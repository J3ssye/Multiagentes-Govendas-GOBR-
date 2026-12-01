# -*- coding: utf-8 -*-
"""Confere o que vai para o commit: chave de API e dado pessoal de cliente.

    python pendencias/checar_diff.py      # confere `git diff --cached` (só as linhas acrescentadas)

Sai com código 1 se achar algo e 0 se o diff estiver limpo. Nunca imprime o valor de uma chave:
procura o formato (AIza..., sk-ant-...), a atribuição a uma variável de chave e o valor exato das
variáveis GOOGLE_API_KEY, GEMINI_API_KEY e ANTHROPIC_API_KEY do ambiente, sem mostrá-lo.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

PADROES = {
    "chave do Google (AIza...)": re.compile(r"AIza[0-9A-Za-z_\-]{30,}"),
    "chave da Anthropic (sk-ant-...)": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "valor atribuído a variável de chave": re.compile(
        r"(?:GOOGLE|GEMINI|ANTHROPIC)_API_KEY\s*[:=]\s*['\"]?[A-Za-z0-9_\-]{16,}"),
    "CPF": re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"),
    "CNPJ": re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b"),
    "e-mail": re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"),
    "telefone": re.compile(r"(?:\(\d{2}\)\s?|\b\d{2}\s)9?\d{4}-\d{4}\b"),
}
VARIAVEIS_DE_CHAVE = ("GOOGLE_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")


def linhas_acrescentadas(diff: str):
    """(arquivo, número da linha no arquivo novo, texto) de cada linha '+' do diff."""
    arquivo, n = None, 0
    for linha in diff.splitlines():
        if linha.startswith("+++ "):
            arquivo = linha[6:] if linha.startswith("+++ b/") else linha[4:]
            continue
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", linha)
        if m:
            n = int(m.group(1))
            continue
        if linha.startswith("+") and not linha.startswith("+++"):
            yield arquivo, n, linha[1:]
            n += 1
        elif not linha.startswith("-"):
            n += 1


def conferir(diff: str, env=None) -> list[str]:
    env = os.environ if env is None else env
    valores = [(nome, env.get(nome)) for nome in VARIAVEIS_DE_CHAVE if env.get(nome)]
    achados = []
    for arquivo, n, texto in linhas_acrescentadas(diff):
        for nome, valor in valores:
            if valor in texto:
                achados.append(f"{arquivo}:{n}: valor de {nome} do ambiente")
        for rotulo, padrao in PADROES.items():
            if padrao.search(texto):
                achados.append(f"{arquivo}:{n}: {rotulo}")
    return achados


def main() -> int:
    diff = subprocess.run(["git", "diff", "--cached", "--no-color", "-U0"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace").stdout
    achados = conferir(diff)
    if achados:
        print("O diff tem algo que não pode ir para o commit:")
        for a in achados:
            print("  - " + a)
        return 1
    print("diff limpo: sem chave de API e sem dado pessoal")
    return 0


if __name__ == "__main__":
    sys.exit(main())
