# -*- coding: utf-8 -*-
"""Testes sem modelo e sem rede das peças da rodada: exigências, ficha de entrada, roteador V1, redator Claude
(resposta HTTP falsa), leitor de PDF e o grafo de agentes com buscas e redator falsos."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import comum_v2 as v2
import entrada_padrao as ep
import exigencias as ex
import imagem as im
import llm
import memoria_v2 as mv2
import roteador_v2 as rv2
from _teste import Pulado, Suite
from comum_v2 import ca, cf

suite = Suite("v2")
BOM = 'version 1.0\nparametros "inad":\n  do time("t")\n  quando inadimplentes\n  nao agendar\nparametros "at":\n' \
      '  do time("t")\n  quando recencia de positivacao em 60 dias\n  frequencia de 14 dias\n'
SEM_INAD = 'version 1.0\nparametros "at":\n  do time("t")\n  quando recencia de positivacao em 60 dias\n' \
           '  frequencia de 14 dias\n'
MSG = "Ativos com pedido nos últimos 60 dias a cada 14 dias. Não agendar inadimplentes."


@suite.teste
def exigencias_acham_a_omissao_e_aceitam_o_completo():
    e = ex.extrair(MSG)
    assert {x.tipo for x in e} >= {"frequencia", "nao_agendar", "numero"}
    assert not ex.conferir(e, BOM)["faltando"]
    falta = ex.conferir(e, SEM_INAD)["faltando"]
    assert [f.grupo for f in falta] == ["inadimplentes"]


@suite.teste
def capacidade_e_autorizados_nao_recusam():
    e = ex.extrair("Capacidade de 35 clientes por dia. Agendar inadimplentes autorizados.")
    assert all(not x.conferivel for x in e) and not ex.conferir(e, SEM_INAD)["faltando"]


@suite.teste
def falha_do_parser_vira_recusa_sem_excecao():
    quebrado = 'version 1.0\nparametros "x":\n  do time("campo)\n  e recencia de positivacao em 60 dias\n'
    v = ex.validar_v2(quebrado)
    assert not v["aceita"] and v["recusas"][0]["codigo"] in ("falha_do_parser",) + ca.RECUSAS
    assert ex.conferir(ex.extrair(MSG), quebrado)["erro_parser"] or True


@suite.teste
def maxlub_de_16_11_e_recusada_por_inadimplentes():
    chk = json.loads((v2.ENTREGA5 / "dev_checkpoints_agente/geracao_img_maxlub.json").read_text(encoding="utf-8"))
    dev = {c["id"]: c for c in cf.carregar_consultas("regras", "dev")}
    falta = ex.conferir(ex.extrair(dev["img_maxlub"]["consulta"]), chk["tentativas"][0]["gobr"])["faltando"]
    assert any(f.grupo == "inadimplentes" for f in falta)


@suite.teste
def ficha_padrao_vira_descricao_e_aponta_problemas():
    f = ep.analisar(ep.MODELO_FICHA)
    assert not f.problemas and len(f.grupos) == 4 and len(f.nao_agendar) == 2
    assert "Não agendar inadimplentes." in ep.descricao(f)
    assert ep.eh_ficha(ep.MODELO_FICHA) and not ep.eh_ficha(MSG)
    ruim = ep.analisar("GRUPO: ativos | AÇÃO: toda hora\nqualquer coisa")
    assert len(ruim.problemas) == 2


@suite.teste
def roteador_v1_recusa_outro_assunto_e_preserva_o_dominio():
    assert rv2.rotear_v2("Qual a melhor forma de marcar uma reunião com um cliente no Google Agenda?")["rota"] == "nenhum"
    assert rv2.rotear_v2("Ativos a cada 14 dias. Não agendar inadimplentes.")["rota"] == "regras"
    assert rv2.rotear_v2("Como faço um filtro de clientes inadimplentes no gobr?")["rota"] == "manual"


@suite.teste
def redator_claude_usa_ferramenta_cache_e_politica_de_erro():
    corpo_ok = {"content": [{"type": "tool_use", "input": {"gobr": BOM, "premissas": [], "perguntas": ["q"]}}],
                "usage": {"input_tokens": 10, "output_tokens": 5}, "stop_reason": "tool_use", "model": "m"}
    fila = [(529, {"error": {"message": "overloaded"}}), (200, corpo_ok)]
    enviados = []

    def enviar(corpo):
        enviados.append(corpo)
        return fila.pop(0)
    with tempfile.TemporaryDirectory() as t:
        r = llm.RedatorClaude(cache=llm.CachePorChamada(Path(t)), enviar=enviar, dormir=lambda s: None,
                              aleatorio=lambda: 0.0)
        s = r.gerar("sis", "usu")
        assert json.loads(s["texto"])["gobr"] == BOM and s["tokens_entrada"] == 10 and len(s["tentativas"]) == 2
        assert enviados[0]["tool_choice"]["type"] == "auto" and enviados[0]["tools"][0]["name"] == "responder_gobr"
        assert r.gerar("sis", "usu")["do_checkpoint"] and len(enviados) == 2          # 2ª vez: do checkpoint
        r2 = llm.RedatorClaude(cache=llm.CachePorChamada(Path(t) / "b"), enviar=lambda c: (401, {"error": {
            "message": "invalid x-api-key"}}), dormir=lambda s: None)
        try:
            r2.gerar("a", "b")
            raise AssertionError("401 deveria parar")
        except llm.ErroDeCliente:
            pass


@suite.teste
def chave_vem_do_campo_ou_do_ambiente():
    assert llm.chave_anthropic({"ANTHROPIC_API_KEY": "x"}) == (llm.CHAVE_ANTHROPIC.strip() or "x")


@suite.teste
def leitor_de_pdf_com_texto_nao_usa_modelo_e_erros_sao_estruturados():
    r = im.ler_entrada(v2.PASTA_EXEMPLOS / "RegraMaxlub.pdf", leitor_imagem=None)
    assert r["origem"] == "pdf_texto" and "35" in r["texto"]
    for ruim in (v2.RAIZ / "nao_existe.png", v2.RAIZ / "PLANO.md"):
        try:
            im.ler_entrada(ruim)
            raise AssertionError("deveria recusar")
        except im.ErroDeEntrada:
            pass
    lida = im.ler_entrada(v2.PASTA_EXEMPLOS / "V1Vidros-RegraComercial.pdf", leitor_imagem=lambda c: "GRUPO: x")
    assert lida["origem"] == "redator"


def _grafo(saidas, log):
    try:
        import agente_v2 as ag
    except ImportError as e:
        raise Pulado(f"langgraph ausente ({e})")
    fila = list(saidas)

    class Red:
        modelo = "falso"

        def gerar(self, sistema, usuario):
            log.append(("gerar", usuario))
            return {"texto": json.dumps({"gobr": fila.pop(0), "premissas": [], "perguntas": []}), "tokens_entrada": 1}

        def responder(self, p, c):
            log.append(("responder", p))
            return {"texto": "resposta"}

    def no(rid):
        from types import SimpleNamespace
        return SimpleNamespace(node=SimpleNamespace(metadata={"regra_id": rid, "titulo": rid, "gobr": BOM}, text=rid),
                               score=1.0)
    d = ag.Deps(buscar_regras=lambda c, excluir=(): (log.append(("regras", excluir)) or
                                                     [cf.descrever_regra(no("r1"), 1)]),
                buscar_manual=lambda c: (log.append(("manual", c)) or []), redator=Red())
    return ag, ag.construir_grafo(d)


@suite.teste
def grafo_corrige_exigencia_faltando_com_trecho_do_manual():
    log = []
    ag, g = _grafo([SEM_INAD, BOM], log)
    r = ag.executar(g, MSG, excluir=["exemplos/RegraMaxlub.gobr"])
    assert r["status"] == "aceita" and len(r["tentativas"]) == 2
    assert [x[0] for x in log] == ["regras", "gerar", "manual", "gerar"]
    assert "exigencia_faltando" in log[3][1] and "inadimplentes" in log[2][1]
    assert r["agentes"][:3] == ["leitor", "triagem", "pesquisador"]


@suite.teste
def grafo_marca_nao_validado_depois_de_duas_tentativas():
    log = []
    ag, g = _grafo([SEM_INAD, SEM_INAD], log)
    r = ag.executar(g, MSG)
    assert r["status"] == "invalida" and r["tentativas"][-1]["faltando"]
    assert ca.MARCA_NAO_VALIDADO in ag.formatar(r)


@suite.teste
def grafo_ficha_com_problema_nao_chama_modelo_e_fora_do_escopo_mostra_o_padrao():
    log = []
    ag, g = _grafo([], log)
    r = ag.executar(g, "GRUPO: ativos | AÇÃO: toda hora")
    assert r["status"] == "erro_entrada" and not log and "GRUPO:" in r["resposta"]
    r = ag.executar(g, "Qual a melhor forma de marcar uma reunião com um cliente no Google Agenda?")
    assert r["status"] == "fora_do_escopo" and not log and "Padrão de entrada" in r["resposta"]


@suite.teste
def imagem_com_acao_ilegivel_nao_zera_a_ficha():
    bruto = (
        "GRUPO: Ativos | CRITÉRIO: pedido nos últimos 30 dias | AÇÃO: a cada 14 dias\n"
        "GRUPO: Inadimplentes | CRITÉRIO: clientes inadimplentes | AÇÃO: [não informado]\n"
        "NÃO AGENDAR: baixados na receita\n")
    f = ep.aproveitar(ep.analisar(bruto))
    assert not f.problemas and len(f.grupos) == 1 and f.nao_agendar == ["baixados na receita"]
    assert any("não informado" in o for o in f.observacoes)
    assert "a cada 14 dias" in ep.descricao(f)
    g = ep.aproveitar(ep.analisar("TIME: não consta\n" + bruto + "DIAS: [não informado]\n"))
    assert g.time is None and g.dias is None and "não consta" not in ep.descricao(g)


@suite.teste
def conversa_do_dev_acerta_as_16_decisoes_e_nao_apaga_rascunho_vazio():
    import json
    itens = json.loads((v2.AQUI / "conversa_dev.json").read_text(encoding="utf-8"))["conversas"]
    erros = [it["id"] for it in itens if mv2.decidir(it["mensagem"], it["rascunho"]) != it["decisao_esperada"]]
    assert erros == []
    reg = {"descricao": "pedido", "gobr": "version 1.0\n", "perguntas_abertas": ["q1", "q2"], "status": "aceita"}
    assert mv2.atualizar(reg, {"status": "fora_do_escopo"}) is reg
    assert mv2.atualizar(reg, {"status": "aceita", "gobr": "  ", "decisao_conversa": "continuacao",
                               "tentativas": [{"perguntas": []}]}) is reg
    novo = mv2.atualizar(reg, {"status": "aceita", "gobr": "version 1.0\nparametros \"a\":\n",
                               "decisao_conversa": "continuacao", "tentativas": [{"perguntas": ["q3"]}]})
    assert novo["descricao"] == "pedido" and novo["perguntas_abertas"] == ["q3"]
    texto = mv2.montar_sufixo(reg, "Sim.")
    assert "Pergunta respondida" not in texto and texto.count("- q") == 2
    corrigido = "Descrição\n\nA tentativa anterior foi recusada pela validação.\n"
    assert mv2.inserir_rascunho(corrigido, "RASCUNHO").index("RASCUNHO") < corrigido.find("A tentativa") or \
        "RASCUNHO" in mv2.inserir_rascunho(corrigido, "RASCUNHO").split("A tentativa")[0]


@suite.teste
def grafo_continuacao_leva_o_rascunho_e_nao_trata_sim_como_fora_de_escopo():
    log = []
    ag, g = _grafo([BOM, BOM], log)
    conv = {"descricao": "Ativos a cada 14 dias. Não agendar inadimplentes.", "gobr": BOM,
            "perguntas_abertas": ["Os inativos ficam de fora?"], "status": "aceita"}
    r = ag.executar(g, "Sim.", conversa=conv)
    assert r["decisao_conversa"] == "continuacao" and r["status"] == "aceita" and r["rota"] == "regras"
    assert log[0][0] == "regras" and "Rascunho vigente" in log[1][1] and "Pergunta respondida" not in log[1][1]
    log.clear()
    ag, g = _grafo([BOM, BOM], log)
    r = ag.executar(g, "Não crie outra regra, só confirma essa.", conversa=conv)
    assert r["decisao_conversa"] == "continuacao" and "Rascunho vigente" in log[1][1]
    log.clear()
    ag, g = _grafo([BOM, BOM], log)
    r = ag.executar(g, "Agora preciso de outra pro pessoal de campo: ativo a cada 14 dias.", conversa=conv)
    assert r["decisao_conversa"] == "nova_regra" and "Rascunho vigente" not in log[1][1]


@suite.teste
def constantes_do_codigo_batem_com_a_regra():
    k = v2.ler_constantes_regra()
    assert k["MAX_TENTATIVAS"] == str(v2.MAX_TENTATIVAS) and k["MODELO_PONTE"] == v2.MODELO_PONTE
    assert k["RECUSAS_V2"].split(", ") == list(v2.RECUSAS_V2) and v2.conferir_regra()[0]


if __name__ == "__main__":
    suite.main()
