# Regra de pré-registro da rodada de pendências

**Status:** pré-registro. Escrita em 01/12/2026, antes de qualquer código desta rodada (fora `checar_diff.py`) e antes de qualquer execução com modelo de linguagem. A prova da data é o commit deste arquivo junto com os arquivos de mensagens da seção 6.3. O código desta rodada, na pasta `pendencias/`, só mede com esse commit feito e confere o sha256 deste arquivo, com fins de linha LF.

**Relação com as regras anteriores.** Esta regra **não edita** `entrega5/regra_agente.md`, que está travada por sha256, nem `entrega6/regra_memoria.md`. As Entregas 1 a 6 ficam como estão e são importadas. A seção 2 lista o que muda em relação a elas e o motivo; o resto vale como lá. Toda mudança feita depois do commit desta regra é **desvio** e vai declarada em `pendencias/README.md`. As únicas exceções são os ajustes no desenvolvimento previstos na seção 12, cada um declarado.

**Origem.** O diagnóstico de 01/12/2026, com a evidência de cada pendência, está em `PLANO.md`, seção 1. Decisões da aluna em 01/12/2026:

- vários agentes são permitidos;
- o custo de cota do Gemini está aceito;
- usar o Claude no lugar do Gemini, em caráter de teste.

Onde a escolha é de engenharia, vai marcada "não encontrei no material".

## 1. O que o desenvolvimento decide

Três escolhas, cada uma por regra fixada aqui:

1. a variante do roteador v2 (seção 6.2);
2. a configuração de busca de regras: o R4 da Entrega 5 ou uma variante (seção 7);
3. o leitor padrão de imagem: o OCR do Windows ou o leitor do redator (seção 8).

Todo o resto está fixado desde o commit:

- os agentes e as arestas;
- as recusas e a conferência de exigências (tipos e limites);
- os prompts da Entrega 5 e a correção única;
- a infraestrutura;
- as métricas.

## 2. O que muda em relação às Entregas 5 e 6

| # | Mudança | Pendência (PLANO.md) |
|---|---|---|
| 1 | O grafo passa a ser organizado em **agentes especializados** (subgrafos do LangGraph): leitor, triagem, pesquisador, redator, revisor e linguagem. Quem coordena é um **supervisor em código**; nenhum LLM decide o próximo passo. | D12 |
| 2 | O **leitor de entrada** aceita imagem (PNG, JPG) e PDF antes da triagem. | P3 |
| 3 | O **revisor** confere a forma (o validador da Entrega 5) **e** as exigências da mensagem (seção 5). Uma correção só, com recusas e exigências faltantes juntas e o trecho do manual achado com a exigência faltante. Continua valendo `MAX_TENTATIVAS = 2`. | P2, D4, D5 |
| 4 | Exceção do parser da Entrega 1 vira a recusa estruturada `falha_do_parser`, sem editar a Entrega 1. | N11 |
| 5 | **Roteador v2** para a classe "domínio decidido por palavra comum sem contexto" (seção 6), e regras de **continuação** numa conversa com rascunho. | P4, N5, N15 |
| 6 | Infraestrutura: classes de erro, esperas, parada no 429 diário, contador de cota e **checkpoint por chamada** (seção 10). Só erro de API ou de rede é infraestrutura; erro do nosso código interrompe. | N1, N2, N3, N12 |
| 7 | A tentativa já paga entra nas métricas, e G5 e G6 contam todos os turnos, inclusive os com falha (seção 11). | N3, N13 |
| 8 | Uma tentativa sem GOBR (JSON inválido ou truncado) não apaga o último GOBR não vazio do turno. O `finish_reason` é guardado quando o provedor o informa. | N14 |
| 9 | Na avaliação, as **gêmeas de código** da referência (mesmo código sem comentários nem linhas vazias) ficam escondidas junto com ela. | N4 |
| 10 | Memória v2: | N14, N15, N-c3-2 |
| | (a) guarda a mensagem original; | |
| | (b) lista todas as perguntas abertas, sem afirmar qual foi respondida; | |
| | (c) não grava GOBR vazio por cima de um rascunho; | |
| | (d) na correção, o rascunho vem antes do bloco de correção; | |
| | (e) "não crie outra regra" não troca o rascunho. | |
| 11 | A trava do teste confere também o sha256 do código desta rodada, e os resultados registram o commit e o sha256 dos arquivos `.py`. | N16 |
| 12 | Dois **redatores** registrados: Gemini pela API e Claude pela **ponte de arquivos**, em caráter de teste (seção 9). | D15 |

## 3. Constantes

Os testes sem modelo leem este bloco e comparam com `pendencias/comum_v2.py`.

```
K = 3
TETO_BUSCA_S = 20.0
MAX_TENTATIVAS = 2
MAX_BUSCAS_MANUAL_TURNO = 2
RETENTATIVAS_INFRA = 2
ESPERAS_INFRA_S = 60, 180
FRACAO_ALEATORIA_ESPERA = 0.20
ESPERA_MAX_POR_MINUTO_S = 120
TIMEOUT_GEMINI_S = 300
COTA_DIARIA_GEMINI = 20
HORA_ZERA_COTA = 05:00-03:00
DISJUNTOR_ITENS_SEGUIDOS = 3
DIAS_MAX_INFRA = 3
MODELO_GEMINI = gemini-3.8-flash
MODELO_PONTE = claude-sonnet-5-5
PROVEDORES = gemini, ponte
RECUSAS_V2 = saida_invalida, linha_nao_reconhecida, sem_bloco_parametros, bloco_sem_fonte, bloco_sem_acao, nao_agendar_com_frequencia, linha_de_corpo_nao_classificada, cabecalho_parametros_invalido, falha_do_parser, exigencia_faltando
STATUS_V2 = aceita, invalida, resposta_linguagem, fora_do_escopo, erro_infra, erro_entrada
DECISOES_CONVERSA = continuacao, nova_regra, pergunta_linguagem, fora_do_escopo
VARIANTES_ROTEADOR = V1, V2, V3
LEITORES = pdf_texto, ocr_windows, redator
LIMITE_RECUSAS_INDEVIDAS_CORPUS = 12
DETECCAO_MINIMA_MUTANTES = 9/10
N_ROTEAMENTO_NOVAS = 20
N_CONVERSA = 16
```

## 4. Os agentes (grafo v2)

**Estado compartilhado:** os campos da saída da Entrega 5 (`regra_agente.md`, seção 4), mais estes:

- `arquivo` e `leitura` (origem, texto lido, avisos);
- `conversa` (rascunho vigente, perguntas abertas, mensagem original);
- `decisao_conversa`;
- `exigencias` (extraídas, conferidas, faltantes, não conferíveis);
- `chamadas` (cada tentativa à API, com classe de erro e chave do checkpoint).

| Agente | Papel | Usa modelo? |
|---|---|---|
| `leitor` | Se há `arquivo`: PDF com texto → `pdf_texto`; imagem ou PDF sem texto → leitor padrão (seção 8). O texto vira a `mensagem`, e a leitura aparece na resposta ("Li na imagem: ..."). Arquivo ausente ou de tipo não suportado → `erro_entrada`. | Só o leitor `redator` (1 chamada) |
| `triagem` | Roteador v2 (seção 6) e, havendo rascunho, decisão de conversa. | não (V2 usa embeddings locais) |
| `pesquisador` | `buscar_regras` (K = 3; na avaliação esconde a referência e as gêmeas), `buscar_manual` (K = 3; no máximo `MAX_BUSCAS_MANUAL_TURNO` por turno), `montar_contexto` (o da Entrega 4). | embeddings e reranker locais |
| `redator` | O prompt da Entrega 5 (`SISTEMA_GERAR`, `USUARIO_GERAR`, `USUARIO_CORRIGIR`) e o JSON `gobr`, `premissas`, `perguntas`. Na correção recebe as recusas, as exigências faltantes e o trecho do manual. | sim |
| `revisor` | Validador da Entrega 5 (protegido, item 4 da seção 2), depois a conferência de exigências (seção 5). Decide aceitar, pedir uma correção (se `len(tentativas) < MAX_TENTATIVAS`) ou encerrar como `invalida` ("NÃO VALIDADO", com a lista). | não |
| `linguagem` | Rota `manual`: o prompt da Entrega 4 (`responder`). | sim |
| `supervisor` | As arestas condicionais (código). Ordem: leitor → triagem → (pesquisador → redator → revisor → [pesquisador → redator → revisor]) ou (pesquisador → linguagem) ou encerrar. | não |

**Equivalência.** Sem `arquivo`, sem conversa e sem exigência faltante, a sequência de chamadas, os prompts e o status final são os da Entrega 5 com os mesmos falsos. Testes sem modelo conferem isso.

## 5. Conferência de exigências

**O que é extraído da mensagem**, normalizada (minúsculas e sem acento) e só por código:

| Tipo | Na mensagem | Conferido no GOBR (estrutura do `parse_texto`) |
|---|---|---|
| `frequencia` | "a cada N dias / semanas / meses", "de N em N dias", "semanal", "quinzenal", "mensal" | Ação `frequencia` com N (semanal: `semanal()` ou 7; quinzenal: 14 ou 15; mensal: `mensal()`, 28 ou 30) |
| `nao_agendar` | "não agendar / não agende / bloquear / sem agendamento" + grupo | Bloco com ação `nao_agendar` cujo filtro tem o termo GOBR do grupo; "os demais / o resto" = bloco `nao_agendar` sem `quando` |
| `grupo` | inadimplentes, adimplentes, prospects, ativos, inativos, nunca comprou / sem vendas, compra única, bloqueados, baixados na Receita, pessoa física, rota da semana / hoje, ramo N, vendedor N, televendas, campo, dias úteis, sem choque | O termo GOBR do grupo num filtro, numa fonte ou numa ação de algum bloco `parametros` (ou `time`, para times) |
| `numero` | prazos de recência e faixas ("últimos N dias", "mais de N dias", "entre A e B dias", "N dias sem comprar") | O número N em algum filtro do GOBR. O 0 de faixa não conta, nem "bloco N" (metatexto). |
| `nao_conferivel` | capacidade ("N clientes por dia"), "autorizados", nomes de região, critério sem valor ("por faturamento", "não prioritários"), rótulos ("Regra 01") | **Não recusa:** vai para os pontos de atenção como "não conferível pelo GOBR". |

**Decisão.** Uma exigência conferível que não aparece é uma `exigencia_faltando`. Se ainda há tentativa, vem uma correção, com a consulta ao manual montada das exigências faltantes ("Como escrevo em GOBR: {exigência}?"). Se não há mais tentativa, o status é `invalida` e a lista de faltas sai junto com a marca "NÃO VALIDADO".

**Calibração sem modelo**, antes de medir a geração:

- **Recusas indevidas no corpus:** os 249 pares (explicação da Entrega 1, GOBR válido). As explicações vêm de `entrega1/saida/explicacoes.jsonl`; as duplicatas usam a explicação do id que representam. Limite: `LIMITE_RECUSAS_INDEVIDAS_CORPUS` = 12 de 249 (≈ 5 %). Os 3 recusados pelo validador de forma (032, 080, 236) contam à parte.
- **Recusas indevidas nos 14 pares de dev** (mensagem, referência): cada uma explicada por item que a referência não tem (PLANO.md, N8), ou corrigida.
- **Detecção de omissão em mutantes:** para cada par de dev e cada exigência conferível atendida na referência, a referência sem o bloco que a atende tem de ser recusada por essa exigência. Mínimo: `DETECCAO_MINIMA_MUTANTES` = 9 de 10.
- **Caso real:** o GOBR da Maxlub de 16/11 (`entrega5/dev_checkpoints_agente/geracao_img_maxlub.json`) tem de ser recusado por inadimplentes.

Os limites são escolha de engenharia (não encontrei no material). O léxico pode ser ajustado nesses dados de calibração; depois do commit da versão de desenvolvimento, só por "ajuste olhando o dev" declarado (seção 12).

## 6. Roteamento v2 e conversa

### 6.1 A classe do erro

O traço `dominio` da Entrega 5 é verdadeiro se **qualquer** prefixo do léxico aparece, e 23 dos 31 prefixos são palavras comuns do português (cliente, agend, time, rota, mensagem, aviso, ativo, regra, linguagem, ...). Uma mensagem de outro assunto com uma dessas palavras deixa de ser recusada. É o caso de `rdev_06` ("reunião com um cliente no Google Agenda"), **visto antes da medição** (`entrega5/regra_agente.md:133, 145`; `teste_plumbing_agente.py:232`).

O espelho, numa conversa: uma resposta legítima **sem** palavra do léxico ("Sim.", "Pode ser 30 dias.") é recusada.

### 6.2 Variantes e escolha

- **V1, marcadores de outro assunto.** Mensagem que nomeia outro sistema ou atividade e não tem termo específico (gobr, govendas, gorules, parametr, segmentac, prospect, inadimpl, televendas) vai para `nenhum`.
- **V2, similaridade semântica.** Só para mensagens cujo domínio depende apenas de termos comuns. O domínio vale se a maior similaridade do cosseno (bge-m3, o modelo de embedding do índice) entre a mensagem e os textos indexados (199 regras e 94 trechos do manual) for ≥ θ. θ é escolhido no dev assim:
  1. o menor θ que recusa o maior número de negativos da classe sem errar nenhuma das 44 originais nem nenhuma positiva nova;
  2. se não existir, o θ de maior acerto de rota no dev;
  3. empate: o menor θ.
- **V3:** V1 e V2 juntas.

**Escolha.** Fica excluída a variante que erra alguma das 44 mensagens originais que a Entrega 5 acertava. Entre as restantes vence o maior acerto de rota no dev (44 + 20 novas); empate, a mais simples (V1, depois V2, depois V3). Nenhuma variante melhora `rdev_06` sem regressão: fica o roteador da Entrega 5, e isso é relatado.

### 6.3 Mensagens novas

Escritas por **agentes independentes**, que não veem o roteador v2. O escritor do teste não vê as de dev, e as de teste ficam **lacradas**: o sha256 está na seção 15 e o conteúdo não é aberto antes do teste. Formato e rótulos seguem `entrega5/regra_agente.md`, seções 5 e 8 (rota esperada é o que a mensagem pede).

- `roteamento_novas_dev.json` e `roteamento_novas_teste.json`, 20 cada (`N_ROTEAMENTO_NOVAS`):
  - 10 **alheias com termo comum** (rota `nenhum`): ao menos 3 citam outra ferramenta e ao menos 3 trazem número ou "a cada N dias";
  - 10 **legítimas só com termos comuns** (rotas `regras`, `manual` ou `ambos`).
- `conversa_dev.json` e `conversa_teste.json`, 16 cada (`N_CONVERSA`). Cada item tem um rascunho (descrição, GOBR curto e perguntas abertas) e uma mensagem, com `decisao_esperada` em `DECISOES_CONVERSA`. Tipos:
  - resposta curta: 3;
  - resposta numérica: 2;
  - alteração do rascunho: 3;
  - "não crie outra regra...": 2;
  - pergunta sobre o rascunho: 2;
  - nova regra de fato: 2;
  - pergunta de linguagem: 1;
  - fora do escopo ou cumprimento: 1.

**Continuação.** Com rascunho vigente, a decisão é tomada por código. Na continuação, a busca usa a mensagem original mais a nova, e o redator recebe o rascunho (item 10 da seção 2).

## 7. Busca de regras (reranker)

1. **Verificação antes de mudar.** A hipótese dos 512 tokens foi contada em 01/12/2026: o par da V1 Vidros soma 450 tokens e é lido inteiro, então a hipótese está refutada para a V1 Vidros. Antes de tudo, grava-se o top 20, com as notas do R4, da V1 Vidros e da Maxlub, e roda-se o R4 com a consulta truncada e com a consulta dividida em cláusulas (nota máxima), como verificação.
2. **Variantes** sobre o índice `com_pontos`, fase 1 híbrida:
   - R5a, reranquear com o texto sem a linha "Pontos de atenção" (a variante `sem_pontos` da Entrega 2);
   - R5b, consulta dividida em cláusulas, com a nota máxima;
   - R5c, regra longa dividida em janelas de 512 tokens, com a nota máxima.
3. **Escolha.** Uma variante substitui o R4 só com hit@3 no dev **estritamente maior que 12/14**. Desempates: MRR, depois latência. A latência é medida isolada, como em `entrega5/regra_agente.md`, seção 7.4, e precisa caber no teto: busca de regras + manual ≤ 20 s. Se nenhuma supera, fica o R4, e a causa vai registrada (mesmo que continue sem explicação).

## 8. Imagem

- **Leitores.**
  - `pdf_texto`: `pdfplumber`, quando o PDF tem texto.
  - `ocr_windows`: `Windows.Media.Ocr` em pt-BR, por subprocesso do PowerShell, sem instalar nada.
  - `redator`: o provedor do redator lê a imagem, com 1 chamada.
- **Gabarito:** `entrega1/prompts/referencias_imagens.json`, 19 itens nas 3 imagens.
- **Medida:** recall de itens, ou seja, a fração dos itens cujos números (critério e ação) e termo principal aparecem no texto lido; e recall de números. Medida nas 3 imagens como raster:
  - a V1 Vidros, que já é PNG;
  - a Infinitto e a Maxlub, renderizadas a 150 dpi com `pypdfium2`.
- **Escolha do leitor padrão para imagem:** o leitor `redator` só substitui o `ocr_windows` com recall de itens **estritamente maior**; empate, o OCR, que custa 0 chamada. A escolha é medida por redator (Claude agora, Gemini depois).
- **Não há conjunto de teste de imagem:** só existem 3 exemplos, todos no dev. Isso fica declarado.

## 9. Redatores e ponte

- **Gemini:** `MODELO_GEMINI`, com os parâmetros da Entrega 1 (temperatura 0,2, JSON com schema, 32768 tokens) e a chave do ambiente, nunca registrada.
- **Ponte (Claude, em caráter de teste):** `MODELO_PONTE`, configurado como `model: sonnet` nos agentes do Claude Code. O fluxo:
  1. O pipeline grava o pedido em `pendencias/ponte/<execucao>/pedidos/<chave>.json`, com chave, tipo, sistema, usuário, schema e, se houver, o caminho e o sha256 da imagem.
  2. Se a resposta ainda não existe, o item fica **pendente**. Pendente não é desfecho.
  3. Um agente redator lê **só** o pedido (e a imagem indicada), segue `sistema`, responde a `usuario` no schema e grava `respostas/<chave>.json`.
  4. Uma **auditoria** dos registros dos agentes aceita só estas ferramentas: Read no pedido e na imagem, Write na resposta e a saída estruturada. Resposta de agente que usou outra coisa é descartada e o pedido volta para a fila.
  5. O mesmo prompt e o mesmo schema da Entrega 5. O texto que acompanha o pedido do agente ("faça o papel do modelo...") é a única diferença, e vai declarada.
- **Não medido com a ponte:** tokens (G5), latência do redator (G6 do nó) e `finish_reason`. Temperatura e limite de saída não são controláveis.

## 10. Infraestrutura

| Erro | Ação |
|---|---|
| 429 com quotaId `...PerDay...` | Não repete. Grava o estado e para a execução até `HORA_ZERA_COTA`. |
| 429 por minuto | Espera o `retryDelay` (até `ESPERA_MAX_POR_MINUTO_S`) e repete. |
| 503, 504, tempo esgotado, rede | Esperas `ESPERAS_INFRA_S` (+ até 20 % aleatório). Depois, o item fica pendente para a próxima execução. |
| 400, 401, 403, 404 | Não repete. A execução para com a mensagem, sem a chave. |
| Exceção do nosso código | Não é infraestrutura: a execução para com o traceback. |

**Contador.** Toda tentativa ao Gemini, com sucesso ou falha, conta no dia de cota. A tentativa `COTA_DIARIA_GEMINI + 1` é bloqueada antes de sair.

**Checkpoint por chamada.** A chave é o sha256 de provedor, modelo, parâmetros, sistema, usuário, schema e imagem. A resposta é guardada com tokens, classe de erro e hora. Uma chamada idêntica não é repetida.

**Item concluído** só com status final:

- `aceita`, `invalida`, `resposta_linguagem`, `fora_do_escopo` ou `erro_entrada`;
- `erro_infra` só depois de `DIAS_MAX_INFRA` dias de cota com falha.

**Disjuntor:** `DISJUNTOR_ITENS_SEGUIDOS` itens seguidos com falha de infraestrutura param a execução.

## 11. Medição e relato

**Conjuntos e n.**

| Medida | Dev | Teste |
|---|---|---|
| Geração | `entrega2/consultas_avaliacao.json` (14) | `entrega2/consultas_teste.json` (20) |
| Roteamento | 44 da Entrega 5 + 20 novas | 55 da Entrega 5 + 20 novas |
| Conversa | 16 | 16 |
| Busca | 14 regras + 15 manual | 20 + 20 |
| Imagem | 3 | — |

**Geração** (k de n; denominador = itens com status final, fora `erro_infra`):

- **G1:** a 1ª tentativa passa no validador de forma. É o critério da Entrega 5 e dá o "antes".
- **E1:** a 1ª tentativa passa na forma **e** não tem exigência faltando.
- **G2\*:** aceita ao fim (forma e exigências).
- **Esquecidas:** G1 e não E1, ou seja, o que a Entrega 5 teria deixado passar.
- **NÃO VALIDADO:** os itens nessa situação, com a lista do que faltou.
- **G3 a G9:** como na Entrega 5, com quatro diferenças:
  - G5 e G6 contam todos os turnos, inclusive os de falha de infraestrutura;
  - G5 só para o Gemini (com a ponte: "não medido");
  - a tentativa paga entra em G1 e E1 mesmo que a correção falhe;
  - as tentativas à API são contadas por turno.

**Roteamento:** rota e desfecho, por origem e por classe nova (alheias e legítimas), mais a matriz de confusão. No teste, os roteadores da Entrega 5 e da v2 rodam nas mesmas mensagens (0 chamada), o que dá "antes" e "agora".

**Conversa:** decisão igual à esperada (k de 16), por tipo.

**Busca:** hit@1, hit@3, hit@5, hit@10, MRR e latência da configuração escolhida; no teste, só relato. **Imagem:** seção 8. **Exigências:** seção 5.

**Demonstrações** (não são medidas): imagem → GOBR nos 3 exemplos e duas conversas de 2 turnos com memória, só no dev.

**"Antes"** da tabela final: o valor da Entrega 5 quando existe (rota 40/44, desfecho 42/44, hit@3 12/14, manual 14/15, geração 1/1). Para a geração, o G1 da v2 vale como "antes" pelo critério de forma, aplicado à mesma 1ª tentativa. O que não tem "antes" sai como "—".

## 12. Ordem

1. **D0, sem modelo:** calibrações (seção 5), roteamento no dev e escolha da variante (6.2), verificação e escolha da busca (7), OCR nas 3 imagens (8) e testes sem modelo.
2. **D1, por redator:**
   1. leitura das 3 imagens pelo leitor `redator` e escolha do leitor (8);
   2. geração nas 14 de dev;
   3. demonstrações.
3. **Ajustes olhando o dev:** só no dev, antes do congelamento, cada um declarado no README com o erro que o motivou. Os itens afetados rodam de novo, e o relato mostra o antes e o depois do ajuste.
4. **Congelamento:**
   - commit da versão, de `resultados_dev_<redator>.json` e da configuração;
   - a regra commitada antes;
   - o sha256 do código registrado.
5. **T, por redator, uma vez:** roteamento (75 + 16 de conversa), relato da busca e geração nas 20.

Ordem dos redatores: primeiro a ponte (Claude), depois o Gemini, quando houver cota, com o **mesmo código congelado**.

## 13. Uso do teste

O código recusa rodar o teste de um redator se não valer **tudo**:

- (a) esta regra está commitada, sem mudanças, com o sha256 do código;
- (b) os `.py` da rodada estão commitados e sem mudanças;
- (c) `resultados_dev_<redator>.json` está commitado depois de (a);
- (d) `resultados_teste_<redator>.*` não existe.

Durante o teste o código não imprime rota, aceitação, tentativas nem GOBR de nenhum item, só o progresso. Retomar é continuar a mesma execução. **Depois de qualquer execução de teste, nada se ajusta.**

## 14. Limites declarados

- **n pequeno:** 14 e 20 na geração, 20 e 16 nas mensagens novas, 3 imagens. Sem teste de significância (não encontrei critério no material).
- **Autoria:** as mensagens novas foram escritas por agentes do mesmo modelo de base que implementa o roteador, mas independentes dele, e as de teste estão lacradas. O limite "mesma autoria" diminui, mas não some.
- **Redator Claude ≠ Gemini:** os resultados da ponte não medem o agente com Gemini. Tokens e latência do redator não são medidos com a ponte.
- **Gabarito:** não é tradução exata da mensagem (N8). G8 é descritivo.
- **Forma, não Govendas:** não há validador oficial do GOBR. "Aceita" quer dizer forma e exigências conferíveis, não que o Govendas aceita a regra.
- **Famílias de bloco:** só `parametros` é aceita (N18).

## 15. Insumos (sha256 com fins de linha LF, calculado em 01/12/2026)

| Arquivo | sha256 |
|---|---|
| `pendencias/roteamento_novas_dev.json` | `7aff29b0d03a15ea1e7c072580e338ac07c70fdb77bf431b89e40d769f140301` |
| `pendencias/roteamento_novas_teste.json` (lacrado) | `c7b2684d995390caa5f6871ce279f98a68cf06c09d1a2c7b75fbae535e695440` |
| `pendencias/conversa_dev.json` | `2747f595170ff20b8c831e566a5d81ba84dfcce340636fa1dee7fabbecb50bf8` |
| `pendencias/conversa_teste.json` (lacrado) | `85a47eaa0ef80ab454fb85eee8bbbbd46e4cf6c7e5d0363892633d960baeee32` |
| `entrega5/regra_agente.md` | `77c0529959f7a09bf707aa14ba063dde0a979d136b5e42e9570b1f828868a203` |
| `entrega5/comum_agente.py` | `6eb7debffd170125ecaa41e85b98bec4d4e5e60cc782a62afd95a6b2f876b00d` |
| `entrega5/agente.py` | `2580c5d0807a1fea84fc39de14fc5696827af9ebab39c8e6e1889cffbcb4c286` |
| `entrega6/memoria.py` | `e0233003b4f8367e8a0d67f7f02b2ce2c2b1c55a434bfb19674659963541ad29` |
| `entrega1/prompts/referencias_imagens.json` | `b67c15720cbec8a994846870932e1169a9cf6183a599d3aa319143526f76735c` |
| `entrega1/saida/explicacoes.jsonl` | `88f203bf1bb4779161043d21b23a186b2dc3c3ed2f81bb10d48d8d27056d18a8` |

Os arquivos de teste foram escritos por agentes que rodam em outro modelo (Sonnet) e só devolveram contagens e sha256. A estrutura foi conferida só por contagem, sem ler o texto.

## 16. Arquivos desta rodada

| Arquivo | Papel |
|---|---|
| `regra_pendencias.md` | esta regra |
| `roteamento_novas_{dev,teste}.json`, `conversa_{dev,teste}.json` | mensagens novas (6.3) |
| `comum_v2.py` | constantes, caminhos, sha256 e trava |
| `llm.py` | provedores (Gemini e ponte), classes de erro, esperas, contador e checkpoint por chamada |
| `exigencias.py` | extração e conferência de exigências, calibração |
| `roteador_v2.py`, `memoria_v2.py` | roteador v2, decisão de conversa e memória v2 |
| `reranker_diag.py` | verificação e variantes da busca |
| `imagem.py` | leitores de entrada |
| `agente_v2.py` | grafo de agentes |
| `avaliar_v2.py` | desenvolvimento, teste, checkpoints, métricas e relatório |
| `teste_*.py`, `rodar_testes.py` | testes sem modelo e sem internet |
| `checar_diff.py` | conferência do diff antes de cada commit |
| `README.md` | desvios, ajustes e resultados |
