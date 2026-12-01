# Entrega 5 — Fluxo agêntico para gerar uma parametrização

O gestor descreve em português uma regra comercial ("ativos a cada 14 dias, não agendar inadimplentes") e o agente devolve o arquivo em GOBR. O fluxo é um grafo do LangGraph com 8 nós (`agente.py:179-181`). O código decide cada passo: o roteador é uma função pura e o validador é o parser da Entrega 1 com critérios da regra. O Gemini só redige, em dois nós:

- `gerar`: o JSON com `gobr`, `premissas` e `perguntas`;
- `responder_linguagem`: a resposta a perguntas sobre a linguagem.

O pré-registro é `regra_agente.md`, commitado em `0c681b5` (14/11/2026) antes de qualquer execução com modelo.

Este README é o que a regra prevê na seção 14, passo 7. Foi escrito em 01/12/2026, depois do desenvolvimento, durante a rodada de pendências (`../pendencias/`, `../PLANO.md`).

**Resultado em resumo** (desenvolvimento, 16/11/2026; `resultados_agente_dev.md`)

| Medida | Resultado | n | Fonte |
|---|---|---|---|
| Rota certa | 40 de 44 | 44 | `resultados_agente_dev.md:20` |
| Desfecho certo (gera, responde ou recusa) | 42 de 44 | 44 | idem |
| Regra certa entre as 3 primeiras (R4) | 12 de 14 (exibido como 6/7); R0, a linha de base: 10 de 14 | 14 | `resultados_agente_dev.md:10,14` |
| Trecho do manual entre os 3 primeiros | 14 de 15 | 15 | `resultados_agente_dev.md:9` |
| GOBR aceito pelo validador | 1 de 1; 13 das 14 gerações terminaram em erro de infraestrutura | 1 | `resultados_agente_dev.md:32-35` |

- **A geração não foi medida (n = 1).** Pelo último erro gravado em cada checkpoint, foram 6 por cota diária (429), 5 por sobrecarga (503) e 2 por tempo esgotado (504) (`dev_checkpoints_agente/geracao_*.json`).
  - Cada geração com falha fez 3 chamadas (`comum_agente.py:46, 458`). Foram cerca de 40 chamadas ao todo; não há registro por chamada.
- **O teste desta entrega não foi rodado.** A medição da geração e o teste ficaram para a rodada de pendências, com a versão v2 (`../pendencias/regra_pendencias.md`).

## Como rodar (PowerShell, na pasta `trabalho\entrega5`)

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
pip install -r requirements.txt
python teste_plumbing_agente.py                       # 40 testes sem modelo e sem rede
python agente.py "Ativos a cada 14 dias e inativos a cada 30. Não agendar inadimplentes."
python agente.py "Como separo os clientes inadimplentes?"
python agente.py "..." --sem-llm                      # só roteamento, busca e contexto (0 token)
python agente.py --sessao                             # várias mensagens; modelos carregados uma vez
python avaliar_agente.py roteamento                   # roteamento do dev (função pura)
```

A chave do Gemini vem de `GOOGLE_API_KEY` (ou, na falta dela, de `GEMINI_API_KEY`) e nunca é impressa nem gravada.

**Não rode `python avaliar_agente.py teste`.** Desde o commit dos resultados de dev (`fa2d6b1`, 01/12/2026) a trava do teste da Entrega 5 está aberta. O teste que vale agora é o da v2, na pasta `../pendencias/`.

Versões no computador da medição:

- Python 3.12.10;
- langgraph 1.2.22;
- google-genai 2.31.0;
- sentence-transformers 6.2.0;
- transformers 5.21.0;
- torch 2.14.1.

## Arquivos

| Arquivo | Papel |
|---|---|
| `regra_agente.md` | pré-registro: grafo, roteamento, validação, busca, medição, uso do teste, insumos com sha256 |
| `consultas_roteamento_dev.json`, `consultas_roteamento_teste.json` | 15 + 15 mensagens novas de roteamento (as de teste não foram abertas) |
| `comum_agente.py` | constantes da regra, roteador, validador, consulta ao manual na retentativa, chamada ao Gemini com JSON, grade de busca, medição e travas do git |
| `agente.py` | o grafo e a linha de comando |
| `avaliar_agente.py` | busca, escolha, roteamento, geração, dev e teste |
| `teste_plumbing_agente.py` | 40 testes sem modelo e sem rede |
| `config_agente.json` | a escolha da busca (R4) com todas as medidas |
| `resultados_agente_dev.json`, `.md`, `dev_checkpoints_agente/` | o desenvolvimento de 16/11/2026, commitado em 01/12/2026 (`fa2d6b1`) |

## Ajustes feitos olhando resultado

Todos antes do commit da regra (`0c681b5`), declarados na própria regra:

1. **Léxico do roteador.** Recebeu cinco termos (`linguagem`, `aviso`, `notifica`, `mensagem`, `whatsapp`) por causa de `mdev_13`, que não tinha nenhum termo do domínio (`regra_agente.md:133`).
2. **Variante D do roteador.** Foi escolhida entre as variantes A a E medidas nas 44 mensagens de dev (`regra_agente.md:135-145`). Os 40 de 44 do resultado vêm do **mesmo conjunto** usado para calibrar o léxico e escolher a variante, então o acerto é otimista.
3. **Configuração de busca R4.** Foi escolhida pela regra pré-registrada (seção 7.5), como o maior hit@3 nas mesmas 14 consultas do dev.

Depois do desenvolvimento, nada foi ajustado nesta pasta.

## Desvios e erratas

- **Commit tardio dos resultados.** Os resultados de dev (16/11) foram commitados só em 01/12/2026 (`fa2d6b1`), sem nenhuma alteração. O checkpoint `geracao_img_maxlub.json` é lido pelos testes da Entrega 6.
- **A geração do dev não foi refeita nesta pasta.** Refazer exigiria tirar do lugar o resultado e os checkpoints com erro, porque o código não regrava (`avaliar_agente.py:203-206, 363-365`). A rodada de pendências mede a geração com a versão v2 e faz o teste uma vez (`../pendencias/regra_pendencias.md`, seções 12 e 13).
- **Erratas da regra** (a regra está travada por sha256 e não é editada):
  - `regra_agente.md:231` chama o `max_length` 512 do reranker menor de "escolha de engenharia". 512 é o **teto** do modelo (`max_position_embeddings` 514, com 2 posições reservadas). Valores menores eram possíveis; um maior, não.
  - **"13 de 14 chamadas"**, no resumo em PDF, deve ser lido como "13 de 14 gerações". Cada uma fez 3 chamadas.
- **G6** relata o máximo de turno só entre os aceitos (219,4 s). O pior turno observado, de um item com falha, levou 690,4 s (`dev_checkpoints_agente/geracao_sint_televendas_x_campo.json`). G5 e G6 deixam de fora os turnos com erro de infraestrutura (`avaliar_agente.py:221-234`).

## Lacunas e limites

Achados do diagnóstico de 01/12/2026 (`../PLANO.md`, seção 1). Cada um tem tratamento na rodada de pendências.

- **"Aceita" é só forma.** No caso medido, o GOBR passou sem o bloco "não agendar inadimplentes" pedido na mensagem (`dev_checkpoints_agente/geracao_img_maxlub.json:81, 88`).
- **Entrada por imagem.** Ficou fora (`regra_agente.md:21`), embora o enunciado peça.
- **Roteador.** Uma mensagem alheia com palavra comum do léxico não é recusada. É o caso de `rdev_06`, já previsto (`regra_agente.md:133, 145, 335`).
- **Busca.** O R4 tira do top 3 as duas consultas de imagem mais longas: a V1 Vidros (2º → 8º) e a Maxlub (1º → 5º). O par da V1 Vidros tem 450 tokens e é lido inteiro, então o limite de 512 tokens não explica a queda.
- **Infraestrutura.**
  - A retentativa espera 2 s e 4 s e trata cota diária, sobrecarga e tempo esgotado do mesmo jeito.
  - Qualquer exceção conta como infraestrutura.
  - O checkpoint grava o erro como item concluído.
  - Se a correção falha, a 1ª tentativa paga sai do denominador.
- **Validador.** O parser da Entrega 1 levanta `AttributeError` em GOBR plausível (aspa faltando na fonte; linha começando com "e") e no exemplo oficial de alerta do manual. Isso derruba o turno depois da chamada paga.
- **Leave-one-out.** As gêmeas de código (`exemplos/RegraMaxlub.gobr` = `referencias/regra_173.gobr`; `RegraInfinittoDesign` = `regra_194`) continuam no índice quando a referência é escondida.
