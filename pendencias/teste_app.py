# -*- coding: utf-8 -*-
"""Testes sem modelo e sem rede das funções auxiliares da interface (app.py): custo por chamada, registrador de
chamadas, cache desligado, resumo do turno e histórico em disco.

    python pendencias/teste_app.py

app.py chama main() na última linha; aqui o código é lido, a chamada final a main() é retirada e o resto é executado
num módulo próprio. Nenhuma tela é desenhada e nenhum modelo é carregado (carregar_agente não é chamada).
"""
from __future__ import annotations

import ast
import json
import tempfile
import time
import types
from pathlib import Path

import llm
from _teste import Pulado, Suite

suite = Suite("app")
AQUI = Path(__file__).resolve().parent
PRECOS = {"claude": {"entrada": 2.0, "saida": 10.0}, "gemini": {"entrada": 1.0, "saida": 4.0}}
_APP = {}


def _app():
    """app.py sem a chamada final a main(), num módulo à parte (carregado uma vez)."""
    if "m" in _APP:
        return _APP["m"]
    try:
        import pandas  # noqa: F401
        import streamlit  # noqa: F401
    except ImportError as e:
        raise Pulado(f"streamlit/pandas ausentes ({e}); pip install -r pendencias/requirements-app.txt")
    caminho = AQUI / "app.py"
    arvore = ast.parse(caminho.read_text(encoding="utf-8"), filename=str(caminho))
    ultimo = arvore.body[-1]
    assert (isinstance(ultimo, ast.Expr) and isinstance(ultimo.value, ast.Call)
            and getattr(ultimo.value.func, "id", None) == "main"), "app.py deveria terminar em main()"
    arvore.body = [n for n in arvore.body
                   if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)
                           and getattr(n.value.func, "id", None) == "main")]
    m = types.ModuleType("app_sem_main")
    m.__file__ = str(caminho)
    try:
        exec(compile(arvore, str(caminho), "exec"), m.__dict__)
    except ImportError as e:
        raise Pulado(f"dependência de app.py ausente ({e})")
    _APP["m"] = m
    return m


# ------------------------------------------------------------------ custo ----
@suite.teste
def custo_da_chamada_usa_preco_por_milhao_e_zera_cache_e_erro():
    app = _app()
    c = {"provedor": "claude", "tokens_entrada": 1_000_000, "tokens_saida": 1_000_000}
    assert abs(app.custo_da_chamada(c, PRECOS) - 12.0) < 1e-9
    assert app.custo_da_chamada({**c, "do_checkpoint": True}, PRECOS) == 0
    assert app.custo_da_chamada({**c, "erro": "FalhaDeInfra"}, PRECOS) == 0
    g = {"provedor": "gemini", "tokens_entrada": 1_000_000, "tokens_saida": 500_000, "tokens_raciocinio": 500_000}
    assert abs(app.custo_da_chamada(g, PRECOS) - 5.0) < 1e-9          # raciocínio é cobrado como saída
    assert app.custo_da_chamada({"provedor": "outro", "tokens_entrada": 10}, PRECOS) == 0
    assert app.custo_da_chamada({"provedor": "claude", "tokens_entrada": None, "tokens_saida": None}, PRECOS) == 0


# ------------------------------------------------------------------ registrador ----
class _RedatorFalso:
    provedor = "claude"
    modelo = "modelo-falso"

    def __init__(self):
        self.extra = "delegado"

    def gerar(self, sistema, usuario):
        time.sleep(0.01)
        return {"tipo": "gerar", "provedor": self.provedor, "texto": f"{sistema}|{usuario}", "tokens_entrada": 3}

    def responder(self, pergunta, contexto):
        return {"tipo": "responder", "provedor": self.provedor, "texto": pergunta}

    def ler_imagem(self, caminho):
        return {"tipo": "ler_imagem", "provedor": self.provedor, "texto": str(caminho)}


class _RedatorQueFalha(_RedatorFalso):
    def gerar(self, sistema, usuario):
        raise llm.FalhaDeInfra("sobrecarga", "x", tentativas=[{"classe": "sobrecarga"}])


@suite.teste
def redator_observado_registra_chamadas_e_delega_atributos():
    app = _app()
    obs = app.RedatorObservado(_RedatorFalso())
    assert obs.gerar("s", "u")["texto"] == "s|u"
    assert obs.responder("p", "c")["texto"] == "p"
    assert obs.ler_imagem("img.png")["texto"] == "img.png"
    assert [c["tipo"] for c in obs.chamadas] == ["gerar", "responder", "ler_imagem"]
    assert all(isinstance(c["segundos_parede"], float) and c["segundos_parede"] >= 0 for c in obs.chamadas)
    assert obs.chamadas[0]["tokens_entrada"] == 3
    assert obs.provedor == "claude" and obs.modelo == "modelo-falso" and obs.extra == "delegado"


@suite.teste
def redator_observado_registra_falha_e_repassa_a_excecao():
    app = _app()
    obs = app.RedatorObservado(_RedatorQueFalha())
    try:
        obs.gerar("s", "u")
        raise AssertionError("a FalhaDeInfra deveria ser repassada")
    except llm.FalhaDeInfra as e:
        assert e.classe == "sobrecarga"
    [c] = obs.chamadas
    assert c["erro"] == "FalhaDeInfra" and c["tipo"] == "gerar" and c["provedor"] == "claude"
    assert c["modelo"] == "modelo-falso" and c["tentativas"] == [{"classe": "sobrecarga"}] and c["segundos"] >= 0
    assert app.custo_da_chamada(c, PRECOS) == 0
    obs.responder("p", "c")                                   # depois da falha, as outras chamadas seguem
    assert len(obs.chamadas) == 2 and "erro" not in obs.chamadas[1]


@suite.teste
def redator_claude_de_verdade_com_http_falso_gera_chamada_com_custo():
    app = _app()
    corpo = {"content": [{"type": "tool_use", "input": {"gobr": "x", "premissas": [], "perguntas": []}}],
             "usage": {"input_tokens": 1_000_000, "output_tokens": 100_000}, "stop_reason": "tool_use", "model": "m"}
    with tempfile.TemporaryDirectory() as t:
        base = llm.RedatorClaude(cache=app.SemCache(Path(t)), enviar=lambda c: (200, corpo), dormir=lambda s: None,
                                 aleatorio=lambda: 0.0)
        obs = app.RedatorObservado(base)
        obs.gerar("sis", "usu")
        obs.gerar("sis", "usu")                                # sem cache: vai de novo ao "modelo"
        assert not list(Path(t).iterdir())
    assert len(obs.chamadas) == 2 and not any(c["do_checkpoint"] for c in obs.chamadas)
    c = obs.chamadas[0]
    assert c["provedor"] == "claude" and c["tokens_entrada"] == 1_000_000
    assert abs(app.custo_da_chamada(c, PRECOS) - 3.0) < 1e-9


# ------------------------------------------------------------------ cache desligado ----
@suite.teste
def sem_cache_nao_le_nem_grava_arquivo():
    app = _app()
    with tempfile.TemporaryDirectory() as t:
        pasta = Path(t) / "chamadas"
        cache = app.SemCache(pasta)
        assert isinstance(cache, llm.CachePorChamada)
        assert cache.ler("abc") is None
        reg = {"texto": "oi", "tokens_entrada": 1}
        assert cache.gravar("abc", reg) == {"texto": "oi", "tokens_entrada": 1, "chave": "abc"}
        assert reg == {"texto": "oi", "tokens_entrada": 1}         # não altera o registro recebido
        assert cache.ler("abc") is None
        assert not pasta.exists() and not list(Path(t).iterdir())


# ------------------------------------------------------------------ resumo do turno ----
@suite.teste
def resumo_do_turno_soma_chamadas_novas_cache_retentativas_tokens_e_custo():
    app = _app()
    res = {"status": "aceita", "rota": "regras", "tentativas": [{}, {}], "segundos": 10.0}
    chamadas = [
        {"provedor": "claude", "tokens_entrada": 1_000_000, "tokens_saida": 1_000_000, "segundos": 2.0,
         "do_checkpoint": False, "tentativas": [{"classe": "ok"}]},
        {"provedor": "claude", "tokens_entrada": 500, "tokens_saida": 500, "segundos": 9.0,
         "do_checkpoint": True, "tentativas": [{"classe": "ok"}]},
        {"provedor": "claude", "tokens_entrada": 1_000_000, "tokens_saida": 0, "tokens_raciocinio": 1_000_000,
         "segundos": 3.5, "do_checkpoint": False, "tentativas": [{"classe": "sobrecarga"}, {"classe": "ok"}]},
    ]
    r = app.resumo_do_turno(res, chamadas, PRECOS, "x" * 100, "claude")
    assert r["status"] == "aceita" and r["rota"] == "regras" and r["redator"] == "claude"
    assert r["entrada"] == "x" * 80 and r["tentativas_gobr"] == 2 and r["segundos"] == 10.0
    assert r["chamadas_novas"] == 2 and r["do_cache"] == 1 and r["retentativas"] == 1
    assert r["segundos_modelo"] == 5.5
    assert r["tokens_entrada"] == 2_000_000 and r["tokens_saida"] == 2_000_000
    assert r["custo_usd"] == 24.0
    json.dumps(r)                                              # vai para o .jsonl


@suite.teste
def resumo_do_turno_sem_chamadas_e_com_falha():
    app = _app()
    falha = {"tipo": "gerar", "provedor": "claude", "erro": "FalhaDeInfra", "segundos": 1.0,
             "tentativas": [{"classe": "sobrecarga"}] * 3}
    r = app.resumo_do_turno({"status": "fora_do_escopo"}, [falha], PRECOS, "pergunta", "gemini")
    assert r["chamadas_novas"] == 0 and r["do_cache"] == 0 and r["custo_usd"] == 0
    assert r["retentativas"] == 2 and r["tentativas_gobr"] == 0 and r["segundos"] == 0
    r = app.resumo_do_turno({}, [], PRECOS, "", "claude")
    assert r["chamadas_novas"] == 0 and r["tokens_entrada"] == 0 and r["segundos_modelo"] == 0


# ------------------------------------------------------------------ histórico ----
@suite.teste
def gravar_log_e_ler_log_fazem_ida_e_volta_numa_pasta_temporaria():
    app = _app()
    antes = (app.PASTA_INTERATIVA, app.ARQ_LOG)
    with tempfile.TemporaryDirectory() as t:
        pasta = Path(t) / "interativo"
        app.PASTA_INTERATIVA, app.ARQ_LOG = pasta, pasta / "observabilidade.jsonl"
        try:
            assert app.ler_log() == []
            regs = [{"status": "aceita", "custo_usd": 0.01, "entrada": "Não agendar inadimplentes"},
                    {"status": "invalida", "custo_usd": 0.0, "entrada": "ficha: GRUPO"}]
            for reg in regs:
                app.gravar_log(reg)
            assert app.ler_log() == regs
            with app.ARQ_LOG.open("a", encoding="utf-8") as f:
                f.write("linha quebrada\n\n")
            assert app.ler_log() == regs                          # linha que não é JSON é ignorada
            assert "Não agendar" in app.ARQ_LOG.read_text(encoding="utf-8")
        finally:
            app.PASTA_INTERATIVA, app.ARQ_LOG = antes
    assert app.ARQ_LOG == antes[1]


if __name__ == "__main__":
    suite.main()
