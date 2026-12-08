# -*- coding: utf-8 -*-
"""Rodada de pendências - padrão de entrada do usuário (a "ficha da regra").

Em vez de texto livre, a pessoa preenche uma ficha com chaves fixas, no mesmo formato das imagens de exemplo do
enunciado (grupo, critério, ação). O código lê a ficha sem modelo, aponta o que falta antes de qualquer chamada e
monta uma descrição canônica. Essa descrição vai para a busca, para o redator e para a conferência de exigências.
Texto livre continua aceito (é o que os conjuntos de dev e de teste usam).

    python pendencias/entrada_padrao.py modelo        # imprime o modelo da ficha
    python pendencias/entrada_padrao.py conferir ARQ  # lê uma ficha e mostra a descrição ou os problemas
"""
from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from comum_v2 import ca

MODELO_FICHA = """\
TIME: televendas
GRUPO: Ativos | CRITÉRIO: pedido nos últimos 60 dias | AÇÃO: a cada 14 dias
GRUPO: Risco de inatividade | CRITÉRIO: pedido entre 60 e 90 dias | AÇÃO: a cada 7 dias
GRUPO: Inativos | CRITÉRIO: sem pedido há mais de 90 dias | AÇÃO: a cada 28 dias
GRUPO: Prospects | CRITÉRIO: ciclo de vida prospect | AÇÃO: a cada 7 dias
NÃO AGENDAR: inadimplentes
NÃO AGENDAR: clientes na rota da semana do externo
DIAS: dias úteis
OBSERVAÇÃO: capacidade de 35 clientes por dia
"""

INSTRUCOES_FICHA = (
    "Preencha uma linha por item, nesta ordem de prioridade (o cliente cai no primeiro grupo em que se encaixa):\n"
    "  TIME: nome do time (opcional)\n"
    "  GRUPO: nome | CRITÉRIO: quem entra | AÇÃO: a cada N dias (ou semanas), semanal, quinzenal, mensal ou "
    "não agendar\n"
    "  NÃO AGENDAR: quem fica fora da agenda\n"
    "  DIAS: dias de atendimento (opcional)\n"
    "  OBSERVAÇÃO: o que mais importa (opcional; vira ponto de atenção)\n"
    "Exemplo:\n" + MODELO_FICHA)

_CHAVES = ("time", "grupo", "nao agendar", "dias", "observacao")
_RE_LINHA = re.compile(r"^\s*(time|grupo|nao agendar|dias|observacao|observacoes)\s*:\s*(.*)$")
_RE_ACAO = re.compile(r"^(?:a cada \d+ ?(?:dias?|semanas?|mes|meses)|de \d+ em \d+ dias|semanal|quinzenal|mensal|"
                      r"nao agendar)$")


@dataclass
class Ficha:
    time: str | None = None
    grupos: list = field(default_factory=list)          # [{nome, criterio, acao}]
    nao_agendar: list = field(default_factory=list)
    dias: str | None = None
    observacoes: list = field(default_factory=list)
    problemas: list = field(default_factory=list)


def eh_ficha(texto: str) -> bool:
    """A mensagem segue o padrão: tem ao menos uma linha GRUPO: ou NÃO AGENDAR:."""
    return any(_RE_LINHA.match(ca.normalizar(l)) and ca.normalizar(l).split(":")[0].strip() in ("grupo", "nao agendar")
               for l in texto.splitlines())


def analisar(texto: str) -> Ficha:
    f = Ficha()
    for n, bruta in enumerate(texto.splitlines(), 1):
        if not bruta.strip():
            continue
        norm = ca.normalizar(bruta)
        m = _RE_LINHA.match(norm)
        if not m:
            f.problemas.append(f"linha {n} fora do padrão: {bruta.strip()!r}")
            continue
        chave = m.group(1)
        valor = bruta.split(":", 1)[1].strip()
        if not valor:
            f.problemas.append(f"linha {n}: {chave.upper()} sem conteúdo")
        elif chave == "time":
            f.time = valor
        elif chave == "dias":
            f.dias = valor
        elif chave.startswith("observac"):
            f.observacoes.append(valor)
        elif chave == "nao agendar":
            f.nao_agendar.append(valor)
        else:
            partes = [p.strip() for p in bruta.split("|")]
            campos = {"grupo": None, "criterio": None, "acao": None}
            for p in partes:
                k, _, v = p.partition(":")
                k = ca.normalizar(k).strip()
                if k in campos:
                    campos[k] = v.strip() or None
            if not campos["grupo"]:
                f.problemas.append(f"linha {n}: GRUPO sem nome")
            if not campos["acao"]:
                f.problemas.append(f"linha {n}: falta AÇÃO (ex.: 'a cada 14 dias' ou 'não agendar')")
            elif not _RE_ACAO.match(ca.normalizar(campos["acao"]).strip(" .")):
                f.problemas.append(f"linha {n}: AÇÃO não reconhecida: {campos['acao']!r}")
            f.grupos.append({"nome": campos["grupo"], "criterio": campos["criterio"], "acao": campos["acao"]})
    if not f.grupos and not f.nao_agendar:
        f.problemas.append("a ficha não tem nenhuma linha GRUPO nem NÃO AGENDAR")
    return f


def aproveitar(f: Ficha) -> Ficha:
    """Imagem transcrita com uma ação ilegível não pode zerar o turno.

    Grupo cuja ação o padrão não reconhece vira observação. Se sobra grupo ou
    "não agendar", os problemas deixam de barrar a geração e passam a ser texto
    para o usuário confirmar. Ficha digitada pela pessoa não passa por aqui.
    """
    vazio = re.compile(r"^\[?\s*nao (?:consta|informad[oa]|legivel)\s*\]?$")
    if f.time and vazio.match(ca.normalizar(f.time).strip(" .")):
        f.time = None
    if f.dias and vazio.match(ca.normalizar(f.dias).strip(" .")):
        f.dias = None
    bons = []
    for g in f.grupos:
        acao = ca.normalizar(g.get("acao") or "").strip(" .")
        if acao and _RE_ACAO.match(acao):
            bons.append(g)
            continue
        nome = g.get("nome") or "grupo sem nome"
        crit = g.get("criterio") or "sem critério"
        lida = g.get("acao") or "sem ação"
        f.observacoes.append(f"trecho lido sem ação utilizável: {nome} ({crit}); ação lida: {lida}")
    f.grupos = bons
    if f.problemas and (f.grupos or f.nao_agendar):
        f.observacoes.extend(p for p in f.problemas if "AÇÃO" not in p)
        f.problemas = []
    return f


def descricao(f: Ficha) -> str:
    """A descrição canônica, na ordem da ficha: é o que a busca, o redator e a conferência recebem."""
    frases = [f"Regra para o time {f.time}."] if f.time else []
    for g in f.grupos:
        crit = f" ({g['criterio']})" if g["criterio"] else ""
        frases.append(f"Clientes {g['nome']}{crit}: {g['acao']}.")
    frases += [f"Não agendar {x}." for x in f.nao_agendar]
    if f.dias:
        frases.append(f"Atendimento em {f.dias}.")
    frases += [f"Observação: {o}." for o in f.observacoes]
    frases.append("Os grupos estão em ordem de prioridade.")
    return " ".join(frases)


def main(argv=None) -> int:
    ca.cf.configurar_saida()
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["modelo"]:
        print(INSTRUCOES_FICHA)
        return 0
    if argv[:1] == ["conferir"] and len(argv) > 1:
        f = analisar(Path(argv[1]).read_text(encoding="utf-8"))
        if f.problemas:
            print("Problemas na ficha:\n" + "\n".join(f"  - {p}" for p in f.problemas))
            return 1
        print(descricao(f))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
