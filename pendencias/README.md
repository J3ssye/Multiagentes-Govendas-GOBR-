# Rodada de pendências — agente GOBR v2

Esta rodada resolve as pendências diagnosticadas em 01/12/2026 (`../PLANO.md`) sem editar as Entregas 1 a 6, que são importadas. O pré-registro é `regra_pendencias.md`, commitado em `8cfe327` antes de qualquer medição. Ele é conferido por sha256 em `comum_v2.py`.

## Como usar (PowerShell, na pasta `trabalho`)

```powershell
$env:PYTHONDONTWRITEBYTECODE = "1"
python pendencias/rodar_testes.py --todas                  # testes sem modelo: rodada, Entrega 5 e Entrega 6
python pendencias/agente_v2.py --modelo-entrada             # mostra o padrão de entrada (a ficha)
python pendencias/agente_v2.py --ficha minha_regra.txt      # gera o GOBR a partir de uma ficha
python pendencias/agente_v2.py --arquivo exemplos/RegraMaxlub.pdf     # entrada por PDF ou imagem
python pendencias/agente_v2.py "Ativos a cada 14 dias. Não agendar inadimplentes."   # texto livre
python pendencias/avaliar_v2.py dev --redator claude --imagens        # desenvolvimento
python pendencias/avaliar_v2.py teste --redator claude                # teste, uma vez, com trava
```

**Chave da Anthropic.** Há duas formas:

- preencher o campo `CHAVE_ANTHROPIC` no início da seção "Claude pela API da Anthropic" de `pendencias/llm.py`;
- ou definir `$env:ANTHROPIC_API_KEY`.

Não commite a chave: `python pendencias/checar_diff.py` (rodado antes de cada commit) barra o diff que a tiver.

## Interface local (Streamlit)

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install torch --index-url https://download.pytorch.org/whl/cpu    # opcional: torch só de CPU, bem menor
pip install -r pendencias/requirements-app.txt
streamlit run pendencias/app.py                                       # abre em http://localhost:8501
```

- **Aba Agente:** texto livre, ficha ou PDF/imagem, com exemplos da demonstração prontos. Mostra os agentes percorridos, a rota, o GOBR (com download), o status e os pontos de atenção (premissas, perguntas, não conferíveis).
- **Observabilidade por turno:** tempo total e tempo no modelo, chamadas novas e do cache, tokens de entrada e saída, retentativas e **custo estimado** (tokens × preço oficial por milhão: Claude Sonnet 5.5 US$ 2 / US$ 10; Gemini no plano gratuito, US$ 0). A tabela mostra cada chamada ao modelo.
- **Aba Observabilidade:** custo total, custo médio por GOBR, taxa de aceite e tempo mediano, da sessão ou de todas as sessões (`execucoes/interativo/observabilidade.jsonl`, fora do git), com gráficos e exportação CSV.
- **Chave:** não é digitada na tela. Ponha `ANTHROPIC_API_KEY = "..."` (ou `GOOGLE_API_KEY`) em `.streamlit/secrets.toml`, na pasta `trabalho`, que está no `.gitignore`; ou defina a variável de ambiente antes de rodar.
- **Cache:** ligado, um pedido idêntico volta do disco sem custo; desligue na barra lateral para medir de novo.
- A interface não altera o agente: usa `agente_v2.montar` e `agente_v2.executar` e só registra as chamadas do redator.

## Padrão de entrada (a ficha)

A pessoa preenche uma linha por item, na ordem de prioridade. É o formato das imagens de exemplo do enunciado:

```
TIME: televendas
GRUPO: Ativos | CRITÉRIO: pedido nos últimos 60 dias | AÇÃO: a cada 14 dias
GRUPO: Inativos | CRITÉRIO: sem pedido há mais de 90 dias | AÇÃO: a cada 28 dias
NÃO AGENDAR: inadimplentes
DIAS: dias úteis
OBSERVAÇÃO: capacidade de 35 clientes por dia
```

O que o código faz com ela (`entrada_padrao.py`), sem modelo:

- **Lê a ficha.** Linha fora do padrão, grupo sem ação ou ação não reconhecida voltam como problema **antes** de qualquer chamada ao modelo, junto com o modelo da ficha.
- **Monta uma descrição canônica.** É ela que vai para a busca, para o redator e para a conferência de exigências.
- **Pede a imagem no mesmo formato.** O leitor de imagem pede a transcrição já como ficha.
- **Mostra o padrão.** A resposta "fora do escopo" traz o modelo da ficha.

Texto livre continua aceito, e é o que os conjuntos de dev e de teste usam.

## Agentes (D12)

São seis agentes: leitor, triagem, pesquisador, redator, revisor e linguagem. Eles são nós do LangGraph, coordenados por um supervisor feito só de arestas condicionais em código; nenhum LLM decide o próximo passo. Só o redator e o agente de linguagem chamam modelo. O revisor faz duas conferências:

- **forma**, com o validador da Entrega 5 protegido: exceção do parser vira `falha_do_parser`;
- **exigências da mensagem**, com `exigencias.py`.

Se algo falta, há uma correção, com o trecho do manual achado com a exigência faltante. Se ainda falta, o GOBR sai marcado "NÃO VALIDADO", com a lista do que faltou.

## Resultados sem modelo (desenvolvimento)

| Medida | Agora | Antes | n | Fonte |
|---|---|---|---|---|
| Recusas indevidas da conferência de exigências (pares explicação × GOBR válido) | 11 | — | 249 | `calibracao_exigencias.json` |
| Referências de dev recusadas pela conferência | 0 | — | 14 | idem |
| Omissões detectadas (mutantes) | 58 | — | 58 | idem |
| GOBR da Maxlub de 16/11 recusado por "não agendar inadimplentes" | sim | aceito | 1 | idem |
| Rota certa, 44 mensagens da Entrega 5 (roteador V1) | 41 | 40 | 44 | `escolha_roteador.json` |
| Rota certa, 20 mensagens novas (10 alheias com palavra comum) | 20 | 10 | 20 | idem |

**Ajustes de calibração**, permitidos pela seção 5 da regra. A conferência começou com 80 recusas indevidas em 249. Os ajustes que a trouxeram para 11 foram:

- "de N dias" deixou de contar como frequência;
- a negação ganhou alcance curto;
- `semanal()` passou a valer 7;
- "prospecção" deixou de contar como prospects;
- zeros à esquerda e metatexto ("17 vendedores", "regra padrão 053") passaram a ser ignorados.

## Desvios declarados (em relação a `regra_pendencias.md`)

Por decisão da aluna em 01/12/2026 ("pular o que não for de extrema importância"; cota do Claude limitada):

1. **Redator Claude pela API, não pela ponte.** O modelo é o mesmo registrado (`claude-sonnet-5-5`). A ponte (`auditar_ponte.py`, `llm.RedatorPonte`) continua implementada, mas não foi usada. Tokens são medidos pela API. O modelo recusou (erro 400) duas coisas, que viram desvio:
   - **`temperature`**: a temperatura 0,2 da Entrega 1 não foi aplicada;
   - **uso forçado de ferramenta**: a ferramenta `responder_gobr` fica disponível com `tool_choice: auto` e uma linha a mais no prompt de sistema; se a resposta vier em texto, o JSON é extraído.
2. **Roteador.** Só a variante V1 (marcadores de outro assunto) foi implementada. V2 e V3 (similaridade semântica) não foram. A escolha pela regra 6.2 ficou entre a Entrega 5 e V1.
3. **Conversa.** A memória v2 (`memoria_v2.py`) foi implementada em 08/12/2026, **depois do teste**, e fica fora dos números de teste abaixo. Ela trata N5, N14 e N15: com rascunho vigente, "Sim.", "Pode ser 30 dias." ou "Não crie outra regra, só..." continuam a mesma regra; a busca usa o pedido original mais a frase nova; o sufixo lista todas as perguntas abertas sem afirmar qual foi respondida; um GOBR vazio não apaga o rascunho. A decisão acerta as 16 mensagens de conversa do dev (`teste_v2.py`). Um ajuste foi feito olhando o dev: `conv_dev_11` ("Põe o ramo 21... junto com o hospitalar") caía em fora do escopo pelo marcador "hospital"; um verbo de edição do rascunho agora impede isso. As 16 de teste seguem lacradas e não foram medidas. Ligada em `agente_v2.py --sessao` e na tela Streamlit; `entrega6/sessao.py` não muda.
4. **Reranker.** As variantes R5a a R5c não foram medidas e fica o R4. A hipótese dos 512 tokens foi refutada por contagem (o par da V1 Vidros tem 450 tokens e é lido inteiro); a causa da queda segue sem explicação.
5. **Imagem.** A comparação com o OCR do Windows não foi feita. O leitor de imagem é o redator; PDF com texto usa `pdfplumber`, sem modelo. Na execução de dev, a V1 Vidros (o único exemplo só imagem) parou em `erro_entrada`: o redator transcreveu um grupo com "AÇÃO: [não informado]", e a ficha recusou a imagem inteira (`execucoes/dev_claude/imagens/itens/img_v1vidros.json`). Desde 08/12/2026, quando a ficha vem de uma imagem, o grupo sem ação utilizável vira um ponto para o usuário confirmar e o resto segue para a geração (`entrada_padrao.aproveitar`). Ficha digitada pela pessoa continua sendo recusada se tiver problema.
6. **Agentes.** São nós de um só grafo com supervisor em código, não subgrafos separados.
7. **A ficha de entrada é um acréscimo posterior ao pré-registro**, pedido pela aluna. Ela não muda a medição: os conjuntos são de texto livre.
8. **O teste da Entrega 5 não será rodado.** A trava dele está aberta desde `fa2d6b1`; o teste que vale é o desta pasta.

## Resultados com modelo (redator Claude, `claude-sonnet-5-5`)

| Medida | Dev (n = 14) | Teste (n = 20, rodado uma vez) |
|---|---|---|
| GOBR na forma na 1ª tentativa (critério da Entrega 5) | 14 | 20 |
| Forma e exigências na 1ª tentativa | 10 | 15 |
| Exigências esquecidas que a Entrega 5 aceitaria | 4 | 5 |
| Aceito ao fim (forma e exigências, até 1 correção) | 14 | 19 (1 "NÃO VALIDADO") |
| Rota certa, mensagens da Entrega 5 (V1; antes E5) | 41/44 (40) | 48/55 (48) |
| Rota certa, mensagens novas (V1; antes E5) | 20/20 (10) | 18/20 (10) |

Fontes: `resultados_dev_claude.json` e `resultados_teste_claude.json`, com os itens e as chamadas em `execucoes/`. Depois do teste, só entraram a memória v2 e o aproveitamento da imagem (desvios 3 e 5). Nenhum dos dois muda o caminho de uma mensagem de texto avulsa, que é o que o teste mede, e o teste **não foi rodado de novo**: a trava não deixa, e não deve.

## Conversa com memória (08/12/2026)

```powershell
python pendencias/agente_v2.py --sessao
```

Com um rascunho aceito, a próxima mensagem é decidida por código (`memoria_v2.decidir`):

| Mensagem | Decisão |
|---|---|
| "Sim.", "Fechado.", "Pode ser 45 dias para os inativos." | continuação: o redator recebe o rascunho e a resposta |
| "Não crie outra regra, só acrescenta os inadimplentes." | continuação |
| "Agora preciso de outra regra para o campo..." | nova regra |
| "Como escrevo um alerta em GOBR?" | pergunta sobre a linguagem |
| "Me ajuda a calcular a carne do churrasco?" | fora do escopo |

`nova` descarta o rascunho. Demonstração gravada com o redator Claude: `logs/demo_2026-12-08.txt` (entradas em `logs/demo_entrada_2026-12-08.txt`).
