# -*- coding: utf-8 -*-
"""Utilitário de testes sem modelo e sem rede, no estilo das Entregas 4 e 5.

    from _teste import Suite, Pulado
    suite = Suite("exigencias")

    @suite.teste
    def extrai_frequencia():
        assert ...

    if __name__ == "__main__":
        suite.main()

Um teste "pulado" não passou nem falhou: não rodou porque falta um insumo (a mensagem diz qual).
"""
from __future__ import annotations

import sys
import traceback


class Pulado(Exception):
    """Falta um insumo (pacote, arquivo, sistema operacional): o teste não roda."""


class Suite:
    def __init__(self, nome: str):
        self.nome = nome
        self.testes = []

    def teste(self, f):
        self.testes.append(f)
        return f

    def rodar(self, imprimir=print) -> dict:
        passaram = falhas = puladas = 0
        for f in self.testes:
            try:
                f()
                passaram += 1
                imprimir(f"ok     {self.nome}.{f.__name__}")
            except Pulado as e:
                puladas += 1
                imprimir(f"PULADO {self.nome}.{f.__name__}: {e}")
            except AssertionError as e:
                falhas += 1
                imprimir(f"FALHA  {self.nome}.{f.__name__}: {e}")
                traceback.print_exc(limit=-3)
            except SystemExit as e:                       # um teste não pode encerrar o processo
                falhas += 1
                imprimir(f"SAIU   {self.nome}.{f.__name__}: SystemExit({e.code})")
            except Exception as e:  # noqa: BLE001
                falhas += 1
                imprimir(f"ERRO   {self.nome}.{f.__name__}: {type(e).__name__}: {e}")
                traceback.print_exc(limit=-4)
        return {"suite": self.nome, "total": len(self.testes), "passaram": passaram, "falharam": falhas,
                "pulados": puladas}

    def main(self) -> None:
        configurar_saida()
        r = self.rodar()
        print(f"\n{r['passaram']}/{r['total']} testes passaram; {r['falharam']} falharam; {r['pulados']} pulados")
        sys.exit(1 if r["falharam"] else 0)


def configurar_saida() -> None:
    """Saída em UTF-8 no console do Windows (acentos e símbolos)."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
