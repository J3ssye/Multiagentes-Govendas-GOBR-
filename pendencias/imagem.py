# -*- coding: utf-8 -*-
"""Rodada de pendências - leitor de entrada (regra, seção 8; P3).

    ler_entrada(caminho, leitor_imagem)  -> {texto, origem, avisos}

PDF com texto: pdfplumber (exato, 0 chamada). PDF sem texto: a imagem embutida (pymupdf) vai ao leitor de imagem.
PNG e JPG: leitor de imagem. O leitor de imagem desta rodada é o do redator (`redator.ler_imagem`, 1 chamada).
Desvio declarado no README: a comparação com o OCR do Windows (seção 8) não foi feita, por cota.
"""
from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

import comum_v2 as v2

MINIMO_TEXTO_PDF = 20          # caracteres; abaixo disso o PDF é tratado como imagem
SUFIXOS_IMAGEM = (".png", ".jpg", ".jpeg")


class ErroDeEntrada(Exception):
    """Arquivo ausente, tipo não suportado ou sem leitor de imagem: o grafo devolve status erro_entrada."""


def _imagem_do_pdf(caminho: Path) -> Path:
    import pymupdf
    doc = pymupdf.open(caminho)
    imagens = doc[0].get_images(full=True) if len(doc) else []
    if not imagens:
        raise ErroDeEntrada(f"{caminho.name}: PDF sem texto e sem imagem embutida")
    img = doc.extract_image(imagens[0][0])
    destino = Path(tempfile.gettempdir()) / f"{caminho.stem}_pagina1.{img['ext']}"
    destino.write_bytes(img["image"])
    return destino


def ler_entrada(caminho, leitor_imagem=None) -> dict:
    """`leitor_imagem(caminho) -> texto`. Devolve o texto que vira a mensagem do turno."""
    caminho = Path(caminho)
    if not caminho.is_file():
        raise ErroDeEntrada(f"arquivo não encontrado: {caminho}")
    sufixo = caminho.suffix.lower()
    if sufixo == ".pdf":
        import pdfplumber
        with pdfplumber.open(caminho) as pdf:
            texto = "\n".join((p.extract_text() or "") for p in pdf.pages).strip()
        if len(texto) >= MINIMO_TEXTO_PDF:
            return {"texto": texto, "origem": "pdf_texto", "avisos": []}
        caminho = _imagem_do_pdf(caminho)
    elif sufixo not in SUFIXOS_IMAGEM:
        raise ErroDeEntrada(f"tipo não suportado: {sufixo or '(sem extensão)'} (use PDF, PNG ou JPG)")
    if leitor_imagem is None:
        raise ErroDeEntrada("imagem sem leitor configurado")
    texto = (leitor_imagem(caminho) or "").strip()
    if not texto:
        raise ErroDeEntrada("o leitor não achou texto na imagem")
    return {"texto": texto, "origem": "redator", "avisos": ["texto lido da imagem por modelo: confira"]}


def leitor_do_redator(redator):
    return lambda caminho: redator.ler_imagem(caminho)["texto"]


def recall_numeros(texto: str, chave_gabarito: str) -> dict:
    """Números do gabarito (critério e ação de cada item de referencias_imagens.json) achados no texto lido."""
    itens = json.loads(v2.ARQ_REFERENCIAS_IMAGENS.read_text(encoding="utf-8"))[chave_gabarito]
    achados = re.findall(r"\d+", texto)
    total = ok = 0
    for it in itens:
        for n in re.findall(r"\d+", f"{it.get('criterio') or ''} {it.get('acao') or ''}"):
            total += 1
            if n in achados:
                ok += 1
                achados.remove(n)
    return {"numeros_gabarito": total, "achados": ok}
