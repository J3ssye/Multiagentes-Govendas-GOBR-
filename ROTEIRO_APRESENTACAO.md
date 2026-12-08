# Roteiro de testes antes da apresentação (cerca de 1 h)

Rode tudo no PowerShell, na pasta `trabalho`. Cada passo diz quanto tempo leva, o que digitar e o que deve aparecer. Se algo não bater, anote o passo e siga: nada aqui altera resultado gravado.

```powershell
cd C:\Users\Gutoso\OneDriveDoc\Documentos\UFG\SMA\trabalho
$env:PYTHONDONTWRITEBYTECODE = "1"
```

**Chave.** O campo `CHAVE_ANTHROPIC` em `pendencias/llm.py` (linha 717) precisa estar preenchido para os passos 6 e 7. **Não commite** esse arquivo: `python pendencias/checar_diff.py` barra o commit que tiver a chave. Depois da apresentação, revogue a chave no console da Anthropic, porque ela foi colada no chat.

## Parte A — sem modelo (cerca de 10 min, custo zero)

**1. Bateria de testes (2 min)**

```powershell
python pendencias/rodar_testes.py --todas
```

Esperado:

- `31/31 testes passaram` (rodada de pendências; inclui as 16 decisões de conversa do dev e a imagem com ação ilegível);
- `[entrega5/...] 40/40`;
- `[entrega6/...] 9/9`.

**2. Roteador: a classe do erro corrigida (1 min)**

```powershell
python pendencias/roteador_v2.py escolher
```

Esperado:

- `E5: 44 originais rota 40/44 ... 20 novas rota 10/20`
- `V1: 44 originais rota 41/44 ... 20 novas rota 20/20`
- `regressão do V1 nas 44: [] | escolhida: V1`

O que falar: `rdev_06` ("reunião ... Google Agenda") **já tinha sido visto** na Entrega 5 (`entrega5/regra_agente.md:133`). A correção pega a classe "outro assunto com palavra comum", não só a frase. As 20 mensagens novas foram escritas por agentes independentes.

**3. Conferência de exigências (1 min)**

```powershell
python pendencias/exigencias.py calibrar
```

Esperado:

- `corpus: 11 recusas indevidas de 249 (limite 12)`;
- `dev: 0 de 14`;
- `mutantes: 58 de 58`;
- `Maxlub 16/11: faltando ['não agendar inadimplentes ...']; detectou inadimplentes: True`.

O que falar: o validador antigo aceitava esse GOBR sem o bloco de inadimplentes (P2). Agora o revisor recusa, faz 1 correção com o trecho do manual e, se ainda faltar, marca "NÃO VALIDADO".

**4. Padrão de entrada, a ficha (2 min)**

```powershell
python pendencias/agente_v2.py --modelo-entrada
python pendencias/entrada_padrao.py conferir pendencias/fichas/exemplo_com_erro.txt
python pendencias/entrada_padrao.py conferir pendencias/fichas/exemplo_valido.txt
```

Esperado:

- a ficha com erro lista 3 problemas (falta AÇÃO, AÇÃO não reconhecida, linha fora do padrão), **sem chamar modelo**;
- a válida vira a descrição canônica.

**5. Leitura de PDF sem modelo (1 min)**

```powershell
python -c "import sys; sys.path.insert(0,'pendencias'); import imagem as im; print(im.ler_entrada('exemplos/RegraMaxlub.pdf')['texto'][:400])"
```

Esperado: o texto do mapa mental da Maxlub, com `origem` pdf_texto (exato, 0 chamada).

## Parte B — com modelo (cerca de 25 min; cada entrada custa 1 ou 2 chamadas à API)

**6. Sessão de demonstração (carrega os modelos uma vez, cerca de 2 min)**

```powershell
python pendencias/agente_v2.py --sessao
```

Digite, uma por vez:

| Entrada | Esperado |
|---|---|
| `Qual a melhor forma de marcar uma reunião com um cliente no Google Agenda?` | `fora_do_escopo`, 0 chamada, com o padrão de entrada na resposta |
| `ficha: pendencias/fichas/exemplo_com_erro.txt` | `erro_entrada` com os 3 problemas, 0 chamada |
| `ficha: pendencias/fichas/exemplo_valido.txt` | GOBR com bloco `inadimplentes` + `nao agendar`; "capacidade" aparece como não conferível |
| `arquivo: exemplos/V1Vidros-RegraComercial.pdf` | "Li no arquivo" (a imagem transcrita como ficha), "Trechos para você confirmar" (o grupo sem frequência na imagem) e depois o GOBR |
| `Como escrevo um filtro de clientes inadimplentes em GOBR?` | rota `manual`, resposta do agente de linguagem |
| `nova` | descarta o rascunho |
| `Ativos com pedido nos últimos 60 dias a cada 14 dias e inativos a cada 30 dias. Não agendar inadimplentes.` | GOBR com perguntas sobre os furos (quem fica sem regra) |
| `Sim.` | `Conversa: continuacao`: o redator recebe o rascunho; **não** cai em "fora do escopo" |
| `Pode ser 45 dias para os inativos.` | `Conversa: continuacao`: o rascunho é ajustado para 45 |
| `sair` | encerra |

O que falar: o enunciado pede "um agente de conversação" e "proativo". O agente pergunta (premissas e perguntas), a pessoa responde em uma palavra e a mesma regra é ajustada. A decisão de continuar é código, sem chamada extra, e acerta as 16 mensagens de conversa do dev. Se a demonstração ao vivo falhar, mostre `pendencias/logs/demo_2026-12-08.txt`, gravado com o modelo real.

O que olhar em cada saída:

- a linha **Agentes: leitor -> triagem -> pesquisador -> redator -> revisor -> ...**, que é o desenho multiagente com supervisor em código;
- **Status**: aceita ou NÃO VALIDADO, com a lista;
- **Pontos de atenção**: premissas, perguntas e o que o GOBR não expressa.

**7. Resultados medidos (2 min, sem chamada)**

```powershell
Get-Content pendencias/resultados_dev_claude.md
Get-Content pendencias/resultados_teste_claude.md     # se o teste já rodou
```

Mostre G1 (forma na 1ª tentativa), E1 (forma e exigências), **exigências esquecidas que a Entrega 5 aceitaria** e G2 (aceita ao fim).

## Parte C — números para a fala (5 min de leitura)

- `pendencias/README.md`: o que mudou, os resultados sem modelo e os **desvios declarados**: redator Claude pela API, roteador só V1, memória v2 feita depois do teste (fora dos números de teste), R4 mantido, imagem lida pelo redator.
- `PLANO.md`, seções 1.2 a 1.6: o diagnóstico com evidência e a verificação cética (nenhum achado refutado).
- `entrega5/README.md`: as erratas do resumo antigo.
  - "13 de 14 **gerações**", não chamadas.
  - O 512 é o teto do modelo, e a hipótese dos 512 tokens está **refutada**: o par da V1 Vidros tem 450 tokens e é lido inteiro.

## Se algo falhar na hora

- **Erro de cliente, 401:** a chave está errada ou foi revogada. Confira o campo em `llm.py`.
- **Falha de infraestrutura, 529 ou 5xx:** o código espera 60 s e depois 180 s; o item fica pendente e não se perde nada.
- **Demorou demais:** use as saídas já gravadas (passo 7) e os resultados sem modelo (parte A).
