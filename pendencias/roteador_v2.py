# -*- coding: utf-8 -*-
"""Rodada de pendências - roteador v2, variante V1 (regra, seção 6; P4).

Classe do erro: o domínio da Entrega 5 vale com QUALQUER prefixo do léxico, e 23 dos 31 são palavras comuns.
V1: mensagem que nomeia outro sistema ou outra atividade e não tem termo específico do Govendas vai para `nenhum`;
o resto segue o roteador da Entrega 5 sem mudança (o léxico DOMINIO não muda).

    python pendencias/roteador_v2.py escolher     # dev: Entrega 5 x V1 nas 44 + 20 novas; grava escolha_roteador.json

Desvio declarado no README: V2 e V3 (similaridade semântica) não foram implementadas, por cota.
"""
from __future__ import annotations

import json
import re
import sys

import comum_v2 as v2
from comum_v2 import ca

ESPECIFICOS = ("gobr", "govendas", "gorules", "parametr", "segmentac", "prospect", "inadimpl", "televendas")
# Outros sistemas e ferramentas, e outras atividades. A classe é "nomeia outra coisa"; a lista é de categorias,
# não de frases do dev (rdev_06 cita "Google Agenda": entra pela categoria "Google").
MARCADORES_ALHEIOS = (
    r"google|gmail|outlook|excel|planilha|word|power ?point|teams|zoom|\bmeet\b|whatsapp business|instagram|"
    r"facebook|tiktok|linkedin|youtube|\bmaps\b|waze|uber|ifood|detran|\bapp do banco|aplicativo do banco|"
    r"\bpython\b|javascript|\bsql\b|\bjava\b|calendario do celular|agenda do celular|celular|e-?mail|"
    r"futebol|society|academia|escola|faculdade|aula|aluno|professor|condominio|sindico|apartamento|aluguel|"
    r"remedio|medico|consulta medica|hospital|dentista|churrasco|receita de|bolo|viagem|ferias|hotel|voo|"
    r"aniversario|casamento|festa|carteira de motorista|cnh|imposto de renda|balanco patrimonial|contabilidade|"
    r"reuniao|previsao do tempo|filme|serie|musica|jogo")
_RE_ALHEIO = re.compile(r"\b(?:" + MARCADORES_ALHEIOS + r")")
_RE_ESPECIFICO = re.compile(r"\b(?:" + "|".join(ESPECIFICOS) + r")")


def rotear_v2(mensagem: str, variante: str = "V1") -> dict:
    r = dict(ca.rotear(mensagem))
    if variante == "E5":
        return r
    t = ca.normalizar(mensagem)
    alheio = _RE_ALHEIO.search(t)
    r["marcador_alheio"] = alheio.group(0) if alheio else None
    if alheio and not _RE_ESPECIFICO.search(t) and r["rota"] != "nenhum":
        r.update(rota="nenhum", motivo=f"nomeia outro assunto ('{alheio.group(0)}') sem termo específico do Govendas")
    return r


def medir(itens: list[dict], variante: str) -> dict:
    linhas = []
    for it in itens:
        rota = rotear_v2(it["consulta"], variante)["rota"]
        linhas.append({"id": it["id"], "esperada": it["rota_esperada"], "obtida": rota,
                       "acerto": rota == it["rota_esperada"],
                       "acerto_desfecho": ca.desfecho(rota) == ca.desfecho(it["rota_esperada"])})
    return {"n": len(linhas), "rota": sum(x["acerto"] for x in linhas),
            "desfecho": sum(x["acerto_desfecho"] for x in linhas), "erros": [x for x in linhas if not x["acerto"]]}


def carregar(conjunto: str) -> tuple[list[dict], list[dict]]:
    """As mensagens da Entrega 5 e as 20 novas do conjunto (o de teste só é lido no modo teste do avaliador)."""
    novas = json.loads(v2.ARQ_ROTEAMENTO_NOVAS[conjunto].read_text(encoding="utf-8"))["consultas"]
    return ca.carregar_roteamento(conjunto), novas


def escolher() -> dict:
    e5, novas = carregar("dev")
    res = {v: {"originais": medir(e5, v), "novas": medir(novas, v)} for v in ("E5", "V1")}
    certas_e5 = {x["id"] for x in medir(e5, "E5")["erros"]}
    regressao = [x["id"] for x in res["V1"]["originais"]["erros"] if x["id"] not in certas_e5]
    escolhida = "E5" if regressao else "V1"
    return {"variante_escolhida": escolhida, "regressao_v1_nas_44": regressao, "resultados": res,
            "nota": "rdev_06 já tinha sido visto antes da medição (entrega5/regra_agente.md:133, 145; "
                    "entrega5/teste_plumbing_agente.py:232)."}


def main(argv=None) -> int:
    ca.cf.configurar_saida()
    if (sys.argv[1:] if argv is None else argv)[:1] != ["escolher"]:
        print(__doc__)
        return 2
    r = escolher()
    (v2.AQUI / "escolha_roteador.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n",
                                                   encoding="utf-8", newline="\n")
    for v, d in r["resultados"].items():
        print(f"{v}: 44 originais rota {d['originais']['rota']}/44 desfecho {d['originais']['desfecho']}/44 | "
              f"20 novas rota {d['novas']['rota']}/20 desfecho {d['novas']['desfecho']}/20")
    print("regressão do V1 nas 44:", r["regressao_v1_nas_44"], "| escolhida:", r["variante_escolhida"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
