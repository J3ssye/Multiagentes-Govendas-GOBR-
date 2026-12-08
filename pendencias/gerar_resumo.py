# -*- coding: utf-8 -*-
"""Gera o resumo do projeto em 3 páginas (HTML -> PDF pelo Edge sem janela). Todo número vem de um arquivo de
resultado; o que não foi medido sai como "não medido".

    python pendencias/gerar_resumo.py        # grava RESUMO_PROJETO.html e RESUMO_PROJETO.pdf na raiz
"""
from __future__ import annotations

import html
import json
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
P = RAIZ / "pendencias"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")


def ler(caminho: Path):
    return json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else None


def frac(k, n):
    return f"{k}/{n} ({round(100 * k / n)} %)" if n else "—"


def main() -> None:
    dev, teste = ler(P / "resultados_dev_claude.json"), ler(P / "resultados_teste_claude.json")
    cal, rot = ler(P / "calibracao_exigencias.json"), ler(P / "escolha_roteador.json")
    g = dev["geracao"]
    gt = teste["geracao"] if teste else None

    def col_teste(chave):
        return frac(gt[chave], gt["com_gobr"]) if gt else "não medido"

    rt = teste["roteamento"] if teste else None
    rot_teste = (f"{rt['V1']['originais']['rota']}/{rt['V1']['originais']['n']} · novas "
                 f"{rt['V1']['novas']['rota']}/{rt['V1']['novas']['n']}") if rt and "V1" in rt else "não medido"
    rot_teste_e5 = (f"{rt['E5']['originais']['rota']}/{rt['E5']['originais']['n']} · novas "
                    f"{rt['E5']['novas']['rota']}/{rt['E5']['novas']['n']}") if rt else "—"
    r1, r0 = rot["resultados"]["V1"], rot["resultados"]["E5"]
    linhas_acc = [
        ("Rota certa (44 da Entrega 5 · 20 novas)", f"{r1['originais']['rota']}/44 · {r1['novas']['rota']}/20",
         f"{r0['originais']['rota']}/44 · {r0['novas']['rota']}/20", "44 + 20", "escolha_roteador.json"),
        ("Rota certa no TESTE (55 · 20 novas lacradas)", rot_teste, rot_teste_e5, "55 + 20", "resultados_teste_claude.json"),
        ("GOBR na forma, 1ª tentativa (critério antigo)", frac(g["G1_forma_na_1a"], g["com_gobr"]), "1/1 (n = 1)", "14",
         "resultados_dev_claude.json"),
        ("Forma + exigências, 1ª tentativa", frac(g["E1_forma_e_exigencias_na_1a"], g["com_gobr"]), "não medido", "14", "idem"),
        ("Exigência esquecida que a versão antiga aceitaria", f"{g['esquecidas_que_a_E5_aceitaria']}/{g['com_gobr']}",
         "não detectava", "14", "idem"),
        ("GOBR aceito ao fim (forma + exigências)", frac(g["G2_aceita_ao_fim"], g["com_gobr"]), "1/1 só forma", "14", "idem"),
        ("TESTE: forma + exigências na 1ª · aceito ao fim",
         f"{col_teste('E1_forma_e_exigencias_na_1a')} · {col_teste('G2_aceita_ao_fim')}", "não medido", "20",
         "resultados_teste_claude.json"),
        ("TESTE: exigências esquecidas corrigidas",
         f"{gt['esquecidas_que_a_E5_aceitaria']}/{gt['com_gobr']}" if gt else "não medido", "—", "20", "idem"),
        ("Recusa indevida da conferência (regras válidas)", f"{cal['corpus']['recusas_indevidas']}/{cal['corpus']['n']}",
         "—", "249", "calibracao_exigencias.json"),
        ("Omissões detectadas (mutantes)", f"{cal['mutantes']['detectados']}/{cal['mutantes']['total']}", "—",
         str(cal["mutantes"]["total"]), "idem"),
        ("Regra certa entre as 3 primeiras (busca R4)", "12/14 (mantida)", "10/14 (R0)", "14",
         "entrega5/resultados_agente_dev.md"),
    ]
    tabela = "".join(f"<tr><td>{html.escape(a)}</td><td><b>{html.escape(b)}</b></td><td>{html.escape(c)}</td>"
                     f"<td>{d}</td><td class='f'>{html.escape(e)}</td></tr>" for a, b, c, d, e in linhas_acc)
    def n(x):
        return f"{x:,}".replace(",", ".")

    def s_(x):
        return "—" if x is None else f"{x:.1f}".replace(".", ",")
    custo = (f"Dev: {g['chamadas']} chamadas, {n(g['tokens_entrada'])} tokens de entrada e {n(g['tokens_saida'])} de "
             f"saída; turno mediano {s_(g['segundos_mediana'])} s (máx. {s_(g['segundos_max'])} s)")
    if gt:
        custo += (f". Teste: {gt['chamadas']} chamadas, {n(gt['tokens_entrada'])} / {n(gt['tokens_saida'])} tokens; "
                  f"turno mediano {s_(gt['segundos_mediana'])} s (máx. {s_(gt['segundos_max'])} s)")
    doc = TEMPLATE.replace("{{TABELA}}", tabela).replace("{{CUSTO}}", html.escape(custo)).replace(
        "{{STATUS_TESTE}}", "rodado uma vez" if teste else "em execução no momento desta versão")
    (RAIZ / "RESUMO_PROJETO.html").write_text(doc, encoding="utf-8")
    subprocess.run([str(EDGE), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={RAIZ / 'RESUMO_PROJETO.pdf'}", (RAIZ / "RESUMO_PROJETO.html").as_uri()],
                   check=True, capture_output=True, timeout=120)
    print("gravados RESUMO_PROJETO.html e RESUMO_PROJETO.pdf")


TEMPLATE = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Agente de regras GOBR</title>
<style>
@page { size: A4; margin: 10mm 13mm; }
body { font-family: 'Segoe UI', Arial, sans-serif; font-size: 9.2pt; line-height: 1.33; color: #1d2330; }
h1 { font-size: 17pt; margin: 0 0 2px; color: #13306b; }
h2 { font-size: 11.6pt; color: #13306b; margin: 11px 0 4px; border-bottom: 1.5px solid #c9d4ea; padding-bottom: 2px; }
.sub { color: #5a6478; font-size: 9pt; margin-bottom: 6px; }
p { margin: 3px 0 5px; text-align: justify; }
ul { margin: 2px 0 5px 16px; padding: 0; } li { margin: 1.5px 0; }
table { border-collapse: collapse; width: 100%; font-size: 8.4pt; margin: 4px 0 6px; }
th, td { border: 1px solid #d3daea; padding: 3px 5px; vertical-align: top; text-align: left; }
th { background: #eef2fa; } td.f { color: #5a6478; font-size: 7.8pt; }
.fluxo { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; margin: 5px 0 6px; font-size: 8.6pt; }
.ag { border: 1.4px solid #4a6bb5; border-radius: 6px; padding: 3px 6px; background: #f3f6fd; }
.llm { background: #fff3dc; border-color: #d99b2b; } .seta { color: #4a6bb5; font-weight: bold; }
pre { background: #f5f7fb; border: 1px solid #dde3f0; padding: 5px 7px; font-size: 8.2pt; margin: 4px 0; white-space: pre-wrap; }
.quebra { page-break-before: always; } .nota { font-size: 8.4pt; color: #4b5568; }
.duas { display: flex; gap: 12px; } .duas > div { flex: 1; }
</style></head><body>

<h1>Agente de regras GOBR — como funciona e o que foi medido</h1>
<div class="sub">Sistemas Multiagentes (UFG) · resumo detalhado do projeto · dezembro de 2026 · teste: {{STATUS_TESTE}}</div>

<h2>1. O problema e o enunciado</h2>
<p>O <b>Govendas</b> agenda ligações e visitas de vendedores a clientes. As regras de agendamento são escritas numa linguagem própria, o <b>GOBR</b>: blocos <code>parametros</code> que dizem de que time ou carteira vêm os clientes, quais filtros os selecionam (inadimplentes, ramo, dias sem compra, ciclo de vida) e qual ação recebem (<code>frequencia de 14 dias</code>, <code>nao agendar</code>). A ordem dos blocos importa: o cliente cai no primeiro bloco em que se encaixa. O enunciado pede um <b>agente de conversação</b> que receba <b>uma imagem ou uma descrição</b> das regras de negócio, seja <b>proativo</b> ao apontar pontos falhos da modelagem comercial e devolva o <b>conjunto de regras em GOBR</b>. As dicas: traduzir as regras de exemplo em descrições, indexá-las com embeddings para um RAG, indexar o manual, cuidar da quebra em trechos e orquestrar com <b>LangGraph</b>.</p>

<h2>2. Princípio de desenho: o código decide, o modelo redige</h2>
<p>Em vez de deixar um LLM decidir o caminho, cada passo é decidido por código verificável e o modelo de linguagem entra só onde é preciso redigir. Isso dá custo previsível, testes sem modelo e resultados auditáveis. Quatro regras atravessam o projeto:</p>
<ul>
<li><b>Todo GOBR passa pelo validador</b> (o parser escrito na Entrega 1) e agora também pela <b>conferência de exigências</b>; o que não passa sai marcado <i>NÃO VALIDADO</i>.</li>
<li><b>A regra de medição é registrada antes de medir</b> (pré-registro commitado; o código confere o sha256 e se recusa a medir se a regra mudou).</li>
<li><b>Desenvolvimento escolhe, teste só relata</b>: o conjunto de teste roda uma única vez, com a versão congelada, e nada se ajusta depois.</li>
<li><b>Testes sem modelo e sem internet</b> para todas as peças (69 testes ao todo: 20 da rodada, 40 da Entrega 5, 9 da Entrega 6).</li>
</ul>

<h2>3. A arquitetura multiagente (versão atual)</h2>
<p>Seis agentes especializados, nós de um grafo LangGraph coordenados por um <b>supervisor feito de arestas condicionais em código</b>. Só os dois em amarelo chamam modelo de linguagem.</p>
<div class="fluxo"><span class="ag">Leitor<br><small>PDF · imagem · ficha</small></span><span class="seta">→</span>
<span class="ag">Triagem<br><small>roteador sem modelo</small></span><span class="seta">→</span>
<span class="ag">Pesquisador<br><small>regras + manual (RAG)</small></span><span class="seta">→</span>
<span class="ag llm">Redator<br><small>LLM: GOBR + premissas + perguntas</small></span><span class="seta">⇄</span>
<span class="ag">Revisor<br><small>forma + exigências</small></span><span class="seta">→</span>
<span class="ag">Resposta</span>
<span class="nota">&nbsp;· pergunta sobre a linguagem → <span class="ag llm">Linguagem</span> · assunto alheio → recusa sem custo</span></div>
<ul>
<li><b>Leitor.</b> PDF com texto é lido por <code>pdfplumber</code> (exato, sem modelo). Imagem (ou PDF que é só imagem) é transcrita pelo modelo <b>já no formato da ficha</b>. Se o texto segue a ficha padrão, o código a valida e monta uma descrição canônica.</li>
<li><b>Triagem.</b> Decide entre gerar regra, responder sobre a linguagem, as duas coisas ou recusar. Usa quatro traços da frase (domínio, pedido, pergunta, descrição) e, na versão atual, recusa mensagens que nomeiam <i>outro assunto</i> (Google Agenda, Excel, condomínio, futebol…) sem termo específico do Govendas.</li>
<li><b>Pesquisador.</b> Busca híbrida (vetor bge-m3 + BM25) com reranker sobre 199 regras explicadas e 94 trechos do manual; monta o contexto com os 3 melhores exemplos e trechos.</li>
<li><b>Redator.</b> Uma chamada ao LLM devolve JSON com o GOBR, as <b>premissas</b> que assumiu e as <b>perguntas</b> sobre pontos falhos — é a proatividade pedida.</li>
<li><b>Revisor.</b> Confere a forma e, sem modelo, extrai da mensagem cada exigência (frequências, "não agendar X", grupos, números) e verifica no GOBR, bloco a bloco. Se falta algo: <b>uma correção</b>, com o trecho do manual achado para a exigência faltante. Persistindo: <i>NÃO VALIDADO</i> com a lista. O que o GOBR não expressa (capacidade por dia) vira ponto de atenção, não recusa.</li>
</ul>

<div class="quebra"></div>
<h2>4. O padrão de entrada (a "ficha da regra")</h2>
<div class="duas"><div>
<p>Para o modelo não precisar adivinhar a forma do pedido, a pessoa pode preencher uma ficha com chaves fixas, no mesmo formato das imagens de exemplo do enunciado (grupo, critério, ação), em ordem de prioridade. O código lê a ficha sem modelo; linha fora do padrão, grupo sem ação ou ação não reconhecida voltam como problema <b>antes</b> de qualquer chamada. Texto livre continua aceito.</p>
<p class="nota">Exemplo real: lendo a imagem da V1 Vidros, o modelo transcreveu os 6 itens com os 8 números certos, e a ficha apontou que o grupo "Agendar inadimplentes autorizados" não tem ação — um ponto falho da própria regra de negócio. Desde 08/12 esse grupo vira um ponto para o usuário confirmar e o resto da imagem segue para a geração.</p>
</div><div>
<pre>TIME: televendas
GRUPO: Ativos | CRITÉRIO: pedido nos últimos 60 dias | AÇÃO: a cada 14 dias
GRUPO: Inativos | CRITÉRIO: sem pedido há mais de 90 dias | AÇÃO: a cada 28 dias
NÃO AGENDAR: inadimplentes
DIAS: dias úteis
OBSERVAÇÃO: capacidade de 35 clientes por dia</pre></div></div>

<h2>5. Como o projeto foi construído (Entregas 1 a 6)</h2>
<table><tr><th>Entrega</th><th>O que entregou</th><th>Decisão-chave</th></tr>
<tr><td>1 · Explicações</td><td>Parser do GOBR e 199 descrições das 249 regras de exemplo, verificadas contra o código</td><td>Descrições no estilo das imagens, com verificação automática de números e ações</td></tr>
<tr><td>2 · Índice de regras</td><td>Embeddings locais (bge-m3), busca híbrida e reranker; conjuntos de dev (14) e teste (20)</td><td>Um nó por regra; padrão escolhido no dev</td></tr>
<tr><td>3 · Índice do manual</td><td>Manual de 62 páginas em 94 trechos por estrutura</td><td>Quebra estrutural venceu tamanho fixo</td></tr>
<tr><td>4 · Fluxo RAG</td><td>Contexto único (regras + manual) com teto de 20 s de busca</td><td>Latência medida no computador real decide a configuração</td></tr>
<tr><td>5 · Fluxo agêntico</td><td>Grafo LangGraph de 8 nós, roteador, validador e ciclo de correção</td><td>Workflow condicional, não orquestrador autônomo</td></tr>
<tr><td>6 · Memória</td><td>Rascunho e perguntas abertas lembrados entre turnos</td><td>Memória no processo, sem chamada extra</td></tr>
<tr><td>Rodada de pendências</td><td>Agentes com supervisor, conferência de exigências, ficha, imagem, roteador v2, resiliência, memória v2 da conversa</td><td>Pasta própria que importa as entregas sem editá-las</td></tr></table>

<h2>6. O que estava pendente e como foi resolvido</h2>
<ul>
<li><b>Geração não medida (n = 1).</b> Em 16/11, 13 de 14 gerações falharam no Gemini gratuito (cota diária de 20 pedidos, sobrecarga, tempo esgotado), e o checkpoint gravava o erro como item concluído. Agora há classes de erro com espera crescente, parada na cota, contador local e <b>checkpoint por chamada</b> (nada pago se perde). A medição foi feita com o redator Claude (claude-sonnet-5-5).</li>
<li><b>Exigência esquecida.</b> O GOBR da Maxlub passava no validador sem "não agendar inadimplentes". O revisor agora confere conteúdo — e no dev o mesmo esquecimento reapareceu e foi corrigido.</li>
<li><b>Roteador.</b> "Reunião com um cliente no Google Agenda" era tratada como pergunta de GOBR. A classe do erro (palavra comum como cliente/agenda decidindo o domínio) foi corrigida, não só a frase — medida em 20 mensagens novas escritas por agentes independentes, com as de teste lacradas.</li>
<li><b>Entrada por imagem</b> (pedida no enunciado) passou a existir. <b>Vários agentes</b>: organização explícita em agentes, permitida pela professora.</li>
<li><b>Conversa.</b> Respostas curtas às perguntas do próprio agente ("Sim.", "Pode ser 45 dias") caíam em "fora do escopo". Com um rascunho vigente, o código decide agora se a mensagem continua a regra, pede outra, pergunta sobre a linguagem ou é outro assunto; acerta as 16 mensagens de conversa do dev. Feito depois do teste, fora dos números de teste.</li>
<li><b>Reranker.</b> A hipótese de que o limite de 512 tokens derrubava a V1 Vidros foi <b>refutada por contagem</b> (o par tem 450 tokens e é lido inteiro); a configuração R4 foi mantida.</li>
<li><b>Vazamento no teste.</b> Duas regras de exemplo tinham "gêmeas" de código no índice; agora a avaliação esconde a referência e as gêmeas.</li>
</ul>

<div class="quebra"></div>
<h2>7. Resultados (cada número com fonte; pasta <code>pendencias/</code> salvo indicação)</h2>
<table><tr><th>Medida</th><th>Agora</th><th>Antes</th><th>n</th><th>Fonte</th></tr>{{TABELA}}</table>
<p class="nota"><b>Custo e tempo.</b> {{CUSTO}}. Carregar os modelos locais leva cerca de 2 minutos por sessão. Antes: 1 turno de 219 s no Gemini, e turnos com falha de até 690 s.</p>

<h2>8. Como a medição foi mantida honesta</h2>
<ul>
<li>Pré-registro commitado antes de medir, com sha256 conferido pelo código; mudanças posteriores declaradas como desvio no README.</li>
<li>Conjunto de teste rodado uma vez, com trava em código (regra e código commitados, resultados de dev commitados depois, saída do teste inexistente); durante o teste só o progresso é impresso.</li>
<li>"Antes" da geração calculado da mesma 1ª tentativa pelo critério antigo (só forma) — mostra quantas regras incompletas a versão anterior teria aceitado.</li>
<li>A conferência de exigências foi calibrada sem modelo: recusas indevidas em 249 regras válidas, mutantes com blocos removidos e o caso real da Maxlub.</li>
<li>Chave de API nunca entra em commit (checagem automática do diff antes de cada commit).</li>
</ul>

<h2>9. Limites declarados</h2>
<ul>
<li><b>Amostras pequenas</b>: 14 pedidos no dev, 20 no teste, 3 imagens (todas no dev). Sem teste de significância.</li>
<li><b>Outro modelo</b>: a medição usa Claude Sonnet 5.5 pela API, não o Gemini do projeto original; o modelo não aceita temperatura nem uso forçado de ferramenta.</li>
<li><b>"Aceita" é forma + exigências conferíveis</b>, não aprovação do Govendas real (não há validador oficial do GOBR). Revisão humana não medida.</li>
<li><b>Não feito, por prioridade</b>: similaridade semântica no roteador, variantes do reranker, comparação com OCR local. As 16 mensagens de conversa do teste seguem lacradas, sem medição.</li>
<li>As mensagens novas foram escritas por agentes independentes do mesmo modelo de base: o limite "mesma autoria" diminui, mas não some.</li>
</ul>

<h2>10. Como rodar</h2>
<pre>python pendencias/rodar_testes.py --todas                 # 80 testes sem modelo
python pendencias/agente_v2.py --modelo-entrada            # padrão de entrada
python pendencias/agente_v2.py --sessao                    # conversa: mensagens, "arquivo: X", "ficha: X", "nova"
python pendencias/avaliar_v2.py dev --redator claude --imagens</pre>
</body></html>
"""

if __name__ == "__main__":
    main()
