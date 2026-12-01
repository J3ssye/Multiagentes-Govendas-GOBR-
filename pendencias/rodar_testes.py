# -*- coding: utf-8 -*-
"""Roda todos os testes sem modelo e sem rede da rodada de pendências (pendencias/teste_*.py).

    python pendencias/rodar_testes.py            # só os desta pasta
    python pendencias/rodar_testes.py --todas    # também os das Entregas 5 e 6 (subprocesso, sem a chave)

Cada arquivo teste_*.py define `suite = Suite(...)`. A saída termina com "N/M testes passaram; F falharam; P pulados".
O processo roda sem GOOGLE_API_KEY, GEMINI_API_KEY e ANTHROPIC_API_KEY: nenhum teste pode chamar um modelo.
"""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

from _teste import configurar_saida  # noqa: E402

VARIAVEIS_DE_CHAVE = ("GOOGLE_API_KEY", "GEMINI_API_KEY", "ANTHROPIC_API_KEY")


def ambiente_sem_chave() -> dict:
    env = {k: v for k, v in os.environ.items() if k not in VARIAVEIS_DE_CHAVE}
    env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1", "PYTHONIOENCODING": "utf-8",
                "PYTHONDONTWRITEBYTECODE": "1"})
    return env


def rodar_desta_pasta() -> list[dict]:
    for nome in VARIAVEIS_DE_CHAVE:
        os.environ.pop(nome, None)
    os.environ.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
    resultados = []
    for arq in sorted(AQUI.glob("teste_*.py")):
        modulo = importlib.import_module(arq.stem)
        suite = getattr(modulo, "suite", None)
        if suite is None:
            print(f"AVISO  {arq.name} não define `suite`")
            continue
        resultados.append(suite.rodar())
    return resultados


def rodar_entregas_anteriores() -> list[dict]:
    resultados = []
    for pasta, arq in (("entrega5", "teste_plumbing_agente.py"), ("entrega6", "teste_memoria.py")):
        r = subprocess.run([sys.executable, arq], cwd=RAIZ / pasta, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=ambiente_sem_chave())
        ultima = [l for l in r.stdout.splitlines() if "testes passaram" in l]
        print(f"[{pasta}/{arq}] {ultima[-1] if ultima else '(sem resumo)'}")
        if r.returncode != 0:
            print(r.stdout[-2000:])
            print(r.stderr[-2000:])
        resultados.append({"suite": f"{pasta}/{arq}", "linha": ultima[-1] if ultima else "", "rc": r.returncode})
    return resultados


def main() -> int:
    configurar_saida()
    resultados = rodar_desta_pasta()
    total = sum(r["total"] for r in resultados)
    passaram = sum(r["passaram"] for r in resultados)
    falharam = sum(r["falharam"] for r in resultados)
    pulados = sum(r["pulados"] for r in resultados)
    print(f"\n{passaram}/{total} testes passaram; {falharam} falharam; {pulados} pulados")
    rc = 1 if falharam else 0
    if "--todas" in sys.argv:
        print()
        rc = max(rc, max((r["rc"] for r in rodar_entregas_anteriores()), default=0))
    return rc


if __name__ == "__main__":
    sys.exit(main())
