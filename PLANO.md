# Plano para resolver as pendências do agente GOBR

**Status:** **aprovado em 01/12/2026**, com três decisões da aluna:

1. Vários agentes são permitidos (D12).
2. O custo em cota do Gemini está aceito.
3. Se possível, usar o Claude no lugar do Gemini, em caráter de teste (D15).

O plano foi escrito em 01/12/2026. Nenhuma chamada ao Gemini foi feita no diagnóstico.

**Em resumo.** As seis pendências conhecidas se confirmam. Uma delas, a do reranker, se confirma só em parte: a regra certa da V1 Vidros cai mesmo do 2º para o 8º lugar, mas a causa não é o limite de 512 tokens. O diagnóstico achou pendências novas. Duas pesam mais: a execução de 16/11 perdeu itens porque a retentativa não distingue cota esgotada de sobrecarga, e o checkpoint grava o erro como item concluído. O plano põe o código novo numa pasta própria, `pendencias/`, que importa as Entregas 5 e 6 sem editá-las. A Entrega 5 continua reproduzível como "antes". Antes de medir, a regra de medição é commitada. A medição no desenvolvimento e o teste único custam de 44 a 96 chamadas ao Gemini, sem contar falhas, ou seja, de 5 a 7 dias de cota gratuita. A seção 9 lista o que depende de você.

---

## 1. Diagnóstico (fase 1)

### 1.1 Como foi feito

- Leitura direta de `entrega5/agente.py`, `comum_agente.py`, `avaliar_agente.py`, `regra_agente.md`, `resultados_agente_dev.md`, dos checkpoints de geração e de `entrega6/`.
- Sete revisores independentes, só leitura, cada um com uma frente:
  - c1 a c4 confirmaram as pendências P1 a P6;
  - s1 varreu o código das Entregas 5 e 6 atrás de defeitos;
  - s2 auditou o resumo em PDF;
  - s3 conferiu a cobertura do enunciado.
- Dois revisores céticos tentaram refutar os achados.
- Nenhum deles chamou o Gemini. A `GOOGLE_API_KEY` está definida no ambiente, e todo Python rodou sem ela (`env -u GOOGLE_API_KEY ...`). Os conjuntos de teste não foram abertos.
- Testes sem modelo, rodados em 01/12/2026:

```
entrega5> python teste_plumbing_agente.py   ->  40/40 testes passaram; 0 falharam; 0 pulados  (16,8 s)
entrega6> python teste_memoria.py           ->  9/9 testes passaram; 0 falharam               (3,7 s)
```

### 1.2 Tabela de pendências

Esforço em horas de trabalho, estimativa minha. Chamadas = pedidos ao Gemini para resolver e medir; o orçamento completo está na seção 5.

| Pendência | Confirmada? (evidência) | Exigida pelo enunciado? | Impacto na nota ou no agente | Esforço | Chamadas ao Gemini |
|---|---|---|---|---|---|
| **P1** Geração não medida | **Sim.** `resultados_agente_dev.md:32` ("14 (erro de infraestrutura: 13; denominador 1)"). Pelo último erro gravado de cada item, os 13 checkpoints de `dev_checkpoints_agente/geracao_*.json` têm 6×429 (cota diária), 5×503 e 2×504. Os resultados aparecem como `??` no `git status`. `resultados_agente_teste.*` não existe. | Não diretamente: quem exige a medição é a regra do projeto (`regra_agente.md:273, 287-306`). | Alto: a qualidade do GOBR tem n = 1, e o resumo mostra "aceito 1/1". | 2 h de operação, mais os dias de cota | Dev: 14 a 28. Teste: 20 a 40. |
| **P2** Exigência esquecida | **Sim.** O GOBR da Maxlub (`geracao_img_maxlub.json:81`) não tem "inadimpl" e foi aceito (`:92-95`). A 1ª pergunta do modelo pede a sintaxe (`:88`). `validar()` só recebe o GOBR (`comum_agente.py:252-296`). A referência faz `quando inadimplentes` + `nao agendar` (`exemplos/RegraMaxlub.gobr:17-20`). O manual documenta o filtro (`entrega3/saida/manual_limpo.md:735`), mas não entrou no contexto. | Implícita: "gerando o conjunto de regras" pedido. | Alto: GOBR incompleto sai como "aceito". | 7 a 9 h | 0 para construir e calibrar; a medição entra na geração (até 1 correção por pedido). |
| **P3** Entrada por imagem | **Sim.** Fora do escopo por decisão registrada (`regra_agente.md:21, 41, 109`; `agente.py:21`; `regra_memoria.md:44`). Nenhum código lê imagem ou PDF; `gerar_json` só manda texto (`comum_agente.py:437-440`). | **Sim:** "O usuário irá entrar com uma imagem ou uma descrição". | Alto na nota: requisito explícito não atendido. | 4 a 5 h | 0 com PDF e OCR local; 3 para comparar com o Gemini; até 7 para ponta a ponta. |
| **P4** Roteador aceita assunto alheio | **Sim.** `rotear("...reunião com um cliente no Google Agenda?")` dá `manual`, casando `cliente` e `agend` ("agenda"). O caso **já tinha sido visto** antes de medir: `regra_agente.md:133, 145, 335` e `teste_plumbing_agente.py:232`, no commit de 14/11. Classe: falso positivo de domínio por palavra comum sem contexto. 23 dos 31 termos do léxico são palavras correntes, e o dev tem só 1 negativo dessa classe. | Não diretamente. | Médio: 1 de 44 no dev, mas a classe é ampla e quase não é medida. | 5 a 7 h (com a P-nova 5) | 0 |
| **P5** Reranker na V1 Vidros | **Em parte.** A queda 2º → 8º confere (`config_agente.json:240-241, 729-730`). **A causa "512 tokens" é falsa:** consulta (97 tokens) + regra (349) + 4 tokens especiais = 450, lidos inteiros. O R4 também tirou a **Maxlub** do top-3 (1º → 5º, `:231-232, 720-721`), e o resumo não diz. Hipóteses não testadas: a linha "Pontos de atenção" (131 dos 349 tokens), consultas longas, a frase "inadimplentes autorizados". | Não. | Médio: as 2 falhas do R4 são pedidos de imagem. | 3 a 4 h | 0 |
| **P6** Outros limites | **Sim.** Nenhuma métrica envolve pessoa (`regra_agente.md:277-281`). A mesma autoria está declarada (`:271, 335`). O custo em plano pago só aparece no PDF. Vários agentes ficam fora (`:109`) e a memória em disco também (`regra_memoria.md:3, 5, 44`). | Não. Vários agentes: ver 1.3. | Baixo a médio (defesa). | 0,5 h de texto; os opcionais estão na seção 4 | 0 |
| **N1 (nova)** Retentativa cega | **Sim.** Qualquer exceção conta como infraestrutura (`comum_agente.py:461`). As esperas são de 2 s e 4 s (`:467-468`) e o código não lê o `retryDelay` da API (cerca de 7,4 h). O laço não para quando a cota acaba (`avaliar_agente.py:202-210`). Assim se perderam 6 itens em 16/11. | Não. | **Alto:** no teste, um item perdido não pode ser refeito (`regra_agente.md:306`). | 4 a 5 h (com N2 e N3) | 0, e economiza cota |
| **N2 (nova)** Checkpoint marca erro como concluído | **Sim.** Um checkpoint existente é reaproveitado com qualquer status (`avaliar_agente.py:203-206`). `geracao` sai com código 0 se o `.json` do dev existe (`:363-365`) e grava `.json` e `.md` com abertura exclusiva (`:386-387`). | Não. | Alto: impede refazer os 13 itens. | incluído em N1 | 0 |
| **N3 (nova)** Tentativa paga some do denominador | **Sim.** Se a correção falha por infraestrutura, o item vira `erro_infra` (`agente.py:117-119`) e sai do denominador e dos tokens (`avaliar_agente.py:221, 231-233`). A 1ª tentativa, que foi recusada, desaparece e G1 fica otimista. | Não. | Médio. | incluído em N1 | 0 |
| **N4 (nova)** Gêmeas de código vazam no leave-one-out | **Sim.** `exemplos/RegraMaxlub.gobr` e `referencias/regra_173.gobr` têm o mesmo código e diferem só num comentário. O mesmo vale para `RegraInfinittoDesign` e `regra_194`. O hash da Entrega 1 inclui os comentários (`gobr_parser.py:405`), e a avaliação esconde só o id da referência (`avaliar_agente.py:205`). | Não. | Médio: a geração pode copiar a gêmea, inflando o aceite e o G8. | 1 h | 0 |
| **N5 (nova)** Respostas curtas saem do escopo na conversa | **Sim.** `rotear("Sim.")`, `"Pode ser 30 dias."`, `"Use 35 por dia."` e `"Isso mesmo, 180 dias."` dão `nenhum`: o domínio é testado antes (`comum_agente.py:131-132`) e a mensagem nova vai sozinha ao roteador (`regra_memoria.md:18`). O sufixo da memória sempre diz que a 1ª pergunta foi respondida (`memoria.py:40-41`). A memória nunca rodou com o modelo. | Indireto: "agente de conversação" e "proativo". | Alto para a Entrega 6: as respostas mais naturais recebem "Não encontrei nos documentos". | junto com P4 | 0 no roteamento; 4 a 8 numa demonstração com o modelo |
| **N6 (nova)** Testes da Entrega 6 dependem de arquivo fora do git | **Sim.** `teste_memoria.py:18, 85-86` lê `geracao_img_maxlub.json`, que está `??`. Num clone limpo, 3 dos 9 testes quebram (inferência pelo código). Refazer as 14 gerações regravaria esse arquivo. | Não. | Médio: a Entrega 6 não se reproduz. | 0,1 h (commit) | 0 |
| **N7 (nova)** READMEs das Entregas 5 e 6 não existem | **Sim.** `regra_agente.md:383` promete o README, e os ajustes (`:29, 295`) e desvios (`:310`) vão nele. | Não. | Médio: os desvios ficam sem lugar declarado. | 1,5 h | 0 |
| **N8 (nova)** Gabarito de dev não é tradução exata | **Sim.** As mensagens pedem o que a referência não tem ("capacidade de 35 clientes por dia", "inadimplentes autorizados"). Cinco referências têm blocos não pedidos. A `regra_032` é recusada pelo validador. | Não. | Médio: distorce o G8 e a calibração. | 0,5 h | 0 |
| **N9 (nova)** Resumo (PDF) com afirmações a corrigir | **Sim.** Detalhes em 1.4. | Não. | Médio (defesa). | 2 h | 0 |
| **N10 (nova)** Ranking completo não é gravado | **Sim.** Só a posição da regra certa é guardada (`config_agente.json:711-829`). Não dá para saber quem ficou em 4º a 7º. | Não. | Baixo: limita o diagnóstico da P5. | incluído em P5 | 0 |
| *(achados da varredura do código e da cobertura do enunciado: ver 1.5, preenchido quando os revisores s1 e s3 terminarem)* | | | | | |

### 1.3 O que o enunciado pede e o agente ainda não cumpre

Enunciado: `Trabalho da Disciplina de Multiagentes.pdf`, na raiz.

| Trecho do enunciado | Situação |
|---|---|
| "O usuário irá entrar com uma imagem ou uma descrição das regras de negócio." | **Não cumpre** a parte da imagem (P3). Dos 3 exemplos (`exemplos/*.pdf`), 2 são PDFs do Xmind com texto extraível e 1, a V1 Vidros, é só imagem (PNG de 1134×610 dentro do PDF). |
| "Criar um agente de conversação..." | **Parcial.** A Entrega 6 tem sessão com memória, mas as respostas curtas às perguntas do próprio agente são recusadas (N5), e a conversa nunca foi exercitada com o modelo. |
| "O agente deve ser proativo e auxiliar o usuário a identificar pontos falhos..." | **Parcial.** Premissas, perguntas e avisos existem (G9), mas a qualidade não é medida. Uma exigência esquecida vira só uma pergunta do modelo (P2). |
| "Ao final o agente deve devolver ... o conjunto de regras na linguagem GOBR." | **Cumpre na forma; não medido no conteúdo** (P1, P2). |
| Dicas: descrições das regras, RAG, manual indexado, chunks, LangGraph | **Cumpre** (Entregas 1 a 5). |
| **Vários agentes** | **O texto não exige.** Ele fala em "um agente de conversação" e em "o agente". A disciplina, porém, é Sistemas Multiagentes, e o projeto descartou de propósito vários agentes (`regra_agente.md:34, 109`, citando DMAS §11.3.6). **É preciso confirmar com a professora** (decisão D12). |

### 1.4 Fatos que mudam o plano

- **Cota.** São 20 pedidos por dia, **por projeto e por modelo** (`gemini-3.8-flash`, quotaId `GenerateRequestsPerDayPerProjectPerModel-FreeTier`). A cota zera às **05:00 no horário de Brasília**: o horário de cada checkpoint 429 mais o `retryDelay` dá 17/11 05:00:00-03:00. Em 16/11 foram cerca de **40 chamadas** (13 itens × 3 tentativas + 1), não "14". O certo no resumo é "13 de 14 gerações falharam".
  - Se as tentativas que falham também contam na cota não foi verificado. O plano assume que contam.
- **Tempo esgotado custa caro.** O SDK manda um prazo de 300 s ao servidor, então cada tentativa que estoura gasta cerca de 5 min. O pior turno de 16/11 levou 690 s.
- **Trava por hash.** Qualquer byte mudado em `regra_agente.md` trava busca, escolha, geração, dev e teste, porque o sha256 está fixo em `comum_agente.py:78`. A regra nova precisa ser **outro arquivo**.
- **Correções no resumo (N9):**
  - "13 de 14 chamadas" deve ser "13 de 14 gerações".
  - A legenda "só a etapa azul usa modelo" omite `responder_linguagem`, que também chama o Gemini (`agente.py:144-152`).
  - O "log dos testes" de 29/11 não existe no repositório.
  - Os "140 s por sessão" incluem 83,7 s de **download** do reranker (`config_agente.json:860`).
  - "A busca mais precisa (cerca de 50 s)" está mal citada: os 50 s valem para o manual (`entrega3/README.md:148`).
  - O custo ignora os turnos com falha.
  - O 512 é o teto do modelo, não uma escolha (`max_position_embeddings` = 514).
  - "Números não ajustados" convive com o léxico e o R4 escolhidos no próprio dev (`regra_agente.md:133, 145`), o que está declarado na regra mas não no resumo.
  - Há citações erradas: revisão humana, memória em disco, `config.json:853-861`.
- **Imagem sem gastar cota.** O OCR do Windows (`Windows.Media.Ocr`, com pt-BR) leu os 6 itens da V1 Vidros sem instalar nada, com erros pequenos e a ordem misturada (é um mapa mental). `pdfplumber`, `pymupdf` e `pypdfium2` já estão instalados. Não há OCR em Python nem Tesseract instalados. `entrega1/prompts/referencias_imagens.json` traz a transcrição fiel das 3 imagens (19 itens) e serve de gabarito.

### 1.5 Achados da varredura de código (s1) e da cobertura do enunciado (s3)

Os scripts de prova rodaram sem modelo e sem chave e ficaram no scratchpad da sessão. As linhas citadas são do código em HEAD (`a747546`).

| Pendência (nova) | Evidência | Impacto | Entra no passo |
|---|---|---|---|
| **N11** O validador quebra em GOBR plausível | `gp.parse_texto` levanta `AttributeError` (`entrega1/gobr_parser.py:267-268`) quando a fonte tem uma aspa faltando ou quando a linha seguinte começa com `e`. Quebram 65 de 3.265 mutações do corpus, e também o exemplo oficial de `alerta` do manual (§8.2). Não há proteção em `comum_agente.py:259` nem em `agente.py:135`. | **Alto:** a chamada paga se perde, e dev e teste param sem checkpoint, pagando de novo a cada retomada. | 3: recusa estruturada `falha_do_parser`, sem editar a Entrega 1 |
| **N12** Qualquer exceção vira infraestrutura | `comum_agente.py:461`. SDK ausente, erro 400 ou bug viram `erro_infra`, são repetidos 3 vezes e saem do denominador. | Médio a alto | 2 |
| **N13** Pedidos que falham não são contados, e G5 e G6 ignoram os turnos com falha | `agente.py:80` conta só o sucesso; `avaliar_agente.py:221-234`. O turno de 690 s some do G6, que relata máximo de 219 s. | Médio | 2 e regra (seção 3) |
| **N14** Última tentativa sem GOBR apaga o anterior | `agente.py:121, 128`. `memoria.py:76` grava um GOBR vazio por cima de um rascunho aceito. O `finish_reason` não é guardado. | Médio | 2 e 4 (memória v2) |
| **N15** Memória: um pedido de regra numa frase negada troca o rascunho; na correção, o rascunho velho entra depois da instrução | `memoria.py:30-32` e `:57`. "Não crie outra regra, só mude..." casa `PEDIDO_1` e descarta o rascunho. | Médio | 4 |
| **N16** A trava do teste não cobre o código | `comum_agente.py:775-792` não confere nenhum `.py`, e os resultados não registram a versão do código. | Médio | 2: a trava v2 confere o sha256 dos `.py` |
| **N17** G9 conta pontos sem qualificar | Só 1 das 3 perguntas da Maxlub é falha de modelagem: uma esbarra no limite da linguagem, outra numa lacuna da busca (classificação manual, não conferida). | Médio (proatividade) | O1 (rubrica) |
| **N18** Só a família `parametros` é aceita | Um pedido só de alerta, tag ou carteira nunca sai aceito (`comum_agente.py:263-265`). | Baixo a médio | Limite declarado; com N11, não quebra mais |
| **N19** Documentos da defesa desatualizados | `EXPLICACAO.md:441, 647` dizem que o GitHub está em `bb9b779`. `EXPLICACAO.md:48, 374, 390, 433` citam `regra_agente.md:33` para o padrão de orquestração, mas a linha certa é a `:34`. | Baixo a médio | 10 |

O risco "um agente só numa disciplina de multiagentes" (s3) fica resolvido pela decisão D12.

### 1.6 Verificação cética

Dois revisores tentaram refutar os achados, abrindo cada `arquivo:linha` e rodando os comandos de novo.

- **Pendências conhecidas e divergências do PDF:** todas confirmadas. P1 saiu "parcial" só porque o commit `fa2d6b1`, feito durante a revisão, resolveu "resultados fora do git". **Efeito colateral:** desde esse commit, a trava do teste da Entrega 5 está aberta. Esse teste **não** será rodado: o teste desta rodada é o da v2.
- **Achados novos:** 22 confirmados, 7 parciais, 13 duplicados (fundidos acima) e **nenhum refutado**. As ressalvas dos parciais ajustam a redação, não o plano:
  - 512 é o teto do mmarco: um valor maior não cabe, mas valores menores eram possíveis;
  - "números não ajustados" é literalmente verdade (os ajustes do léxico são anteriores ao commit da regra); falta dizer que o dev foi o mesmo conjunto da calibração e da escolha;
  - a ordem do prompt na correção (N15) é ambiguidade, sem efeito medido;
  - a classificação das perguntas do G9 (N17) é julgamento, e a regra já declara que G9 não mede qualidade.

---

## 2. Decisões

| # | Decisão | Alternativas | Escolhida e por quê |
|---|---|---|---|
| D1 | Onde fica o código novo | (a) editar `entrega5/` e `entrega6/`; (b) pasta nova `pendencias/` que importa as entregas, como a Entrega 6 já fez | **(b).** Editar quebra a trava por hash, os 40 testes que fixam a calibração e a regra "nunca reescreve esta regra" (`regra_agente.md:310`). Também apaga o "antes". O nome da pasta pode mudar. |
| D2 | Linha de base ("antes") da geração | (a) rodar a Entrega 5 congelada nos 13 itens que faltam (+13 a 26 chamadas) e depois a versão nova; (b) rodar só a versão nova e calcular o "antes" aplicando o critério da Entrega 5 à 1ª tentativa | **(b).** A 1ª tentativa usa o mesmo prompt da Entrega 5, e a própria regra já usa a 1ª tentativa como linha de base (`regra_agente.md:283`). Custa 0 chamada a mais. Limite declarado: não é a execução da Entrega 5, e o "antes" do fim do ciclo (G2) fica "não medido". |
| D3 | Ler a imagem | (a) Gemini multimodal: 1 chamada por imagem, provavelmente melhor em mapa mental; (b) OCR do Windows: 0 chamada, sem instalar, só Windows, ordem de leitura misturada; (c) Tesseract: 0 chamada, mas exige instalar um programa (sua permissão); (d) texto do PDF com `pdfplumber`: exato, 0 chamada, só serve para PDF com texto | **(d) sempre que o PDF tiver texto.** Para imagem, **(b) por padrão, e (a) só se ler mais itens que (b)** nas 3 imagens, regra fixada antes. A comparação custa 3 chamadas. A cota é o recurso escasso, e a escolha sai de medida. |
| D4 | Conferir exigências | (a) só números; (b) léxico de exigências ligado à estrutura do parser (bloco com o filtro e a ação), mais números; (c) juiz Gemini | **(b).** (a) não acha "não agendar inadimplentes", que não tem número. (c) custa 1 chamada por pedido e não tem calibração (`regra_agente.md:280`). O que o GOBR não expressa (capacidade por dia) sai como "não conferível", e não como recusa. |
| D5 | Chamadas por pedido | (a) correção de exigência como 3ª chamada; (b) uma correção só, com as recusas de forma e as exigências que faltam juntas | **(b).** Mantém `MAX_TENTATIVAS = 2` e o orçamento de até 2 chamadas por pedido. |
| D6 | Roteador | (a) incluir a frase ou o termo do exemplo (não corrige a classe); (b) marcadores de outro assunto (outra ferramenta, outra atividade); (c) similaridade semântica, só nas mensagens que dependem de termo genérico, usando o bge-m3 que já é carregado; (d) LLM roteador | **Medir (b), (c) e (b)+(c) no dev ampliado e escolher pela regra:** maior acerto de rota; empate, a mais simples. (a) é proibido pelo pedido; (d) gasta cota e fere o princípio "o código decide". |
| D7 | Continuação na conversa | (a) prefixar o rascunho à mensagem antes de rotear (muda a busca); (b) regra de continuação: com rascunho vigente, resposta curta, sim/não, número ou termo das perguntas abertas vira continuação; (c) LLM | **(b).** É determinística e testável sem modelo. O sufixo passa a listar as perguntas abertas, sem afirmar que a 1ª foi respondida. |
| D8 | Reranker | (a) trocar de modelo; (b) truncar ou dividir a consulta; (c) reranquear sem a linha "Pontos de atenção" (o índice `sem_pontos` da Entrega 2 já existe); (d) dividir a regra longa em janelas e ficar com a maior nota; (e) manter o R4 e corrigir a causa nos documentos | **Primeiro verificar** (contagem já feita; rodar o reranker local nas variantes (b), (c) e (d)). Troca só se o acerto entre as 3 primeiras no dev for **estritamente maior** que 12/14, dentro do teto de 20 s. Senão fica (e). |
| D9 | Resiliência | (a) manter 3 tentativas com 2 s e 4 s; (b) espera crescente por tipo de erro, parada no 429 diário, contador local e checkpoint por chamada; (c) plano pago, outra chave ou outro modelo (a cota é separada por modelo) | **(b).** (c) só com a sua autorização: muda o custo e o modelo pré-registrado. |
| D10 | Gêmeas no leave-one-out | (a) esconder só o id; (b) esconder também as gêmeas de código (mesmo código, sem comentários) | **(b).** Calculadas por código no momento da execução, inclusive no teste, sem abrir o conjunto. |
| D11 | Parâmetros do Gemini (raciocínio longo, 216 s) | (a) reduzir o orçamento de raciocínio para cortar tempo e 504; (b) manter os da Entrega 1 | **(b).** Mudar seria outra variável e quebraria a comparação. |
| D12 | Vários agentes | (a) manter um agente e justificar (o enunciado não pede; DMAS §11.3.6); (b) reorganizar em agentes especializados (leitor, roteador, pesquisador, redator, revisor) com supervisor em código, sem chamadas extras, provando a equivalência com testes; (c) agente crítico com LLM (+1 chamada por pedido) | **(b), adotada.** Em 01/12/2026 a aluna informou que vários agentes são permitidos. O grafo v2 (passo 7) sai organizado em agentes especializados, cada um como subgrafo do LangGraph: leitor de entrada, triagem, pesquisador, redator, revisor e linguagem. Quem coordena é um supervisor em código. Não há chamadas extras, e testes de equivalência provam que o fluxo da Entrega 5 se mantém. (c) não cabe na cota e não tem gabarito. |
| D15 | Redator nesta rodada | (a) Gemini pela API: cota de 20 por dia, 5 a 7 dias; (b) Claude pela **ponte de arquivos**: o pipeline grava o pedido (o mesmo prompt e o mesmo schema), um agente do Claude Code (Claude Sonnet 5.5) responde sem ferramentas além de ler o pedido e gravar a resposta, e a resposta entra no checkpoint por chamada; (c) Claude pela API da Anthropic, que exige chave e plano pago | **(b) agora**, a pedido da aluna, **em caráter de teste**. Ressalvas: (1) é outro modelo, e os resultados dizem "redator Claude Sonnet 5.5"; (2) não há temperatura nem limite de saída fixados; tokens e latência ficam "não medidos"; (3) para evitar vazamento, o redator só pode ler o arquivo do pedido, e auditoria pelo registro de cada agente descarta e refaz o que fugir disso; (4) gasta uso da conta Claude. **(a)** segue implementado e testado sem modelo e roda depois, com a **mesma versão congelada** (custo aceito). Nenhum ajuste depois de qualquer execução de teste. **(c)** não. |
| D13 | Mensagens novas de teste (roteador e conversa) | (a) escrevo antes de implementar e lacro com sha256; (b) você ou um colega escreve | **(b), se possível:** reduz o limite "gabarito e roteador da mesma pessoa" (P6). Senão (a), com o limite declarado. |
| D14 | Resumo (PDF) | (a) editar o PDF; (b) gerar de um fonte versionado (Markdown ou HTML) no repositório | **(b).** Cada número com fonte conferível. |

---

## 3. Regra de medição (resumo; o texto completo será commitado no passo 1, antes de medir)

- **Conjuntos.**
  - Geração: dev = `entrega2/consultas_avaliacao.json` (14); teste = `entrega2/consultas_teste.json` (20).
  - Roteamento: dev = as 44 da Entrega 5 mais as novas de dev (cerca de 10 alheias com termo comum e 10 legítimas só com termos comuns); teste = as 55 da Entrega 5 mais as novas de teste, lacradas.
  - Conversa: cerca de 12 pares (rascunho, resposta) no dev e 12 no teste, lacrados.
  - Imagem: as 3 de `exemplos/` (só dev; **não há conjunto de teste de imagem**, e isso fica declarado).
- **Acerto.**
  - Rota igual à esperada; desfecho igual.
  - Busca: regra do gabarito entre as 3 primeiras (hit@3) e MRR.
  - Geração:
    - **G1:** a 1ª tentativa passa no validador de forma (o critério da Entrega 5, que dá o "antes");
    - **E1:** a 1ª tentativa passa na forma **e** não esquece exigência conferível;
    - **G2\*:** aceita ao fim pelos dois critérios;
    - **esquecidas** = G1 e não E1, o que a Entrega 5 teria deixado passar;
    - "NÃO VALIDADO" com a lista do que faltou.
  - Imagem: fração dos 19 itens do gabarito (`referencias_imagens.json`) cujos números e termos aparecem no texto lido.
- **Denominadores.** Sempre k de n. Problema de infraestrutura não é desfecho: o item é retomado. Depois de 3 dias de cota com falha, conta como `erro_infra`, à parte. **A tentativa já paga entra no G1 e no E1** mesmo que a correção falhe (corrige N3).
- **Checagem de exigências, calibrada sem modelo.**
  - Recusas indevidas nos 249 pares (explicação da Entrega 1, GOBR válido): limite **≤ 12 (≈ 5 %)**.
  - Recusas indevidas nos 14 pares (mensagem de dev, referência): cada uma explicada por N8.
  - Detecção de omissão em mutantes do dev (a referência sem um bloco exigido): **≥ 90 %**.
  - O GOBR da Maxlub de 16/11 tem de ser recusado por "inadimplentes".
  - Os limites são escolha de engenharia: não encontrei no material.
- **Regras de escolha.**
  - Reranker: D8.
  - Leitor de imagem: D3. O Gemini só substitui o OCR com recall **estritamente maior**.
  - Roteador: D6. Sem regressão nas 44, e rdev_06 certa.
- **Ajustes olhando o dev:** só valem no dev e entram no README com o erro que os motivou. **Nada se ajusta pelo teste.**
- **Trava do teste.**
  - Regra nova commitada, com o sha256 no código.
  - Config e resultados do dev commitados depois dela.
  - Saídas do teste inexistentes.
  - O teste roda **uma vez**: retomar é continuar a mesma execução, e só o progresso é impresso.

---

## 4. Passos

### 4.1 Ordem e dependências

| Fase | Passo | Depende de | Gemini |
|---|---|---|---|
| **1. Sem Gemini** | 0 Preservar o estado atual | — | 0 |
| | 1 Pré-registro da rodada | 0 | 0 |
| | 2 Resiliência e avaliação v2 | 1 | 0 |
| | 3 Checagem de exigências | 1 | 0 |
| | 4 Roteador v2 e continuação | 1 | 0 |
| | 5 Reranker: verificar e decidir | 1 | 0 |
| | 6 Nó de imagem | 1 | 0 |
| | 7 Grafo v2 integrado | 2 a 6 | 0 |
| **2. Dev** | 8 Medição no desenvolvimento | 7 | 24 a 56 |
| **3. Teste** | 9 Teste, uma vez, com a versão congelada | 8 | 20 a 40 |
| Documentos | 10 Resultados, READMEs e resumo | 9 (parte antes) | 0 |

Os passos 2 a 6 não dependem uns dos outros e mexem em arquivos diferentes. Depois do "aprovado", posso propor rodá-los em paralelo.

### 4.2 Detalhe de cada passo

**Passo 0. Preservar o estado atual**

- **Objetivo:** versionar os resultados de dev da Entrega 5 (n = 1) e o checkpoint de que os testes da Entrega 6 dependem (N6), e guardar a saída dos testes de hoje (N9, "log dos testes").
- **Arquivos:**
  - `entrega5/config_agente.json`;
  - `entrega5/resultados_agente_dev.{json,md}`;
  - `entrega5/dev_checkpoints_agente/` (21 arquivos);
  - `pendencias/logs/testes_2026-12-01.txt`;
  - fora do commit: os `.zip`, `prompt_revisao_harmonizacao.md` (outro projeto) e o PDF do resumo, que só entra se você quiser.
- **Pronto quando:**
  - `git status --porcelain entrega5` volta vazio;
  - os testes dão 40/40 e 9/9, com a saída gravada;
  - o diff passa na checagem de segredos (seção 7).
- **Gemini:** 0. **Horas:** 0,5.

**Passo 1. Pré-registro da rodada**

- **Objetivo:** fixar, antes de qualquer código novo, a regra da seção 3 e as mensagens novas.
- **Arquivos:**
  - `pendencias/regra_pendencias.md`;
  - `pendencias/roteamento_novas_{dev,teste}.json`;
  - `pendencias/conversa_{dev,teste}.json`;
  - rubrica opcional de revisão humana.
- **Pronto quando:**
  - tudo está commitado;
  - um teste sem modelo confere o sha256 da regra e as constantes, no padrão da Entrega 5;
  - os arquivos de teste estão lacrados por sha256 e não são abertos de novo.
- **Gemini:** 0. **Horas:** 3 a 4.

**Passo 2. Resiliência e avaliação v2 (N1, N2, N3)**

- **Objetivo:** não perder chamada paga nem item.
- **Arquivos:** `pendencias/cota.py`, `pendencias/avaliar_v2.py` e os testes.
- **Comportamento:**
  - a seção 6 define a classificação de erros, a espera crescente, a parada no 429 diário e o contador local de cota;
  - o checkpoint é por chamada, com chave = sha256 de modelo, parâmetros, prompts e imagem;
  - o item só é concluído com status final;
  - um "disjuntor" para a execução depois de 3 itens seguidos com falha;
  - há a opção `--max-chamadas N`;
  - o log registra cada tentativa.
- **Pronto quando**, nos testes com cliente falso e relógio falso:
  - 429 diário para tudo sem marcar o item;
  - 503 e 504 seguem as esperas e param no limite;
  - 400 não repete;
  - uma chamada idêntica sai do cache;
  - o item com a 1ª tentativa paga e a 2ª falha retoma só a 2ª;
  - a 21ª tentativa do dia é bloqueada;
  - nenhuma mensagem contém a chave.
- **Gemini:** 0. **Horas:** 4 a 5.

**Passo 3. Checagem de exigências (P2, N8)**

- **Objetivo:** extrair, em código, exigências e números da mensagem e conferir no GOBR, bloco a bloco: filtro, ação e números.
- **Arquivos:** `pendencias/exigencias.py`, um nó `conferir_exigencias` depois de `validar`, e os testes.
- **Comportamento:**
  - Se falta algo, faz 1 correção que inclui o trecho do manual achado com a exigência faltante. O teto de 20 s das buscas é mantido: no máximo 2 buscas no manual por turno.
  - Se ainda falta, a saída vai marcada "NÃO VALIDADO" com a lista do que faltou.
  - "Não conferível" (capacidade, "autorizados") vai para os pontos de atenção.
- **Pronto quando** os critérios da seção 3 forem cumpridos, cada um com n e o arquivo de resultado:
  - recusas indevidas ≤ 12 de 249;
  - mutantes ≥ 90 %;
  - a Maxlub de 16/11 recusada por "inadimplentes";
  - mais os testes do caminho no grafo.
- **Gemini:** 0. **Horas:** 6 a 8.

**Passo 4. Roteador v2 e continuação (P4, N5)**

- **Objetivo:** corrigir a **classe** do erro: domínio decidido por palavra comum sem contexto. O mesmo vale para o espelho dela na conversa.
- **Arquivos:** `pendencias/roteador_v2.py`, o sufixo da memória v2 e os testes (similaridade falsa).
- **Pronto quando:**
  - existe a tabela antes/depois no dev (44 originais + novas + conversa), sem regressão nas 44, com rdev_06 indo para `nenhum`;
  - a variante foi escolhida pela regra D6;
  - o README registra que **o caso já tinha sido visto** (`regra_agente.md:133, 145`; `teste_plumbing_agente.py:232`).
- **Gemini:** 0. **Horas:** 5 a 7.

**Passo 5. Reranker: verificar e decidir (P5, N10)**

- **Objetivo:** primeiro, verificar.
  1. Gravar o top 20 com as notas da V1 Vidros e da Maxlub no R4.
  2. Confirmar rodando que truncar ou dividir a consulta **não muda** a V1 Vidros, cujo par não é truncado.
  3. Testar as variantes D8 (b), (c) e (d) nas 14 consultas de dev, com latência medida como na Entrega 5.
- **Arquivos:** `pendencias/reranker_diag.py` e `pendencias/resultados_reranker_dev.json`.
- **Pronto quando:**
  - existe a tabela variante × (hit@3, MRR, latência) com n = 14 e fonte;
  - a decisão saiu pela regra D8;
  - a causa ficou registrada (inclusive se continuar sem explicação).
- **Gemini:** 0. **Horas:** 3 a 4. Na máquina, a carga dos modelos leva cerca de 2 min.

**Passo 6. Nó de imagem (P3)**

- **Objetivo:** nó `ler_imagem` do LangGraph antes de `rotear`.
  - PDF com texto: `pdfplumber`.
  - Imagem (PNG, JPG ou PDF sem texto): leitor injetável, com OCR do Windows por padrão e o leitor Gemini já implementado.
  - O texto lido aparece na resposta ("Li na imagem: ..."), para a pessoa conferir.
- **Arquivos:**
  - `pendencias/imagem.py`;
  - `pendencias/testes/fixtures/v1vidros.png` (extraído do PDF de exemplo);
  - os testes.
- **Pronto quando:**
  - um teste sem modelo usa a imagem de exemplo com leitor falso;
  - um teste do caminho PDF usa `exemplos/RegraMaxlub.pdf`, sem modelo;
  - o erro estruturado cobre arquivo ausente ou tipo não suportado;
  - existe a tabela de recall do OCR nas 3 imagens (n = 3, 0 chamada).
- **Gemini:** 0. **Horas:** 4 a 5.

**Passo 7. Grafo v2 integrado**

- **Objetivo:** juntar as peças num grafo só.
  - Os nós da Entrega 5, mais `ler_imagem`, `conferir_exigencias` e o roteador v2.
  - Gêmeas escondidas na avaliação (N4).
  - O gancho da memória preservado.
  - Na linha de comando: `--imagem` e `--sessao`.
- **Arquivos:** `pendencias/agente_v2.py` e os testes de ponta a ponta com falsos.
- **Pronto quando:**
  - 40/40, 9/9 e todos os testes novos passam;
  - `--sem-llm` nos 3 exemplos mostra rota, busca e contexto sem Gemini;
  - o commit "v2 de desenvolvimento" está feito.
- **Gemini:** 0. **Horas:** 3 a 4.

**Passo 8. Medição no desenvolvimento**

- **8.1** Leitura das 3 imagens pelo Gemini e escolha do leitor pela regra D3 (3 chamadas).
- **8.2** Geração nas 14 de dev (14 a 28).
- **8.3** Imagem → GOBR ponta a ponta, n = 3 (3 a 7).
- **8.4** Duas conversas de 2 turnos com memória: é demonstração, não medida (4 a 8).
- **8.5** Reserva para ajustes olhando o dev, só no dev (até 10).
- **8.6** Commit dos resultados e congelamento.
- **Arquivos:** `pendencias/resultados_dev.{json,md}`, `pendencias/checkpoints_dev/`, `pendencias/chamadas_dev/` e `pendencias/cota/`.
- **Pronto quando:**
  - os resultados têm n e fonte, sem item perdido;
  - o contador ficou em 20 ou menos por dia;
  - a trava do teste passa.
- **Gemini:** 24 a 56. **Horas:** 3 a 4, mais **3 a 4 dias de cota**.

**Passo 9. Teste, uma vez**

- **O que roda:**
  - roteamento: 55 + novas, com os roteadores antes e agora, 0 chamada;
  - busca, como relato, 0 chamada;
  - geração nas 20, com retomada entre dias.
- **Pronto quando:**
  - a trava passa;
  - a execução termina;
  - os resultados estão commitados;
  - nada foi ajustado depois.
- **Gemini:** 20 a 40. **Horas:** 1 a 2, mais **2 a 3 dias de cota**.

**Passo 10. Documentos**

- **Arquivos:**
  - `pendencias/README.md`;
  - `entrega5/README.md`, com os ajustes da seção 5 da regra, a errata do 512 e os desvios (N7);
  - `entrega6/README.md`;
  - o resumo regenerado de um fonte versionado, com a tabela no formato do PDF (Medida | Agora | Antes | n | Fonte) e as correções N9.
- **Pronto quando** todo número tiver arquivo e linha de origem, e o que não foi medido aparecer como "não medido".
- **Gemini:** 0. **Horas:** 3.

**Opcionais (dependem de você)**

| Opcional | O que é | Quando | Gemini | Horas |
|---|---|---|---|---|
| O1 Revisão humana | Você avalia os 14 GOBR de dev pela rubrica do passo 1; os 20 do teste, depois do teste, só como relato. | antes de 9 / depois de 9 | 0 | cerca de 2 h suas |
| O2 Custo em plano pago | Tokens medidos × preço oficial, com a página citada e a data. É **estimativa**, não cobrança. | passo 10 | 0 | 0,5 |
| O3 Vários agentes (D12 b) | Reorganizar em agentes especializados, com testes de equivalência. | **antes** do passo 8 | 0 | 6 a 10 |

**Total:** cerca de 37 a 48 h de trabalho, mais 5 a 7 dias de cota. Prioridades:

- **Essencial:** passos 0, 1, 2, 3, 6, 7, 8, 9 e 10.
- **Importante:** passos 4 e 5.
- **Opcional:** O1 a O3 e o 8.4.

---

## 5. Orçamento de cota

Cada pedido gera até 2 chamadas (geração + 1 correção). Os números abaixo **não incluem falhas de infraestrutura**: elas não se preveem, e o plano reserva dias para isso.

| Etapa | Pedidos | Chamadas, mínimo | Chamadas, máximo |
|---|---|---|---|
| 8.1 Leitura das 3 imagens pelo Gemini | 3 | 3 | 3 |
| 8.2 Geração no dev | 14 | 14 | 28 |
| 8.3 Imagem → GOBR (2 PDFs com texto + 1 imagem) | 3 | 3 | 7 |
| 8.4 Conversa com memória (demonstração) | 4 | 4 | 8 |
| 8.5 Reserva para ajustes no dev | até 5 | 0 | 10 |
| **Desenvolvimento** | | **24** | **56** |
| 9 Teste | 20 | 20 | 40 |
| **Total** | | **44** | **96** |

| | Dias de cota (20 por dia, zera às 05:00) |
|---|---|
| Dev, sem falhas | 2 (mínimo) a 3 (máximo) |
| Teste, sem falhas | 2 (com folga; 20 exatos num dia não deixam margem) |
| Reserva para falhas | 1 no dev e 1 no teste |
| **Total** | **5 a 7 dias** |

Calendário proposto:

- Dia 1: 8.1 + 8.2, itens 1 a 8 (até 19 chamadas).
- Dia 2: 8.2, itens 9 a 14, + 8.3 (até 19).
- Dia 3: 8.4 + 8.5 (até 18), se houver.
- Dias 4 e 5: teste, 10 itens por dia (até 20 cada).
- Dias 6 e 7: reserva.

Nesses dias, a chave não deve ser usada em outro lugar.

**Com o redator Claude (D15), esta rodada gasta 0 chamada ao Gemini.** As contagens acima viram execuções de agente do Claude, sem limite diário. A execução com o Gemini usa a mesma versão congelada, segue o calendário acima e fica para depois (custo aceito). O teste roda **uma vez para cada redator** registrado antes, sem nenhum ajuste depois de qualquer execução de teste.

---

## 6. Resiliência

| Erro | Como reconhecer | Ação |
|---|---|---|
| 429, cota diária | `RESOURCE_EXHAUSTED` com quotaId `...PerDay...` | Não repete. Grava o estado e para a execução. Retoma depois das 05:00. |
| 429, por minuto | quotaId `...PerMinute...` | Espera o `retryDelay` da API (até 120 s) e repete. |
| 503, sobrecarga | `UNAVAILABLE` | Espera 60 s e depois 180 s (+ até 20 % aleatório). Depois disso, o item fica pendente para a próxima execução. |
| 504 e tempo esgotado | `DEADLINE_EXCEEDED`, timeout do cliente | Igual ao 503. Cada tentativa já pode custar 300 s. |
| Rede | erro de conexão | Igual ao 503. |
| 400, 401, 403, 404 | `ClientError` com esses códigos | Não repete. É erro de configuração ou de código, e a execução para com a mensagem (sem a chave). |
| Erro do nosso código | qualquer outra exceção | **Não** vira "infraestrutura": a execução para com o traceback. |

- **Contador local:** toda tentativa, com sucesso ou falha, conta no dia de cota (de 05:00 a 05:00). A 21ª é bloqueada antes de sair.
- **Checkpoint por chamada:** guarda a resposta bruta e os tokens. Refazer um turno reaproveita a chamada idêntica já paga, então a 1ª tentativa nunca se perde.
- **Disjuntor:** 3 itens seguidos com falha de infraestrutura param a execução.

---

## 7. Fechamento de cada passo (autochecagem)

Antes de cada commit:

1. **Critério de pronto do passo cumprido**, com a evidência (saída ou arquivo).
2. **Testes sem modelo:** 40/40 (Entrega 5), 9/9 (Entrega 6) e os novos, com a saída real.
3. **Números:** todo número em documento vem de um arquivo de resultado, com n e fonte.
4. **Segredos e dados de cliente:** `git diff --cached` sem `AIza`, sem `GOOGLE_API_KEY=` e sem `GEMINI_API_KEY=`; nada com cara de CPF, CNPJ, e-mail ou telefone. Os nomes de empresas já estão no repositório (`exemplos/`).

Se um item falhar, corrijo e confiro de novo, no máximo duas vezes. Se continuar falhando, registro o motivo e sigo. Commits pequenos e **sem push**.

---

## 8. Riscos

- **A cota pode não render:** sobrecarga, ou falhas que contam na cota. Mitigação: disjuntor, contador e dias de reserva. No pior caso o teste atrasa, mas não se perde.
- **O roteador semântico pode não separar o quase-domínio.** Mitigação: a regra D6 pode escolher a variante só com marcadores, e o que sobrar da classe fica declarado.
- **A checagem de exigências pode recusar demais.** Mitigação: limite no corpus antes de medir; o que o GOBR não expressa é "não conferível".
- **n pequeno:** 14 no dev, 20 no teste e 3 imagens. Os números são descritivos, sem teste de significância (não encontrei critério no material).
- **Mesma autoria:** se as mensagens novas forem escritas por mim, o limite continua (D13).

---

## 9. O que depende de você

1. ~~"Aprovado"~~: **aprovado em 01/12/2026.**
2. **Cota:** custo aceito. A execução com o Gemini precisa de 5 a 7 dias com a chave reservada, e **nenhum** plano pago ou outra chave sem autorização (D9). Nesta rodada o redator é o Claude (D15).
3. **Push:** nenhum push sem a sua permissão. Os commits ficam locais.
4. **Enunciado:** ~~vários agentes~~: **permitidos** (D12 b). Falta saber se há prazo ou entrega com outro nome.
5. **Opcionais:**
   - escrever as mensagens novas de teste (D13);
   - fazer a revisão humana (O1);
   - incluir no commit o PDF do resumo atual;
   - o nome da pasta `pendencias/`.
