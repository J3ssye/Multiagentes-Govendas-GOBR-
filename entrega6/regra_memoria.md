# Regra da memória — Entrega 6

A Entrega 6 fixa a memória de um rascunho entre turnos. A sessão morre com o processo.

Um registro por conversa, na memória do processo, fora do `Estado` do LangGraph. Não há arquivo de sessão.

Campos: `conversa_id` (string), `turno` (inteiro), `gobr` (string, só `tentativas[-1]`), `perguntas_abertas` (lista de strings, só as perguntas da última tentativa), `premissas` (lista de `{texto, julgamento}`), `status` (`aceita` ou `invalida`).

Julgamento começa em `aberta`. Nada nesta entrega muda um julgamento: o roteador não liga uma frase a uma premissa. O campo existe para o sufixo.

Quem lê e quem grava:

- Antes de `executar`: se não há registro do id, ou se a mensagem normalizada casa `PEDIDO_1`, o turno segue sem sufixo. Caso contrário há rascunho `aceita` ou `invalida` e o sufixo entra.
- `PEDIDO_1` e `normalizar` são os de `entrega5/comum_agente.py`.
- Depois de `executar`: status `aceita` ou `invalida` grava o registro (turno incrementado, GOBR e listas vindos da última tentativa, premissas novas todas `aberta`). Status `erro_infra`, `resposta_linguagem`, `fora_do_escopo`, `None` ou exceção deixa o registro como estava.
- Outro `conversa_id` não lê este registro.

O sufixo entra na mesma chamada de `gerar`, depois do texto que `USUARIO_GERAR` já produz. `{mensagem}` continua sendo só a frase nova. `{contexto}` continua sendo a busca deste turno. A mensagem nova não é prefixada ao GOBR antes de `rotear`.

Forma do sufixo, com o GOBR byte a byte como está no registro:

```
Rascunho vigente:
---------------------
{gobr}
---------------------
Pergunta respondida: {perguntas_abertas[0]}
```

Sem perguntas abertas, a linha `Pergunta respondida:` não entra. Com `status` `invalida`, a linha `NÃO VALIDADO` (`MARCA_NAO_VALIDADO`) fica imediatamente acima de `Rascunho vigente:`. Premissa `aberta` não gera linha. `confirmada` e `derrubada` geram uma linha cada, depois da pergunta:

```
Premissa confirmada: {texto}
Premissa derrubada: {texto}
```

Prova numérica, com `entrega5/dev_checkpoints_agente/geracao_img_maxlub.json`: o `gobr` tem 1.066 caracteres, a primeira pergunta tem 114, os rótulos do sufixo (sem a marca e sem premissa, status `aceita`) têm 84. O sufixo soma 1.264. A mensagem "Não agende inadimplentes." não entra nessa conta e não casa `PEDIDO_1`.

Descartado:

- reenviar o `Estado` do turno anterior;
- resumir a conversa com outra chamada ao Gemini.

Fora do código: índice vetorial da conversa; gravar a sessão em disco; entrada por imagem; editar `entrega1/` a `entrega4/`; alterar nó, aresta ou o `Estado` da Entrega 5.
