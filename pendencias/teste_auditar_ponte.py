# -*- coding: utf-8 -*-
"""Testes sem modelo da fila e da auditoria da ponte (auditar_ponte.py). Tudo em pasta temporária."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import auditar_ponte as ap
from _teste import Suite

suite = Suite("auditar_ponte")


def _ponte(tmp: Path, chave="abc", tipo="gerar", imagem=None):
    (tmp / "ponte" / "pedidos").mkdir(parents=True)
    (tmp / "ponte" / "respostas").mkdir(parents=True)
    pedido = {"chave": chave, "tipo": tipo, "sistema": "s", "usuario": "u", "schema": None, "imagem": imagem}
    (tmp / "ponte" / "pedidos" / f"{chave}.json").write_text(json.dumps(pedido), encoding="utf-8")
    return tmp / "ponte"


def _agente(wf: Path, nome: str, chave: str, usos: list[tuple[str, dict]], modelo="sonnet"):
    wf.mkdir(parents=True, exist_ok=True)
    (wf / f"agent-{nome}.meta.json").write_text(json.dumps({"description": ap.ROTULO + chave, "model": modelo}),
                                                encoding="utf-8")
    linhas = [json.dumps({"type": "assistant", "message": {"content": [
        {"type": "tool_use", "name": n, "input": i} for n, i in usos]}})]
    (wf / f"agent-{nome}.jsonl").write_text("\n".join(linhas) + "\n", encoding="utf-8")


def _resposta(pasta: Path, chave: str, resposta):
    (pasta / "respostas" / f"{chave}.json").write_text(json.dumps({"chave": chave, "resposta": resposta}),
                                                       encoding="utf-8")


BOA = {"gobr": "version 1.0\n", "premissas": [], "perguntas": ["q"]}


@suite.teste
def fila_lista_so_pedidos_sem_resposta_e_nao_mostra_conteudo():
    with tempfile.TemporaryDirectory() as t:
        p = _ponte(Path(t))
        f = ap.fila(p)
        assert [x["chave"] for x in f] == ["abc"] and set(f[0]) == {"chave", "pedido", "resposta"}
        _resposta(p, "abc", BOA)
        assert ap.fila(p) == []


@suite.teste
def agente_que_so_le_o_pedido_e_grava_a_resposta_passa():
    with tempfile.TemporaryDirectory() as t:
        p = _ponte(Path(t))
        _resposta(p, "abc", BOA)
        _agente(Path(t) / "wf", "1", "abc", [("Read", {"file_path": str(p / "pedidos" / "abc.json")}),
                                             ("Write", {"file_path": str(p / "respostas" / "abc.json")}),
                                             ("StructuredOutput", {"chave": "abc", "ok": True})])
        r = ap.auditar(p, Path(t) / "wf", Path(t))
        assert r["ok"] == 1 and not r["violacoes"] and not r["formato"] and r["modelos"] == {"sonnet": 1}


@suite.teste
def agente_que_abre_outro_arquivo_e_descartado_com_aplicar():
    with tempfile.TemporaryDirectory() as t:
        p = _ponte(Path(t))
        _resposta(p, "abc", BOA)
        _agente(Path(t) / "wf", "1", "abc", [("Read", {"file_path": str(p / "pedidos" / "abc.json")}),
                                             ("Read", {"file_path": str(Path(t) / "exemplos" / "RegraMaxlub.gobr")}),
                                             ("Write", {"file_path": str(p / "respostas" / "abc.json")})])
        r = ap.auditar(p, Path(t) / "wf", Path(t), aplicar=True)
        assert r["violacoes"] and r["violacoes"][0]["chave"] == "abc"
        assert not (p / "respostas" / "abc.json").exists() and [x["chave"] for x in ap.fila(p)] == ["abc"]


@suite.teste
def bash_grep_e_glob_sao_violacao():
    with tempfile.TemporaryDirectory() as t:
        p = _ponte(Path(t))
        _resposta(p, "abc", BOA)
        _agente(Path(t) / "wf", "1", "abc", [("Grep", {"pattern": "inadimpl"}), ("Bash", {"command": "ls"})])
        r = ap.auditar(p, Path(t) / "wf", Path(t))
        assert r["ok"] == 0 and r["violacoes"][0]["tipo"] == ["Bash(sem arquivo)", "Grep(sem arquivo)"]


@suite.teste
def leitura_da_imagem_do_pedido_e_permitida():
    with tempfile.TemporaryDirectory() as t:
        img = Path(t) / "fixtures" / "v1vidros.png"
        img.parent.mkdir(parents=True)
        img.write_bytes(b"png")
        p = _ponte(Path(t), tipo="ler_imagem", imagem={"caminho": "fixtures/v1vidros.png", "sha256": "x"})
        _resposta(p, "abc", "Regra 01: ativos -> 14 dias")
        _agente(Path(t) / "wf", "1", "abc", [("Read", {"file_path": str(p / "pedidos" / "abc.json")}),
                                             ("Read", {"file_path": str(img)}),
                                             ("Write", {"file_path": str(p / "respostas" / "abc.json")})])
        r = ap.auditar(p, Path(t) / "wf", Path(t))
        assert r["ok"] == 1 and not r["violacoes"]


@suite.teste
def resposta_fora_do_formato_e_recusada():
    with tempfile.TemporaryDirectory() as t:
        p = _ponte(Path(t))
        _resposta(p, "abc", {"gobr": "", "premissas": "x", "perguntas": []})
        _agente(Path(t) / "wf", "1", "abc", [("Read", {"file_path": str(p / "pedidos" / "abc.json")}),
                                             ("Write", {"file_path": str(p / "respostas" / "abc.json")})])
        r = ap.auditar(p, Path(t) / "wf", Path(t), aplicar=True)
        assert r["formato"] and not (p / "respostas" / "abc.json").exists()


@suite.teste
def caminho_do_git_bash_equivale_ao_do_windows():
    assert ap._norm("/c/Users/x/a.json") == ap._norm("C:\\Users\\x\\a.json")


if __name__ == "__main__":
    suite.main()
