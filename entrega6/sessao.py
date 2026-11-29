# -*- coding: utf-8 -*-
"""Entrega 6 - uma conversa, um id, modelos carregados uma vez.

    python entrega6/sessao.py
    python entrega6/sessao.py --sem-llm

Linha vazia ou `sair` encerra. O registro vive no processo: --sem-llm não grava.
"""
from __future__ import annotations

import argparse
import sys
import time
import uuid
from pathlib import Path

import memoria as mem
from memoria import ag, ca


def _argumentos(argv):
    p = argparse.ArgumentParser(description="Sessão do agente com a memória de um rascunho GOBR.")
    p.add_argument("--sem-llm", action="store_true", help="só roteamento, busca e contexto; não grava registro")
    p.add_argument("--modelo", default=ca.MODELO_GEMINI_PADRAO, help="modelo do Gemini (padrão: o da Entrega 1)")
    p.add_argument("--config", default=str(ca.ARQ_CONFIG), help="configuração de busca (padrão: config_agente.json)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    ca.cf.configurar_saida()
    a = _argumentos(argv)
    try:
        cfg = ca.carregar_config_agente(Path(a.config))
    except FileNotFoundError:
        print(f"Não achei {a.config}. Rode antes: python avaliar_agente.py dev", file=sys.stderr)
        return 2
    except (ValueError, KeyError) as e:
        print(f"{Path(a.config).name} inválido: {e}", file=sys.stderr)
        return 2
    if not a.sem_llm and not ca.chave_gemini():
        print("Defina GOOGLE_API_KEY (ou GEMINI_API_KEY) no ambiente, ou use --sem-llm.", file=sys.stderr)
        return 2
    buscador = ca.Buscador()
    ca.cf.imprimir(f"Carregando modelos e índices (regras: {cfg.descricao()}; manual: {buscador.cfg_manual.descricao()})...")
    t0 = time.perf_counter()
    buscador.preparar(cfg)
    ca.cf.imprimir(f"Carregado em {time.perf_counter() - t0:.0f} s (fora do teto de busca de {ca.TETO_BUSCA_S:g} s).\n")
    grafo = ag.construir_grafo(ag.dependencias_reais(buscador, cfg, modelo=a.modelo, sem_llm=a.sem_llm,
                                                     avisar=ca.cf.imprimir))
    conversa_id = uuid.uuid4().hex
    ca.cf.imprimir(f"conversa_id: {conversa_id}")
    ca.cf.imprimir("Digite a mensagem (linha vazia ou 'sair' encerra).")
    estado = 0
    while True:
        try:
            mensagem = input("mensagem> ").strip()
        except EOFError:
            break
        if not mensagem or mensagem.lower() == "sair":
            break
        try:
            res = mem.turno(conversa_id, mensagem, grafo, gravar=not a.sem_llm)
            ca.cf.imprimir(ag.formatar_saida(res))
            estado = max(estado, 1 if res["status"] in ("erro_infra", "invalida") else 0)
        except Exception as e:  # noqa: BLE001  (o registro fica como estava)
            print(f"Erro neste turno: {type(e).__name__}: {e}", file=sys.stderr)
            estado = 1
        ca.cf.imprimir("")
    return estado


if __name__ == "__main__":
    sys.exit(main())
