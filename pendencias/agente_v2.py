# -*- coding: utf-8 -*-
"""Rodada de pendências - o agente v2: agentes especializados coordenados por um supervisor em código (D12).

  leitor       arquivo (PDF ou imagem) -> texto; ficha padrão (entrada_padrao) -> descrição canônica
  triagem      roteador v2 (V1: assunto alheio com palavra comum vai para `nenhum`)
  pesquisador  regras (R4 da Entrega 5; na avaliação esconde a referência e as gêmeas) e manual; contexto da Entrega 4
  redator      LLM: o prompt da Entrega 5 (JSON gobr, premissas, perguntas); na correção, recusas e exigências faltantes
  revisor      validador da Entrega 5 protegido (falha_do_parser) + conferência de exigências (exigencias.py)
  linguagem    LLM: pergunta sobre a linguagem (prompt da Entrega 4)
O supervisor são as arestas condicionais: nenhum LLM decide o próximo passo. No máximo 2 gerações por turno e 2
buscas no manual. Erros do redator (FalhaDeInfra, ParadaPorCota, ErroDeCliente, PendenteLLM) sobem a quem chamou.

    python pendencias/agente_v2.py "mensagem"                      # redator Claude (chave em llm.CHAVE_ANTHROPIC)
    python pendencias/agente_v2.py --arquivo exemplos/RegraMaxlub.pdf
    python pendencias/agente_v2.py --ficha minha_regra.txt          # entrada no padrão (ver entrada_padrao.py)
    python pendencias/agente_v2.py --modelo-entrada                 # mostra o padrão de entrada
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import TypedDict

import comum_v2 as v2
import entrada_padrao as ep
import exigencias as ex
import imagem as im
import memoria_v2 as mv2
import roteador_v2 as rv2
from comum_v2 import ca, cf


class Estado(TypedDict, total=False):
    mensagem: str
    arquivo: str
    excluir: list
    leitura: dict
    ficha: bool
    conversa: dict
    decisao_conversa: str
    mensagem_busca: str
    mensagem_exigencias: str
    sufixo_rascunho: str
    rota: str
    motivo_rota: str
    regras: list
    manual: list
    consulta_manual: str
    buscas_manual: int
    contexto: str
    tentativas: list
    gobr: str
    resposta: str
    status: str
    erro: str
    agentes: list
    tokens: dict


class Deps:
    def __init__(self, *, buscar_regras, buscar_manual, redator, variante="V1", relogio=time.perf_counter):
        self.buscar_regras, self.buscar_manual, self.redator = buscar_regras, buscar_manual, redator
        self.variante, self.relogio = variante, relogio


def _passo(e: Estado, agente: str) -> list:
    return list(e.get("agentes") or []) + [agente]


def _tokens(e: Estado, chamada: dict) -> dict:
    t = dict(e.get("tokens") or {"entrada": 0, "saida": 0, "chamadas": 0})
    t["entrada"] += chamada.get("tokens_entrada") or 0
    t["saida"] += chamada.get("tokens_saida") or 0
    t["chamadas"] += 0 if chamada.get("do_checkpoint") else 1
    return t


def criar_agentes(d: Deps) -> dict:
    def leitor(e: Estado) -> dict:
        saida = {"agentes": _passo(e, "leitor"), "ficha": False}
        msg = e.get("mensagem") or ""
        if e.get("arquivo"):
            try:
                leitura = im.ler_entrada(e["arquivo"], im.leitor_do_redator(d.redator))
            except im.ErroDeEntrada as erro:
                return {**saida, "status": "erro_entrada", "resposta": str(erro)}
            saida["leitura"], msg = leitura, leitura["texto"]
        if ep.eh_ficha(msg):
            f = ep.analisar(msg)
            if saida.get("leitura"):
                antes = len(f.observacoes)
                f = ep.aproveitar(f)
                saida["leitura"]["avisos"] = list(saida["leitura"].get("avisos") or []) + f.observacoes[antes:]
            if f.problemas:
                return {**saida, "status": "erro_entrada", "mensagem": msg, "resposta":
                        "A ficha tem problemas:\n" + "\n".join(f"- {p}" for p in f.problemas) + "\n\n" +
                        ep.INSTRUCOES_FICHA}
            saida["ficha"], msg = True, ep.descricao(f)
        saida["mensagem"] = msg
        return saida

    def triagem(e: Estado) -> dict:
        passo = {"agentes": _passo(e, "triagem")}
        if e.get("ficha"):
            return {**passo, "rota": "regras", "motivo_rota": "ficha no padrão de entrada",
                    "decisao_conversa": "nova_regra"}
        conv = e.get("conversa") or {}
        if (conv.get("gobr") or "").strip():
            decisao = mv2.decidir(e["mensagem"], conv)
            if decisao == "continuacao":
                return {**passo, "rota": "regras", "motivo_rota": "continuação do rascunho",
                        "decisao_conversa": decisao,
                        "mensagem_busca": mv2.consulta_de_busca(conv, e["mensagem"]),
                        "mensagem_exigencias": e["mensagem"],
                        "sufixo_rascunho": mv2.montar_sufixo(conv, e["mensagem"])}
            if decisao == "pergunta_linguagem":
                return {**passo, "rota": "manual", "motivo_rota": "pergunta sobre a linguagem",
                        "decisao_conversa": decisao}
            if decisao == "fora_do_escopo":
                return {**passo, "rota": "nenhum", "motivo_rota": "outro assunto, com rascunho vigente",
                        "decisao_conversa": decisao}
            passo["decisao_conversa"] = "nova_regra"
        r = rv2.rotear_v2(e["mensagem"], d.variante)
        return {**passo, "rota": r["rota"], "motivo_rota": r["motivo"]}

    def pesquisador(e: Estado) -> dict:
        saida = {"agentes": _passo(e, "pesquisador")}
        regras = e.get("regras") or []
        consulta_regras = e.get("mensagem_busca") or e["mensagem"]
        if e["rota"] in ("regras", "ambos") and not regras:
            regras = d.buscar_regras(consulta_regras, excluir=tuple(e.get("excluir") or ()))
        manual = e.get("manual") or []
        buscas = e.get("buscas_manual") or 0
        consulta = e.get("consulta_manual") or (e["mensagem"] if e["rota"] in ("manual", "ambos") and not buscas
                                                else None)
        if consulta and buscas < v2.MAX_BUSCAS_MANUAL_TURNO:
            manual, buscas = d.buscar_manual(consulta), buscas + 1
        saida.update(regras=regras, manual=manual, buscas_manual=buscas, consulta_manual=None,
                     contexto=cf.montar_contexto(regras, manual))
        return saida

    def redator(e: Estado) -> dict:
        anteriores = list(e.get("tentativas") or [])
        ultima = anteriores[-1] if anteriores else None
        sistema, usuario = ca.montar_prompt_gerar(e["mensagem"], e["contexto"],
                                                  anterior=ultima["gobr"] if ultima else None,
                                                  recusas=ultima["para_correcao"] if ultima else None)
        usuario = mv2.inserir_rascunho(usuario, e.get("sufixo_rascunho"))
        chamada = d.redator.gerar(sistema, usuario)
        saida = ca.interpretar_saida(chamada["texto"])
        anteriores.append({"n": len(anteriores) + 1, "gobr": saida["gobr"] if saida else "",
                           "premissas": saida["premissas"] if saida else [],
                           "perguntas": saida["perguntas"] if saida else [], "saida_valida": saida is not None,
                           "finish_reason": chamada.get("finish_reason"), "chave": chamada.get("chave")})
        gobr = next((t["gobr"] for t in reversed(anteriores) if t["gobr"]), "")   # N14: não apaga o anterior
        return {"tentativas": anteriores, "gobr": gobr, "tokens": _tokens(e, chamada),
                "agentes": _passo(e, "redator")}

    def revisor(e: Estado) -> dict:
        tentativas = [dict(t) for t in e["tentativas"]]
        t = tentativas[-1]
        v = ex.validar_v2(t["gobr"] if t["saida_valida"] else "")
        texto_ex = e.get("mensagem_exigencias") or e["mensagem"]
        conf = ex.conferir(ex.extrair(texto_ex), t["gobr"]) if t["saida_valida"] else \
            {"faltando": [], "nao_conferiveis": [], "erro_parser": None}
        faltas = [{"codigo": "exigencia_faltando", "linha": None, "texto": f"a mensagem pede {f.texto()}"}
                  for f in conf["faltando"]]
        t.update(aceita_forma=v["aceita"], recusas=v["recusas"], avisos=v["avisos"],
                 faltando=[f.texto() for f in conf["faltando"]],
                 nao_conferiveis=[f.trecho for f in conf["nao_conferiveis"]],
                 aceita=v["aceita"] and not faltas, para_correcao=v["recusas"] + faltas)
        saida = {"tentativas": tentativas, "agentes": _passo(e, "revisor")}
        if not t["aceita"] and len(tentativas) < v2.MAX_TENTATIVAS:
            conhecidas = [r for r in v["recusas"] if r["codigo"] in ca.CONSULTA_MANUAL]
            partes = [ca.consulta_manual_das_recusas(conhecidas, t["gobr"]), ex.consulta_manual(conf["faltando"])]
            saida["consulta_manual"] = " ".join(p for p in partes if p) or None
        return saida

    def linguagem(e: Estado) -> dict:
        chamada = d.redator.responder(e["mensagem"], e["contexto"])
        return {"resposta": chamada["texto"], "status": "resposta_linguagem", "tokens": _tokens(e, chamada),
                "agentes": _passo(e, "linguagem")}

    def encerrar(e: Estado) -> dict:
        if e.get("status") in ("erro_entrada", "resposta_linguagem"):
            return {}
        if e.get("rota") == "nenhum":
            return {"status": "fora_do_escopo", "resposta": ca.MSG_FORA_DO_ESCOPO + "\n\nPadrão de entrada:\n" +
                    ep.INSTRUCOES_FICHA}
        return {"status": "aceita" if e["tentativas"][-1]["aceita"] else "invalida"}

    return {"leitor": leitor, "triagem": triagem, "pesquisador": pesquisador, "redator": redator,
            "revisor": revisor, "linguagem": linguagem, "encerrar": encerrar}


# ------------------------------------------------------------------ supervisor (arestas em código) ----
def depois_do_leitor(e: Estado) -> str:
    return "encerrar" if e.get("status") == "erro_entrada" else "triagem"


def depois_da_triagem(e: Estado) -> str:
    return "encerrar" if e["rota"] == "nenhum" else "pesquisador"


def depois_do_pesquisador(e: Estado) -> str:
    return "linguagem" if e["rota"] == "manual" else "redator"


def depois_do_revisor(e: Estado) -> str:
    t = e["tentativas"][-1]
    if t["aceita"] or len(e["tentativas"]) >= v2.MAX_TENTATIVAS:
        return "encerrar"
    return "pesquisador" if e.get("consulta_manual") and (e.get("buscas_manual") or 0) < v2.MAX_BUSCAS_MANUAL_TURNO \
        else "redator"


def construir_grafo(d: Deps):
    from langgraph.graph import END, START, StateGraph
    g = StateGraph(Estado)
    for nome, f in criar_agentes(d).items():
        g.add_node(nome, f)
    g.add_edge(START, "leitor")
    g.add_conditional_edges("leitor", depois_do_leitor, ["triagem", "encerrar"])
    g.add_conditional_edges("triagem", depois_da_triagem, ["pesquisador", "encerrar"])
    g.add_conditional_edges("pesquisador", depois_do_pesquisador, ["linguagem", "redator"])
    g.add_edge("redator", "revisor")
    g.add_conditional_edges("revisor", depois_do_revisor, ["encerrar", "pesquisador", "redator"])
    g.add_edge("linguagem", "encerrar")
    g.add_edge("encerrar", END)
    return g.compile()


def executar(grafo, mensagem: str = "", arquivo=None, excluir=(), conversa=None) -> dict:
    t0 = time.perf_counter()
    final = grafo.invoke({"mensagem": mensagem, "arquivo": str(arquivo) if arquivo else None,
                          "excluir": list(excluir), "conversa": conversa}, {"recursion_limit": 40})
    final["segundos"] = round(time.perf_counter() - t0, 2)
    return final


def formatar(res: dict) -> str:
    linhas = [f"Agentes: {' -> '.join(res.get('agentes') or [])}", f"Rota: {res.get('rota')} ({res.get('motivo_rota')})"]
    if res.get("decisao_conversa"):
        linhas.append(f"Conversa: {res['decisao_conversa']}")
    if res.get("leitura"):
        linhas += ["", "Li no arquivo (confira):", res["leitura"]["texto"]]
        if res["leitura"].get("avisos"):
            linhas.append("Trechos para você confirmar:")
            linhas += [f"  - {a}" for a in res["leitura"]["avisos"]]
    if res["status"] in ("aceita", "invalida"):
        t = res["tentativas"][-1]
        marca = "" if res["status"] == "aceita" else f" - {ca.MARCA_NAO_VALIDADO}"
        linhas += ["", f"=== GOBR ({len(res['tentativas'])} tentativa(s)){marca} ===", res["gobr"].rstrip()]
        if res["status"] == "invalida":
            linhas += ["", "Problemas:", ca.formatar_recusas(t["para_correcao"])]
        pontos = [f"[premissa] {p}" for p in t["premissas"]] + [f"[pergunta] {p}" for p in t["perguntas"]]
        pontos += [f"[não conferível pelo GOBR] {p}" for p in t["nao_conferiveis"]]
        pontos += [f"[validador] {a['texto']}" for a in t["avisos"]]
        if pontos:
            linhas += ["", "Pontos de atenção:"] + [f"  - {p}" for p in pontos]
    else:
        linhas += ["", res.get("resposta") or ""]
    tk = res.get("tokens") or {}
    linhas += ["", f"Status: {res['status']} | {res.get('segundos')} s | tokens entrada {tk.get('entrada', 0)}, "
                   f"saída {tk.get('saida', 0)} | chamadas novas {tk.get('chamadas', 0)}"]
    return "\n".join(linhas)


def montar(redator=None, variante: str = "V1"):
    import llm
    if redator is None:
        redator = llm.RedatorClaude(cache=llm.CachePorChamada(v2.PASTA_EXECUCOES / "interativo" / "chamadas"),
                                    avisar=cf.imprimir)
    cfg = ca.carregar_config_agente()
    buscador = ca.Buscador()
    buscador.preparar(cfg)
    return construir_grafo(Deps(buscar_regras=lambda c, excluir=(): buscador.buscar_regras(c, cfg, excluir=excluir),
                                buscar_manual=buscador.buscar_manual, redator=redator, variante=variante))


def main(argv=None) -> int:
    cf.configurar_saida()
    p = argparse.ArgumentParser(description="Agente GOBR v2 (agentes com supervisor em código).")
    p.add_argument("mensagem", nargs="?", default="")
    p.add_argument("--arquivo", help="PDF, PNG ou JPG com a regra")
    p.add_argument("--ficha", help="arquivo de texto com a ficha no padrão de entrada")
    p.add_argument("--modelo-entrada", action="store_true", help="mostra o padrão de entrada e sai")
    p.add_argument("--sessao", action="store_true", help="várias entradas; modelos carregados uma vez")
    a = p.parse_args(argv)
    if a.modelo_entrada:
        print(ep.INSTRUCOES_FICHA)
        return 0
    if a.sessao:
        grafo = montar()
        print("Entrada: uma mensagem; 'arquivo: CAMINHO' (PDF/PNG/JPG); 'ficha: CAMINHO' (texto no padrão); "
              "'modelo' mostra a ficha; linha vazia ou 'sair' encerra.")
        print("Com um rascunho aceito, uma resposta curta ('Sim.', 'Pode ser 30 dias.') continua a mesma regra; "
              "'nova' descarta o rascunho.")
        conversa = None
        while True:
            try:
                linha = input("entrada> ").strip()
            except EOFError:
                break
            if not linha or linha.lower() == "sair":
                break
            if linha.lower() == "modelo":
                print(ep.INSTRUCOES_FICHA)
                continue
            if linha.lower() == "nova":
                conversa = None
                print("Rascunho descartado: a próxima mensagem começa outra regra.\n")
                continue
            try:
                if linha.lower().startswith("arquivo:"):
                    res = executar(grafo, "", linha.split(":", 1)[1].strip())
                elif linha.lower().startswith("ficha:"):
                    res = executar(grafo, Path(linha.split(":", 1)[1].strip()).read_text(encoding="utf-8"))
                else:
                    res = executar(grafo, linha, conversa=conversa)
                print(formatar(res), "\n")
                conversa = mv2.atualizar(conversa, res)
            except Exception as e:  # noqa: BLE001  (a sessão continua; a mensagem não leva a chave)
                print(f"Erro neste turno: {type(e).__name__}: {str(e)[:300]}\n")
        return 0
    mensagem = Path(a.ficha).read_text(encoding="utf-8") if a.ficha else a.mensagem
    if not mensagem and not a.arquivo:
        p.error("informe a mensagem, --arquivo ou --ficha")
    res = executar(montar(), mensagem, a.arquivo)
    print(formatar(res))
    return 0 if res["status"] in ("aceita", "resposta_linguagem", "fora_do_escopo") else 1


if __name__ == "__main__":
    sys.exit(main())
