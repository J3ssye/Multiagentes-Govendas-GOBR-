# -*- coding: utf-8 -*-
"""Rodada de pendências - conferência de exigências da mensagem no GOBR, só por código (regra, seção 5; P2, N11).

    extrair(mensagem)            -> exigências (frequência, não agendar, grupo, número, não conferível)
    conferir(exigencias, gobr)   -> atendidas, faltando, nao_conferiveis, erro_parser
    validar_v2(gobr)             -> o validador da Entrega 5, protegido: exceção do parser vira `falha_do_parser`

    python pendencias/exigencias.py calibrar     # corpus de 249 pares, 14 pares de dev, mutantes e o caso Maxlub

Escopo declarado: ativos e inativos não são conferidos pelo termo (no corpus aparecem por recência, inatividade,
ciclo de vida ou só pela ordem dos blocos); os números deles são. Frase com capacidade, "autoriz", região,
faturamento ou prioridade vira "não conferível" inteira (PLANO.md, N8).
"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

import comum_v2 as v2
from comum_v2 import ca, gp

# grupo -> (como aparece na mensagem, como aparece no GOBR); textos normalizados (minúsculas, sem acento)
GRUPOS = {
    "inadimplentes": (r"\binadimpl", r"inadimpl"),
    "prospects": (r"\bprospects?\b", r"prospect"),
    "nunca comprou": (r"nunca compr|sem (?:nenhuma )?vendas?\b|nunca fez pedido|nenhuma compra",
                      r"sem vendas?|prospect|nunca|sem compra"),
    "compra unica": (r"compra unica|unica compra|apenas uma compra|so uma compra|um unico pedido|apenas um pedido",
                     r"unica compra|uma compra"),
    "bloqueados": (r"\bbloqueados\b", r"bloque"),
    "baixados na receita": (r"baixad", r"baixad"),
    "pessoa fisica": (r"pessoa fisica|\bpf\b", r"pessoa fisica"),
    "rota da semana": (r"rota (?:da|na|de) (?:semana|visita)|(?:esta|estao|estiver) na rota", r"data da rota"),
    "rota de hoje": (r"rota (?:de |d)?hoje", r"data da rota hoje"),
    "dias uteis": (r"dias? ute?is|segunda a sexta", r"dias uteis"),
    "sem choque": (r"sem choque|mesmo dia (?:do|da|que)", r"sem choque"),
}
NEGACAO = re.compile(r"\bnao (?:agend\w*|ligar|ligue|visit\w*|sao agendad\w*|entr\w+)|\bbloque(?:ar|ie|ando)\b|"
                     r"sem agendamento|(?:fica|ficam|sai|saem) (?:sem|da|fora)\b|\bexclu\w+|\btirar\b")
DEMAIS = re.compile(r"\b(?:os demais|o resto|restante|demais clientes|resto dos clientes|outros clientes)\b")
NAO_CONFERIVEL = re.compile(r"capacidade|clientes? (?:por|ao|/) ?dia|autoriz|regi(?:ao|oes)|faturament|"
                            r"prioridade|prioritari")
FREQ = re.compile(r"\b(?:a cada|cada) (\d+) ?(dias?|semanas?|mes|meses)\b|\bde (\d+) em \3 ?(dias?|semanas?|meses)?")
FREQ_PALAVRA = {r"\bsemanal\w*|toda semana|uma vez por semana": (7,), r"\bquinzena\w*|quinzenal": (14, 15),
                r"\bmensal\w*|uma vez por mes|todo mes|por mes": (28, 30)}
NUMERO = re.compile(r"\b(\d{1,5})\b")
IGNORAR_NUMERO = re.compile(r"\b(?:regra|bloco|item|passo|padrao)\s*0?\d+|\d+\s*(?:h|horas|reais|r\$|%|anos|"
                            r"vendedor\w*|opco\w*|blocos?|times?|segmentos?|regras?|itens?|opcoes)\b|r\$\s*\d")


@dataclass
class Exigencia:
    tipo: str                    # frequencia | nao_agendar | grupo | numero | nao_conferivel
    trecho: str
    valores: list = field(default_factory=list)
    grupo: str | None = None
    conferivel: bool = True

    def texto(self) -> str:
        if self.tipo == "frequencia":
            return f"frequência de {' ou '.join(map(str, self.valores))} dias ({self.trecho})"
        if self.tipo == "nao_agendar":
            return f"não agendar {self.grupo} ({self.trecho})"
        if self.tipo == "grupo":
            return f"grupo {self.grupo} ({self.trecho})"
        if self.tipo == "numero":
            return f"número {self.valores[0]} ({self.trecho})"
        return self.trecho


def _frases(texto: str) -> list[str]:
    return [f.strip() for f in re.split(r"[.;!?\n]+", ca.normalizar(texto)) if f.strip()]


def extrair(mensagem: str) -> list[Exigencia]:
    saida: list[Exigencia] = []
    vistos = set()

    def add(e: Exigencia):
        k = (e.tipo, tuple(e.valores), e.grupo)
        if k not in vistos:
            vistos.add(k)
            saida.append(e)

    for frase in _frases(mensagem):
        if NAO_CONFERIVEL.search(frase):
            add(Exigencia("nao_conferivel", frase, conferivel=False))
            continue
        usados = set()
        for m in FREQ.finditer(frase):
            n, unidade = int(m.group(1) or m.group(3)), (m.group(2) or m.group(4) or "dias")
            dias = n * 7 if unidade.startswith("semana") else n * 30 if unidade.startswith("mes") else n
            valores = (dias, 28) if dias == 30 and unidade.startswith("mes") else (dias,)
            add(Exigencia("frequencia", m.group(0), list(valores)))
            g = 1 if m.group(1) else 3
            usados.update(range(m.start(g), m.end(0)))
        for padrao, valores in FREQ_PALAVRA.items():
            if re.search(padrao, frase):
                add(Exigencia("frequencia", re.search(padrao, frase).group(0), list(valores)))
        negada = NEGACAO.search(frase)
        grupos = [g for g, (pm, _) in GRUPOS.items() if re.search(pm, frase)]
        negs = [n.end() for n in NEGACAO.finditer(frase)]
        for g in grupos:
            pos = re.search(GRUPOS[g][0], frase).start()
            if any(0 <= pos - fim <= 40 and not re.search(r",| e | ou ", frase[fim:pos]) for fim in negs) or any(0 <= n0 - pos <= 25 for n0 in
                                                                 [n.start() for n in NEGACAO.finditer(frase)]):
                add(Exigencia("nao_agendar", frase, grupo=g))
            else:
                add(Exigencia("grupo", frase, grupo=g))
        if negada and not grupos and DEMAIS.search(frase):
            add(Exigencia("nao_agendar", frase, grupo="demais"))
        limpa = IGNORAR_NUMERO.sub(" ", frase)
        for m in NUMERO.finditer(frase):
            if m.start() in usados or int(m.group(1)) == 0 or m.group(0) not in limpa.split() and \
                    not re.search(rf"\b{m.group(1)}\b", limpa):
                continue
            add(Exigencia("numero", frase, [int(m.group(1))]))
    return saida


def _blocos(gobr: str):
    ir = gp.parse_texto(gobr, "<conferir>")
    return [p for p in ir["parametros"] if p["categoria"] == "parametros"]


def _texto_bloco(p: dict) -> str:
    partes = [p["fonte"].get("texto", "") if p.get("fonte") else ""]
    partes += [f["texto"] for f in p.get("filtros") or []] + [t if isinstance(t, str) else str(t)
                                                              for t in p.get("temporais") or []]
    partes += [a["texto"] for a in p.get("acoes") or []] + [str(c) for c in p.get("conflito") or []]
    return ca.normalizar(" ".join(partes))


def _frequencias(blocos) -> set:
    vals = set()
    for p in blocos:
        for a in p.get("acoes") or []:
            if a["tipo"] != "frequencia":
                continue
            t = ca.normalizar(a["texto"])
            vals |= {int(x) for x in re.findall(r"\d+", t)}
            if "semanal" in t:
                vals.add(7)
            if "quinzenal" in t:
                vals |= {14, 15}
            if "mensal" in t:
                vals |= {28, 30}
    return vals


def _atende(e: Exigencia, blocos, codigo: str, freq: set) -> bool:
    if e.tipo == "frequencia":
        return bool(freq & set(e.valores))
    if e.tipo == "nao_agendar":
        nao = [p for p in blocos if any(a["tipo"] == "nao_agendar" for a in p.get("acoes") or [])]
        if e.grupo == "demais":
            return bool(nao)
        return any(re.search(GRUPOS[e.grupo][1], _texto_bloco(p)) for p in nao)
    if e.tipo == "grupo":
        return re.search(GRUPOS[e.grupo][1], codigo) is not None
    if e.tipo == "numero":
        return e.valores[0] in freq or re.search(rf"(?<!\d)0*{e.valores[0]}(?!\d)", codigo) is not None
    return True


def conferir(exigencias: list[Exigencia], gobr: str) -> dict:
    """Usa a estrutura de gp.parse_texto. Exceção do parser vira erro_parser (recusa estruturada), sem quebrar."""
    out = {"atendidas": [], "faltando": [], "nao_conferiveis": [e for e in exigencias if not e.conferivel],
           "erro_parser": None}
    try:
        blocos = _blocos(gobr)
    except Exception as e:  # noqa: BLE001  (N11: o parser da Entrega 1 levanta AttributeError em GOBR plausível)
        out["erro_parser"] = f"{type(e).__name__}: {e}"
        return out
    codigo = ca.normalizar(v2.codigo_normalizado(gobr))
    freq = _frequencias(blocos)
    for e in exigencias:
        if e.conferivel:
            (out["atendidas"] if _atende(e, blocos, codigo, freq) else out["faltando"]).append(e)
    return out


def validar_v2(gobr: str) -> dict:
    try:
        return ca.validar(gobr)
    except Exception as e:  # noqa: BLE001
        return {"aceita": False, "recusas": [{"codigo": "falha_do_parser", "linha": None,
                                              "texto": f"o parser não leu o GOBR ({type(e).__name__}: {e})"}],
                "avisos": [], "resumo": None}


def consulta_manual(faltando: list[Exigencia]) -> str | None:
    perguntas = [f"Como escrevo em GOBR: {e.texto()}?" for e in faltando[:2]]
    return " ".join(perguntas) or None


def formatar_faltas(faltando: list[Exigencia]) -> str:
    return "\n".join(f"- [exigencia_faltando] a mensagem pede {e.texto()}, e o GOBR não tem" for e in faltando)


# ------------------------------------------------------------------ calibração (sem modelo) ----
def _mensagem_da_explicacao(ex: dict) -> str:
    e = ex["explicacao"]
    partes = [e.get("titulo", ""), e.get("resumo", "")]
    for s in e.get("segmentos") or []:
        partes += [s.get("criterio") or "", s.get("acao") or "", s.get("observacao") or ""]
    return ". ".join(p for p in partes if p)


def _remover_bloco(gobr: str, p: dict, blocos) -> str:
    linhas = gobr.splitlines()
    inicio = p["linha"] - 1
    seguintes = [b["linha"] - 1 for b in blocos if b["linha"] > p["linha"]]
    fim = min(seguintes) if seguintes else len(linhas)
    return "\n".join(linhas[:inicio] + linhas[fim:]) + "\n"


def calibrar(raiz: Path = v2.RAIZ) -> dict:
    exps = [json.loads(l) for l in (raiz / "entrega1/saida/explicacoes.jsonl").read_text(encoding="utf-8").splitlines()]
    corpus = []
    for ex in exps:
        msg = _mensagem_da_explicacao(ex)
        for rid in [ex["id"], *ex.get("duplicatas", [])]:
            gobr = (raiz / rid).read_text(encoding="utf-8", errors="replace")
            r = conferir(extrair(msg), gobr)
            if r["faltando"] or r["erro_parser"]:
                corpus.append({"id": rid, "erro_parser": r["erro_parser"], "faltando": [e.texto() for e in r["faltando"]]})
    n_corpus = sum(1 + len(ex.get("duplicatas", [])) for ex in exps)
    dev = json.loads((raiz / "entrega2/consultas_avaliacao.json").read_text(encoding="utf-8"))["consultas"]
    pares, mutantes = [], {"total": 0, "detectados": 0, "falhas": []}
    for c in dev:
        ref = (raiz / c["relevantes"][0]).read_text(encoding="utf-8", errors="replace")
        exig = extrair(c["consulta"])
        r = conferir(exig, ref)
        pares.append({"id": c["id"], "faltando": [e.texto() for e in r["faltando"]], "erro_parser": r["erro_parser"],
                      "nao_conferiveis": len(r["nao_conferiveis"]), "conferiveis": len(r["atendidas"]) + len(r["faltando"])})
        try:
            blocos = _blocos(ref)
        except Exception:  # noqa: BLE001
            continue
        codigo, freq = ca.normalizar(v2.codigo_normalizado(ref)), _frequencias(blocos)
        for e in r["atendidas"]:
            if e.tipo not in ("frequencia", "nao_agendar", "grupo"):
                continue                    # números: o mesmo valor costuma estar em vários blocos
            mutante = ref
            for p in reversed(blocos):      # tira todos os blocos que atendem a exigência
                if _atende(e, [p], ca.normalizar(v2.codigo_normalizado(_texto_bloco(p))), _frequencias([p])):
                    mutante = _remover_bloco(mutante, p, _blocos(mutante))
            if mutante == ref:
                continue
            mutantes["total"] += 1
            rm = conferir([e], mutante)
            if rm["faltando"] or rm["erro_parser"]:
                mutantes["detectados"] += 1
            else:
                mutantes["falhas"].append({"id": c["id"], "exigencia": e.texto()})
    chk = json.loads((raiz / "entrega5/dev_checkpoints_agente/geracao_img_maxlub.json").read_text(encoding="utf-8"))
    maxlub = next(c for c in dev if c["id"] == "img_maxlub")
    rmx = conferir(extrair(maxlub["consulta"]), chk["tentativas"][0]["gobr"])
    return {"corpus": {"n": n_corpus, "recusas_indevidas": len(corpus), "limite": v2.LIMITE_RECUSAS_INDEVIDAS_CORPUS,
                       "itens": corpus},
            "dev_pares": {"n": len(pares), "com_falta": sum(1 for p in pares if p["faltando"] or p["erro_parser"]),
                          "itens": pares},
            "mutantes": {**mutantes, "minimo": str(v2.DETECCAO_MINIMA_MUTANTES)},
            "maxlub_16_11": {"faltando": [e.texto() for e in rmx["faltando"]],
                             "nao_conferiveis": [e.trecho for e in rmx["nao_conferiveis"]],
                             "detectou_inadimplentes": any(e.grupo == "inadimplentes" for e in rmx["faltando"])}}


def main(argv=None) -> int:
    ca.cf.configurar_saida()
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] != ["calibrar"]:
        print(__doc__)
        return 2
    r = calibrar()
    (v2.AQUI / "calibracao_exigencias.json").write_text(json.dumps(r, ensure_ascii=False, indent=1) + "\n",
                                                        encoding="utf-8", newline="\n")
    m = r["mutantes"]
    print(f"corpus: {r['corpus']['recusas_indevidas']} recusas indevidas de {r['corpus']['n']} (limite {r['corpus']['limite']})")
    print(f"dev: {r['dev_pares']['com_falta']} de {r['dev_pares']['n']} referências com falta")
    print(f"mutantes: {m['detectados']} de {m['total']} detectados (mínimo {m['minimo']})")
    print(f"Maxlub 16/11: faltando {r['maxlub_16_11']['faltando']}; detectou inadimplentes: "
          f"{r['maxlub_16_11']['detectou_inadimplentes']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
