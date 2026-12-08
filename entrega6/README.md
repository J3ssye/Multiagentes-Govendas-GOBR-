# Entrega 6 — Agente com memória de contexto

O agente da Entrega 5 passa a lembrar, entre turnos de uma mesma conversa, o último rascunho de GOBR e as perguntas que fez. A pessoa responde a uma pergunta, e o próximo pedido ao Gemini leva o rascunho junto. Tudo fica na memória do processo, sem arquivo de sessão: a sessão morre com o processo (`regra_memoria.md:3-5`).

Não muda nó, aresta nem o `Estado` da Entrega 5. `memoria.py` troca, no processo, a função que monta o prompt de geração (`memoria.py:50-60`). Não há chamada extra ao Gemini: o rascunho vai como sufixo na mesma chamada do nó `gerar` (`regra_memoria.md:18, 42`).

A regra é `regra_memoria.md`, commitada em `5c94df2`; o código é de `a747546` (29/11/2026). Este README foi escrito em 01/12/2026, durante a rodada de pendências (`../PLANO.md`, pendência N7).

## Como rodar (PowerShell, na pasta `trabalho\entrega6`)

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
python teste_memoria.py          # 9 testes sem modelo
python sessao.py                 # uma conversa; precisa da chave do Gemini e de ..\entrega5\config_agente.json
python sessao.py --sem-llm       # só roteamento, busca e contexto; não grava registro
```

**Testes:** 9 de 9 passaram em 01/12/2026 (`../pendencias/logs/testes_2026-12-01.txt`). Três deles leem `../entrega5/dev_checkpoints_agente/geracao_img_maxlub.json`, que está no git desde `fa2d6b1`.

## O que a memória faz

| Ponto | Comportamento |
|---|---|
| O que fica registrado | Um registro por `conversa_id`: o GOBR da última tentativa, as perguntas abertas, as premissas (sempre "aberta") e o status (`regra_memoria.md:7-9`). |
| Quando o sufixo entra | Quando há registro `aceita` ou `invalida` e a mensagem nova não pede outra regra (`PEDIDO_1`). |
| Sufixo da prova numérica (Maxlub) | 1.264 caracteres (`regra_memoria.md:37`; `teste_memoria.py:120`). |
| Quando o registro muda | Status `erro_infra`, `resposta_linguagem`, `fora_do_escopo` e exceção não mudam o registro (`regra_memoria.md:15`). |

## Lacunas e limites (diagnóstico de 01/12/2026, `../PLANO.md`)

- **A conversa nunca rodou com o modelo.** "Ele corrige o rascunho" é propriedade da construção do prompt, não algo observado.
- **Respostas curtas saem do escopo.** O roteador da Entrega 5 vê só a mensagem nova (`regra_memoria.md:18`). "Sim.", "Pode ser 30 dias." e "Use 35 por dia." vão para `nenhum`, e a pessoa recebe "Não encontrei nos documentos". Já uma pergunta como "E os inadimplentes?" vai ao manual, sem o rascunho.
- **"Pergunta respondida"** é sempre a 1ª pergunta aberta (`memoria.py:40-41`), mesmo quando a mensagem responde a outra.
- **Rascunho apagado por GOBR vazio.** Uma tentativa sem GOBR (JSON inválido ou truncado) grava um GOBR vazio por cima de um rascunho aceito (`memoria.py:76`).
- **Rascunho trocado em frase negada.** "Não crie outra regra, só mude..." casa `PEDIDO_1`, e o rascunho é descartado (`memoria.py:30-32`).
- **Ordem do prompt na correção.** Na retentativa, o rascunho antigo entra depois da instrução de correção (`memoria.py:57`). É uma ambiguidade; o efeito não foi medido.

A memória v2, em `../pendencias/memoria_v2.py` (08/12/2026), trata esses pontos sem editar esta pasta. Ela roda em `python pendencias/agente_v2.py --sessao` e na tela Streamlit; `sessao.py`, aqui, continua com a memória descrita acima.
