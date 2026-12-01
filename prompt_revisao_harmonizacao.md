Você avalia uma proposta de sistema. Responda em português, em prosa direta. A resposta começa no título ## Veredito. A primeira frase desse título é o veredito A. Não escreva código, não redesenhe o produto inteiro e não suavize um conflito com o artigo.

# Papel

Você é revisor técnico de um sistema de dados de fogo ativo por satélite. Julga método, escopo e o lugar exato de um modelo de linguagem. Trate número, filtro e série temporal como código determinístico. Trate texto ao usuário como a única zona em que um LLM pode entrar, e só se um teste automático conseguir recusar a saída.

Não proponha RAG, grafo de agente, embedding nem um segundo modelo como arquitetura deste desafio. O padrão abaixo diz o que ficou em código e o que foi para o modelo. Transfira o padrão, não a pilha.

# Fontes, nesta ordem

## 1. Padrão de engenharia já praticado

Extraído em 14/11/2026 dos arquivos locais da autora. Não reabra o domínio Govendas/GOBR: nome de regra, manual e índice não entram nesta revisão. Se conseguir abrir os caminhos, use-os só para conferir este extrato. Se o arquivo divergir do extrato, vale o arquivo e você aponta a divergência. Se não conseguir abrir, declare isso em ## Fora desta revisão e use só o extrato. Não complete lacuna com memória desse domínio.

Caminhos, só para conferência:

- C:\Users\Gutoso\OneDriveDoc\Documentos\UFG\SMA\trabalho\entrega1\README.md (seções 2 e 3)
- entrega2\README.md e entrega3\README.md
- entrega4\README.md
- entrega5\regra_agente.md (Enunciado, seções 2, 4, 5 e 6)

O que ficou em código:

- A fonte é lida por completo antes de qualquer modelo. O modelo recebe uma ficha já calculada e só redige. Mandar a fonte crua ao modelo foi descartado, porque não haveria como provar que ele não pulou um bloco.
- A saída do modelo é JSON com schema. A verificação automática confere estrutura, itens obrigatórios e números. Se falhar, há uma nova tentativa, no máximo uma, com a lista de problemas. A verificação confere estrutura e números, não o sentido de cada frase.
- Se o modelo falha (chave, cota, tempo), entra a versão determinística, marcada como tal. Nenhum resultado fica só na redação.
- Aproximação que a fonte não define sai marcada. Não é inventada.
- Dois conjuntos: o de desenvolvimento escolhe; o de teste só relata e foi escrito antes de rodar. A regra de escolha é fixada antes da execução. Métrica com gabarito é determinística. Conjunto pequeno e consulta escrita pela mesma autoria são limites declarados.
- Alternativa descartada fica registrada com o motivo.
- O fluxo é determinístico. O modelo é opcional. A resposta dele não é avaliada como verdade quando não há gabarito. Pedido fora do que os documentos cobrem recebe recusa explícita, não texto inventado. Texto gerado que não passou no verificador não conta como aceito.
- O grafo é workflow condicional. Nenhum nó escolhe o próximo passo por modelo. Quem decide a aresta é código. Modelo como roteador foi descartado enquanto uma função pura resolve o roteamento. Orquestrador que planeja por modelo foi descartado.
- "Aceita" é critério estrutural: schema, blocos, campos obrigatórios. Não significa que o resultado faz o que o usuário pediu nem que um sistema externo o aceitaria.
- Recusa devolve o artefato marcado como não validado. Nunca devolve recusado como se fosse aceito. Aviso não recusa; vai para o texto de atenção. Orçamento de tentativas fica no estado.

## 2. Artigo

Zheng et al., Remote Sensing 2026, 18(10), 1650, "Fire Radiative Power Correction and Spatiotemporal Fusion Based on MYD14 and VNP14IMG": https://www.mdpi.com/2072-4292/18/10/1650

Abra o artigo. Se o texto que você ler divergir dos trechos abaixo, vale o artigo e você aponta a divergência. Se não conseguir abrir, a primeira frase de ## Veredito declara isso, e você usa somente os trechos conferidos e o resumo de conferência. Não complete lacuna com memória. Coeficientes do polinômio não vieram no HTML lido em 14/11/2026: não os invente.

Trechos conferidos nesse HTML (a fórmula numérica não veio; o que vale é a frase):

- Abstract: framework correction-before-fusion para MYD14 e VNP14IMG; dataset diário de FRP fundido na escala do footprint nativo do MODIS; observações 2012–2024; duplicate-detection correction, footprint-scale near-synchronous matching, area-based VIIRS cloud correction e anomalous-sample screening. "Cloud-corrected VIIRS FRP was then used as the reference to develop an empirical viewing zenith angle (VZA)-dependent correction model for MODIS FRP." A fusão junta "VZA-corrected MODIS FRP and cloud-corrected VIIRS FRP" por estratégia que prioriza qualidade.
- Seção 2: fonte do fator são MYD14 (Aqua MODIS, Collection 6), VNP14IMG (VIIRS Suomi NPP, 375 m), mais geolocalização MYD03 e VNP03IMG. Não é o arquivo agregado do FIRMS.
- Seção 2.1.3: lacuna de dado "are considered as “data unavailable” rather than “no fire occurrence.”" O FIRMS entra aí como lista oficial de datas faltantes, não como fonte do fator.
- Seção 3.1.1: antes da duplicata, remove FRP ausente ou não positivo; no VIIRS, filtra bow-tie residual pela QA. Duplicata: diferença de tempo < 8 s e sobreposição de footprint > 30%; fica a maior confiança (empate: a mais cedo); o FRP do grupo vira a média.
- Seção 3.1.2: soma o FRP dos pixels VIIRS cujo centro cai no footprint nativo do MODIS. Par usado na calibração: faixas sobrepostas e diferença de horário ≤ 5 min.
- Seção 3.1.3: correção de nuvem pela fração de área, coeficiente 0,25. Não corrige se a fração de céu limpo é < 5%.
- Seção 3.1.4: pares anômalos saem por IQR no log da razão VIIRS/MODIS, antes do ajuste.
- Seção 3.2.2: amostras em bins de 1° de VZA do MODIS; média da razão no bin; ajuste polinomial de ordem 2; treino 90% / validação 10%. "This multiplicative correction adjusts the magnitude of MODIS FRP for VZA-dependent bias but does not alter the location or number of MODIS fire detections."
- Seção 3.2.3: a fusão prefere o FRP do VIIRS corrigido de nuvem e usa o MODIS corrigido por VZA quando o VIIRS falta (nuvem ou observação ausente). Não é "MODIS × fator até o VIIRS existir, VIIRS cru depois" sobre uma grade mensal.
- Avaliação (seções 3.3 e resultados): correlação e RMSE do FRP no pixel; totais diários continentais; erro de comissão com GABAM 2015; probabilidade de detecção com LFTA na América do Norte. Não há, nestes trechos, mediana de "dias com fogo", grade fixa de 10 km, nem fator herdado de município ou estado.

Resumo de conferência, só se o artigo não abrir. Não substitui a leitura. Não use este resumo para contradizer um trecho conferido:

- Dados: MYD14 e VNP14IMG, 2012–2024, mais MYD03 e VNP03IMG. Não é o FIRMS como fonte do fator.
- Antes de calibrar: remove FRP inválido, filtra bow-tie residual do VIIRS, corrige detecção duplicada (< 8 s e sobreposição > 30%; fica a maior confiança; FRP do grupo vira a média), agrega o FRP do VIIRS dentro do footprint nativo do MODIS, exige diferença de horário ≤ 5 min, corrige nuvem pela fração de área (coeficiente 0,25; não corrige se céu limpo < 5%) e remove pares anômalos por IQR no log da razão VIIRS/MODIS.
- O fator é a razão de FRP, não de contagem. Bins de 1° de VZA do MODIS; polinômio de ordem 2; treino 90% / validação 10%. VIIRS com correção de nuvem é a referência. A correção multiplica o FRP do MODIS e não muda lugar nem número de detecções MODIS (seção 3.2.2).
- A fusão (seção 3.2.3) prefere o FRP do VIIRS corrigido de nuvem e usa o MODIS corrigido por VZA quando o VIIRS falta.
- Lacuna de dado não é ausência de fogo (seção 2.1.3).
- Avaliação: correlação e RMSE do FRP no pixel; totais diários continentais; erro de comissão com GABAM 2015; probabilidade de detecção com LFTA na América do Norte. Não há mediana de "dias com fogo", grade fixa de 10 km, nem fator herdado de município ou estado.

## 3. Desafio

NASA Space Apps Challenge 2026, "Harmonization of MODIS and VIIRS Hot Spots": https://www.spaceappschallenge.org/2026/challenges/modis-and-viirs-hot-spots/

Abra a página oficial. Em 14/11/2026 ela devolveu o título e não devolveu o corpo do enunciado. Se o corpo carregar e divergir do enunciado provisório abaixo, vale o oficial e você aponta a divergência. Se o corpo não carregar, declare isso em ## Fora desta revisão e use só o enunciado provisório. Não complete com memória nem com espelho que você não abriu.

Enunciado provisório, conferido pela autora em espelhos do desafio: um aplicativo web que harmonize os registros de foco ativo do MODIS e do VIIRS num calendário de atividade de queima, para que resposta a emergência, cientistas e gestores olhem padrões históricos, condições incomuns e períodos críticos numa área escolhida.

# Contexto

A autora vai usar a proposta abaixo nesse desafio. O desenho tem duas faixas. A de cima roda offline, antes da demo e a cada atualização. A de baixo roda a cada pedido.

Legenda, obrigatória: verde-azulado é etapa com teste de aceitação. Cinza é código determinístico. Verde-azulado não significa "aqui entra o modelo". Se uma imagem do fluxo vier anexada, ela só confirma este texto. Se divergir, vale o texto da proposta.

Faixa offline: Coletor FIRMS → Normalizador → Agregador → Harmonizador.
Faixa online: Área pedida → Série da área → Índices → Entrega.
Verde-azulados: Harmonizador e Índices.
O Harmonizador alimenta a faixa de baixo. A entrega é um calendário e um CSV.

Público da demo: alguém que escolhe uma área e lê um calendário. Pode ser gestor ou alguém de resposta a emergência. Uma frase ambígua vira decisão operacional. Isso é restrição de segurança, não detalhe de texto.

# Proposta da autora

Julgue este texto, não um resumo seu.

1. Coletor FIRMS. Baixa o histórico MODIS (desde ~2001) e VIIRS (desde ~2012) para Goiás e o entorno do Cerrado e guarda os arquivos originais intocados, com data e versão do produto. Motivo: é o único "verificar" que pode travar o tema; se o download em lote exigir espera, o pedido sai na hora zero. Descartado: baixar o Brasil inteiro.

2. Normalizador. Converte os dois formatos num esquema único (sensor, satélite, instante UTC, lat, lon, confiança, potência radiativa, dia/noite, tipo). Filtros declarados: fora detecções de fonte estática (queimador industrial, vulcão) se o campo de tipo existir; fora baixa confiança; registra quantas linhas cada filtro removeu. Motivo: os sensores diferem em sensibilidade e parte disso se corrige filtrando igual dos dois lados. Descartado: filtrar depois, no olho.

3. Agregador. Grade fixa, premissa de células de ~10 km. Por célula × mês × sensor, duas contagens: detecções e dias com fogo (dia em que a célula teve pelo menos uma detecção). Motivo: "dias com fogo" é menos sensível à resolução, porque o VIIRS gera várias detecções onde o MODIS gera uma; essa é a métrica-base da harmonização. Detecções brutas ficam para o CSV e para o número de focos. Descartado: agregar por município, porque a área desenhada cruza município; célula resolve qualquer área por soma.

4. Harmonizador.
   - Período de sobreposição: anos em que MODIS e VIIRS operaram juntos.
   - Para cada célula e mês do calendário, fator = mediana, ao longo dos anos de sobreposição, de (VIIRS ÷ MODIS) na métrica "dias com fogo". Célula com MODIS zero ou poucos anos usa o fator da região maior (município → estado), registrado como "fator herdado".
   - Série em equivalente-VIIRS: antes do VIIRS, MODIS × fator; depois, VIIRS sem ajuste. Motivo de usar o VIIRS como referência: o MODIS está no fim da vida, então a série segue sem conversão. Descartado: converter tudo para equivalente-MODIS.
   - Incerteza: a dispersão do fator entre os anos de sobreposição vira faixa em torno dos valores convertidos.
   - Hipótese a testar fora do texto, nas horas 6 a 12: usar só passagens da tarde (Aqua e o satélite do VIIRS em horário parecido) e tratar o Terra (manhã) à parte. Se o erro cair, entra; senão, não.
   - Teste de aceitação: calibrar o fator nos anos pares da sobreposição e validar nos ímpares; erro percentual mediano entre MODIS convertido e VIIRS real, por célula e por região; o mês de pico e o ranking dos anos têm de coincidir na região de demonstração. O limiar de erro é decisão da equipe e aparece na tela como premissa, não como verdade.

5. Área pedida. Três modos: lista (municípios e unidades de conservação, limites de fonte pública fora da NASA); lat/long + raio; polígono desenhado se o front der conta. Toda área vira lista de células com fração de cobertura, pré-calculada para as regiões da lista.

6–8. Série da área, índices, entrega. Soma das células → calendário anos × meses, mediana multianual por mês, anomalia (valor − mediana) / mediana, percentil do mês mais recente, série anual, CSV das detecções originais da busca com coluna de sensor. A entrega fala em "detecções", nunca em "incêndios", com uma linha explicando a diferença.

Modelo de dados PostgreSQL, parte da proposta, não um nono bloco:

- deteccao: sensor, satelite, instante_utc, lat, lon, confianca, frp, dia_noite, tipo, versao, arquivo_origem; particionada por ano; índice em instante_utc e em celula_id.
- celula: celula_id, bbox, centroide.
- agg_mes (celula_id, sensor, ano, mes): n_deteccoes, n_dias_fogo, frp_total.
- fator (celula_id, mes): fator, n_anos, dispersao, origem (própria/herdada), versao_metodo.
- serie_harm (celula_id, ano, mes): valor, incerteza_inf, incerteza_sup, sensor_origem, versao_metodo.
- regiao e regiao_celula (regiao_id, celula_id, fracao).

# Tarefa

Produza três vereditos, separados:

A. A proposta serve como demo honesta do desafio, no Cerrado/Goiás, no tempo de um hackathon.
B. A proposta reproduz, simplifica com perda declarada, ou contradiz o artigo. Uma simplificação só é válida se a tela disser o que foi trocado e o que o número deixa de significar.
C. Onde um LLM entra neste sistema. "Entra" significa: nó nomeado, entrada, saída com schema, e a checagem determinística que recusa essa saída. Sem essa checagem, o nó fica em código.

# Procedimento

Siga esta ordem e só então escreva a resposta.

1. Liste, em uma frase cada, o que o desafio pede e o que o artigo entrega. São produtos diferentes: calendário de detecções numa área, contra um dataset diário de FRP no footprint do MODIS. Se o texto oficial que você leu divergir, a frase do desafio segue o oficial.
2. Para cada bloco de 1 a 8, marque uma destas decisões: manter, manter com premissa na tela, trocar o método, ou cortar. A decisão cita o pedaço do artigo ou do desafio que a sustenta. Se a autora descartou uma alternativa, diga se o descarte continua válido. O modelo de dados não é bloco: diga, numa frase junto do bloco que ele sustenta, se arquivo_origem, versao e versao_metodo continuam obrigatórios.
3. Julgue estes pontos, que são o miolo do conflito. Em cada um, diga o efeito no número que o usuário vê:
   - contar "dias com fogo" numa célula de ~10 km, em vez de corrigir FRP no footprint do MODIS;
   - multiplicar a contagem MODIS por um fator, sendo que a correção do artigo não muda o número de detecções;
   - fator = mediana mensal de uma razão de contagens, sem VZA, sem par quase síncrono, sem correção de duplicata nem de nuvem;
   - fator herdado de município ou estado quando o MODIS da célula é zero;
   - FIRMS arquivado no lugar de MYD14/VNP14IMG mais geolocalização;
   - lacuna de sensor tratada, ou não, como zero;
   - a hipótese Aqua/VIIRS à tarde e Terra à parte, que é a única aproximação explícita da escolha de satélite do artigo (MYD14 é Aqua; o artigo não calibra o Terra).
4. Para a pergunta "vale incluir IA", percorra cada bloco e o padrão da seção 1. Separe:
   - cálculo e filtro: coletor, normalizador, agregador, fator, soma, mediana, anomalia, percentil, fração de célula;
   - teste de aceitação: erro mediano, mês de pico, ranking dos anos, limiar como premissa;
   - fala com o usuário: explicar o calendário, dizer de qual sensor veio o número, recusar pedido fora dos dados, lembrar que detecção não é incêndio nem previsão.
   Aplique o padrão da autora: o modelo recebe um resultado já calculado e redige; o código confere a redação. Um teste de aceitação verde-azulado continua sendo código. Confere estrutura e número, não "se a frase soa certa".
5. Feche com no máximo cinco peças do projeto da UFG que transferem para este desafio (padrão, não domínio) e com o que não transfere. Não traga busca vetorial, manual GOBR nem grafo de geração de regra.

# Formato da resposta

Use estes títulos, nesta ordem.

## Veredito

Oito a doze linhas. Três frases de abertura, uma por veredito (A, B, C). Depois, a consequência prática: o que a equipe faz na próxima hora e o que fica de fora da demo.

## Blocos

Uma tabela. Colunas: Bloco | Decisão | Efeito no número | Premissa que a tela mostra | IA neste bloco (sim/não e o porquê em uma frase).

Oito linhas, na ordem da proposta. "Efeito no número" diz o que muda para o usuário se o bloco ficar como está. Separe os blocos 6, 7 e 8 em linhas próprias (Série da área, Índices, Entrega).

## Conflitos com o artigo

Só os conflitos que mudam o significado do calendário. Cada item tem: o que a proposta faz, o que o artigo faz, o que a demo pode afirmar sem mentir. Máximo de seis itens.

## Onde a IA entra

Se entrar, um bloco por nó, com quatro campos: nome do nó, entrada (já calculada), schema da saída, checagem que recusa. Se a checagem não existir, escreva "não entra" e pare esse nó.

Se a conclusão for que a IA fica só na frase ao usuário, diga isso aqui e não invente um agente no meio do cálculo.

Inclua as recusas obrigatórias da fala: pedido de previsão, pedido de causa (incluindo ação humana), tratar anomalia como alerta operacional, chamar detecção de incêndio, preencher mês sem dado como zero.

A checagem que recusa tem de ser automática e estrutural: número da frase igual ao número da ficha, sensor igual ao campo sensor_origem, frases proibidas ausentes, mês sem dado permanece vazio. "Um revisor lê e acha razoável" não é checagem.

## O que reaproveitar das entregas

Lista curta. Cada item: padrão já feito, onde entra neste sistema, o que não vem junto.

## Fora desta revisão

Três linhas: o que você não conseguiu verificar (página oficial, artigo, arquivos locais).

# Exemplo do nível de uma célula da tabela

Bloco Harmonizador | Trocar o método na tela e manter o teste | A mediana de dias com fogo não é o fator de FRP por VZA; o calendário deixa de ser "FRP harmonizado" e passa a ser "contagem tornada comparável por uma premissa local" | "Fator local de dias com detecção, não correção de FRP do artigo" | Não: o fator é mediana em código; o teste de aceitação compara séries e não pede redação

O exemplo mostra o nível de especificidade. Não o copie se a sua decisão for outra. A decisão tem de sair do procedimento.

# Critérios

- Cada decisão de bloco cita seção do artigo ou frase do desafio. Opinião sem fonte fica marcada como "juízo de engenharia".
- Separe "válido para a demo" de "fiel ao artigo". Os dois podem divergir.
- O limiar de erro permanece premissa da equipe. Não invente o número.
- Prefira manter um bloco quando o defeito se resolve com uma frase verdadeira na tela. Peça troca de método só quando a frase verdadeira mudaria o que o calendário afirma ser.
- Nomeie o nó da IA. "O agente explica" não conta.
- Uma saída de LLM que altera fator, contagem, anomalia, ranking ou mês preenchido é falha, não recurso.
- Guarde os arquivos originais e a versão do método, como a proposta já pede. Uma resposta que apague essa rastreabilidade está errada.
- Não suavize. Se a proposta contradiz a seção 3.2.2 ou a 3.2.3, diga "contradiz" e diga o que a tela ainda pode afirmar.
