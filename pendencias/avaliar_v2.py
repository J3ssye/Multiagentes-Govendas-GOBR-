# -*- coding: utf-8 -*-
"""Rodada de pendências - desenvolvimento e teste do agente v2 (regra_pendencias.md, seções 11 a 13).

    python pendencias/avaliar_v2.py dev   --redator claude [--imagens]   # 14 de dev (+ 3 imagens ponta a ponta)
    python pendencias/avaliar_v2.py teste --redator claude               # UMA vez, com a trava; só o progresso

Checkpoint por item (só status final) e por chamada (llm.CachePorChamada): retomar não paga de novo. Falha de
infraestrutura deixa o item pendente; 3 seguidas param (disjuntor). Cota diária e erro de cliente param.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import agente_v2 as ag
import comum_v2 as v2
import llm
import roteador_v2 as rv2
from comum_v2 import ca, cf

FINAIS = ("aceita", "invalida", "resposta_linguagem", "fora_do_escopo", "erro_entrada")
IMAGENS = {"img_infinitto": "exemplos/RegraInfinittoDesign.pdf", "img_maxlub": "exemplos/RegraMaxlub.pdf",
           "img_v1vidros": "exemplos/V1Vidros-RegraComercial.pdf"}


def redator(nome: str, pasta: Path, avisar=None):
    cache = llm.CachePorChamada(pasta / "chamadas")
    if nome == "claude":
        return llm.RedatorClaude(cache=cache, avisar=avisar)
    if nome == "gemini":
        return llm.RedatorGemini(cache=cache, contador=llm.ContadorDeCota(v2.PASTA_COTA), avisar=avisar)
    raise ValueError(f"redator desconhecido nesta linha de comando: {nome}")


def item(c: dict, res: dict) -> dict:
    t = res.get("tentativas") or []
    p = t[0] if t else {}
    return {"id": c["id"], "rota": res.get("rota"), "status": res["status"], "n_tentativas": len(t),
            "G1_forma_1a": bool(p.get("aceita_forma")), "E1_completa_1a": bool(p.get("aceita")),
            "aceita_ao_fim": res["status"] == "aceita",
            "faltando_1a": p.get("faltando") or [], "faltando_fim": (t[-1].get("faltando") if t else []) or [],
            "recusas_fim": [r["codigo"] for r in (t[-1].get("recusas") if t else []) or []],
            "nao_conferiveis": len(p.get("nao_conferiveis") or []), "premissas": len(p.get("premissas") or []),
            "perguntas": len(p.get("perguntas") or []), "agentes": res.get("agentes"),
            "regras": [r["regra_id"] for r in res.get("regras") or []], "tokens": res.get("tokens"),
            "segundos": res.get("segundos"), "leitura": (res.get("leitura") or {}).get("origem"),
            "gobr": res.get("gobr"), "tentativas": t}


def rodar(grafo, consultas, pasta: Path, *, detalhar=True, arquivos=None) -> list:
    pasta_itens = pasta / "itens"
    pasta_itens.mkdir(parents=True, exist_ok=True)
    itens, seguidas = [], 0
    for i, c in enumerate(consultas, 1):
        arq = pasta_itens / f"{c['id']}.json"
        if arq.exists():
            itens.append(json.loads(arq.read_text(encoding="utf-8")))
            continue
        try:
            res = ag.executar(grafo, c["consulta"], (arquivos or {}).get(c["id"]),
                              excluir=v2.excluir_com_gemeas(c.get("relevantes")))
        except llm.FalhaDeInfra as e:
            seguidas += 1
            print(f"  {i}/{len(consultas)}: falha de infraestrutura ({e.classe if hasattr(e, 'classe') else ''}); "
                  f"fica pendente")
            if seguidas >= v2.DISJUNTOR_ITENS_SEGUIDOS:
                print("  disjuntor: 3 itens seguidos com falha; pare e retome depois")
                break
            continue
        except (llm.ParadaPorCota, llm.ErroDeCliente) as e:
            print(f"  parada: {e}")
            break
        seguidas = 0
        x = item(c, res)
        cf.gravar_exclusivo(arq, json.dumps(x, ensure_ascii=False, indent=1))
        itens.append(x)
        print(f"  {i}/{len(consultas)}" + (f" {c['id']}: {x['status']} em {x['n_tentativas']} tentativa(s)"
                                           if detalhar else ""))
    return itens


def metricas(itens: list, n_total: int) -> dict:
    g = [x for x in itens if x["status"] in ("aceita", "invalida")]
    tk = [x["tokens"] or {} for x in itens]
    seg = [x["segundos"] for x in itens if x["segundos"] is not None]
    return {"n": n_total, "concluidos": len(itens), "pendentes": n_total - len(itens), "com_gobr": len(g),
            "G1_forma_na_1a": sum(x["G1_forma_1a"] for x in g),
            "E1_forma_e_exigencias_na_1a": sum(x["E1_completa_1a"] for x in g),
            "esquecidas_que_a_E5_aceitaria": sum(x["G1_forma_1a"] and not x["E1_completa_1a"] for x in g),
            "G2_aceita_ao_fim": sum(x["aceita_ao_fim"] for x in g),
            "nao_validado": sum(x["status"] == "invalida" for x in g),
            "status": {s: sum(1 for x in itens if x["status"] == s) for s in sorted({x["status"] for x in itens})},
            "tentativas": {str(k): sum(1 for x in g if x["n_tentativas"] == k) for k in (1, 2)},
            "tokens_entrada": sum(t.get("entrada", 0) for t in tk), "tokens_saida": sum(t.get("saida", 0) for t in tk),
            "chamadas": sum(t.get("chamadas", 0) for t in tk),
            "segundos_mediana": statistics.median(seg) if seg else None, "segundos_max": max(seg) if seg else None}


def roteamento(conjunto: str) -> dict:
    e5, novas = rv2.carregar(conjunto)
    escolha = json.loads((v2.AQUI / "escolha_roteador.json").read_text(encoding="utf-8"))["variante_escolhida"]
    return {v: {"originais": rv2.medir(e5, v), "novas": rv2.medir(novas, v)} for v in ("E5", escolha)}


def formatar_md(r: dict, titulo: str) -> str:
    m = r["geracao"]
    d = m["com_gobr"]
    linhas = [f"# {titulo}", "", f"Redator: {r['redator']} ({r['modelo']}). Commit: `{(r['versao']['commit'] or '')[:7]}`. "
              f"Regra: sha256 `{r['regra_sha256'][:12]}...`.", "", "## Geração", "",
              f"Concluídos {m['concluidos']} de {m['n']} (pendentes {m['pendentes']}); com GOBR: {d}.", "",
              f"- G1 forma na 1ª tentativa (critério da Entrega 5): {m['G1_forma_na_1a']} de {d}",
              f"- E1 forma e exigências na 1ª tentativa: {m['E1_forma_e_exigencias_na_1a']} de {d}",
              f"- Exigência esquecida que a Entrega 5 aceitaria: {m['esquecidas_que_a_E5_aceitaria']} de {d}",
              f"- G2 aceita ao fim (forma e exigências): {m['G2_aceita_ao_fim']} de {d}",
              f"- NÃO VALIDADO: {m['nao_validado']}; status: {m['status']}; tentativas: {m['tentativas']}",
              f"- Tokens: entrada {m['tokens_entrada']}, saída {m['tokens_saida']}; chamadas novas {m['chamadas']}",
              f"- Turno (s): mediana {m['segundos_mediana']}, máximo {m['segundos_max']}", ""]
    for nome, v in (r.get("roteamento") or {}).items():
        linhas.append(f"- Roteador {nome}: originais rota {v['originais']['rota']}/{v['originais']['n']}, desfecho "
                      f"{v['originais']['desfecho']}/{v['originais']['n']}; novas rota {v['novas']['rota']}/"
                      f"{v['novas']['n']}")
    if r.get("imagens"):
        linhas += ["", "## Imagem → GOBR (demonstração, n = 3)", ""]
        linhas += [f"- {x['id']}: leitura {x['leitura']}, {x['status']}, faltando ao fim {x['faltando_fim']}"
                   for x in r["imagens"]]
    linhas += ["", "## Por item", "", "| id | status | tent. | G1 | E1 | faltando na 1ª |", "|---|---|---|---|---|---|"]
    linhas += [f"| {x['id']} | {x['status']} | {x['n_tentativas']} | {int(x['G1_forma_1a'])} | {int(x['E1_completa_1a'])} | "
               f"{'; '.join(f[:60] for f in x['faltando_1a'])} |" for x in r["itens"]]
    return "\n".join(linhas) + "\n"


def _so_a_chave_mudou(arq: Path) -> bool:
    """llm.py difere do commit só na linha CHAVE_ANTHROPIC (a chave fica fora do git). Não lê nem mostra a chave:
    compara o arquivo commitado com o atual, ambos com essa linha zerada."""
    import subprocess
    r = subprocess.run(["git", "--no-optional-locks", "-C", str(v2.RAIZ), "show", f"HEAD:pendencias/{arq.name}"],
                       capture_output=True, encoding="utf-8", errors="replace", timeout=30)
    return r.returncode == 0 and v2.sem_linha_da_chave(r.stdout).strip() == \
        v2.sem_linha_da_chave(arq.read_text(encoding="utf-8")).strip()


def trava_teste(nome: str) -> list[str]:
    problemas = []
    ok, _ = v2.conferir_regra()
    if not ok:
        problemas.append("o sha256 da regra não é o registrado em comum_v2.HASH_REGRA_V2")
    regra = ca.estado_git(v2.ARQ_REGRA_V2)
    if not regra["commitado"]:
        problemas.append(f"regra: {regra['erro']}")
    for arq in [*(v2.AQUI / n for n in v2.ARQUIVOS_DE_CODIGO if (v2.AQUI / n).exists()),
                v2.AQUI / "entrada_padrao.py", v2.AQUI / "escolha_roteador.json"]:
        e = ca.estado_git(arq)
        if not e["commitado"] and not (arq.name == "llm.py" and _so_a_chave_mudou(arq)):
            problemas.append(f"código: {e['erro']}")
    dev_json, _ = v2.arquivos_resultado("dev", nome)
    e = ca.estado_git(dev_json)
    if not e["commitado"]:
        problemas.append(f"dev: {e['erro']}")
    elif regra.get("commit"):
        rc, _ = ca._git(v2.AQUI, "merge-base", "--is-ancestor", regra["commit"], e["commit"])
        if rc != 0 or e["commit"] == regra["commit"]:
            problemas.append("o commit dos resultados de dev não é posterior ao da regra")
    for arq in v2.arquivos_resultado("teste", nome):
        if arq.exists():
            problemas.append(f"{arq.name} já existe: o teste roda uma vez só")
    return problemas


def main(argv=None) -> int:
    cf.configurar_saida()
    p = argparse.ArgumentParser()
    p.add_argument("comando", choices=["dev", "teste"])
    p.add_argument("--redator", default="claude", choices=["claude", "gemini"])
    p.add_argument("--imagens", action="store_true")
    a = p.parse_args(argv)
    if a.comando == "teste":
        problemas = trava_teste(a.redator)
        if problemas:
            print("Nada foi executado. A trava do teste não passou:\n" + "\n".join(f"  - {x}" for x in problemas))
            return 2
    pasta = v2.pasta_execucao(a.comando, a.redator)
    red = redator(a.redator, pasta, avisar=print if a.comando == "dev" else None)
    print("Carregando modelos e índices...")
    grafo = ag.montar(red, variante=json.loads((v2.AQUI / "escolha_roteador.json").read_text(encoding="utf-8"))
                      ["variante_escolhida"])
    consultas = cf.carregar_consultas("regras", a.comando)
    itens = rodar(grafo, consultas, pasta, detalhar=a.comando == "dev")
    res = {"conjunto": a.comando, "redator": a.redator, "modelo": red.modelo, "gerado_em": ca.agora(),
           "regra_sha256": v2.conferir_regra()[1], "versao": v2.versao_do_codigo(),
           "geracao": metricas(itens, len(consultas)), "roteamento": roteamento(a.comando), "itens": itens}
    if a.imagens and a.comando == "dev":
        dev = {c["id"]: c for c in consultas}
        res["imagens"] = rodar(grafo, [{**dev[k], "id": k} for k in IMAGENS], pasta / "imagens",
                               arquivos={k: v2.RAIZ / f for k, f in IMAGENS.items()})
    if res["geracao"]["pendentes"]:
        print(f"{res['geracao']['pendentes']} item(ns) pendente(s): rode de novo para continuar (nada foi gravado).")
        return 3
    arq_json, arq_md = v2.arquivos_resultado(a.comando, a.redator)
    cf.gravar_exclusivo(arq_json, json.dumps(res, ensure_ascii=False, indent=1))
    cf.gravar_exclusivo(arq_md, formatar_md(res, f"Rodada de pendências - {a.comando} ({a.redator})"))
    print(f"Gravados {arq_json.name} e {arq_md.name}.")
    if a.comando == "dev":
        print(formatar_md(res, "dev"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
