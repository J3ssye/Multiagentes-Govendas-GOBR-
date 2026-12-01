# -*- coding: utf-8 -*-
"""Rodada de pendências - constantes da regra pré-registrada, caminhos, gêmeas de código e versão do código.

Reaproveita as entregas anteriores SÓ por import; nenhum arquivo delas é alterado:
  Entrega 5 (comum_agente.py, como `ca`): roteador, validador, prompts, chamada ao Gemini, buscas, travas do git.
  Entrega 4 (comum_fluxo.py, como `cf`): contexto, sha256, gravação exclusiva, consultas.
  Entrega 1 (gobr_parser.py, como `gp`): parser do GOBR.
Nenhuma função daqui carrega modelo ao ser importada.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from fractions import Fraction
from pathlib import Path

AQUI = Path(__file__).resolve().parent            # trabalho/pendencias
RAIZ = AQUI.parent                                # trabalho/
ENTREGA5 = RAIZ / "entrega5"
ENTREGA6 = RAIZ / "entrega6"
for _pasta in (ENTREGA5, ENTREGA6):               # no FIM do caminho: esta pasta continua na frente
    if str(_pasta) not in sys.path:
        sys.path.append(str(_pasta))

import comum_agente as ca                         # noqa: E402  (Entrega 5, sem alteração)
from comum_agente import cf, gp                   # noqa: E402  (Entregas 4 e 1, sem alteração)

# ------------------------------------------------ constantes da regra (seção 3 de regra_pendencias.md) ----
# Os testes leem o bloco da seção 3 do arquivo da regra e comparam com estes valores.
K = 3
TETO_BUSCA_S = 20.0
MAX_TENTATIVAS = 2
MAX_BUSCAS_MANUAL_TURNO = 2
RETENTATIVAS_INFRA = 2
ESPERAS_INFRA_S = (60, 180)
FRACAO_ALEATORIA_ESPERA = 0.20
ESPERA_MAX_POR_MINUTO_S = 120
TIMEOUT_GEMINI_S = 300
COTA_DIARIA_GEMINI = 20
HORA_ZERA_COTA = "05:00-03:00"
DISJUNTOR_ITENS_SEGUIDOS = 3
DIAS_MAX_INFRA = 3
MODELO_GEMINI = "gemini-3.8-flash"
MODELO_PONTE = "claude-sonnet-5-5"
PROVEDORES = ("gemini", "ponte")
REDATORES = PROVEDORES + ("claude",)              # claude = API da Anthropic (desvio declarado no README)
RECUSAS_V2 = ("saida_invalida", "linha_nao_reconhecida", "sem_bloco_parametros", "bloco_sem_fonte",
              "bloco_sem_acao", "nao_agendar_com_frequencia", "linha_de_corpo_nao_classificada",
              "cabecalho_parametros_invalido", "falha_do_parser", "exigencia_faltando")
STATUS_V2 = ("aceita", "invalida", "resposta_linguagem", "fora_do_escopo", "erro_infra", "erro_entrada")
DECISOES_CONVERSA = ("continuacao", "nova_regra", "pergunta_linguagem", "fora_do_escopo")
VARIANTES_ROTEADOR = ("V1", "V2", "V3")
LEITORES = ("pdf_texto", "ocr_windows", "redator")
LIMITE_RECUSAS_INDEVIDAS_CORPUS = 12
DETECCAO_MINIMA_MUTANTES = Fraction(9, 10)
N_ROTEAMENTO_NOVAS = 20
N_CONVERSA = 16

assert MODELO_GEMINI == ca.MODELO_GEMINI_PADRAO, "o modelo do Gemini é o mesmo das Entregas 1, 4 e 5"
assert TIMEOUT_GEMINI_S == ca.TIMEOUT_GEMINI_S and K == ca.K and MAX_TENTATIVAS == ca.MAX_TENTATIVAS

# ------------------------------------------------ arquivos ----
ARQ_REGRA_V2 = AQUI / "regra_pendencias.md"
# sha256 da regra com fins de linha LF, do commit do pré-registro (8cfe327, 01/12/2026). Se mudar, nada mede.
HASH_REGRA_V2 = "33199c3a9199f51d329a988bb53a44734909d85db5c173609972d3f826865c8d"
ARQ_ROTEAMENTO_NOVAS = {"dev": AQUI / "roteamento_novas_dev.json", "teste": AQUI / "roteamento_novas_teste.json"}
ARQ_CONVERSA = {"dev": AQUI / "conversa_dev.json", "teste": AQUI / "conversa_teste.json"}
ARQ_REFERENCIAS_IMAGENS = RAIZ / "entrega1" / "prompts" / "referencias_imagens.json"
ARQ_EXPLICACOES = RAIZ / "entrega1" / "saida" / "explicacoes.jsonl"
PASTA_EXEMPLOS = RAIZ / "exemplos"
PASTA_REFERENCIAS = RAIZ / "referencias"
PASTA_FIXTURES = AQUI / "fixtures"
PASTA_EXECUCOES = AQUI / "execucoes"              # uma subpasta por (conjunto, redator)
PASTA_COTA = AQUI / "cota"                        # contador de tentativas ao Gemini por dia de cota
ARQ_CONFIG_V2 = AQUI / "config_v2.json"           # escolhas do desenvolvimento (seção 1 da regra)

# Código desta rodada e das entregas importadas: o sha256 vai nos resultados e na trava do teste (N16).
ARQUIVOS_DE_CODIGO = ("comum_v2.py", "llm.py", "exigencias.py", "roteador_v2.py", "memoria_v2.py", "imagem.py",
                      "agente_v2.py", "avaliar_v2.py", "reranker_diag.py", "auditar_ponte.py")
ARQUIVOS_IMPORTADOS = ("entrega5/comum_agente.py", "entrega5/agente.py", "entrega6/memoria.py",
                       "entrega4/comum_fluxo.py", "entrega1/gobr_parser.py")


def pasta_execucao(conjunto: str, redator: str) -> Path:
    """Checkpoints por item e por chamada, pedidos e respostas da ponte e log de uma execução."""
    if conjunto not in ("dev", "teste") or redator not in REDATORES:
        raise ValueError(f"execução desconhecida: {conjunto}/{redator}")
    return PASTA_EXECUCOES / f"{conjunto}_{redator}"


def arquivos_resultado(conjunto: str, redator: str) -> tuple[Path, Path]:
    pasta_execucao(conjunto, redator)                      # valida os nomes
    return AQUI / f"resultados_{conjunto}_{redator}.json", AQUI / f"resultados_{conjunto}_{redator}.md"


# ------------------------------------------------ regra ----
def ler_constantes_regra(caminho: Path = ARQ_REGRA_V2) -> dict[str, str]:
    """Bloco da seção 3 da regra: nome -> valor (texto cru, do jeito que está escrito)."""
    texto = Path(caminho).read_text(encoding="utf-8")
    m = re.search(r"## 3\. Constantes.*?```\n(.*?)```", texto, re.S)
    if not m:
        raise ValueError("bloco de constantes (seção 3) não encontrado na regra")
    return dict(linha.split(" = ", 1) for linha in m.group(1).splitlines() if " = " in linha)


def conferir_regra(caminho: Path = ARQ_REGRA_V2, esperado: str | None = None) -> tuple[bool, str]:
    obtido = cf.sha256_arquivo(caminho, lf=True)
    return obtido == (HASH_REGRA_V2 if esperado is None else esperado), obtido


_RE_LINHA_CHAVE = re.compile(r"^CHAVE_ANTHROPIC = .*$", re.M)


def sem_linha_da_chave(texto: str) -> str:
    """O texto com a linha CHAVE_ANTHROPIC zerada: a chave nunca entra em hash, diff conferido nem commit."""
    return _RE_LINHA_CHAVE.sub('CHAVE_ANTHROPIC = ""', texto.replace("\r\n", "\n"))


def sha256_codigo(arq: Path) -> str:
    return hashlib.sha256(sem_linha_da_chave(Path(arq).read_text(encoding="utf-8")).encode("utf-8")).hexdigest()


def versao_do_codigo() -> dict:
    """sha256 (LF; no llm.py, sem a linha da chave) de cada arquivo de código desta rodada e dos importados, e o
    commit atual do repositório."""
    arquivos = {}
    for nome in ARQUIVOS_DE_CODIGO:
        arq = AQUI / nome
        arquivos[f"pendencias/{nome}"] = sha256_codigo(arq) if arq.exists() else None
    for rel in ARQUIVOS_IMPORTADOS:
        arquivos[rel] = cf.sha256_arquivo(RAIZ / rel, lf=True)
    rc, commit = ca._git(RAIZ, "rev-parse", "HEAD")
    return {"commit": commit if rc == 0 else None, "arquivos": arquivos}


# ------------------------------------------------ gêmeas de código (regra, seção 2, item 9) ----
def codigo_normalizado(texto: str) -> str:
    """O GOBR sem comentários, sem linhas vazias e com espaços colapsados: duas regras com o mesmo código
    normalizado são 'gêmeas', ainda que difiram num comentário (ex.: o '### Solicitação: URL')."""
    linhas = []
    for bruta in texto.splitlines():
        if bruta.strip().startswith("#"):
            continue
        linha = gp.tira_comentario(bruta)
        linha = re.sub(r"\s+", " ", linha).strip()
        if linha:
            linhas.append(linha)
    return "\n".join(linhas)


_GEMEAS: dict[str, frozenset[str]] | None = None


def mapa_de_gemeas(raiz: Path = RAIZ) -> dict[str, frozenset[str]]:
    """regra_id (caminho relativo, ex. 'exemplos/RegraMaxlub.gobr') -> todos os ids com o mesmo código."""
    grupos: dict[str, set[str]] = {}
    for pasta in ("referencias", "exemplos"):
        for arq in sorted((Path(raiz) / pasta).glob("*.gobr")):
            chave = hashlib.sha256(codigo_normalizado(arq.read_text(encoding="utf-8", errors="replace"))
                                   .encode("utf-8")).hexdigest()
            grupos.setdefault(chave, set()).add(f"{pasta}/{arq.name}")
    mapa = {}
    for membros in grupos.values():
        congelado = frozenset(membros)
        for m in membros:
            mapa[m] = congelado
    return mapa


def gemeas(regra_id: str) -> frozenset[str]:
    """A referência e as gêmeas de código dela (inclui a própria)."""
    global _GEMEAS
    if _GEMEAS is None:
        _GEMEAS = mapa_de_gemeas()
    return _GEMEAS.get(regra_id, frozenset({regra_id}))


def excluir_com_gemeas(relevantes) -> tuple[str, ...]:
    """Os ids a esconder na avaliação: cada referência e as gêmeas dela, sem repetição, em ordem estável."""
    ids = set()
    for r in relevantes or ():
        ids |= gemeas(r)
    return tuple(sorted(ids))


def ler_json(caminho: Path):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))
