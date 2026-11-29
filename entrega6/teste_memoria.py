# -*- coding: utf-8 -*-
"""Entrega 6 - testes da memória, sem chave e sem rede.

    python entrega6/teste_memoria.py
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import memoria as mem
from memoria import ag, ca

RAIZ = Path(__file__).resolve().parent.parent
JSON_MAXLUB = RAIZ / "entrega5" / "dev_checkpoints_agente" / "geracao_img_maxlub.json"
MSG_PROVA = "Não agende inadimplentes."
BOM = """version 1.0
time "campo":
  vendedores ativos
parametros "ativos":
  do time("campo")
  quando cliente ativo
  frequencia 14 dias
parametros "resto":
  do time("campo")
  frequencia 30 dias
"""
SEM_ACAO = 'version 1.0\nparametros "x":\n  do time("a")\n  quando cliente ativo\n'

TESTES = []


def teste(f):
    TESTES.append(f)
    return f


def saida_json(gobr, premissas=("p1",), perguntas=("q1", "q2")):
    return json.dumps({"gobr": gobr, "premissas": list(premissas), "perguntas": list(perguntas)})


def no(regra_id=None, folha=None):
    meta = {"regra_id": regra_id, "titulo": f"Regra {regra_id}", "gobr": BOM} if regra_id else \
        {"folha": folha, "caminho": "", "pagina_impressa_ini": 1, "pagina_impressa_fim": 2}
    return SimpleNamespace(node=SimpleNamespace(metadata=meta, text=f"texto de {regra_id or folha}"), score=0.5)


def deps(saidas=(), log=None, sem_llm=False):
    log = log if log is not None else []
    fila = iter(saidas)

    def gerar(sistema, usuario):
        log.append(("gerar", usuario))
        x = next(fila)
        if isinstance(x, Exception):
            raise x
        return {"texto": x, "tokens_entrada": 10, "tokens_saida": 5, "tokens_raciocinio": 1, "tokens_total": 16,
                "segundos": 1.0}

    def responder(pergunta, contexto):
        log.append(("responder", pergunta))
        return {"texto": "resposta do manual", "tokens_entrada": 3, "tokens_saida": 2, "tokens_raciocinio": 0,
                "tokens_total": 5, "segundos": 0.5}

    def buscar_regras(consulta, excluir=()):
        log.append(("regras", consulta))
        return [ca.cf.descrever_regra(no(f"r{i}"), i) for i in (1, 2, 3)]

    def buscar_manual(consulta):
        log.append(("manual", consulta))
        return [ca.cf.descrever_trecho(no(folha="7.1"), 1)]

    return ag.Dependencias(buscar_regras=buscar_regras, buscar_manual=buscar_manual,
                           gerar=None if sem_llm else gerar, responder=None if sem_llm else responder,
                           contar=len, dormir=lambda s: None)


def grafo(saidas=(), log=None, sem_llm=False):
    return ag.construir_grafo(deps(saidas, log, sem_llm))


def registro_prova():
    item = json.loads(JSON_MAXLUB.read_text(encoding="utf-8"))
    ultima = item["tentativas"][-1]
    return {"conversa_id": "img_maxlub", "turno": ultima["n"], "gobr": ultima["gobr"],
            "perguntas_abertas": list(ultima["perguntas"]),
            "premissas": [{"texto": p, "julgamento": "aberta"} for p in ultima["premissas"]],
            "status": item["status"]}


def semear(conversa_id, gobr="version 1.0\nGOBR-VELHO\n", status="aceita", turno=1):
    mem._registros[conversa_id] = {
        "conversa_id": conversa_id, "turno": turno, "gobr": gobr, "status": status,
        "perguntas_abertas": ["pergunta velha que nao pode sumir"],
        "premissas": [{"texto": "premissa velha", "julgamento": "confirmada"}],
    }
    return mem._registros[conversa_id]


@teste
def wrapper_sem_sufixo_devolve_o_par_da_entrega_5():
    recusas = [{"codigo": "bloco_sem_acao", "texto": "falta ação"}]
    args = ("Ativos a cada 14 dias.", "ctx", "version\n", recusas)
    assert mem._SUFIXO.get() is None
    assert ca.montar_prompt_gerar(*args[:2], anterior=args[2], recusas=args[3]) == mem._original(
        *args[:2], anterior=args[2], recusas=args[3])
    sistema, usuario = ca.montar_prompt_gerar(*args[:2], anterior=args[2], recusas=args[3])
    assert sistema == ca.SISTEMA_GERAR and "A tentativa anterior foi recusada" in usuario
    assert ca.USUARIO_CORRIGIR.split("{", 1)[0].strip() in usuario


@teste
def turno_de_prova_soma_1264_e_a_mensagem_fica_so_no_template():
    reg = registro_prova()
    gobr, q1 = reg["gobr"], reg["perguntas_abertas"][0]
    sufixo = mem.montar_sufixo(reg)
    assert (len(gobr), len(q1), len(sufixo) - len(gobr) - len(q1), len(sufixo)) == (1066, 114, 84, 1264)
    assert sufixo == ("Rascunho vigente:\n" + "-" * 21 + "\n" + gobr + "\n" + "-" * 21 + "\n"
                      + "Pergunta respondida: " + q1)
    assert not mem.pede_outra_regra(MSG_PROVA)
    mem._registros["img_maxlub"] = reg
    token = mem._SUFIXO.set(mem._sufixo_do_turno("img_maxlub", MSG_PROVA))
    try:
        sistema, usuario = ca.montar_prompt_gerar(MSG_PROVA, "BUSCA-DESTE-TURNO")
        original = mem._original(MSG_PROVA, "BUSCA-DESTE-TURNO")
    finally:
        mem._SUFIXO.reset(token)
    assert sistema == original[0]
    assert usuario == original[1] + "\n" + sufixo
    assert usuario.count(MSG_PROVA) == 1 and MSG_PROVA not in sufixo
    assert "BUSCA-DESTE-TURNO" in usuario and usuario.index(MSG_PROVA) < usuario.index("Rascunho vigente:")
    assert reg["gobr"] in sufixo and sufixo[sufixo.index(gobr):sufixo.index(gobr) + len(gobr)] == gobr


@teste
def segunda_e_terceira_perguntas_nao_entram_no_sufixo():
    reg = registro_prova()
    sufixo = mem.montar_sufixo(reg)
    assert reg["perguntas_abertas"][0] in sufixo
    assert reg["perguntas_abertas"][1] not in sufixo
    assert reg["perguntas_abertas"][2] not in sufixo


@teste
def pedido_1_nao_arma_sufixo_e_aceita_substitui_o_rascunho():
    semear("pedido", gobr="version 1.0\nGOBR-VELHO\n", turno=4)
    mensagem = "Crie outra regra com ativos a cada 14 dias."
    assert mem.pede_outra_regra(mensagem) and mem._sufixo_do_turno("pedido", mensagem) is None
    log = []
    res = mem.turno("pedido", mensagem, grafo([
        saida_json(SEM_ACAO, premissas=["premissa da primeira"], perguntas=["pergunta da primeira"]),
        saida_json(BOM, premissas=["premissa nova"], perguntas=["pergunta nova"]),
    ], log))
    assert res["status"] == "aceita" and log[0] == ("regras", mensagem)
    assert all("Rascunho vigente:" not in u and "GOBR-VELHO" not in u for nome, u in log if nome == "gerar")
    reg = mem._registros["pedido"]
    assert reg["gobr"] == res["tentativas"][-1]["gobr"] == BOM
    assert reg["perguntas_abertas"] == ["pergunta nova"]
    assert reg["premissas"] == [{"texto": "premissa nova", "julgamento": "aberta"}]
    assert reg["turno"] == 5 and reg["status"] == "aceita"
    assert "pergunta da primeira" not in reg["perguntas_abertas"]
    assert set(res) == set(ag.CAMPOS_SAIDA)


@teste
def desfechos_sem_rascunho_deixam_o_registro_quieto():
    antes = json.dumps(semear("quieto"), ensure_ascii=False)
    casos = [
        ("Ativos a cada 14 dias.", [RuntimeError("503")] * (ca.RETENTATIVAS_INFRA + 1), False, "erro_infra"),
        ("Como separo os clientes inadimplentes?", [], False, "resposta_linguagem"),
        ("Oi, tudo bem?", [], False, "fora_do_escopo"),
        ("Ativos a cada 14 dias.", [], True, None),
    ]
    for mensagem, saidas, sem_llm, status in casos:
        log = []
        res = mem.turno("quieto", mensagem, grafo(saidas, log, sem_llm))
        assert res["status"] == status, (mensagem, res["status"])
        assert json.dumps(mem._registros["quieto"], ensure_ascii=False) == antes


@teste
def invalida_poe_a_marca_acima_do_rascunho():
    log = []
    res = mem.turno("inv", "Ativos a cada 14 dias.", grafo([saida_json(SEM_ACAO), saida_json(SEM_ACAO)], log))
    reg = mem._registros["inv"]
    assert res["status"] == "invalida" and reg["status"] == "invalida"
    assert reg["gobr"] == res["tentativas"][-1]["gobr"]
    sufixo = mem.montar_sufixo(reg)
    assert sufixo.startswith(ca.MARCA_NAO_VALIDADO + "\nRascunho vigente:\n")
    assert sufixo.split("Rascunho vigente:", 1)[0] == ca.MARCA_NAO_VALIDADO + "\n"
    assert reg["gobr"] in sufixo and ca.MARCA_NAO_VALIDADO == "NÃO VALIDADO"


@teste
def premissa_aberta_some_e_as_julgadas_a_mao_entram_depois_da_pergunta():
    reg = registro_prova()
    reg["conversa_id"] = "julgadas"
    reg["premissas"] = [
        {"texto": "premissa que permanece aberta", "julgamento": "aberta"},
        {"texto": "premissa que o teste confirma", "julgamento": "confirmada"},
        {"texto": "premissa que o teste derruba", "julgamento": "derrubada"},
    ]
    mem._registros["julgadas"] = reg
    sufixo = mem.montar_sufixo(mem._registros["julgadas"])
    assert "premissa que permanece aberta" not in sufixo
    confirmada = "Premissa confirmada: premissa que o teste confirma"
    derrubada = "Premissa derrubada: premissa que o teste derruba"
    assert sufixo.index("Pergunta respondida:") < sufixo.index(confirmada) < sufixo.index(derrubada)
    token = mem._SUFIXO.set(sufixo)
    try:
        _, usuario = ca.montar_prompt_gerar("pode manter", "ctx")
    finally:
        mem._SUFIXO.reset(token)
    assert confirmada in usuario and derrubada in usuario and "premissa que permanece aberta" not in usuario
    sem_pergunta = dict(reg, perguntas_abertas=[])
    texto = mem.montar_sufixo(sem_pergunta)
    assert "Pergunta respondida:" not in texto and confirmada in texto and derrubada in texto


@teste
def dois_ids_no_mesmo_processo_nao_se_leem():
    def marcado(marca, dias):
        return (f'version 1.0\ntime "campo":\n  vendedores ativos\n'
                f'parametros "{marca}":\n  do time("campo")\n  quando cliente ativo\n'
                f'  frequencia {dias} dias\nparametros "resto {marca}":\n  do time("campo")\n'
                f'  frequencia 30 dias\n')

    gobr_a, gobr_b = marcado("marca-a", 14), marcado("marca-b", 21)
    ra = mem.turno("id-a", "Ativos a cada 14 dias.", grafo([saida_json(gobr_a, perguntas=["qa"])]))
    rb = mem.turno("id-b", "Inativos a cada 30 dias.", grafo([saida_json(gobr_b, perguntas=["qb"])]))
    assert ra["status"] == rb["status"] == "aceita"
    log = []
    mem.turno("id-b", MSG_PROVA, grafo([saida_json(gobr_b, perguntas=["qb2"])], log))
    usuario = next(u for nome, u in log if nome == "gerar")
    assert "marca-b" in usuario and "marca-a" not in usuario
    assert mem._registros["id-a"]["gobr"] == gobr_a
    assert "marca-a" not in mem._registros["id-b"]["gobr"]
    assert mem._registros["id-a"]["perguntas_abertas"] == ["qa"]


@teste
def um_turno_nao_cria_arquivo():
    antes = {p.resolve() for p in RAIZ.rglob("*") if p.is_file()}
    mem.turno("disco", "Ativos a cada 14 dias.", grafo([saida_json(BOM, perguntas=["qd"])]))
    depois = {p.resolve() for p in RAIZ.rglob("*") if p.is_file()}
    assert depois == antes
    assert mem._registros["disco"]["status"] == "aceita"


def main():
    ca.cf.configurar_saida()
    passaram = falhas = 0
    for f in TESTES:
        try:
            f()
            passaram += 1
            print(f"ok     {f.__name__}")
        except AssertionError as e:
            falhas += 1
            print(f"FALHA  {f.__name__}: {e}")
            traceback.print_exc(limit=-3)
        except Exception as e:
            falhas += 1
            print(f"ERRO   {f.__name__}: {type(e).__name__}: {e}")
            traceback.print_exc(limit=-4)
    print(f"\n{passaram}/{len(TESTES)} testes passaram; {falhas} falharam")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
