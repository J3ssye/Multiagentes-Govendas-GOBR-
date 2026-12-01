# -*- coding: utf-8 -*-
"""Ponte do redator Claude (regra, seção 9): fila de pedidos e auditoria dos agentes que responderam.

    python pendencias/auditar_ponte.py fila <pasta_ponte>
        Imprime, em JSON, os pedidos sem resposta: [{chave, pedido, resposta}] com caminhos absolutos.
        Não imprime o conteúdo de nenhum pedido (no teste, quem orquestra não lê os prompts).

    python pendencias/auditar_ponte.py auditar <pasta_ponte> <pasta_do_workflow> [--aplicar]
        Lê os registros dos agentes "redator ponte: <chave>" do workflow e confere que cada um usou só:
        Read do próprio pedido (e da imagem indicada nele), Write da própria resposta e a saída estruturada.
        Confere também o formato da resposta. Com --aplicar, apaga a resposta de quem violou, e o pedido
        volta para a fila. Imprime só contagens, chaves e o tipo de violação.

A pasta da ponte tem `pedidos/<chave>.json` e `respostas/<chave>.json` (pendencias/llm.py, RedatorPonte).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROTULO = "redator ponte: "
FERRAMENTAS_DE_SAIDA = {"StructuredOutput"}


def _norm(caminho: str | Path) -> str:
    """Caminho comparável: absoluto, barras normais e minúsculas (Windows), com /c/ do Git Bash convertido."""
    s = str(caminho).replace("\\", "/")
    if len(s) > 3 and s[0] == "/" and s[2] == "/" and s[1].isalpha():
        s = f"{s[1]}:/{s[3:]}"
    return os.path.normcase(os.path.abspath(s)).replace("\\", "/").lower()


def fila(pasta_ponte: Path) -> list[dict]:
    pedidos = Path(pasta_ponte) / "pedidos"
    respostas = Path(pasta_ponte) / "respostas"
    saida = []
    for arq in sorted(pedidos.glob("*.json")) if pedidos.is_dir() else []:
        resposta = respostas / arq.name
        if not resposta.exists():
            saida.append({"chave": arq.stem, "pedido": str(arq.resolve()), "resposta": str(resposta.resolve())})
    return saida


def _tool_uses(arq_jsonl: Path) -> list[tuple[str, dict]]:
    usos = []
    for linha in Path(arq_jsonl).read_text(encoding="utf-8").splitlines():
        try:
            reg = json.loads(linha)
        except ValueError:
            continue
        if reg.get("type") != "assistant":
            continue
        conteudo = (reg.get("message") or {}).get("content")
        for bloco in conteudo if isinstance(conteudo, list) else []:
            if isinstance(bloco, dict) and bloco.get("type") == "tool_use":
                usos.append((bloco.get("name"), bloco.get("input") or {}))
    return usos


def _agentes_redatores(pasta_workflow: Path) -> list[dict]:
    agentes = []
    for meta in sorted(Path(pasta_workflow).glob("agent-*.meta.json")):
        try:
            m = json.loads(meta.read_text(encoding="utf-8"))
        except ValueError:
            continue
        desc = m.get("description") or ""
        if not desc.startswith(ROTULO):
            continue
        jsonl = meta.with_name(meta.name.replace(".meta.json", ".jsonl"))
        agentes.append({"chave": desc[len(ROTULO):].strip(), "modelo": m.get("model"), "jsonl": jsonl})
    return agentes


def _imagem_do_pedido(pedido: dict, raiz: Path) -> str | None:
    img = pedido.get("imagem")
    if not img:
        return None
    caminho = Path(img["caminho"])
    return _norm(caminho if caminho.is_absolute() else Path(raiz) / caminho)


def validar_formato(pedido: dict, resposta: dict) -> list[str]:
    problemas = []
    if resposta.get("chave") != pedido.get("chave"):
        problemas.append("chave da resposta difere da do pedido")
    if "resposta" not in resposta:
        problemas.append("resposta sem o campo 'resposta'")
        return problemas
    r = resposta["resposta"]
    if pedido.get("tipo") == "gerar":
        if not isinstance(r, dict):
            problemas.append("gerar: 'resposta' não é objeto")
        else:
            if not isinstance(r.get("gobr"), str) or not r["gobr"].strip():
                problemas.append("gerar: 'gobr' vazio ou ausente")
            for campo in ("premissas", "perguntas"):
                v = r.get(campo)
                if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
                    problemas.append(f"gerar: '{campo}' não é lista de textos")
    elif not isinstance(r, str) or not r.strip():
        problemas.append(f"{pedido.get('tipo')}: 'resposta' não é texto")
    return problemas


def auditar(pasta_ponte: Path, pasta_workflow: Path, raiz: Path, aplicar: bool = False) -> dict:
    pedidos_dir, respostas_dir = Path(pasta_ponte) / "pedidos", Path(pasta_ponte) / "respostas"
    relatorio = {"agentes": 0, "ok": 0, "violacoes": [], "formato": [], "sem_agente": [], "modelos": {}}
    vistos = set()
    for ag in _agentes_redatores(pasta_workflow):
        relatorio["agentes"] += 1
        relatorio["modelos"][str(ag["modelo"])] = relatorio["modelos"].get(str(ag["modelo"]), 0) + 1
        chave = ag["chave"]
        arq_pedido, arq_resposta = pedidos_dir / f"{chave}.json", respostas_dir / f"{chave}.json"
        if not arq_pedido.exists():
            relatorio["violacoes"].append({"chave": chave, "tipo": "pedido inexistente"})
            continue
        pedido = json.loads(arq_pedido.read_text(encoding="utf-8"))
        permitidos_leitura = {_norm(arq_pedido)}
        img = _imagem_do_pedido(pedido, raiz)
        if img:
            permitidos_leitura.add(img)
        problemas = []
        for nome, entrada in _tool_uses(ag["jsonl"]):
            if nome in FERRAMENTAS_DE_SAIDA:
                continue
            alvo = entrada.get("file_path") or entrada.get("path") or ""
            if nome == "Read" and _norm(alvo) in permitidos_leitura:
                continue
            if nome == "Write" and _norm(alvo) == _norm(arq_resposta):
                continue
            problemas.append(f"{nome}({'arquivo não permitido' if alvo else 'sem arquivo'})")
        vistos.add(chave)
        if problemas:
            relatorio["violacoes"].append({"chave": chave, "tipo": sorted(set(problemas))})
            if aplicar and arq_resposta.exists():
                arq_resposta.unlink()
            continue
        if arq_resposta.exists():
            formato = validar_formato(pedido, json.loads(arq_resposta.read_text(encoding="utf-8")))
            if formato:
                relatorio["formato"].append({"chave": chave, "problemas": formato})
                if aplicar:
                    arq_resposta.unlink()
                continue
        relatorio["ok"] += 1
    for resposta in sorted(respostas_dir.glob("*.json")) if respostas_dir.is_dir() else []:
        if resposta.stem not in vistos:
            relatorio["sem_agente"].append(resposta.stem)
    return relatorio


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    if len(argv) >= 2 and argv[0] == "fila":
        print(json.dumps(fila(Path(argv[1])), ensure_ascii=False, indent=1))
        return 0
    if len(argv) >= 3 and argv[0] == "auditar":
        raiz = Path(__file__).resolve().parent.parent
        rel = auditar(Path(argv[1]), Path(argv[2]), raiz, aplicar="--aplicar" in argv)
        print(json.dumps(rel, ensure_ascii=False, indent=1))
        return 1 if rel["violacoes"] or rel["formato"] else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
