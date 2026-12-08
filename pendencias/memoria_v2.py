# -*- coding: utf-8 -*-
"""Memória de um rascunho entre turnos da sessão (regra_pendencias.md, seção 2 item 10 e seção 6).

A decisão é código, sem modelo. Não altera a Entrega 6: `entrega6/sessao.py` continua no grafo antigo.
Quem usa isto é `agente_v2.py --sessao` e a tela Streamlit.
"""
from __future__ import annotations

import re

import roteador_v2 as rv2
from comum_v2 import ca

_TRACO = "-" * 21
# "não crie / não precisa fazer outra regra" continua o rascunho (N15).
_RE_NEGACAO = re.compile(
    r"\bnao\b.{0,60}\b(?:crie|criar|cria|faca|fazer|faz|precisa|gere|gerar|escreva|monte)\b.{0,40}\boutr[ao]\b"
    r"|\bnao\b.{0,40}\boutr[ao]\s+regra\b")
_RE_NOVA = re.compile(r"\b(?:uma|outra)\s+regra\b|\bregra a parte\b|\bagora preciso de outra\b")
_RE_LINGUAGEM = re.compile(r"\bpergunta a parte\b|\bcomo (?:se |eu )?(?:escrev\w*|declar\w*)\b")
# "hospitalar" casa o marcador "hospital" do roteador. Um pedido de edição do rascunho não é outro assunto.
_RE_EDICAO = re.compile(r"\b(?:poe|ponha|muda|coloca|acrescent\w*|em vez|considera|tira|troca|ramo|junta|junto)\w*")


def decidir(mensagem: str, conversa: dict | None) -> str:
    """Uma de DECISOES_CONVERSA. Sem rascunho, espelha a rota do roteador V1."""
    r = rv2.rotear_v2(mensagem, "V1")
    if not conversa or not (conversa.get("gobr") or "").strip():
        if r["rota"] == "nenhum":
            return "fora_do_escopo"
        if r["rota"] == "manual":
            return "pergunta_linguagem"
        return "nova_regra"
    t = ca.normalizar(mensagem)
    if r["rota"] == "nenhum" and r.get("marcador_alheio") and not _RE_EDICAO.search(t):
        return "fora_do_escopo"
    if _RE_LINGUAGEM.search(t) and re.search(r"\b(?:gobr|alerta|bloco|parametro)\w*", t):
        return "pergunta_linguagem"
    if _RE_NEGACAO.search(t):
        return "continuacao"
    if _RE_NOVA.search(t) and not re.search(r"\bnao\b", t):
        return "nova_regra"
    if re.search(ca.PEDIDO_1, t) and not re.search(r"\bnao\b", t):
        return "nova_regra"
    return "continuacao"


def consulta_de_busca(conversa: dict, mensagem: str) -> str:
    """A busca da continuação usa o pedido original e a frase nova, sem o GOBR."""
    return f"{(conversa.get('descricao') or '').strip()}\n{mensagem.strip()}".strip()


def montar_sufixo(conversa: dict, mensagem: str) -> str:
    """O rascunho entra no prompt. As perguntas abertas são listadas, sem marcar qual foi respondida."""
    perguntas = conversa.get("perguntas_abertas") or []
    lista = "\n".join(f"- {p}" for p in perguntas) if perguntas else "- (nenhuma)"
    return (
        f"Pedido original:\n{(conversa.get('descricao') or '').strip()}\n\n"
        f"Rascunho vigente:\n{_TRACO}\n{(conversa.get('gobr') or '').rstrip()}\n{_TRACO}\n"
        f"Perguntas ainda em aberto:\n{lista}\n"
        f"Resposta do usuário neste turno: {mensagem.strip()}\n"
        "Ajuste o rascunho com essa resposta. Mantenha o que o usuário não pediu para mudar."
    )


def inserir_rascunho(usuario: str, sufixo: str | None) -> str:
    """Na correção, o rascunho fica antes do bloco 'A tentativa anterior foi recusada'."""
    if not sufixo:
        return usuario
    marca = "\n\nA tentativa anterior foi recusada"
    if marca in usuario:
        return usuario.replace(marca, "\n" + sufixo + marca, 1)
    return usuario + "\n" + sufixo


def atualizar(conversa: dict | None, res: dict) -> dict | None:
    """Status que não gera GOBR deixa o rascunho como estava. GOBR vazio não apaga o anterior."""
    if res.get("status") not in ("aceita", "invalida"):
        return conversa
    gobr = res.get("gobr") or ""
    if not str(gobr).strip():
        return conversa
    ult = (res.get("tentativas") or [{}])[-1]
    if conversa and res.get("decisao_conversa") == "continuacao":
        descricao = conversa.get("descricao") or ""
    else:
        descricao = res.get("mensagem") or ""
    if not gobr.endswith("\n"):
        gobr += "\n"
    return {"descricao": descricao, "gobr": gobr, "perguntas_abertas": list(ult.get("perguntas") or []),
            "status": res["status"]}
