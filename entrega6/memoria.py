# -*- coding: utf-8 -*-
"""Entrega 6 - um rascunho de GOBR entre turnos, na memória do processo.

Não altera nó, aresta nem o Estado da Entrega 5. O nó `gerar` continua chamando
`comum_agente.montar_prompt_gerar`; este módulo troca essa função no processo por um
wrapper. O sufixo fica num ContextVar só durante `executar` e o registro é gravado
depois, com os campos que `executar` já devolve. A sessão morre com o processo.
"""
from __future__ import annotations

import re
import sys
from contextvars import ContextVar
from pathlib import Path

ENTREGA5 = Path(__file__).resolve().parent.parent / "entrega5"
if str(ENTREGA5) not in sys.path:
    sys.path.insert(0, str(ENTREGA5))

import agente as ag  # noqa: E402
import comum_agente as ca  # noqa: E402

_TRACO = "-" * 21
_GRAVA = ("aceita", "invalida")
_SUFIXO: ContextVar[str | None] = ContextVar("sufixo_memoria", default=None)
_registros: dict[str, dict] = {}
_original = ca.montar_prompt_gerar


def pede_outra_regra(mensagem: str) -> bool:
    """A mensagem normalizada casa PEDIDO_1. A expressão é a da Entrega 5."""
    return re.search(ca.PEDIDO_1, ca.normalizar(mensagem)) is not None


def montar_sufixo(reg: dict) -> str:
    """O bloco do parecer. O GOBR entra byte a byte. Premissa aberta não gera linha."""
    marca = ca.MARCA_NAO_VALIDADO + "\n" if reg["status"] == "invalida" else ""
    bloco = f"Rascunho vigente:\n{_TRACO}\n{reg['gobr']}\n{_TRACO}\n"
    linhas = []
    if reg["perguntas_abertas"]:
        linhas.append("Pergunta respondida: " + reg["perguntas_abertas"][0])
    for p in reg["premissas"]:
        if p["julgamento"] == "confirmada":
            linhas.append("Premissa confirmada: " + p["texto"])
        elif p["julgamento"] == "derrubada":
            linhas.append("Premissa derrubada: " + p["texto"])
    return marca + bloco + ("\n".join(linhas) if linhas else "")


def montar_prompt_gerar(mensagem: str, contexto: str, anterior: str | None = None,
                        recusas: list | None = None) -> tuple[str, str]:
    """Sem sufixo armado, o par da Entrega 5. Com sufixo, o bloco vai ao fim do texto do usuário."""
    sistema, usuario = _original(mensagem, contexto, anterior=anterior, recusas=recusas)
    sufixo = _SUFIXO.get()
    if not sufixo:
        return sistema, usuario
    return sistema, usuario + "\n" + sufixo


ca.montar_prompt_gerar = montar_prompt_gerar


def _sufixo_do_turno(conversa_id: str, mensagem: str) -> str | None:
    reg = _registros.get(conversa_id)
    if reg is None or pede_outra_regra(mensagem) or reg.get("status") not in _GRAVA:
        return None
    return montar_sufixo(reg)


def _gravar(conversa_id: str, res: dict) -> None:
    ultima = res["tentativas"][-1]
    anterior = _registros.get(conversa_id)
    _registros[conversa_id] = {
        "conversa_id": conversa_id,
        "turno": (anterior["turno"] if anterior else 0) + 1,
        "gobr": ultima["gobr"],
        "perguntas_abertas": list(ultima["perguntas"]),
        "premissas": [{"texto": p, "julgamento": "aberta"} for p in ultima["premissas"]],
        "status": res["status"],
    }


def turno(conversa_id: str, mensagem: str, grafo, *, excluir=(), gravar: bool = True) -> dict:
    """Arma o sufixo imediatamente antes de `executar` e limpa no `finally`. Exceção não grava."""
    token = _SUFIXO.set(_sufixo_do_turno(conversa_id, mensagem))
    try:
        res = ag.executar(grafo, mensagem, excluir)
    finally:
        _SUFIXO.reset(token)
    if gravar and res.get("status") in _GRAVA and res.get("tentativas"):
        _gravar(conversa_id, res)
    return res
