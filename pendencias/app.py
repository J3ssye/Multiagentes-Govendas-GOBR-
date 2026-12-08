# -*- coding: utf-8 -*-
"""Interface local (Streamlit) do agente GOBR v2, com observabilidade por geração.

    pip install -r pendencias/requirements-app.txt
    streamlit run pendencias/app.py            # na pasta `trabalho`

O que a tela mostra em cada turno:
- os agentes percorridos, a rota, o GOBR (com download), o status e os pontos de atenção;
- cada chamada ao modelo: tipo, tokens, segundos, tentativas, se veio do cache e o custo estimado;
- o histórico da sessão e de todas as sessões (gravado em execucoes/interativo/observabilidade.jsonl).

Não altera o agente: usa `agente_v2.montar` e `agente_v2.executar` e envolve o redator num registrador de chamadas.
O custo é uma ESTIMATIVA: tokens medidos x preço oficial por milhão (PRECOS_PADRAO), só exibido.
A chave vem do ambiente (ANTHROPIC_API_KEY / GOOGLE_API_KEY) ou de .streamlit/secrets.toml, que fica fora do git.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

import agente_v2 as ag  # noqa: E402
import comum_v2 as v2  # noqa: E402
import entrada_padrao as ep  # noqa: E402
import llm  # noqa: E402
import memoria_v2 as mv2  # noqa: E402
import roteador_v2 as rv2  # noqa: E402
from comum_v2 import ca  # noqa: E402

PASTA_INTERATIVA = v2.PASTA_EXECUCOES / "interativo"
ARQ_LOG = PASTA_INTERATIVA / "observabilidade.jsonl"

# Preço por milhão de tokens (US$), fixo: Claude Sonnet 5.5 pela tabela oficial da Anthropic (12/2026);
# Gemini no plano gratuito usado no projeto (20 pedidos por dia), que não cobra.
PRECOS_PADRAO = {
    "claude": {"modelo": llm.MODELO_CLAUDE, "entrada": 2.00, "saida": 10.00},
    "gemini": {"modelo": v2.MODELO_GEMINI, "entrada": 0.0, "saida": 0.0},
}

EXEMPLOS = {
    "Fora do escopo (Google Agenda)": ("texto", "Qual a melhor forma de marcar uma reunião com um cliente no Google Agenda?"),
    "Pergunta sobre a linguagem": ("texto", "Como escrevo um filtro de clientes inadimplentes em GOBR?"),
    "Texto livre": ("texto", "Ativos a cada 14 dias e inativos a cada 30. Não agendar inadimplentes."),
    "Ficha válida": ("ficha", v2.RAIZ / "pendencias" / "fichas" / "exemplo_valido.txt"),
    "Ficha com erro": ("ficha", v2.RAIZ / "pendencias" / "fichas" / "exemplo_com_erro.txt"),
    "PDF da Maxlub": ("arquivo", v2.RAIZ / "exemplos" / "RegraMaxlub.pdf"),
    "PDF da V1 Vidros": ("arquivo", v2.RAIZ / "exemplos" / "V1Vidros-RegraComercial.pdf"),
}


# ------------------------------------------------------------------ registro das chamadas ----
class SemCache(llm.CachePorChamada):
    """Não lê nem grava checkpoint: toda chamada vai ao modelo (e é paga)."""

    def ler(self, chave):
        return None

    def gravar(self, chave, registro):
        return {**registro, "chave": chave}


class RedatorObservado:
    """Envolve um redator de llm.py e guarda cada chamada (ou falha) do turno em `chamadas`."""

    def __init__(self, base):
        self.base = base
        self.chamadas: list[dict] = []

    def __getattr__(self, nome):
        return getattr(self.base, nome)

    def _rodar(self, tipo, funcao, *args):
        inicio = time.perf_counter()
        try:
            r = funcao(*args)
        except llm.FalhaLLM as e:
            self.chamadas.append({"tipo": tipo, "provedor": getattr(self.base, "provedor", "?"),
                                  "modelo": getattr(self.base, "modelo", "?"), "erro": type(e).__name__,
                                  "segundos": round(time.perf_counter() - inicio, 2),
                                  "tentativas": [dict(t) for t in (e.tentativas or [])]})
            raise
        self.chamadas.append({**r, "segundos_parede": round(time.perf_counter() - inicio, 2)})
        return r

    def gerar(self, sistema, usuario):
        return self._rodar("gerar", self.base.gerar, sistema, usuario)

    def responder(self, pergunta, contexto):
        return self._rodar("responder", self.base.responder, pergunta, contexto)

    def ler_imagem(self, caminho):
        return self._rodar("ler_imagem", self.base.ler_imagem, caminho)


def custo_da_chamada(c: dict, precos: dict) -> float:
    """US$ estimados. Chamada servida do cache ou que falhou custa 0 aqui (falhas podem ter sido cobradas)."""
    if c.get("do_checkpoint") or c.get("erro"):
        return 0.0
    p = precos.get(c.get("provedor"), {"entrada": 0.0, "saida": 0.0})
    entrada = c.get("tokens_entrada") or 0
    saida = (c.get("tokens_saida") or 0) + (c.get("tokens_raciocinio") or 0)
    return (entrada * p["entrada"] + saida * p["saida"]) / 1_000_000


def variante_roteador() -> str:
    arq = v2.AQUI / "escolha_roteador.json"
    try:
        return json.loads(arq.read_text(encoding="utf-8"))["variante_escolhida"]
    except (OSError, ValueError, KeyError):
        return "V1"


@st.cache_resource(show_spinner="Carregando modelos e índices (uma vez por processo, cerca de 2 minutos)...")
def carregar_buscador():
    """A parte lenta (embedding, índices, rerankers): carregada uma vez e compartilhada pelos redatores."""
    cfg = ca.carregar_config_agente()
    buscador = ca.Buscador()
    buscador.preparar(cfg)
    return cfg, buscador


@st.cache_resource(show_spinner=False)
def carregar_agente(provedor: str, usar_cache: bool):
    """O grafo do agente v2 com o redator envolvido pelo registrador (o mesmo que agente_v2.montar faz)."""
    cfg, buscador = carregar_buscador()
    pasta = PASTA_INTERATIVA / "chamadas"
    cache = llm.CachePorChamada(pasta) if usar_cache else SemCache(pasta)
    if provedor == "gemini":
        base = llm.RedatorGemini(cache=cache, contador=llm.ContadorDeCota(v2.PASTA_COTA))
    else:
        base = llm.RedatorClaude(cache=cache)
    observado = RedatorObservado(base)
    deps = ag.Deps(buscar_regras=lambda c, excluir=(): buscador.buscar_regras(c, cfg, excluir=excluir),
                   buscar_manual=buscador.buscar_manual, redator=observado, variante=variante_roteador())
    return ag.construir_grafo(deps), observado


# ------------------------------------------------------------------ histórico ----
def ler_log() -> list[dict]:
    if not ARQ_LOG.exists():
        return []
    linhas = []
    for linha in ARQ_LOG.read_text(encoding="utf-8").splitlines():
        try:
            linhas.append(json.loads(linha))
        except ValueError:
            continue
    return linhas


def gravar_log(registro: dict) -> None:
    PASTA_INTERATIVA.mkdir(parents=True, exist_ok=True)
    with ARQ_LOG.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def resumo_do_turno(res: dict, chamadas: list[dict], precos: dict, entrada_desc: str, provedor: str) -> dict:
    novas = [c for c in chamadas if not c.get("do_checkpoint") and not c.get("erro")]
    tempo_modelo = sum(c.get("segundos_parede") or c.get("segundos") or 0 for c in novas)
    total = res.get("segundos") or 0
    return {
        "quando": datetime.now().isoformat(timespec="seconds"),
        "redator": provedor,
        "entrada": entrada_desc[:80],
        "status": res.get("status"),
        "rota": res.get("rota"),
        "tentativas_gobr": len(res.get("tentativas") or []),
        "segundos": total,
        "segundos_modelo": round(tempo_modelo, 2),
        "chamadas_novas": len(novas),
        "do_cache": sum(1 for c in chamadas if c.get("do_checkpoint")),
        "retentativas": sum(max(len(c.get("tentativas") or []) - 1, 0) for c in chamadas
                            if not c.get("do_checkpoint")),
        "tokens_entrada": sum(c.get("tokens_entrada") or 0 for c in novas),
        "tokens_saida": sum((c.get("tokens_saida") or 0) + (c.get("tokens_raciocinio") or 0) for c in novas),
        "custo_usd": round(sum(custo_da_chamada(c, precos) for c in chamadas), 6),
    }


# ------------------------------------------------------------------ telas ----
CHAVES = ("ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY")


def carregar_chaves() -> None:
    """Lê as chaves de .streamlit/secrets.toml (fora do git) para o ambiente do processo, se não vierem dele."""
    try:
        segredos = dict(st.secrets)
    except Exception:  # noqa: BLE001  (sem secrets.toml)
        return
    for nome in CHAVES:
        valor = str(segredos.get(nome) or "").strip()
        if valor and not os.environ.get(nome):
            os.environ[nome] = valor


def barra_lateral() -> tuple[str, bool]:
    st.sidebar.header("Configuração")
    provedor = st.sidebar.radio("Redator (modelo que escreve o GOBR)", ["claude", "gemini"],
                                format_func=lambda p: f"{p} ({PRECOS_PADRAO[p]['modelo']})")
    if provedor == "claude":
        tem = bool(llm.chave_anthropic())
    else:
        tem = bool(os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY"))
    if tem:
        st.sidebar.caption("Chave do redator: configurada")
    else:
        st.sidebar.warning("Chave do redator não configurada: ponha em .streamlit/secrets.toml (veja o README). "
                           "Fora do escopo e ficha com erro funcionam sem chave.")
    if provedor == "gemini":
        try:
            cont = llm.ContadorDeCota(v2.PASTA_COTA)
            st.sidebar.caption(f"Cota do Gemini hoje: {cont.contar()} de {v2.COTA_DIARIA_GEMINI} tentativas")
        except Exception:  # noqa: BLE001
            pass

    usar_cache = st.sidebar.toggle("Reaproveitar respostas iguais (cache)", value=True,
                                   help="Pedido idêntico já feito volta do disco, sem custo. Desligue para medir de novo.")

    return provedor, usar_cache


def formatar_custo(usd: float) -> str:
    return f"US$ {usd:.4f}"


def tabela_de_precos() -> pd.DataFrame:
    return pd.DataFrame([{"redator": p, "modelo": d["modelo"], "US$ por milhão, entrada": d["entrada"],
                          "US$ por milhão, saída": d["saida"]} for p, d in PRECOS_PADRAO.items()])


def entrada_do_usuario():
    """Devolve (mensagem, caminho_arquivo, descrição) ou None se nada foi pedido."""
    st.subheader("Entrada")
    exemplo = st.selectbox("Carregar um exemplo da demonstração", ["—"] + list(EXEMPLOS))
    modo_padrao, valor = EXEMPLOS.get(exemplo, ("texto", ""))
    modos = ["texto", "ficha", "arquivo"]
    modo = st.radio("Tipo de entrada", modos, index=modos.index(modo_padrao), horizontal=True,
                    format_func={"texto": "Texto livre", "ficha": "Ficha padrão", "arquivo": "PDF ou imagem"}.get)

    if modo == "texto":
        texto = st.text_area("Descreva a regra ou faça uma pergunta",
                             value=valor if modo_padrao == "texto" else "", height=140)
        if st.button("Executar", type="primary") and texto.strip():
            return texto, None, texto
    elif modo == "ficha":
        inicial = ""
        if modo_padrao == "ficha" and Path(valor).exists():
            inicial = Path(valor).read_text(encoding="utf-8")
        with st.expander("Como preencher a ficha"):
            st.code(ep.INSTRUCOES_FICHA, language=None)
        texto = st.text_area("Ficha", value=inicial or ep.MODELO_FICHA, height=220)
        if st.button("Executar", type="primary") and texto.strip():
            return texto, None, "ficha: " + texto.strip().splitlines()[0]
    else:
        caminho_exemplo = Path(valor) if modo_padrao == "arquivo" else None
        enviado = st.file_uploader("PDF, PNG ou JPG com a regra", type=["pdf", "png", "jpg", "jpeg"])
        if caminho_exemplo is not None and enviado is None:
            st.caption(f"Exemplo selecionado: {caminho_exemplo.name}"
                       + ("" if caminho_exemplo.exists() else " (arquivo não encontrado)"))
        if st.button("Executar", type="primary", disabled=enviado is None and not
                     (caminho_exemplo is not None and caminho_exemplo.exists())):
            if enviado is not None:
                sufixo = Path(enviado.name).suffix.lower()
                tmp = Path(tempfile.gettempdir()) / f"gobr_entrada_{int(time.time())}{sufixo}"
                tmp.write_bytes(enviado.getvalue())
                return "", tmp, "arquivo: " + enviado.name
            return "", caminho_exemplo, "arquivo: " + caminho_exemplo.name
    return None


AGENTES = [("leitor", "Leitor", False), ("triagem", "Triagem", False), ("pesquisador", "Pesquisador", False),
           ("redator", "Redator", True), ("revisor", "Revisor", False), ("linguagem", "Linguagem", True)]


def desenhar_fluxo(percorridos: list[str]) -> None:
    """Os 6 agentes em linha; os percorridos ficam acesos (laranja = chama modelo), com ×2 quando repetem."""
    caixas = []
    for chave, nome, usa_llm in AGENTES:
        vezes = percorridos.count(chave)
        if vezes:
            cor = "rgba(230,140,40,0.25)" if usa_llm else "rgba(60,120,220,0.22)"
            borda = "rgb(230,140,40)" if usa_llm else "rgb(60,120,220)"
            estilo = f"background:{cor};border:2px solid {borda};font-weight:600;"
        else:
            estilo = "background:transparent;border:1px dashed rgba(128,128,128,0.6);opacity:0.55;"
        extra = f" ×{vezes}" if vezes > 1 else ""
        selo = " · LLM" if usa_llm else ""
        caixas.append(f"<span style='{estilo}padding:6px 12px;border-radius:8px;display:inline-block;"
                      f"margin:2px 0;'>{nome}{extra}<small>{selo}</small></span>")
    st.markdown("<div style='display:flex;flex-wrap:wrap;gap:6px;align-items:center;'>"
                + "<span style='opacity:0.6'>→</span>".join(caixas) + "</div>", unsafe_allow_html=True)
    st.caption("Aceso = agente que trabalhou neste pedido. Laranja chama modelo; azul é só código. "
               "Quem escolhe o próximo agente é o supervisor em código.")


def ler_resultados() -> dict:
    saida = {}
    for conjunto in ("dev", "teste"):
        arq = v2.AQUI / f"resultados_{conjunto}_claude.json"
        try:
            saida[conjunto] = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    return saida


def aba_resultados() -> None:
    dados = ler_resultados()
    if not dados:
        st.info("Não achei pendencias/resultados_dev_claude.json nem resultados_teste_claude.json.")
        return
    st.markdown("Números da medição gravada no repositório (redator Claude). O teste rodou **uma vez**, "
                "sem ajuste depois.")
    teste = dados.get("teste", {}).get("geracao")
    if teste:
        c = st.columns(4)
        c[0].metric("Aceitas ao fim (teste)", f"{teste['G2_aceita_ao_fim']} de {teste['n']}")
        c[1].metric("Completas na 1ª tentativa", f"{teste['E1_forma_e_exigencias_na_1a']} de {teste['n']}")
        c[2].metric("Esquecimentos pegos pelo revisor", teste["esquecidas_que_a_E5_aceitaria"],
                    help="GOBR bem escrito, mas com exigência faltando: a Entrega 5 teria aceitado.")
        c[3].metric("Tempo mediano por regra", f"{teste['segundos_mediana']:.1f} s")
    linhas = []
    for conjunto, d in dados.items():
        g = d.get("geracao") or {}
        linhas.append({"conjunto": conjunto, "n": g.get("n"), "forma na 1ª (G1)": g.get("G1_forma_na_1a"),
                       "forma + exigências na 1ª (E1)": g.get("E1_forma_e_exigencias_na_1a"),
                       "esquecidas que a E5 aceitaria": g.get("esquecidas_que_a_E5_aceitaria"),
                       "aceitas ao fim (G2)": g.get("G2_aceita_ao_fim"), "NÃO VALIDADO": g.get("nao_validado"),
                       "tokens entrada": g.get("tokens_entrada"), "tokens saída": g.get("tokens_saida"),
                       "custo estimado US$": round(((g.get("tokens_entrada") or 0) * PRECOS_PADRAO["claude"]["entrada"]
                                                    + (g.get("tokens_saida") or 0) * PRECOS_PADRAO["claude"]["saida"])
                                                   / 1_000_000, 4)})
    st.markdown("**Geração**")
    st.dataframe(pd.DataFrame(linhas), hide_index=True)
    rot = []
    for conjunto, d in dados.items():
        for variante, nome in (("E5", "roteador da Entrega 5"), ("V1", "roteador v2 (V1)")):
            r = (d.get("roteamento") or {}).get(variante) or {}
            for grupo in ("originais", "novas"):
                x = r.get(grupo) or {}
                if x:
                    rot.append({"conjunto": conjunto, "roteador": nome, "mensagens": grupo,
                                "rota certa": f"{x.get('rota')} de {x.get('n')}"})
    if rot:
        st.markdown("**Roteamento**")
        st.dataframe(pd.DataFrame(rot), hide_index=True)
    st.caption("“Aceita” = forma certa e exigências encontradas por código. Ninguém revisou ainda se as regras "
               "fazem o que o gestor pediu.")


def mostrar_resultado(res: dict, chamadas: list[dict], resumo: dict, precos: dict) -> None:
    status = res.get("status")
    rotulos = {"aceita": ("success", "Aceita: forma e exigências conferidas"),
               "invalida": ("error", f"{ca.MARCA_NAO_VALIDADO}: ainda falta algo depois da correção"),
               "fora_do_escopo": ("warning", "Fora do escopo: recusado sem chamar o modelo"),
               "resposta_linguagem": ("info", "Resposta sobre a linguagem GOBR"),
               "erro_entrada": ("warning", "Problema na entrada: nada foi gerado")}
    tipo, texto = rotulos.get(status, ("info", str(status)))
    getattr(st, tipo)(texto)

    desenhar_fluxo(res.get("agentes") or [])
    if res.get("rota"):
        st.caption(f"Rota: {res['rota']} — {res.get('motivo_rota')}")
    if res.get("decisao_conversa"):
        st.caption(f"Conversa: {res['decisao_conversa']}")

    c = st.columns(5)
    c[0].metric("Tempo do turno", f"{resumo['segundos']:.1f} s")
    c[1].metric("Tempo no modelo", f"{resumo['segundos_modelo']:.1f} s")
    c[2].metric("Chamadas novas", resumo["chamadas_novas"], help=f"{resumo['do_cache']} vieram do cache")
    c[3].metric("Tokens (entrada / saída)", f"{resumo['tokens_entrada']:,} / {resumo['tokens_saida']:,}".replace(",", "."))
    c[4].metric("Custo estimado", formatar_custo(resumo["custo_usd"]),
                help="Tokens medidos x preço por milhão (aba Observabilidade). Respostas do cache custam 0.")

    if res.get("leitura"):
        with st.expander(f"O que foi lido do arquivo ({res['leitura'].get('origem')})", expanded=True):
            st.text(res["leitura"].get("texto") or "")
            for aviso in res["leitura"].get("avisos") or []:
                st.caption(f"Aviso: {aviso}")

    if status in ("aceita", "invalida"):
        t = res["tentativas"][-1]
        primeira = res["tentativas"][0]
        if primeira.get("aceita_forma") and primeira.get("faltando"):
            depois = "e a correção resolveu" if status == "aceita" else "e nem a correção resolveu"
            st.warning("**O revisor pegou o que a versão anterior deixaria passar.** A 1ª tentativa estava bem "
                       "escrita, mas faltava: " + "; ".join(primeira["faltando"]) + f". A Entrega 5, que só "
                       f"conferia a forma, teria aceitado esse GOBR. O revisor devolveu ao redator {depois}.")
        col_gobr, col_pontos = st.columns([3, 2])
        with col_gobr:
            st.subheader(f"GOBR ({len(res['tentativas'])} tentativa(s))")
            st.code(res.get("gobr") or "", language=None)
            st.download_button("Baixar .gobr", res.get("gobr") or "", file_name="regra_gerada.gobr")
        with col_pontos:
            if status == "invalida":
                st.markdown("**O que ainda falta:**")
                st.code(ca.formatar_recusas(t["para_correcao"]), language=None)
            pontos = ([("Premissa", p) for p in t.get("premissas") or []]
                      + [("Pergunta", p) for p in t.get("perguntas") or []]
                      + [("Não conferível pelo GOBR", p) for p in t.get("nao_conferiveis") or []]
                      + [("Aviso do validador", a.get("texto")) for a in t.get("avisos") or []])
            st.subheader("Pontos de atenção")
            st.caption("O que o agente supôs, pergunta ou não consegue expressar: a proatividade pedida.")
            if not pontos:
                st.caption("Nenhum.")
            for rotulo, p in pontos:
                st.markdown(f"- **{rotulo}:** {p}")
        with st.expander("Revisor: cada tentativa"):
            for tent in res["tentativas"]:
                st.markdown(f"**Tentativa {tent.get('n')}** — forma "
                            f"{'ok' if tent.get('aceita_forma') else 'recusada'}, "
                            f"{'aceita' if tent.get('aceita') else 'recusada'}")
                if tent.get("faltando"):
                    st.markdown("Exigências faltando: " + "; ".join(tent["faltando"]))
                if tent.get("recusas"):
                    st.code(ca.formatar_recusas(tent["recusas"]), language=None)
    elif status == "resposta_linguagem":
        st.markdown((res.get("resposta") or "").replace("$", r"\$"))
    else:
        st.text(res.get("resposta") or "")

    if res.get("regras") or res.get("manual"):
        with st.expander("O que o pesquisador trouxe (RAG)"):
            if res.get("regras"):
                st.markdown("**Regras de exemplo parecidas** (das 199)")
                st.dataframe(pd.DataFrame([{"posição": r.get("posicao"), "regra": r.get("regra_id"),
                                            "título": r.get("titulo"), "nota": round(r.get("nota") or 0, 3)}
                                           for r in res["regras"]]), hide_index=True)
            if res.get("manual"):
                st.markdown("**Trechos do manual** (dos 94)")
                st.dataframe(pd.DataFrame([{"posição": m.get("posicao"), "seção": m.get("caminho"),
                                            "páginas": f"{m.get('pagina_ini')}–{m.get('pagina_fim')}",
                                            "nota": round(m.get("nota") or 0, 3)} for m in res["manual"]]),
                             hide_index=True)

    st.subheader("Chamadas ao modelo neste turno")
    if not chamadas:
        st.caption("Nenhuma: este turno não gastou token.")
    else:
        linhas = []
        for ch in chamadas:
            linhas.append({
                "tipo": ch.get("tipo"), "modelo": ch.get("modelo"),
                "origem": "erro: " + ch["erro"] if ch.get("erro") else ("cache" if ch.get("do_checkpoint") else "API"),
                "tokens entrada": ch.get("tokens_entrada"), "tokens saída": ch.get("tokens_saida"),
                "tokens raciocínio": ch.get("tokens_raciocinio"), "segundos": ch.get("segundos"),
                "tentativas": len(ch.get("tentativas") or []), "fim": ch.get("finish_reason"),
                "custo US$": round(custo_da_chamada(ch, precos), 6),
            })
        st.dataframe(pd.DataFrame(linhas), hide_index=True)
        falhas = [t for ch in chamadas if not ch.get("do_checkpoint")
                  for t in (ch.get("tentativas") or []) if t.get("classe") not in (None, "ok")]
        if falhas:
            with st.expander(f"Tentativas com falha ({len(falhas)})"):
                st.dataframe(pd.DataFrame(falhas), hide_index=True)


def aba_observabilidade() -> None:
    sessao = st.session_state.get("historico", [])
    todos = ler_log()
    with st.expander("Como o custo é calculado"):
        st.markdown("Custo de cada chamada = tokens de entrada × preço de entrada + tokens de saída (com raciocínio) "
                    "× preço de saída, por milhão. Resposta vinda do cache custa 0. É uma estimativa, não a fatura.")
        st.dataframe(tabela_de_precos(), hide_index=True)
    escopo = st.radio("Mostrar", ["Esta sessão", "Todas as sessões"], horizontal=True)
    dados = sessao if escopo == "Esta sessão" else todos
    if not dados:
        st.info("Ainda não há turnos registrados.")
        return
    df = pd.DataFrame(dados)
    custo = float(df["custo_usd"].sum())
    gerados = df[df["status"].isin(["aceita", "invalida"])]
    c = st.columns(5)
    c[0].metric("Turnos", len(df))
    c[1].metric("Custo total", formatar_custo(custo))
    c[2].metric("Custo médio por GOBR",
                formatar_custo(float(gerados["custo_usd"].mean())) if len(gerados) else "—")
    c[3].metric("Aceitas", f"{int((df['status'] == 'aceita').sum())} de {len(gerados)}" if len(gerados) else "—")
    c[4].metric("Tempo mediano", f"{float(df['segundos'].median()):.1f} s")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Custo por turno (US$)**")
        st.bar_chart(df.reset_index()[["index", "custo_usd"]].set_index("index"))
    with c2:
        st.markdown("**Tempo por turno (s): total e no modelo**")
        st.line_chart(df.reset_index()[["index", "segundos", "segundos_modelo"]].set_index("index"))
    st.markdown("**Status dos turnos**")
    st.bar_chart(df["status"].value_counts())
    st.dataframe(df, hide_index=True)
    st.download_button("Baixar histórico (CSV)", df.to_csv(index=False).encode("utf-8"),
                       file_name="observabilidade_gobr.csv")


def triagem_rapida(mensagem: str, conversa: dict | None = None) -> dict | None:
    """O leitor e a triagem do agente v2 sem carregar modelo nenhum.

    Devolve o resultado do turno quando ele termina antes da busca (ficha com problema ou assunto fora do
    escopo), para que esses casos respondam na hora; senão None e o turno vai ao agente completo.
    Com rascunho vigente, "Sim." e "Pode ser 30 dias." seguem para o agente (continuação), em vez de
    caírem em fora de escopo.
    """
    t0 = time.perf_counter()
    if ep.eh_ficha(mensagem):
        f = ep.analisar(mensagem)
        if not f.problemas:
            return None
        return {"status": "erro_entrada", "agentes": ["leitor"], "mensagem": mensagem,
                "resposta": "A ficha tem problemas:\n" + "\n".join(f"- {p}" for p in f.problemas) + "\n\n"
                + ep.INSTRUCOES_FICHA, "segundos": round(time.perf_counter() - t0, 2)}
    if conversa and (conversa.get("gobr") or "").strip():
        if mv2.decidir(mensagem, conversa) != "fora_do_escopo":
            return None
        return {"status": "fora_do_escopo", "agentes": ["leitor", "triagem"], "rota": "nenhum",
                "motivo_rota": "outro assunto, com rascunho vigente", "decisao_conversa": "fora_do_escopo",
                "mensagem": mensagem,
                "resposta": ca.MSG_FORA_DO_ESCOPO + "\n\nPadrão de entrada:\n" + ep.INSTRUCOES_FICHA,
                "segundos": round(time.perf_counter() - t0, 2)}
    r = rv2.rotear_v2(mensagem, variante_roteador())
    if r["rota"] != "nenhum":
        return None
    return {"status": "fora_do_escopo", "agentes": ["leitor", "triagem"], "rota": "nenhum",
            "motivo_rota": r["motivo"], "mensagem": mensagem,
            "resposta": ca.MSG_FORA_DO_ESCOPO + "\n\nPadrão de entrada:\n" + ep.INSTRUCOES_FICHA,
            "segundos": round(time.perf_counter() - t0, 2)}


def rodar_agente(provedor: str, usar_cache: bool, mensagem: str, arquivo, precos: dict, descricao: str,
                 conversa: dict | None = None):
    """O turno completo no grafo do agente v2. Em falha mostra o erro, registra o turno e para a página."""
    try:
        grafo, observado = carregar_agente(provedor, usar_cache)
    except Exception as e:  # noqa: BLE001
        st.error(f"Não consegui carregar o agente: {type(e).__name__}: {e}")
        st.stop()
    observado.chamadas = []
    t0 = time.perf_counter()
    try:
        with st.spinner("Os agentes estão trabalhando..."):
            res = ag.executar(grafo, mensagem, arquivo, conversa=None if arquivo else conversa)
    except Exception as e:  # noqa: BLE001
        if isinstance(e, llm.ErroDeCliente):
            if e.codigo_http in (None, 401, 403):
                texto = ("Chave do redator ausente ou inválida. Confira "
                         f"{'ANTHROPIC_API_KEY' if provedor == 'claude' else 'GOOGLE_API_KEY'} em "
                         ".streamlit/secrets.toml e recarregue a página.")
            else:
                texto = f"O modelo recusou o pedido (HTTP {e.codigo_http}): {str(e)[:300]}"
        elif isinstance(e, llm.ParadaPorCota):
            texto = f"Cota diária esgotada. Volta em {e.retomar_em}."
        elif isinstance(e, llm.FalhaDeInfra):
            texto = f"Falha do serviço do modelo ({e.classe}) depois das esperas. Tente de novo mais tarde."
        else:
            texto = f"Erro neste turno: {type(e).__name__}: {str(e)[:300]}"
        falho = {"status": "erro", "segundos": round(time.perf_counter() - t0, 2)}
        resumo = resumo_do_turno(falho, list(observado.chamadas), precos, descricao, provedor)
        st.session_state.setdefault("historico", []).append(resumo)
        gravar_log(resumo)
        st.error(texto)
        st.stop()
    return res, list(observado.chamadas)


def main() -> None:
    st.set_page_config(page_title="Agente de regras GOBR", layout="wide")
    st.title("Agente de regras GOBR")
    st.caption("Leitor → Triagem → Pesquisador → Redator (LLM) ⇄ Revisor. O código decide; o modelo só redige.")
    carregar_chaves()
    provedor, usar_cache = barra_lateral()
    precos = {p: {"entrada": d["entrada"], "saida": d["saida"]} for p, d in PRECOS_PADRAO.items()}

    aba_agente, aba_obs, aba_res, aba_sobre = st.tabs(["Agente", "Observabilidade", "Resultados medidos",
                                                       "Como funciona"])
    with aba_res:
        aba_resultados()
    with aba_agente:
        if (st.session_state.get("conversa") or {}).get("gobr"):
            c1, c2 = st.columns([4, 1])
            c1.info("Há um rascunho vigente: uma resposta curta (\"Sim.\", \"Pode ser 30 dias.\") ajusta essa regra.")
            if c2.button("Começar outra regra"):
                st.session_state["conversa"] = None
                st.rerun()
        pedido = entrada_do_usuario()
        if pedido is not None:
            mensagem, arquivo, descricao = pedido
            conversa = None if arquivo else st.session_state.get("conversa")
            rapido = triagem_rapida(mensagem, conversa) if arquivo is None else None
            if rapido is not None:
                res, chamadas = rapido, []
            else:
                res, chamadas = rodar_agente(provedor, usar_cache, mensagem, arquivo, precos, descricao, conversa)
            st.session_state["conversa"] = mv2.atualizar(st.session_state.get("conversa"), res)
            resumo = resumo_do_turno(res, chamadas, precos, descricao, provedor)
            st.session_state.setdefault("historico", []).append(resumo)
            gravar_log(resumo)
            st.session_state["ultimo"] = (res, chamadas, resumo)
        if "ultimo" in st.session_state:
            st.divider()
            mostrar_resultado(*st.session_state["ultimo"], precos=precos)

    with aba_obs:
        aba_observabilidade()

    with aba_sobre:
        st.markdown(
            "- **Leitor:** PDF com texto é lido sem modelo; imagem é transcrita pelo redator no formato da ficha.\n"
            "- **Triagem:** decide gerar regra, responder sobre a linguagem ou recusar, só com regras em código.\n"
            "- **Pesquisador:** traz 3 regras parecidas (de 199) e trechos do manual (RAG).\n"
            "- **Redator (LLM):** escreve o GOBR, as premissas e as perguntas.\n"
            "- **Revisor:** confere a forma (parser) e se cada exigência da mensagem aparece no GOBR, sem modelo. "
            "Se falta algo, o redator tem 1 correção; depois disso sai NÃO VALIDADO.\n\n"
            "**Custo:** tokens medidos em cada chamada × preço oficial por milhão (tabela na aba Observabilidade). "
            "Respostas do cache custam 0. É uma estimativa, não a fatura."
        )


main()
