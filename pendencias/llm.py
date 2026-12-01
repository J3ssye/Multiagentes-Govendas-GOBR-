# -*- coding: utf-8 -*-
"""Rodada de pendências - redatores, classes de erro, esperas, contador de cota e checkpoint por chamada
(regra_pendencias.md, seções 9 e 10; PLANO.md, pendências N1, N2, N3, N12 e N13).

Dois redatores com a mesma interface, a que o grafo da Entrega 5 já usa:
  gerar(sistema, usuario)        prompt da Entrega 5 e JSON gobr/premissas/perguntas, com os parâmetros da Entrega 1
  responder(pergunta, contexto)  prompt da Entrega 4 (cf.montar_prompt)
  ler_imagem(caminho)            a imagem (PNG ou JPG) e o texto fixo TEXTO_LER_IMAGEM
Cada chamada devolve um dicionário com as chaves do E5 (modelo, texto, tokens_entrada, tokens_saida,
tokens_raciocinio, tokens_total, segundos), mais provedor, chave (a do checkpoint), finish_reason e tentativas (hora,
classe e mensagem sem segredo de cada tentativa). Acréscimos: tipo e do_checkpoint (a resposta veio do checkpoint).

Checkpoint por chamada (CachePorChamada): a chave é o sha256 do JSON canônico de provedor, modelo, parâmetros,
sistema, usuário, schema e sha256 da imagem. Uma chamada idêntica nunca sai de novo. Só a resposta é guardada; erro
não é checkpoint, então a chamada que falhou é refeita na retomada e a que já foi paga não.

Gemini (RedatorGemini). Toda tentativa conta no ContadorDeCota (dia de cota das 05:00 às 05:00, -03:00), e a
tentativa COTA_DIARIA_GEMINI + 1 é bloqueada antes de sair. Cada erro tem uma classe (classificar_erro):
  cota_diaria     429 com quotaId ...PerDay...    ParadaPorCota(retomar_em = próximas 05:00 -03:00), sem repetir
  cota_minuto     429 sem PerDay                  espera min(retryDelay, ESPERA_MAX_POR_MINUTO_S) e repete
  sobrecarga      503, UNAVAILABLE                esperas ESPERAS_INFRA_S (+ até FRACAO_ALEATORIA_ESPERA); depois de
  tempo_esgotado  504, DEADLINE_EXCEEDED, timeout   RETENTATIVAS_INFRA repetições, FalhaDeInfra (o item fica
  rede            erro de conexão                   pendente para a próxima execução)
  cliente         400, 401, 403, 404              ErroDeCliente, sem repetir
  codigo          todo o resto                    a exceção original sobe: erro do nosso código não é infraestrutura
Nenhuma mensagem leva o valor da chave de API.

Ponte (RedatorPonte, Claude em caráter de teste, regra seção 9). Sem resposta, grava pedidos/<chave>.json e levanta
PendenteLLM: pendente não é desfecho. Um agente lê só o pedido (e a imagem indicada), segue `instrucoes_ponte` e grava
respostas/<chave>.json. Na volta, a resposta é validada (validar_resposta_ponte), entra no checkpoint e é devolvida.
Resposta fora do schema vai para rejeitadas/ (motivo em rejeicoes.jsonl) e o pedido volta para a fila. A ponte não usa
o contador de cota e não mede tokens, latência nem finish_reason.

    python pendencias/llm.py pendentes <pasta_ponte>     # só os caminhos dos pedidos ainda sem resposta

Os dois textos fixos (TEXTO_LER_IMAGEM e INSTRUCOES_PONTE) são escolha de engenharia: não encontrei no material.
Nada pesado é importado aqui; o SDK do Gemini só entra na hora de chamar.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import comum_v2 as v2
from comum_v2 import ca, cf

TIPOS = ("gerar", "responder", "ler_imagem")
CLASSES_ERRO = ("cota_diaria", "cota_minuto", "sobrecarga", "tempo_esgotado", "rede", "cliente", "codigo")
CLASSES_INFRA = ("sobrecarga", "tempo_esgotado", "rede")
CAMPOS_RESPOSTA = ("modelo", "texto", "tokens_entrada", "tokens_saida", "tokens_raciocinio", "tokens_total",
                   "segundos", "provedor", "chave", "finish_reason", "tentativas", "tipo")

# Os parâmetros da Entrega 1 (comum_agente.gerar_json); o schema vai à parte porque também entra na chave.
PARAMETROS_GERAR = {"temperature": 0.2, "response_mime_type": "application/json", "max_output_tokens": 32768}
MIME_IMAGEM = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
LIMITE_MENSAGEM = 2000        # caracteres de cada mensagem de erro guardada (o 429 diário tem cerca de 1.500)

# Leitor `redator` (regra, seção 8): o que acompanha a imagem, igual para o Gemini e para a ponte.
TEXTO_LER_IMAGEM = (
    "Transcreva fielmente esta imagem de regra comercial, em português, sem inventar nada, no formato da ficha "
    "abaixo, uma linha por item, na ordem em que os grupos aparecem. Copie números e nomes exatamente; o que não "
    "couber nas chaves vai em OBSERVAÇÃO; trecho ilegível vira [ilegível]. Responda só com a ficha.\n"
    "TIME: nome do time (se houver)\n"
    "GRUPO: nome | CRITÉRIO: quem entra | AÇÃO: a cada N dias, ou não agendar\n"
    "NÃO AGENDAR: quem fica fora da agenda\n"
    "DIAS: dias de atendimento (se houver)\n"
    "OBSERVAÇÃO: qualquer outra informação da imagem")

# Ponte (regra, seção 9, item 5): o texto que acompanha o pedido do agente. É a única diferença em relação ao prompt
# e ao schema da Entrega 5, e o sha256 dele entra nos parâmetros da chave da ponte.
_SO_O_PEDIDO = ("Faça o papel do modelo de linguagem do agente GOBR. Use só este pedido: não leia outro arquivo, não "
                "rode comandos e não busque na internet. ")
_GRAVAR = ("Grave a resposta com Write em respostas/<chave>.json, na pasta da execução (ao lado de pedidos/), com o "
           "mesmo nome deste arquivo. Não altere o pedido.")
INSTRUCOES_PONTE = {
    "gerar": _SO_O_PEDIDO + (
        "Siga o campo `sistema` como instrução de sistema e responda ao campo `usuario`. A resposta é um objeto JSON "
        "no `schema` do pedido, com exatamente os campos \"gobr\" (texto), \"premissas\" (lista de textos) e "
        "\"perguntas\" (lista de textos), sem cercas de código e sem nada fora do JSON. ") + _GRAVAR,
    "responder": _SO_O_PEDIDO + (
        "Siga o campo `sistema` como instrução de sistema e responda ao campo `usuario`. A resposta é um objeto JSON "
        "com exatamente o campo \"texto\" (a sua resposta), sem cercas de código e sem nada fora do JSON. ") + _GRAVAR,
    "ler_imagem": (
        "Faça o papel do modelo de linguagem do agente GOBR. Use só este pedido e a imagem indicada no campo "
        "`imagem` (caminho relativo à raiz do repositório): não leia outro arquivo, não rode comandos e não busque "
        "na internet. Leia a imagem e siga o campo `usuario`. A resposta é um objeto JSON com exatamente o campo "
        "\"texto\" (a transcrição), sem cercas de código e sem nada fora do JSON. ") + _GRAVAR,
}


# ------------------------------------------------------------------ dia de cota ----
def _ler_hora_zera(texto: str) -> tuple[timezone, timedelta]:
    m = re.fullmatch(r"(\d{2}):(\d{2})([+-])(\d{2}):(\d{2})", texto)
    if not m:
        raise ValueError(f"HORA_ZERA_COTA fora do formato HH:MM-HH:MM: {texto!r}")
    sinal = -1 if m.group(3) == "-" else 1
    fuso = timezone(sinal * timedelta(hours=int(m.group(4)), minutes=int(m.group(5))))
    return fuso, timedelta(hours=int(m.group(1)), minutes=int(m.group(2)))


FUSO_COTA, VIRADA_COTA = _ler_hora_zera(v2.HORA_ZERA_COTA)


def _agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def _no_fuso(instante: datetime) -> datetime:
    if instante.tzinfo is None:
        raise ValueError("o relógio precisa devolver data e hora com fuso horário")
    return instante.astimezone(FUSO_COTA)


def _iso(instante: datetime) -> str:
    return _no_fuso(instante).isoformat(timespec="seconds")


def dia_de_cota(instante: datetime) -> date:
    """O dia de cota começa às 05:00 (-03:00): às 04:59 ainda é o dia anterior."""
    return (_no_fuso(instante) - VIRADA_COTA).date()


def proxima_virada(instante: datetime) -> datetime:
    """As próximas 05:00 (-03:00) depois de `instante`, quando a cota diária zera."""
    d = dia_de_cota(instante) + timedelta(days=1)
    return datetime(d.year, d.month, d.day, tzinfo=FUSO_COTA) + VIRADA_COTA


# ------------------------------------------------------------------ segredos ----
def sem_segredo(texto: str, env=None) -> str:
    """ca._sem_segredo (GOOGLE_API_KEY e GEMINI_API_KEY) e também o valor de ANTHROPIC_API_KEY."""
    env = os.environ if env is None else env
    texto = ca._sem_segredo(texto, env)
    valor = env.get("ANTHROPIC_API_KEY")
    return texto.replace(valor, "***") if valor else texto


def _limitar(texto: str) -> str:
    return texto if len(texto) <= LIMITE_MENSAGEM else texto[:LIMITE_MENSAGEM] + " [...]"


# ------------------------------------------------------------------ classes de erro ----
# Erro de programa nunca vem do transporte: é sempre "codigo", seja qual for o texto.
_ERROS_DE_PROGRAMA = (TypeError, AttributeError, LookupError, NameError, AssertionError, ImportError, ValueError,
                      ArithmeticError, NotImplementedError)
# Pelo nome da classe (httpx, requests, urllib3, aiohttp e os da biblioteca padrão), sem importar nenhum deles.
_NOMES_TEMPO = frozenset({"TimeoutError", "TimeoutException", "Timeout", "ReadTimeout", "ConnectTimeout",
                          "WriteTimeout", "PoolTimeout", "ReadTimeoutError", "ConnectTimeoutError",
                          "ServerTimeoutError", "DeadlineExceeded"})
_NOMES_REDE = frozenset({"ConnectionError", "ConnectError", "NetworkError", "ReadError", "WriteError", "CloseError",
                         "RemoteProtocolError", "ClientConnectionError", "ClientConnectorError",
                         "ServerDisconnectedError", "NewConnectionError", "gaierror"})
_STATUS_CLIENTE = frozenset({"INVALID_ARGUMENT", "FAILED_PRECONDITION", "OUT_OF_RANGE", "UNAUTHENTICATED",
                             "PERMISSION_DENIED", "NOT_FOUND"})
_RE_PREFIXO_API = re.compile(r"\s*(\d{3}) ([A-Z][A-Z_]+)\b")          # como o SDK escreve: "503 UNAVAILABLE. {...}"
_RE_QUOTA = re.compile(r"""quotaId['"]?\s*[:=]\s*['"]?([A-Za-z0-9_.\-]+)""")
_RE_RETRY = re.compile(r"""retryDelay['"]?\s*[:=]\s*['"]?(\d+(?:\.\d+)?)s""")


def _atributo(obj, nome: str):
    try:
        return getattr(obj, nome, None)
    except Exception:  # noqa: BLE001  (propriedade que falha ao ser lida)
        return None


def _texto(exc) -> str:
    try:
        return str(exc)
    except Exception:  # noqa: BLE001
        return type(exc).__name__


def _como_codigo(valor) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if 100 <= valor <= 599 else None
    if isinstance(valor, str) and valor.strip().isdigit():
        return _como_codigo(int(valor))
    return None


def codigo_e_status(exc) -> tuple[int | None, str | None]:
    """Código HTTP e status da API (ex.: 429, "RESOURCE_EXHAUSTED") pelos atributos code, status_code,
    response.status_code e status; sem eles, pelo começo do texto, no formato do SDK ("503 UNAVAILABLE. {...}")."""
    codigo = (_como_codigo(_atributo(exc, "code")) or _como_codigo(_atributo(exc, "status_code"))
              or _como_codigo(_atributo(_atributo(exc, "response"), "status_code")))
    status = _atributo(exc, "status")
    if isinstance(status, int) and not isinstance(status, bool):          # aiohttp: status é o código HTTP
        codigo, status = codigo or _como_codigo(status), None
    status = status.strip().upper() if isinstance(status, str) and status.strip() else None
    if codigo is None and status is None and not isinstance(exc, _ERROS_DE_PROGRAMA):
        m = _RE_PREFIXO_API.match(_texto(exc))
        if m:
            codigo, status = int(m.group(1)), m.group(2)
    return codigo, status


def _valores(obj, nome: str, profundidade: int = 0):
    """Os valores da chave `nome` em qualquer nível de um JSON já lido (dicionários e listas)."""
    if profundidade > 10:
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == nome:
                yield v
            else:
                yield from _valores(v, nome, profundidade + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            yield from _valores(v, nome, profundidade + 1)


def _textos(exc) -> list[str]:
    return [t for t in (_atributo(exc, "details"), _atributo(exc, "message"), _texto(exc)) if isinstance(t, str)]


def quota_ids(exc) -> list[str]:
    """Os quotaId do QuotaFailure de um 429 (ex.: GenerateRequestsPerDayPerProjectPerModel-FreeTier)."""
    ids = [v for v in _valores(_atributo(exc, "details"), "quotaId") if isinstance(v, str)]
    if not ids:
        for t in _textos(exc):
            ids += _RE_QUOTA.findall(t)
    return list(dict.fromkeys(ids))


def _segundos(valor) -> float | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*s?\s*", valor)
        return float(m.group(1)) if m else None
    if isinstance(valor, dict):                                            # Duration: {"seconds": ..., "nanos": ...}
        try:
            return float(valor.get("seconds") or 0) + float(valor.get("nanos") or 0) / 1e9
        except (TypeError, ValueError):
            return None
    return None


def extrair_retry_delay(exc) -> float | None:
    """O retryDelay do RetryInfo (ex.: "26s"), em segundos. None se a API não mandou."""
    for v in _valores(_atributo(exc, "details"), "retryDelay"):
        s = _segundos(v)
        if s is not None:
            return s
    for t in _textos(exc):
        m = _RE_RETRY.search(t)
        if m:
            return float(m.group(1))
    return None


def classificar_erro(exc: BaseException) -> str:
    """A classe de um erro de chamada (regra, seção 10), em CLASSES_ERRO. Por duck typing: lê code, status, details
    e message (os do google.genai.errors.APIError) e, se preciso, o texto. Só cota, sobrecarga, tempo esgotado e
    rede são infraestrutura; "cliente" para a execução; "codigo" é todo o resto e não é infraestrutura."""
    if isinstance(exc, _ERROS_DE_PROGRAMA):
        return "codigo"
    codigo, status = codigo_e_status(exc)
    if codigo == 429 or (codigo is None and status == "RESOURCE_EXHAUSTED"):
        return "cota_diaria" if any("PerDay" in q for q in quota_ids(exc)) else "cota_minuto"
    if codigo == 503 or (codigo is None and status == "UNAVAILABLE"):
        return "sobrecarga"
    if codigo == 504 or (codigo is None and status == "DEADLINE_EXCEEDED"):
        return "tempo_esgotado"
    if codigo in (400, 401, 403, 404) or (codigo is None and status in _STATUS_CLIENTE):
        return "cliente"
    if codigo is None:
        nomes = {c.__name__ for c in type(exc).__mro__}
        if nomes & _NOMES_TEMPO:
            return "tempo_esgotado"
        if nomes & _NOMES_REDE:
            return "rede"
    return "codigo"


# ------------------------------------------------------------------ exceções ----
class PendenteLLM(Exception):
    """A ponte gravou o pedido e a resposta ainda não existe: o item fica pendente (não é desfecho)."""

    def __init__(self, chave: str, pedido=None, mensagem: str | None = None):
        self.chave = chave
        self.pedido = str(pedido) if pedido else None
        super().__init__(mensagem or f"pedido {chave[:12]}... sem resposta da ponte: o item fica pendente")


class RespostaRejeitada(PendenteLLM):
    """A resposta da ponte saiu do schema: foi para rejeitadas/ e o pedido voltou para a fila."""

    def __init__(self, chave: str, problemas, pedido=None):
        self.problemas = list(problemas)
        super().__init__(chave, pedido, f"resposta da ponte rejeitada ({'; '.join(self.problemas)}); o pedido "
                                        f"{chave[:12]}... voltou para a fila")


class FalhaLLM(Exception):
    """Base das falhas de API que interrompem a chamada. Leva as tentativas já feitas, sem segredo."""

    def __init__(self, mensagem: str, *, chave: str | None = None, tentativas=()):
        super().__init__(mensagem)
        self.mensagem, self.chave = mensagem, chave
        self.tentativas = [dict(t) for t in tentativas]


class ParadaPorCota(FalhaLLM):
    """Cota diária esgotada (429 diário ou contador local): a execução para até `retomar_em` (ISO, -03:00)."""

    def __init__(self, retomar_em: datetime, motivo: str, *, chave: str | None = None, tentativas=()):
        self.retomar_em = _iso(retomar_em)
        super().__init__(f"cota diária do Gemini esgotada: {motivo}. A execução para; retome a partir de "
                         f"{self.retomar_em}.", chave=chave, tentativas=tentativas)


class FalhaDeInfra(FalhaLLM):
    """Sobrecarga, tempo esgotado ou rede depois das esperas: o item fica pendente para a próxima execução."""

    def __init__(self, classe: str, ultima: str, *, chave: str | None = None, tentativas=()):
        self.classe = classe
        super().__init__(f"falha de infraestrutura ({classe}) em {len(tentativas)} tentativa(s); o item fica pendente "
                         f"para a próxima execução. Última: {ultima}", chave=chave, tentativas=tentativas)


class ErroDeCliente(FalhaLLM):
    """400, 401, 403 ou 404: configuração ou pedido errado. Não repete; a execução para."""

    def __init__(self, codigo_http: int | None, mensagem: str, *, chave: str | None = None, tentativas=()):
        self.codigo_http = codigo_http
        texto = f"erro do cliente ({codigo_http or 'sem código'}), sem repetir: {mensagem}"
        if codigo_http in (401, 403) or "API key" in mensagem or "API_KEY" in mensagem:
            texto += " | Autenticação: defina a variável GOOGLE_API_KEY de novo no ambiente."
        super().__init__(texto, chave=chave, tentativas=tentativas)


# ------------------------------------------------------------------ checkpoint por chamada ----
def _json_canonico(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha256_texto(texto: str | None) -> str | None:
    return None if texto is None else hashlib.sha256(texto.encode("utf-8")).hexdigest()


_CAMPOS_DESCRITOR = ("provedor", "modelo", "parametros", "sistema", "usuario", "schema", "imagem_sha256")


class CachePorChamada:
    """Checkpoint por chamada (regra, seção 10): <pasta>/<chave>.json, uma resposta por chave, gravada com abertura
    exclusiva (cf.gravar_exclusivo) e nunca regravada."""

    def __init__(self, pasta):
        self.pasta = Path(pasta)

    @staticmethod
    def descritor(*, provedor: str, modelo: str, parametros: dict, sistema: str | None, usuario: str,
                  schema: dict | None = None, imagem_sha256: str | None = None) -> dict:
        return {"provedor": provedor, "modelo": modelo, "parametros": parametros, "sistema": sistema,
                "usuario": usuario, "schema": schema, "imagem_sha256": imagem_sha256}

    @staticmethod
    def chave(descritor: dict) -> str:
        """sha256 do JSON canônico (chaves ordenadas, sem espaços) de provedor, modelo, parâmetros, sistema,
        usuário, schema e sha256 da imagem."""
        if set(descritor) != set(_CAMPOS_DESCRITOR):
            raise ValueError(f"descritor de chamada com campos {sorted(descritor)}; esperados {list(_CAMPOS_DESCRITOR)}")
        return hashlib.sha256(_json_canonico(descritor).encode("utf-8")).hexdigest()

    @staticmethod
    def resumo(descritor: dict) -> dict:
        """O que vai no checkpoint para auditar a chave: os textos entram só pelo sha256."""
        schema = descritor["schema"]
        return {"provedor": descritor["provedor"], "modelo": descritor["modelo"],
                "parametros": descritor["parametros"], "sistema_sha256": _sha256_texto(descritor["sistema"]),
                "usuario_sha256": _sha256_texto(descritor["usuario"]),
                "schema_sha256": None if schema is None else _sha256_texto(_json_canonico(schema)),
                "imagem_sha256": descritor["imagem_sha256"]}

    def caminho(self, chave: str) -> Path:
        return self.pasta / f"{chave}.json"

    def ler(self, chave: str) -> dict | None:
        """None se a chamada nunca respondeu. ValueError se o arquivo existe mas não serve (apague-o)."""
        arq = self.caminho(chave)
        if not arq.exists():
            return None
        try:
            dados = json.loads(arq.read_text(encoding="utf-8"))
        except ValueError as e:
            raise ValueError(f"checkpoint por chamada inválido ({arq.name}): {e}. Apague esse arquivo e rode de "
                             f"novo para refazer só essa chamada.") from e
        if not isinstance(dados, dict) or dados.get("chave") != chave:
            raise ValueError(f"checkpoint por chamada inválido ({arq.name}): a chave gravada não é a do nome do "
                             f"arquivo. Apague esse arquivo e rode de novo para refazer só essa chamada.")
        return dados

    def gravar(self, chave: str, registro: dict) -> dict:
        """Grava uma vez. Se outra execução já gravou essa chave, fica a que estava."""
        self.pasta.mkdir(parents=True, exist_ok=True)
        dados = {**registro, "chave": chave}
        try:
            cf.gravar_exclusivo(self.caminho(chave), json.dumps(dados, ensure_ascii=False, indent=1))
        except FileExistsError:
            return self.ler(chave)
        return dados


def _saida(registro: dict, do_checkpoint: bool) -> dict:
    saida = {c: registro.get(c) for c in CAMPOS_RESPOSTA}
    saida["tentativas"] = [dict(t) for t in registro.get("tentativas") or []]
    saida["do_checkpoint"] = do_checkpoint
    return saida


def _tentativa(inicio: datetime, classe: str, *, segundos: float | None = None, codigo_http: int | None = None,
               mensagem: str | None = None) -> dict:
    return {"hora": _iso(inicio), "classe": classe, "codigo_http": codigo_http, "mensagem": mensagem,
            "segundos": None if segundos is None else round(segundos, 3), "espera_s": None, "retry_delay_s": None}


# ------------------------------------------------------------------ contador de cota ----
class ContadorDeCota:
    """Tentativas ao Gemini por dia de cota (das 05:00 às 05:00, -03:00): uma linha JSON por tentativa, com sucesso
    ou falha, em <pasta>/cota_<dia>.jsonl. Nenhuma tentativa sai a partir de `cota` no dia, nem depois de um 429 de
    cota diária no mesmo dia (o estado fica gravado na própria linha)."""

    def __init__(self, pasta, cota: int = v2.COTA_DIARIA_GEMINI, agora=None):
        self.pasta, self.cota = Path(pasta), cota
        self.agora = agora or _agora_utc

    def arquivo(self, instante: datetime | None = None) -> Path:
        return self.pasta / f"cota_{dia_de_cota(instante or self.agora()).isoformat()}.jsonl"

    def _registros(self, instante: datetime | None = None) -> list[dict | None]:
        arq = self.arquivo(instante)
        if not arq.exists():
            return []
        registros = []
        for linha in arq.read_text(encoding="utf-8").splitlines():
            if not linha.strip():
                continue
            try:
                registros.append(json.loads(linha))
            except ValueError:
                registros.append(None)                    # linha cortada: a tentativa conta assim mesmo
        return registros

    def contar(self, instante: datetime | None = None) -> int:
        return len(self._registros(instante))

    def esgotada_pela_api(self, instante: datetime | None = None) -> bool:
        return any(isinstance(r, dict) and r.get("classe") == "cota_diaria" for r in self._registros(instante))

    def pode_chamar(self, instante: datetime | None = None) -> bool:
        instante = instante or self.agora()
        return self.contar(instante) < self.cota and not self.esgotada_pela_api(instante)

    def proxima_virada(self, instante: datetime | None = None) -> datetime:
        return proxima_virada(instante or self.agora())

    def registrar(self, inicio: datetime, **campos) -> None:
        """Uma tentativa, no dia de cota em que ela saiu."""
        self.pasta.mkdir(parents=True, exist_ok=True)
        linha = json.dumps({"hora": _iso(inicio), **campos}, ensure_ascii=False) + "\n"
        with open(self.arquivo(inicio), "ab") as f:
            f.write(linha.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())


# ------------------------------------------------------------------ resposta do Gemini ----
def _finish_reason(resp) -> str | None:
    candidatos = _atributo(resp, "candidates") or []
    try:
        primeiro = candidatos[0]
    except (IndexError, KeyError, TypeError):
        return None
    valor = _atributo(primeiro, "finish_reason")
    if valor is None:
        return None
    return str(getattr(valor, "value", valor))


def _mime(caminho: Path) -> str:
    mime = MIME_IMAGEM.get(Path(caminho).suffix.lower())
    if mime is None:
        raise ValueError(f"tipo de imagem não suportado: {Path(caminho).name} (só PNG e JPG)")
    return mime


def _parte_imagem(dados: bytes, mime: str):
    try:
        from google.genai import types
    except ImportError as e:
        raise RuntimeError("Instale o SDK: pip install -r requirements.txt (pacote google-genai)") from e
    return types.Part.from_bytes(data=dados, mime_type=mime)


# ------------------------------------------------------------------ redatores ----
class RedatorGemini:
    """O Gemini pela API (regra, seção 9): parâmetros da Entrega 1, checkpoint por chamada, contador de cota e a
    política de erros da seção 10. Cliente, ambiente, relógios, dormir e aleatório são injetáveis."""

    provedor = "gemini"

    def __init__(self, *, cache: CachePorChamada, contador: ContadorDeCota, modelo: str = v2.MODELO_GEMINI,
                 cliente=None, fabrica_cliente=None, env=None, relogio=time.perf_counter, dormir=time.sleep,
                 aleatorio=random.random, agora=None, avisar=None):
        self.cache, self.contador, self.modelo = cache, contador, modelo
        self.env = os.environ if env is None else env
        self._cliente = cliente
        self._fabrica_cliente = fabrica_cliente or (lambda: ca.criar_cliente_gemini(self.env))
        self.relogio, self.dormir, self.aleatorio = relogio, dormir, aleatorio
        self.agora = agora or contador.agora
        self.avisar = avisar

    def gerar(self, sistema: str, usuario: str) -> dict:
        descritor = CachePorChamada.descritor(provedor=self.provedor, modelo=self.modelo,
                                              parametros=dict(PARAMETROS_GERAR), sistema=sistema, usuario=usuario,
                                              schema=ca.SCHEMA_GERACAO)
        config = {"system_instruction": sistema, **PARAMETROS_GERAR, "response_schema": ca.SCHEMA_GERACAO}
        return self._executar("gerar", descritor, lambda: {"model": self.modelo, "contents": usuario, "config": config})

    def responder(self, pergunta: str, contexto: str) -> dict:
        sistema, usuario = cf.montar_prompt(pergunta, contexto)
        descritor = CachePorChamada.descritor(provedor=self.provedor, modelo=self.modelo, parametros={},
                                              sistema=sistema, usuario=usuario)
        return self._executar("responder", descritor, lambda: {"model": self.modelo, "contents": usuario,
                                                               "config": {"system_instruction": sistema}})

    def ler_imagem(self, caminho) -> dict:
        caminho = Path(caminho)
        mime = _mime(caminho)
        dados = caminho.read_bytes()
        descritor = CachePorChamada.descritor(provedor=self.provedor, modelo=self.modelo,
                                              parametros={"mime_type": mime}, sistema=None, usuario=TEXTO_LER_IMAGEM,
                                              imagem_sha256=hashlib.sha256(dados).hexdigest())
        return self._executar("ler_imagem", descritor, lambda: {
            "model": self.modelo, "contents": [_parte_imagem(dados, mime), TEXTO_LER_IMAGEM]})

    # -------------------------------------------------------------- uma chamada, com a política da seção 10 ----
    def _obter_cliente(self):
        if self._cliente is None:
            self._cliente = self._fabrica_cliente()
        return self._cliente

    def _mensagem(self, exc: BaseException) -> str:
        return _limitar(sem_segredo(f"{type(exc).__name__}: {_texto(exc)}", self.env))

    def _registrar(self, inicio: datetime, tipo: str, chave: str, tentativa: dict) -> None:
        self.contador.registrar(inicio, provedor=self.provedor, modelo=self.modelo, tipo=tipo, chave=chave,
                                classe=tentativa["classe"], codigo_http=tentativa["codigo_http"],
                                mensagem=tentativa["mensagem"])

    def _parada_local(self, chave: str, tentativas: list) -> ParadaPorCota:
        agora = self.agora()
        if self.contador.esgotada_pela_api(agora):
            motivo = "a API já respondeu 429 de cota diária neste dia de cota"
        else:
            motivo = (f"o contador local chegou a {self.contador.contar(agora)} de {self.contador.cota} tentativas "
                      f"no dia de cota {dia_de_cota(agora).isoformat()}")
        return ParadaPorCota(proxima_virada(agora), motivo, chave=chave, tentativas=tentativas)

    def _executar(self, tipo: str, descritor: dict, montar) -> dict:
        chave = CachePorChamada.chave(descritor)
        salvo = self.cache.ler(chave)
        if salvo is not None:
            return _saida(salvo, do_checkpoint=True)
        argumentos = montar()
        tentativas: list[dict] = []
        falhas_infra = 0
        while True:
            if not self.contador.pode_chamar(self.agora()):
                raise self._parada_local(chave, tentativas)
            cliente = self._obter_cliente()
            inicio, t0 = self.agora(), self.relogio()
            try:
                resp = cliente.models.generate_content(**argumentos)
            except Exception as e:  # noqa: BLE001  (a classe decide; o que não é da API sobe como veio)
                classe = classificar_erro(e)
                tent = _tentativa(inicio, classe, segundos=self.relogio() - t0, codigo_http=codigo_e_status(e)[0],
                                  mensagem=self._mensagem(e))
                if classe == "cota_minuto":
                    tent["retry_delay_s"] = extrair_retry_delay(e)
                tentativas.append(tent)
                self._registrar(inicio, tipo, chave, tent)
                if classe == "codigo":
                    raise
                if classe == "cota_diaria":
                    raise ParadaPorCota(proxima_virada(self.agora()), "a API respondeu 429 de cota diária",
                                        chave=chave, tentativas=tentativas) from None
                if classe == "cliente":
                    raise ErroDeCliente(tent["codigo_http"], tent["mensagem"], chave=chave,
                                        tentativas=tentativas) from None
                if classe == "cota_minuto":
                    atraso = tent["retry_delay_s"]
                    espera = v2.ESPERA_MAX_POR_MINUTO_S if atraso is None else min(atraso, v2.ESPERA_MAX_POR_MINUTO_S)
                else:
                    falhas_infra += 1
                    if falhas_infra > v2.RETENTATIVAS_INFRA:
                        raise FalhaDeInfra(classe, tent["mensagem"], chave=chave, tentativas=tentativas) from None
                    base = v2.ESPERAS_INFRA_S[min(falhas_infra, len(v2.ESPERAS_INFRA_S)) - 1]
                    espera = base * (1 + v2.FRACAO_ALEATORIA_ESPERA * min(max(self.aleatorio(), 0.0), 1.0))
                tent["espera_s"] = round(espera, 3)
                if self.avisar:
                    self.avisar(f"   {self.provedor}: {classe} na tentativa {len(tentativas)} "
                                f"({tent['mensagem'][:160]}); nova tentativa em {espera:.0f} s")
                self.dormir(espera)
                continue
            except BaseException:
                # Interrompida no meio (Ctrl+C): pode ter chegado à API, então conta.
                self._registrar(inicio, tipo, chave, _tentativa(inicio, "interrompida",
                                                                segundos=self.relogio() - t0))
                raise
            segundos = self.relogio() - t0
            tent = _tentativa(inicio, "ok", segundos=segundos)
            tentativas.append(tent)
            self._registrar(inicio, tipo, chave, tent)
            break
        texto = _atributo(resp, "text") or ""
        registro = {"tipo": tipo, "provedor": self.provedor, "modelo": self.modelo,
                    "texto": texto if tipo == "gerar" else texto.strip(), **ca._contagens(resp),
                    "segundos": round(segundos, 2), "finish_reason": _finish_reason(resp), "tentativas": tentativas,
                    "descritor": CachePorChamada.resumo(descritor), "gravado_em": _iso(self.agora())}
        return _saida(self.cache.gravar(chave, registro), do_checkpoint=False)


class RedatorPonte:
    """Claude pela ponte de arquivos, em caráter de teste (regra, seção 9). O pipeline grava o pedido; um agente do
    Claude Code (MODELO_PONTE) grava a resposta; aqui ela é validada e entra no checkpoint. Sem contador de cota."""

    provedor = "ponte"

    def __init__(self, pasta_ponte, *, cache: CachePorChamada, modelo: str = v2.MODELO_PONTE, raiz=v2.RAIZ,
                 agora=None):
        self.pasta, self.cache, self.modelo, self.raiz = Path(pasta_ponte), cache, modelo, Path(raiz)
        self.agora = agora or _agora_utc

    def gerar(self, sistema: str, usuario: str) -> dict:
        return self._pedir("gerar", sistema, usuario, schema=ca.SCHEMA_GERACAO)

    def responder(self, pergunta: str, contexto: str) -> dict:
        sistema, usuario = cf.montar_prompt(pergunta, contexto)
        return self._pedir("responder", sistema, usuario)

    def ler_imagem(self, caminho) -> dict:
        caminho = Path(caminho)
        _mime(caminho)
        imagem = {"caminho": self._relativo(caminho), "sha256": hashlib.sha256(caminho.read_bytes()).hexdigest()}
        return self._pedir("ler_imagem", None, TEXTO_LER_IMAGEM, imagem=imagem)

    def _relativo(self, caminho: Path) -> str:
        """Relativo à raiz do repositório; fora dela (só nos testes), o caminho absoluto."""
        absoluto = caminho.resolve()
        try:
            return absoluto.relative_to(self.raiz.resolve()).as_posix()
        except ValueError:
            return absoluto.as_posix()

    def _pedir(self, tipo: str, sistema: str | None, usuario: str, schema: dict | None = None,
               imagem: dict | None = None) -> dict:
        descritor = CachePorChamada.descritor(
            provedor=self.provedor, modelo=self.modelo,
            parametros={"instrucoes_ponte_sha256": _sha256_texto(INSTRUCOES_PONTE[tipo])}, sistema=sistema,
            usuario=usuario, schema=schema, imagem_sha256=imagem["sha256"] if imagem else None)
        chave = CachePorChamada.chave(descritor)
        salvo = self.cache.ler(chave)
        if salvo is not None:
            return _saida(salvo, do_checkpoint=True)
        pedido = {"chave": chave, "tipo": tipo, "sistema": sistema, "usuario": usuario, "schema": schema,
                  "imagem": imagem, "instrucoes_ponte": INSTRUCOES_PONTE[tipo], "criado_em": _iso(self.agora())}
        arq_pedido = self.pasta / "pedidos" / f"{chave}.json"
        arq_resposta = self.pasta / "respostas" / f"{chave}.json"
        if not arq_resposta.exists():
            self._gravar_pedido(arq_pedido, pedido)
            raise PendenteLLM(chave, arq_pedido)
        bruto = arq_resposta.read_bytes()
        try:
            resposta = json.loads(bruto.decode("utf-8-sig"))
        except ValueError as e:                    # UnicodeDecodeError e JSONDecodeError são ValueError
            problemas = [f"a resposta não é JSON em UTF-8: {e}"]
        else:
            problemas = validar_resposta_ponte(pedido, resposta)
        if problemas:
            rejeitar_resposta(self.pasta, chave, problemas, agora=self.agora)
            raise RespostaRejeitada(chave, problemas, arq_pedido)
        texto = json.dumps(resposta, ensure_ascii=False) if tipo == "gerar" else resposta["texto"].strip()
        registro = {"tipo": tipo, "provedor": self.provedor, "modelo": self.modelo, "texto": texto,
                    "tokens_entrada": None, "tokens_saida": None, "tokens_raciocinio": None, "tokens_total": None,
                    "segundos": None, "finish_reason": None, "tentativas": [_tentativa(self.agora(), "ok")],
                    "descritor": CachePorChamada.resumo(descritor),
                    "resposta_sha256": hashlib.sha256(bruto).hexdigest(), "gravado_em": _iso(self.agora())}
        return _saida(self.cache.gravar(chave, registro), do_checkpoint=False)

    @staticmethod
    def _gravar_pedido(arq: Path, pedido: dict) -> None:
        arq.parent.mkdir(parents=True, exist_ok=True)
        try:
            cf.gravar_exclusivo(arq, json.dumps(pedido, ensure_ascii=False, indent=1))
        except FileExistsError:
            pass                                    # o pedido já existe: fica como está


# ------------------------------------------------------------------ Claude pela API da Anthropic ----
# >>> CAMPO DA CHAVE <<<  Cole aqui a sua chave da Anthropic ("sk-ant-...") só na sua máquina e NÃO commite:
# pendencias/checar_diff.py barra o commit que tiver a chave. Vazio = usa a variável de ambiente ANTHROPIC_API_KEY.
CHAVE_ANTHROPIC = ""

MODELO_CLAUDE = v2.MODELO_PONTE                       # claude-sonnet-5-5, o mesmo modelo registrado para a ponte
URL_ANTHROPIC = "https://api.anthropic.com/v1/messages"
PARAMETROS_CLAUDE = {"max_tokens": 16000}   # o modelo não aceita temperature (desvio declarado no README)
FERRAMENTA_GOBR = {
    "name": "responder_gobr",
    "description": "Devolve o GOBR completo, as premissas assumidas e as perguntas ao usuário.",
    "input_schema": {"type": "object",
                     "properties": {"gobr": {"type": "string"},
                                    "premissas": {"type": "array", "items": {"type": "string"}},
                                    "perguntas": {"type": "array", "items": {"type": "string"}}},
                     "required": ["gobr", "premissas", "perguntas"]},
}


INSTRUCAO_FERRAMENTA = ("\n- Entregue a resposta chamando a ferramenta responder_gobr (campos gobr, premissas e "
                        "perguntas). Se não puder usar a ferramenta, responda só com o objeto JSON desses três campos.")


def _json_do_texto(texto: str):
    a, b = texto.find("{"), texto.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        return json.loads(texto[a:b + 1])
    except ValueError:
        return None


def chave_anthropic(env=None) -> str | None:
    env = os.environ if env is None else env
    return CHAVE_ANTHROPIC.strip() or env.get("ANTHROPIC_API_KEY")


class RedatorClaude:
    """Claude pela API (redator `claude`, desvio declarado no README: substitui a ponte, com o mesmo modelo).
    O JSON de gerar vem por uso forçado de ferramenta (o mesmo schema gobr/premissas/perguntas). Mesmo checkpoint
    por chamada e mesma política de erros: 429 e 529/5xx esperam e repetem; 400/401/403/404 param; o resto sobe.
    `enviar(corpo) -> (status, json)` é injetável nos testes; sem ele, httpx com a chave do campo ou do ambiente."""

    provedor = "claude"

    def __init__(self, *, cache: CachePorChamada, modelo: str = MODELO_CLAUDE, enviar=None, env=None,
                 relogio=time.perf_counter, dormir=time.sleep, aleatorio=random.random, agora=None, avisar=None):
        self.cache, self.modelo, self.env = cache, modelo, (os.environ if env is None else env)
        self._enviar = enviar
        self.relogio, self.dormir, self.aleatorio = relogio, dormir, aleatorio
        self.agora, self.avisar = agora or _agora_utc, avisar

    def gerar(self, sistema: str, usuario: str) -> dict:
        # O modelo não aceita tool_choice forçado: a instrução pede a ferramenta e, se vier texto, o JSON é extraído.
        sistema = sistema + INSTRUCAO_FERRAMENTA
        corpo = {"system": sistema, "messages": [{"role": "user", "content": usuario}],
                 "tools": [FERRAMENTA_GOBR], "tool_choice": {"type": "auto"}}
        return self._executar("gerar", sistema, usuario, corpo, schema=FERRAMENTA_GOBR["input_schema"])

    def responder(self, pergunta: str, contexto: str) -> dict:
        sistema, usuario = cf.montar_prompt(pergunta, contexto)
        return self._executar("responder", sistema, usuario,
                              {"system": sistema, "messages": [{"role": "user", "content": usuario}]})

    def ler_imagem(self, caminho) -> dict:
        import base64
        caminho = Path(caminho)
        mime, dados = _mime(caminho), caminho.read_bytes()
        conteudo = [{"type": "image", "source": {"type": "base64", "media_type": mime,
                                                 "data": base64.b64encode(dados).decode("ascii")}},
                    {"type": "text", "text": TEXTO_LER_IMAGEM}]
        return self._executar("ler_imagem", None, TEXTO_LER_IMAGEM, {"messages": [{"role": "user", "content": conteudo}]},
                              imagem_sha256=hashlib.sha256(dados).hexdigest())

    def _enviar_http(self, corpo: dict):
        chave = chave_anthropic(self.env)
        if not chave:
            raise ErroDeCliente(None, "Sem chave da Anthropic: preencha CHAVE_ANTHROPIC em pendencias/llm.py ou "
                                      "defina ANTHROPIC_API_KEY.")
        import httpx
        r = httpx.post(URL_ANTHROPIC, json=corpo, timeout=v2.TIMEOUT_GEMINI_S,
                       headers={"x-api-key": chave, "anthropic-version": "2023-06-01",
                                "content-type": "application/json"})
        try:
            return r.status_code, r.json()
        except ValueError:
            return r.status_code, {"error": {"message": r.text[:500]}}

    def _executar(self, tipo, sistema, usuario, corpo, schema=None, imagem_sha256=None) -> dict:
        descritor = CachePorChamada.descritor(provedor=self.provedor, modelo=self.modelo,
                                              parametros=dict(PARAMETROS_CLAUDE), sistema=sistema, usuario=usuario,
                                              schema=schema, imagem_sha256=imagem_sha256)
        chave = CachePorChamada.chave(descritor)
        salvo = self.cache.ler(chave)
        if salvo is not None:
            return _saida(salvo, do_checkpoint=True)
        corpo = {"model": self.modelo, **PARAMETROS_CLAUDE, **corpo}
        enviar = self._enviar or self._enviar_http
        tentativas, falhas = [], 0
        while True:
            inicio, t0 = self.agora(), self.relogio()
            try:
                status, dados = enviar(corpo)
            except ErroDeCliente:
                raise
            except Exception as e:  # noqa: BLE001  (rede e tempo esgotado do httpx; o resto sobe)
                nome = type(e).__name__.lower()
                if not any(s in nome for s in ("timeout", "connect", "network", "protocol", "readerror")):
                    raise
                status, dados = None, {"error": {"message": sem_segredo(f"{type(e).__name__}: {e}", self.env)}}
            seg = self.relogio() - t0
            if status == 200:
                tentativas.append(_tentativa(inicio, "ok", segundos=seg))
                break
            msg = _limitar(sem_segredo(str((dados or {}).get("error", {}).get("message", "")), self.env))
            classe = ("cliente" if status in (400, 401, 403, 404, 413) else
                      "cota_minuto" if status == 429 else "sobrecarga" if status is not None else "rede")
            tent = _tentativa(inicio, classe, segundos=seg, codigo_http=status, mensagem=msg)
            tentativas.append(tent)
            if classe == "cliente":
                raise ErroDeCliente(status, msg, chave=chave, tentativas=tentativas)
            falhas += 1
            if falhas > v2.RETENTATIVAS_INFRA:
                raise FalhaDeInfra(classe, msg, chave=chave, tentativas=tentativas)
            espera = v2.ESPERAS_INFRA_S[min(falhas, len(v2.ESPERAS_INFRA_S)) - 1]
            espera *= 1 + v2.FRACAO_ALEATORIA_ESPERA * min(max(self.aleatorio(), 0.0), 1.0)
            tent["espera_s"] = round(espera, 3)
            if self.avisar:
                self.avisar(f"   claude: {classe} ({status}); nova tentativa em {espera:.0f} s")
            self.dormir(espera)
        blocos = dados.get("content") or []
        if tipo == "gerar":
            uso = next((b.get("input") for b in blocos if b.get("type") == "tool_use"), None)
            if not isinstance(uso, dict):
                uso = _json_do_texto("".join(b.get("text", "") for b in blocos if b.get("type") == "text"))
            texto = json.dumps(uso, ensure_ascii=False) if isinstance(uso, dict) else ""
        else:
            texto = "".join(b.get("text", "") for b in blocos if b.get("type") == "text").strip()
        u = dados.get("usage") or {}
        registro = {"tipo": tipo, "provedor": self.provedor, "modelo": dados.get("model") or self.modelo,
                    "texto": texto, "tokens_entrada": u.get("input_tokens"), "tokens_saida": u.get("output_tokens"),
                    "tokens_raciocinio": None,
                    "tokens_total": (u.get("input_tokens") or 0) + (u.get("output_tokens") or 0) if u else None,
                    "segundos": round(seg, 2), "finish_reason": dados.get("stop_reason"), "tentativas": tentativas,
                    "descritor": CachePorChamada.resumo(descritor), "gravado_em": _iso(self.agora())}
        return _saida(self.cache.gravar(chave, registro), do_checkpoint=False)


# ------------------------------------------------------------------ orquestração da ponte ----
_RE_NOME_PEDIDO = re.compile(r"[0-9a-f]{64}\.json")


def validar_resposta_ponte(pedido: dict, resposta) -> list[str]:
    """Os problemas de uma resposta da ponte; lista vazia = aceita. gerar: exatamente gobr (texto não vazio),
    premissas e perguntas (listas de textos). responder e ler_imagem: exatamente texto (não vazio)."""
    tipo = pedido.get("tipo") if isinstance(pedido, dict) else None
    if tipo not in TIPOS:
        return [f"tipo de pedido desconhecido: {tipo!r}"]
    if not isinstance(resposta, dict):
        return [f"a resposta não é um objeto JSON ({type(resposta).__name__})"]
    if tipo == "gerar":
        esperados = ("gobr", "premissas", "perguntas")
        problemas = [f"falta o campo {c!r}" for c in esperados if c not in resposta]
        if "gobr" in resposta and not (isinstance(resposta["gobr"], str) and resposta["gobr"].strip()):
            problemas.append("gobr não é um texto não vazio")
        for c in ("premissas", "perguntas"):
            if c in resposta and not (isinstance(resposta[c], list) and all(isinstance(x, str) for x in resposta[c])):
                problemas.append(f"{c} não é uma lista de textos")
    else:
        esperados = ("texto",)
        problemas = [] if isinstance(resposta.get("texto"), str) and resposta["texto"].strip() else \
            ["texto ausente ou vazio"]
    problemas += [f"campo fora do schema: {c!r}" for c in resposta if c not in esperados]
    return problemas


def rejeitar_resposta(pasta_ponte, chave: str, problemas, *, agora=None) -> Path:
    """Tira respostas/<chave>.json da fila: o arquivo vai para rejeitadas/<chave>.<n>.json, o motivo para
    rejeicoes.jsonl, e o pedido volta a ficar pendente. Serve à validação do schema e à auditoria dos registros dos
    agentes (regra, seção 9, item 4)."""
    pasta = Path(pasta_ponte)
    destino_pasta = pasta / "rejeitadas"
    destino_pasta.mkdir(parents=True, exist_ok=True)
    n = 1
    while (destino_pasta / f"{chave}.{n}.json").exists():
        n += 1
    destino = destino_pasta / f"{chave}.{n}.json"
    (pasta / "respostas" / f"{chave}.json").rename(destino)
    linha = {"hora": _iso((agora or _agora_utc)()), "chave": chave, "arquivo": destino.relative_to(pasta).as_posix(),
             "problemas": list(problemas)}
    with open(pasta / "rejeicoes.jsonl", "ab") as f:
        f.write((json.dumps(linha, ensure_ascii=False) + "\n").encode("utf-8"))
    return destino


def listar_pedidos_pendentes(pasta_ponte) -> list[Path]:
    """Os pedidos (caminhos absolutos, em ordem de nome) que ainda não têm resposta. Só confere se o arquivo da
    resposta existe; não lê nenhum conteúdo."""
    pasta = Path(pasta_ponte).resolve()
    pedidos = pasta / "pedidos"
    if not pedidos.is_dir():
        return []
    respostas = pasta / "respostas"
    return [p for p in sorted(pedidos.iterdir())
            if _RE_NOME_PEDIDO.fullmatch(p.name) and not (respostas / p.name).exists()]


def main(argv=None) -> int:
    cf.configurar_saida()
    p = argparse.ArgumentParser(description="Redatores e ponte de arquivos (rodada de pendências).")
    sub = p.add_subparsers(dest="comando", required=True)
    s = sub.add_parser("pendentes", help="imprime os caminhos dos pedidos da ponte ainda sem resposta")
    s.add_argument("pasta_ponte")
    a = p.parse_args(argv)
    pasta = Path(a.pasta_ponte)
    if not pasta.is_dir():
        print(f"{pasta} não é uma pasta", file=sys.stderr)
        return 2
    for caminho in listar_pedidos_pendentes(pasta):
        print(caminho)
    return 0


if __name__ == "__main__":
    sys.exit(main())
