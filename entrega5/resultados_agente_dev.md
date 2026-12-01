# Entrega 5 - resultados do desenvolvimento

Gerado em 2026-11-16T21:34:20-03:00. Regra: sha256 `77c0529959f7a09b...`, commit `0c681b5`. Configuração de regras: **R4** (híbrido + cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (N=20, max_length=512)).

## Busca (desenvolvimento)

| id | configuração | hit@3 | MRR | latência (s) | situação |
|---|---|---|---|---|---|
| M | manual_vetor_N5_L2048 | 14/15 | 0.833 | 7.66 |  |
| R0 | híbrido, sem reranker | 5/7 | 0.606 | 0.38 | linha de base |
| R1 | híbrido + BAAI/bge-reranker-v2-m3 (N=5, texto curto (1000 caracteres)) | 11/14 | 0.723 | 8.94 | supera R0 |
| R2 | híbrido + BAAI/bge-reranker-v2-m3 (N=10, texto curto (1000 caracteres)) | | | | excluída em `sint_televendas_x_campo` (14.1, 14.4 s) |
| R3 | híbrido + cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (N=10, max_length=512) | 11/14 | 0.789 | 1.82 | supera R0 |
| R4 | híbrido + cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (N=20, max_length=512) | 6/7 | 0.845 | 3.55 | supera R0 |

Escolha: **R4**, decidida por: maior hit@3.

## Roteamento

Rota: 40 de 44. Desfecho: 42 de 44. Foram ao manual sem precisar: 3.

| origem | n | rota | desfecho |
|---|---|---|---|
| entrega2 | 14 | 14 | 14 |
| entrega3 | 15 | 15 | 15 |
| entrega5 | 15 | 11 | 13 |

Confusão (esperada->obtida): ambos->ambos: 3, manual->ambos: 1, manual->manual: 15, nenhum->manual: 1, nenhum->nenhum: 5, regras->ambos: 2, regras->regras: 17

## Geração

Consultas: 14 (erro de infraestrutura: 13; denominador 1).

- G1 aceita na 1ª tentativa: 1 de 1
- G2 aceita ao fim: 1 de 1
- G3 tentativas: {'1': 1}
- G4 retentativas que consultaram o manual: 0
- G5 tokens por turno (total da API): mediana 9430, máximo 9430, soma 9430
- G6 turno (s): mediana 219.388, máximo 219.388
- G7 buscas de regras acima do teto de 20 s: 0
- G8 estrutura contra a referência: {'comparadas': 1, 'mesmo_n_blocos': 0, 'mesmos_tipos_de_acao': 1, 'mesmas_frequencias': 1}
- G9 pontos de atenção: {'respostas_com_gobr': 1, 'com_premissa_ou_pergunta': 1, 'premissas': {'mediana': 3, 'maximo': 3, 'n': 1}, 'perguntas': {'mediana': 3, 'maximo': 3, 'n': 1}, 'avisos': {'mediana': 0, 'maximo': 0, 'n': 1}}

Todas descritivas; nenhuma decide configuração. "Aceita" é estrutural (regra, seção 6).
