"""
Textos explicativos exibidos no botão **Como ler** de cada gráfico e tabela do painel.

Cada chave é a ``key`` do elemento na página (ex.: ``"vg_evolucao"``). O teste
``tests/test_explicacoes.py`` garante que todo gráfico desenhado pelo painel tem um texto aqui.

Convenção de cada texto: **o que mostra** · **como é calculado** · **como interpretar** (e cuidados).
Escreva para gestores: frases curtas, sem jargão estatístico desnecessário.
"""

_CONCLUSAO = ("**Taxa de conclusão** = matrículas concluídas ÷ matrículas já encerradas (concluídas, desistentes, "
              "reprovadas e trancadas). As matrículas *em andamento* ficam fora, porque ainda podem terminar de "
              "qualquer jeito. Para inscrições muito recentes a taxa ainda vai mudar.")
_ALCANCE = ("**Alunos por 100 mil habitantes** = pessoas distintas matriculadas no período ÷ população estimada "
            "pelo IBGE × 100.000. Mede **penetração**: permite comparar lugares de tamanhos diferentes.")
_FILTROS = "Respeita todos os filtros da barra lateral."

TEXTOS: dict[str, str] = {
    # ------------------------------------------------------------------ sumário executivo
    "sx_comparativo": f"""
**O que mostra:** os principais indicadores do período lado a lado com o **período anterior de mesma duração**
e com o **mesmo período do ano anterior**.

**Por que duas comparações:** o período anterior capta a tendência recente; o ano anterior neutraliza a
sazonalidade (ex.: janeiro costuma ser mais forte que dezembro). Se as duas apontam na mesma direção, o
movimento é consistente.

- Variações de quantidades são relativas (%); variações de percentuais são em **pontos percentuais (p.p.)**.
- {_CONCLUSAO}
- {_ALCANCE}
""",
    "sx_evolucao": """
**O que mostra:** matrículas por mês nos últimos 24 meses até o fim do período (linha contínua) e os mesmos
meses um ano antes (tracejada).

**Como ler:** a distância entre as linhas é o crescimento ano contra ano, mês a mês. Picos isolados costumam
coincidir com lançamentos, prazos de inscrição ou campanhas. O mês corrente aparece incompleto.
""",
    "sx_top_cursos": """
**O que mostra:** os 10 cursos com mais matrículas no período, com a variação em relação ao período anterior,
o eixo temático do catálogo oficial e a avaliação média dada pelos alunos.

**Cuidados:** a avaliação vem da API pública da Escola e reflete todas as avaliações do curso (não só do
período). Cursos "fora do catálogo" são programas exclusivos ou já retirados da vitrine pública.
""",
    "sx_crescimento": """
**O que mostra:** cursos que mais **ganharam matrículas** em números absolutos frente ao período anterior.

**Por que absoluto:** variações percentuais favorecem cursos minúsculos (de 2 para 20 = +900%). O ganho
absoluto mostra o que de fato moveu a plataforma. Considera apenas cursos com pelo menos 100 matrículas no
período.
""",
    "sx_eixos": """
**O que mostra:** matrículas do período por **eixo temático** do catálogo oficial de cursos e a variação em
relação ao período anterior.

**Como é calculado:** um curso pode pertencer a mais de um eixo; nesse caso suas matrículas contam em cada um
deles (por isso a soma pode passar do total). Matrículas de cursos fora do catálogo não aparecem.
""",
    "sx_mapa": f"""
**O que mostra:** {_ALCANCE}

**Como ler:** tons mais escuros = maior penetração. Se uma UF estiver muito acima das demais (tipicamente o
DF, sede da administração federal), a escala de cor é limitada para não esconder as diferenças entre as
outras; isso é indicado na legenda abaixo do mapa.
""",
    "sx_regioes": f"""
**O que mostra:** penetração por região e o **índice de alcance** = penetração da região ÷ penetração do
Brasil. Índice 1,00 = na média; abaixo de 1 = região sub-representada.

Também compara a participação da região **entre os alunos** com a sua participação **na população**:
quando a primeira é menor, a região está proporcionalmente menos atendida. {_FILTROS}
""",
    "sx_capital": f"""
**O que mostra:** penetração (alunos por 100 mil habitantes) nas **27 capitais** versus no **interior**
(todos os demais municípios).

**Por que importa:** a interiorização é um indicador de democratização do acesso. Uma diferença grande indica
concentração da oferta ou da divulgação nos grandes centros. {_ALCANCE}
""",
    "sx_quintil": """
**O que mostra:** penetração por **quintil de PIB per capita** do município de residência do aluno.

**Como é calculado:** os ~5.570 municípios são ordenados pelo PIB per capita (IBGE) e divididos em 5 grupos
com o mesmo número de municípios. Q1 = 20% mais pobres; Q5 = 20% mais ricos. Para cada grupo:
alunos ÷ população do grupo × 100 mil.

**Como ler:** barras crescentes de Q1 para Q5 indicam que a plataforma chega menos aos municípios mais pobres.
""",
    "sx_genero_ano": """
**O que mostra:** participação das **mulheres** entre os alunos, ano a ano (o ano corrente vai até a data dos
dados), e a taxa de conclusão de mulheres e de homens.

**Como é calculado:** % de pessoas distintas que se declararam do sexo feminino entre as que declararam
feminino ou masculino. A opção "outro" é mostrada à parte nos números.
""",
    "sx_genero_eixo": """
**O que mostra:** em quais eixos temáticos as mulheres estão **mais** e **menos** presentes no período.

**Como é calculado:** % de mulheres entre os alunos de cada eixo menos o % de mulheres no total da
plataforma (em p.p.). Barras à direita: eixos com mais mulheres que a média; à esquerda: com menos.
Eixos com menos de 500 pessoas são omitidos.

**Uso típico:** identificar áreas em que ações afirmativas ou de divulgação podem equilibrar a participação
(ex.: tecnologia e dados).
""",
    "sx_raca_indice": """
**O que mostra:** o **índice de representatividade** de cada grupo de cor/raça = % do grupo entre os alunos ÷
% do grupo na população do **Censo 2022** (das UFs/regiões filtradas), × 100.

**Como ler:** 100 = o grupo está entre os alunos na mesma proporção que na população; abaixo de 100 =
sub-representado; acima = sobrerrepresentado.

**Cuidados:** a base são alunos que declararam cor/raça (cerca de 1 em cada 4 não declara). A população
geral é uma referência ampla; o público-alvo (servidores) pode ter composição diferente.
""",
    "sx_raca_ano": """
**O que mostra:** participação de **pessoas pretas e pardas** entre os alunos que declararam cor/raça, ano a
ano, comparada com a proporção no Censo 2022 (linha tracejada).
""",
    "sx_conclusao_grupos": f"""
**O que mostra:** taxa de conclusão por sexo e por cor/raça no período, com a média geral como referência.

{_CONCLUSAO}

**Como ler:** diferenças persistentes entre grupos podem indicar barreiras de permanência (tempo disponível,
acessibilidade, conectividade), e não de acesso.
""",
    # ------------------------------------------------------------------ visão geral
    "vg_evolucao": """
**O que mostra:** matrículas ao longo do período escolhido (linha contínua) e no mesmo período do ano anterior
(tracejada), no agrupamento escolhido (dia, semana, mês ou ano).

**Cuidados:** se o período começa no meio de um mês/semana, esse primeiro grupo incompleto é omitido para não
parecer uma queda. Faixas roxas marcam as campanhas da plataforma inteira e as dirigidas ao recorte filtrado
(ex.: a campanha de um curso só aparece quando o filtro inclui esse curso, sua temática ou seu parceiro conteudista).
""",
    "vg_situacao": """
**O que mostra:** situação **atual** das matrículas feitas no período: concluída, desistente, reprovada,
trancada ou em andamento ("Não Concluído" na origem, ou seja, turma ainda aberta).

**Cuidados:** para períodos recentes há muitas matrículas em andamento, e a distribuição ainda vai mudar.
""",
    "vg_tematicas": f"**O que mostra:** as 10 temáticas (classificação da base de matrículas) com mais matrículas no período. {_FILTROS}",
    "vg_cursos": f"**O que mostra:** os 10 cursos com mais matrículas no período. O ranking completo está na página *Ranking de cursos*. {_FILTROS}",
    "vg_novos": """
**O que mostra:** matrículas de **novos alunos** (a primeira matrícula da pessoa na história da Escola) e de
alunos que **voltam** (que já tinham feito outra matrícula antes).

**Como ler:** a fatia laranja mede a capacidade de atrair público novo; a verde, a fidelização.
""",
    "vg_heatmap": """
**O que mostra:** quando as pessoas se inscrevem, por dia da semana e hora (horário de Brasília, conforme a
origem dos dados). Cores mais escuras = mais matrículas.

**Uso típico:** escolher o melhor momento para disparar e-mails, posts e lançamentos.
""",
    # ------------------------------------------------------------------ destaques
    "dq_momento": """
**O que mostra:** cada ponto é um curso (ou temática, parceiro conteudista, UF). Eixo horizontal: matrículas na janela
recente (escala logarítmica). Eixo vertical: variação frente à **média histórica do próprio item**.

**Como é calculado:** o *esperado* é a média semanal do item nas 52 semanas anteriores à janela,
multiplicada pelo número de semanas da janela. O destaque (cor) exige duas coisas: uma variação mínima
(ex.: 30%) **e** um desvio estatístico relevante (z), que leva em conta o quanto aquele item costuma oscilar.

**Como ler:** canto superior direito = itens grandes em forte alta; inferior direito = itens grandes em queda
(prioridade de investigação). A variação é limitada a +200% no desenho.
""",
    "dq_alta": """
**Acima da média:** itens cuja procura na janela recente está significativamente acima do seu próprio
padrão das 52 semanas anteriores. "vs ano anterior" compara com as mesmas semanas de um ano atrás e ajuda a
separar crescimento real de sazonalidade.
""",
    "dq_queda": """
**Abaixo da média:** itens com procura significativamente abaixo do próprio padrão. Antes de concluir,
confira a coluna *Inscrições até*: se o prazo de inscrição das turmas já terminou, a queda é só calendário.
""",
    # ------------------------------------------------------------------ cursos
    "cr_tabela": f"""
**O que mostra:** todos os cursos com matrícula no período.

- **# e Δ pos.:** posição no período e posições ganhas/perdidas frente ao período anterior de mesma duração.
- **Participação:** fatia das matrículas do período.
- **Conclusão/Desistência:** sobre matrículas encerradas. {_CONCLUSAO}
- **Novos alunos:** % das matrículas que foram a primeira da pessoa na Escola.
- **Eixo, avaliação, lançamento, link:** do catálogo oficial de cursos (quando o curso está no catálogo).
""",
    "cr_pareto": """
**O que mostra:** a **curva de concentração** (Pareto): % acumulado das matrículas, somando os cursos do mais
ao menos procurado. A linha tracejada marca 80%.

**Como ler:** quanto mais rápido a curva sobe, mais a procura depende de poucos cursos (risco de concentração).
""",
    "cr_eixos": """
**O que mostra:** matrículas do período por eixo temático do catálogo e a variação frente ao período anterior.
Um curso com vários eixos conta em cada um deles.
""",
    "cr_safra": """
**O que mostra:** de onde vêm as matrículas do período segundo o **ano de lançamento** do curso no catálogo.

**Como ler:** mostra se a procura é sustentada por lançamentos recentes ou por cursos consolidados. Uma fatia
pequena de cursos recentes pode indicar oportunidade de renovar o catálogo ou de divulgar melhor as novidades.
""",
    "cr_avaliacao": """
**O que mostra:** cada ponto é um curso do catálogo: avaliação média dos alunos (vertical) × taxa de
conclusão (horizontal); o tamanho é o volume de matrículas no período.

**Cuidados:** as avaliações têm forte efeito teto (a maioria fica entre 4,8 e 5,0). Por isso o mais útil é
olhar os cursos **com nota baixa ou conclusão baixa**, sobretudo os de grande volume. Só entram cursos com pelo
menos 30 avaliações.
""",
    "cr_ocioso": """
**O que mostra:** cursos que estão no **catálogo público** mas tiveram **poucas ou nenhuma matrícula** no período.

**Uso típico:** revisar a vitrine (atualizar, divulgar ou retirar cursos sem procura).
""",
    # ------------------------------------------------------------------ público
    "pb_piramide": """
**O que mostra:** pirâmide etária dos alunos (pessoas distintas no período): mulheres à esquerda, homens à
direita. Os percentuais são sobre o total de mulheres e homens somados.
""",
    "pb_raca": """
**O que mostra:** distribuição por cor ou raça dos alunos (quem declarou) comparada à da **população no Censo
2022** (das UFs/regiões filtradas, ou do Brasil).

**Como ler:** barra verde menor que a cinza = grupo proporcionalmente menos presente entre os alunos.
""",
    "pb_equidade": f"""
**O que mostra:** taxas de conclusão e desistência por grupo (sexo, idade, cor/raça, deficiência, região,
vínculo, porte e renda do município). A linha tracejada é a conclusão média.

{_CONCLUSAO} Grupos com menos de 100 matrículas encerradas são omitidos.
""",
    "pb_esfera": "**O que mostra:** servidores públicos (pessoas distintas) por esfera (federal, estadual, municipal) e poder.",
    "pb_def": "**O que mostra:** alunos por tipo de deficiência declarada. Uma pessoa pode declarar mais de um tipo.",
    "pb_nac": "**O que mostra:** países de origem dos alunos estrangeiros (códigos como na origem dos dados).",
    "pb_fid": """
**O que mostra:** quantas matrículas, ao longo de toda a vida, as pessoas ativas no período já fizeram na
Escola. Mede o grau de fidelização da base de alunos.
""",
    "pb_ret": """
**O que mostra:** de quem fez a **primeira** matrícula em cada mês, o % que se inscreveu em **outro curso em até
90 dias**. Os meses mais recentes não aparecem porque ainda não completaram 90 dias.
""",
    # ------------------------------------------------------------------ geografia
    "geo_mapa_uf": f"""
**O que mostra:** o indicador escolhido por UF de residência do aluno. {_ALCANCE}

**Cuidados:** quando uma UF fica muito acima das demais (em geral o DF), a escala de cor é limitada no
segundo maior valor, como avisado abaixo do mapa.
""",
    "geo_rank_uf": "**O que mostra:** as UFs ordenadas pelo indicador escolhido; a linha tracejada é a média do Brasil.",
    "geo_regioes": """
**O que mostra:** indicadores por região. **Índice de alcance** = penetração da região ÷ penetração do Brasil
(1,00 = média). Compare "% dos alunos" com "% da população" para ver quem está proporcionalmente sub-atendido.
""",
    "geo_quintil": """
**O que mostra:** penetração por **quintil de PIB per capita** do município (Q1 = 20% de municípios mais pobres,
Q5 = 20% mais ricos). Responde à pergunta: *a plataforma chega às regiões menos desenvolvidas?*
""",
    "geo_porte": "**O que mostra:** penetração por porte populacional do município. Municípios pequenos costumam ter menos acesso a formação presencial: alta penetração neles é sinal de democratização.",
    "geo_scatter": """
**O que mostra:** cada ponto é uma UF: PIB per capita (horizontal, escala log) × penetração (vertical). A linha
tracejada é a tendência.

**Como ler:** UFs **acima** da linha alcançam mais pessoas do que o esperado para seu nível de renda; as
**abaixo** são as maiores oportunidades.
""",
    "geo_mapa_mun": f"**O que mostra:** penetração por município da UF escolhida. {_ALCANCE} A escala é limitada no percentil 97 para que poucos municípios pequenos com valores altos não escondam as diferenças.",
    "geo_oport": """
**O que mostra:** os municípios acima da população mínima escolhida com mais pessoas a alcançar, no período e nos
filtros da barra lateral. **Por 100 mil** é a taxa do município (alunos ÷ população × 100 mil); **Inclusão de alunos**
é um **número de pessoas**, não uma taxa.

**Como é calculado:** inclusão de alunos = (média da UF − taxa do município) × população ÷ 100 mil. A média da UF
aparece na legenda do mapa ao lado. Exemplo: com média de 931 em MG, um município de 349 mil habitantes com taxa
de 623 precisaria de (931 − 623) × 349 mil ÷ 100 mil ≈ **1.074 alunos a mais** para chegar à média. Municípios
já acima da média ficam com zero.

**Como interpretar:** a ordem é pelo número de pessoas, por isso cidades grandes pouco abaixo da média podem vir
antes de cidades pequenas muito abaixo dela: é onde uma ação de divulgação alcança mais gente. Para ver quem está
mais distante da média em proporção, compare a coluna **Por 100 mil** ou use a tabela de todos os municípios.
""",
    # ------------------------------------------------------------------ campanhas
    "cp_serie": """
**O que mostra:** inscrições diárias reais (linha contínua) e o **esperado sem campanha** (tracejada), antes,
durante (faixa roxa) e depois da campanha.

**Como é calculado:** o esperado de cada dia é a média do mesmo dia da semana nas semanas anteriores ao início
(4 por padrão), o que respeita o padrão semanal (fins de semana mais fracos).
""",
    "cp_placebo": """
**O que mostra:** o **teste placebo**. O mesmo cálculo de "real vs esperado" foi repetido em janelas comuns dos
2 anos anteriores (mesmo tamanho, sem campanha). O histograma mostra quanto essas janelas variaram; a linha
verde é a campanha.

**Como ler:** se a campanha está bem à direita de quase todas as janelas comuns, o aumento dificilmente é acaso.
A "chance de ser acaso" é a fração de janelas comuns com aumento igual ou maior.
""",
    # ------------------------------------------------------------------ sobre
    "sb_sit": """
**O que mostra:** como a quantidade de matrículas em cada situação evolui de uma carga diária para a outra (ex.:
conclusões acumulando).

**Como é calculado:** a cada carga, conta-se o total de matrículas de cada situação no arquivo inteiro. O título de
cada quadro traz o total da última carga e a variação desde a primeira carga registrada.

**Como interpretar:** **cada quadro tem a sua própria escala**, que não começa no zero: concluídas e desistentes
somam milhões, e as demais situações, centenas de milhares; numa escala única, as menores ficariam achatadas. Compare a
**inclinação** de cada linha, não a altura entre quadros. Para comparar os tamanhos, use os números dos títulos. "Em
andamento" pode cair: são matrículas que passaram para concluída, desistente ou reprovada.
""",
    "sb_anomalias": """
**O que mostra:** dias com menos de 15% das matrículas esperadas para aquele dia da semana. Em geral indicam
indisponibilidade da plataforma ou falha na exportação. Evite usá-los como linha de base em campanhas.
""",
}


# ---------------------------------------------------------------------- comparações YoY / MoM (várias páginas)
_CMP_TAB = """
**O que mostra:** o indicador escolhido em quatro janelas fixas, cada uma comparada ao mesmo intervalo de dias
no **mês anterior (MoM)** e no **ano anterior (YoY)**:

- **mês corrente até o dia D**: dias 1 a D do mês vs dias 1 a D do mês anterior e do mesmo mês um ano antes;
  permite acompanhar o mês sem esperar ele fechar;
- **último mês fechado**: o mês inteiro vs o mês anterior inteiro e vs o mesmo mês do ano anterior;
- **acumulado no ano (YTD)**: 1º de janeiro até o dia D vs o mesmo intervalo do ano anterior;
- **últimos 12 meses**: 365 dias vs os 365 dias anteriores.

**Como ler:** o **YoY** é a comparação mais confiável, porque compara épocas equivalentes do ano (férias,
início de exercício, fim de ano). O **MoM** capta mudanças recentes, mas mistura sazonalidade: janeiro vs
dezembro quase sempre sobe, por exemplo. Meses têm quantidades diferentes de dias úteis, o que também afeta o MoM.

**Cuidados:** as janelas são ancoradas no último dia completo da base, **não** no período da barra lateral; os
demais filtros (curso, UF, perfil...) valem. Para a taxa de conclusão, a variação é em pontos percentuais.
Matrículas recentes ainda estão em andamento, então a conclusão dos períodos mais novos tende a subir com o tempo.
"""
_CMP_MENSAL = """
**O que mostra:** a variação de cada um dos últimos 24 meses fechados, **YoY** (vs o mesmo mês do ano anterior)
ou **MoM** (vs o mês imediatamente anterior). Barras teal são altas; laranja, quedas.

**Como ler:** uma sequência de barras YoY positivas indica crescimento sustentado. No MoM, alternâncias de
sinal são normais (sazonalidade); procure padrões que se repetem ou desvios fora do comum. O mês corrente, ainda
incompleto, não aparece.
"""
for _p in ("vg", "sx", "ct", "cu", "es"):
    TEXTOS[f"{_p}_cmp_tab"] = _CMP_TAB
    TEXTOS[f"{_p}_cmp_mensal"] = _CMP_MENSAL

# ---------------------------------------------------------------------- conteudistas
TEXTOS.update({
    "ct_ranking": f"""
**O que mostra:** todos os parceiros conteudistas (instituições que produzem os cursos) com matrícula no período.

- **Participação**: fatia das matrículas do período.
- **vs anterior / YoY**: variação frente ao período anterior de mesma duração e às mesmas datas do ano anterior.
- **Mat./MoM/YoY do mês**: o último mês fechado, comparado ao mês anterior e ao mesmo mês do ano anterior.
- **Cursos ativos** e **matrículas por curso**: diferenciam quem tem um catálogo grande de quem tem poucos cursos
  muito procurados.
- **Alunos/100 mil hab.**: pessoas distintas com UF informada ÷ população do recorte. {_ALCANCE}
- **Novos alunos**: % das matrículas que foram a primeira da pessoa na Escola. Mostra quem funciona como
  **porta de entrada** para novos públicos.
- **Perfil** (mulheres, pretos e pardos, interior, Norte/Nordeste, municípios mais pobres): calculado sobre as
  matrículas, entre quem informou o atributo. Municípios mais pobres = dois quintis de menor PIB per capita (IBGE).
- {_CONCLUSAO}

**Fonte:** coluna "conteudista" da base de matrículas (vale para todos os cursos, inclusive fora do catálogo).
""",
    "ct_top": """
**O que mostra:** os 15 parceiros conteudistas com mais matrículas no período. Passe o mouse para ver a participação e a
variação YoY.
""",
    "ct_dispersao": """
**O que mostra:** cada ponto é um dos 40 maiores parceiros conteudistas (com pelo menos 100 matrículas no mesmo período
do ano anterior). Horizontal: matrículas no período, em escala logarítmica para caber grandes e pequenos.
Vertical: variação YoY. Tamanho: número de cursos ativos.

**Como ler:**
- **direita e acima** da linha tracejada (YoY da plataforma): parceiros grandes que crescem mais que a média;
- **direita e abaixo**: grandes que perdem espaço e merecem atenção;
- **esquerda e acima**: parceiros menores em ascensão.

Variações acima de +300% ficam no topo do gráfico.
""",
    "ct_concentracao": """
**O que mostra:** quanto das matrículas de cada ano veio dos seis maiores parceiros conteudistas do período selecionado,
e quanto veio dos demais ("Outros").

**Como ler:** a faixa "Outros" crescendo indica **diversificação** dos parceiros; um parceiro conteudista ganhando
espaço ano a ano indica dependência crescente dele. O ano corrente está incompleto.
""",
    "ct_perfil": """
**O que mostra:** o perfil do público dos 15 maiores parceiros conteudistas (com pelo menos 500 matrículas). Cada célula
mostra o valor e é colorida pela **diferença em pontos percentuais frente à média da plataforma** no mesmo
recorte: teal acima, vermelho abaixo (a cor satura em ±20 p.p.). "Servidores" = matrículas com vínculo de servidor
público informado.

**Como ler:** compare linhas para ver quais parceiros alcançam mais mulheres, pessoas pretas e pardas, o
interior, o Norte/Nordeste ou os municípios mais pobres. O perfil reflete principalmente o **público-alvo** dos
cursos (ex.: cursos para servidores municipais alcançam mais o interior), não só o esforço de divulgação.
""",
    "ct_regioes": """
**O que mostra:** o **índice de representatividade regional** dos alunos de cada um dos 15 maiores parceiros conteudistas:
a fatia dos seus alunos em cada região dividida pela fatia da população brasileira que vive nela, × 100.

**Como ler:** 100 = alcance proporcional à população. 150 = a região tem 50% mais peso entre os alunos do que na
população; 50 = metade. Teal indica sobre-representação e vermelho, sub-representação; a cor satura em 0 e 200.
Contam pessoas distintas com região informada.
""",
    "ct_mapa": """
**O que mostra:** alunos por 100 mil habitantes em cada UF, só nos cursos do parceiro conteudista escolhido, no período.
Tons mais escuros indicam maior penetração. Se uma UF estiver muito acima das demais, a escala é limitada no
segundo maior valor para não esconder as diferenças.
""",
    "ct_cursos": """
**O que mostra:** os cursos do parceiro conteudista com matrícula no período, sua fatia nas matrículas do parceiro conteudista,
a variação frente ao período anterior, a taxa de conclusão (concluídas ÷ encerradas) e a **avaliação** média dos
alunos (1 a 5, do catálogo; vazia para cursos fora do catálogo ou sem avaliações).
""",
    "ct_quem": """
**O que mostra:** o perfil dos alunos do parceiro conteudista escolhido (ponto) frente à **média da Escola** no mesmo
recorte de filtros (traço escuro), em % das matrículas: mulheres, pessoas pretas e pardas, moradores do interior,
do Norte e Nordeste e dos municípios dos dois quintis de menor PIB per capita, **servidores públicos** (vínculo
informado: instituição, poder ou esfera) e servidores do **Executivo Federal** (esfera federal e poder executivo).
Ao lado, o valor e a diferença em **pontos percentuais**. É o mesmo gráfico do PDF do parceiro conteudista.

**Como ler:** ponto à direita do traço = o parceiro conteudista alcança mais esse público do que a média da Escola. As
porcentagens de gênero, raça e território consideram só as matrículas com a informação preenchida; as de servidores
usam todas as matrículas (o vínculo é autodeclarado, então são um piso).
""",
    "ct_esferas": """
**O que mostra:** como se dividem, por **esfera** (federal, estadual, municipal), as matrículas de servidores públicos
nos cursos do parceiro conteudista (barra), frente à mesma divisão na Escola com os mesmos filtros (traço). Abaixo, a
fatia de servidores e a do Executivo Federal em todas as matrículas.

**Como ler:** barra maior que o traço = o parceiro alcança proporcionalmente mais servidores daquela esfera que a
Escola em geral (ex.: cursos para gestão municipal puxam a esfera municipal). A esfera é a informada pelo aluno.
""",
    "ct_instituicoes": """
**O que mostra:** as 10 instituições informadas pelos servidores com mais matrículas nos cursos do parceiro
conteudista no período, a esfera mais comum entre elas e a fatia sobre todas as matrículas de servidores do parceiro.

**Como ler:** mostra **quem consome** os cursos do parceiro, útil para ações conjuntas de divulgação. O nome da
instituição é autodeclarado: a mesma instituição pode aparecer com grafias diferentes.
""",
    "ct_eixos": """
**O que mostra:** os 8 principais **eixos temáticos** dos cursos do parceiro conteudista (classificação do catálogo
oficial), em % das matrículas do parceiro conteudista no período em cursos do catálogo (barra), frente à mesma fatia na
Escola inteira com os mesmos filtros (traço).

**Como ler:** barra bem maior que o traço indica **especialização** do parceiro conteudista nesse eixo. Um curso pode ter
até quatro eixos, então as fatias somam mais de 100%. Cursos fora do catálogo público (programas exclusivos ou
retirados da vitrine) não têm eixo e ficam de fora; a nota abaixo do gráfico diz quanto eles pesam.
""",
})

# ---------------------------------------------------------------------- pontos de atenção
TEXTOS.update({
    "pa_intro": """
**O que mostra:** verificações automáticas que rodam a cada atualização da base e apontam o que merece atenção.

- **Qualidade dos dados**: problemas do arquivo de dados abertos (duplicidades, campos vazios, datas incoerentes,
  cadastros divergentes, dias sem registro). Olham a **base inteira**, sem os filtros da barra lateral.
- **Oportunidades de melhoria**: resultados que podem melhorar (conclusão, quedas de procura, equidade, alcance
  territorial, retenção, avaliação). Usam o **período e os filtros** escolhidos, salvo indicação no texto.

**Prioridade:** *alta* = impacto relevante em indicadores centrais ou em muitos alunos; *média* = merece ação, com
impacto localizado; *informativo* = limitação conhecida, para ler os números com o cuidado certo.

Cada ponto traz os números, por que importa, o que fazer e os dados de apoio para download. As regras e os limites
de cada verificação estão em docs/METODOLOGIA.md (seção "Pontos de atenção"). O botão **Relatório (texto)** gera
um resumo pronto para e-mail.
""",
    "pa_completude": """
**O que mostra:** a fração das matrículas dos últimos 12 meses sem cada informação.

**Como ler:** indicadores como % de pretos e pardos, penetração territorial e esfera são calculados só sobre quem
informou. Campos com muitos vazios podem enviesar esses números se quem não informa tiver perfil diferente. Na
tabela de apoio, a evolução por ano mostra se o preenchimento está melhorando.
""",
})

# ---------------------------------------------------------------------- análise de curso
_DIST = """
**O que mostra:** como as matrículas do curso no período se distribuem entre os grupos (barras), comparadas à
distribuição de toda a plataforma no mesmo período e com os mesmos filtros (traço escuro).

**Como ler:** barra além do traço = o grupo está **mais presente** neste curso do que na média da Escola; barra
aquém = menos presente. Os percentuais são sobre as matrículas que têm a informação (quem não informou fica de
fora). Esfera vale só para servidores públicos.
"""
TEXTOS.update({
    "cu_evolucao": """
**O que mostra:** as matrículas do curso em toda a história, por mês, trimestre ou ano. As barras teal são o
período escolhido na barra lateral; as cinza, o restante. Faixas lilases marcam as campanhas da plataforma
inteira e as dirigidas a este curso (ou à sua temática ou parceiro conteudista).

**Como ler:** mostra o ciclo de vida do curso: lançamento, crescimento, estabilidade ou declínio. Quedas bruscas
costumam coincidir com turma encerrada ou curso fora do ar (veja as turmas no fim da página).
""",
    "cu_conclusao": f"""
**O que mostra:** a taxa de conclusão das matrículas feitas em cada mês (ou trimestre/ano), deste curso (teal) e da
plataforma (cinza tracejado), com os mesmos filtros de perfil e território.

**Como ler:** {_CONCLUSAO} Por isso a curva costuma cair no fim. Compare com a plataforma para separar o que é do
curso do que é geral. Só aparecem meses com pelo menos 20 matrículas encerradas.
""",
    "cu_anual": """
**O que mostra:** matrículas, variação frente ao ano anterior, % de novos alunos (1º curso na Escola), concluídas e
taxa de conclusão por ano. O ano corrente é parcial (até o último dia da base).
""",
    "cu_diario": """
**O que mostra:** as matrículas do curso a cada dia do período (linha cinza) e a média móvel de 7 dias (teal),
que tira o efeito do dia da semana. Os pontos laranja são os 5 dias de maior procura. Em períodos com mais de 400
dias, a série é semanal. Faixas lilases são campanhas gerais ou dirigidas a este curso.

**Como ler:** picos isolados costumam vir de divulgação (e-mail, rede social, indicação de um órgão); degraus
duradouros, de mudanças de oferta (turma nova, curso exigido por algum programa).
""",
    "cu_sazonal": """
**O que mostra:** o **índice de sazonalidade**: em cada ano completo (janeiro a dezembro), as matrículas do mês
divididas pela média mensal do ano, × 100. A barra é a média entre os anos; o traço fino vai do menor ao maior
valor observado.

**Como ler:** 100 = mês típico. 140 = em geral, 40% acima de um mês típico; 70 = 30% abaixo. Traços longos mostram
que o padrão varia muito de um ano para o outro. Útil para programar divulgação e abertura de turmas.
""",
    "cu_horario": """
**O que mostra:** quantas matrículas do curso foram feitas em cada combinação de dia da semana e hora, no período.
Matrículas sem horário registrado (00:00:00, comuns até 2018) ficam de fora.

**Uso típico:** escolher o melhor dia e horário para enviar e-mails, publicar e lançar turmas.
""",
    "cu_picos": """
**O que mostra:** os 10 dias com mais matrículas na história do curso. **Vezes o normal** = matrículas do dia ÷
média diária das 4 semanas anteriores (dias sem matrícula contam como zero). A última coluna indica se havia
campanha no dia, geral ou dirigida a este curso (arquivo campanhas.csv).

**Como ler:** um pico de 10× o normal raramente é acaso: procure o que aconteceu naquela data (divulgação, prazo de
algum programa, notícia). Se não houver campanha cadastrada, vale registrar para medir na página de campanhas.
""",
    "cu_perfil": f"""
**O que mostra:** indicadores do público do curso no período (círculo teal) e da plataforma inteira no mesmo período
e filtros (círculo cinza). Entre parênteses, a diferença em pontos percentuais.

- Percentuais de perfil são sobre quem informou o atributo (ex.: mulheres sobre quem informou sexo).
- *Moram fora das capitais* considera o município de residência; *Municípios até 100 mil hab.* usa o porte do IBGE.
- {_CONCLUSAO}
""",
    "cu_situacao": """
**O que mostra:** a situação das matrículas feitas no período: concluída, desistente, reprovada, trancada ou em
andamento (barras), comparada à plataforma (traço).

**Como ler:** desistência bem acima da média merece olhar o conteúdo, a carga horária e o prazo. Muitas matrículas
em andamento é normal em períodos recentes.
""",
    "cu_conc_grupos": """
**O que mostra:** a taxa de conclusão do curso em cada grupo de alunos (sexo, cor/raça, faixa etária, região), com
a média do curso tracejada. Teal: acima da média; laranja: abaixo. No tooltip, o mesmo grupo na plataforma.

**Como ler:** diferenças grandes indicam barreiras para certos públicos (linguagem, acessibilidade, tempo
disponível). Só entram grupos com pelo menos 30 matrículas encerradas no período.
""",
    "cu_mapa": f"""
**O que mostra:** a penetração do curso em cada UF no período. {_ALCANCE}

**Como ler:** UFs mais claras são oportunidades de divulgação regional (parcerias com escolas de governo locais,
por exemplo). Quando uma UF tem valor muito acima das demais, a escala é limitada para não apagar as diferenças.
""",
    "cu_municipios": f"""
**O que mostra:** todos os municípios com alunos do curso no período, com a população do IBGE e os alunos por 100
mil habitantes. {_ALCANCE} Em municípios pequenos, poucos alunos já dão valores altos.
""",
    "cu_antes": """
**O que mostra:** os cursos mais feitos pelos alunos **antes** da primeira matrícula neles neste curso, e o % dos
alunos deste curso que fizeram cada um. Toda a história, sem filtros.

**Uso típico:** entender de onde vêm os alunos: que cursos funcionam como porta de entrada para este.
""",
    "cu_depois": """
**O que mostra:** os cursos mais feitos pelos alunos **depois** da primeira matrícula neles neste curso. Toda a
história, sem filtros. Alunos recentes ainda tiveram pouco tempo para fazer outros cursos.

**Uso típico:** desenhar trilhas formativas e recomendar o "próximo curso" ao fim deste.
""",
    "dq_top10": """
**O que mostra:** as matrículas por mês dos 10 cursos com mais matrículas no horizonte escolhido, um quadro por
curso, na ordem do ranking. Em escala comum, as linhas cinza ao fundo são os outros nove cursos, para comparar
volume e momento.

**Como ler:** em escala **comum**, compare volumes: quem domina e quando. Em escala **por curso**, cada quadro tem
o próprio eixo e o que importa é o formato: picos, sazonalidade, tendência de alta ou queda. O horizonte termina
no último mês fechado (o mês corrente, incompleto, fica de fora). Os filtros da barra lateral valem, exceto o
período.
""",
    "dq_top10_calor": """
**O que mostra:** as matrículas mensais dos 10 cursos mais procurados no horizonte, uma linha por curso: quanto mais
escuro, mais matrículas no mês.

**Como ler:** em escala **comum**, a cor compara volumes entre cursos; em escala **por curso**, cada linha mostra o
mês como % do maior mês daquele curso, revelando quando cada um teve seus picos, mesmo os menores.
""",
})
for _d in ("faixa_etaria", "raca", "regiao", "esfera", "porte_municipio", "sexo", "faixa_digital"):
    TEXTOS[f"cu_dist_{_d}"] = _DIST

# ---------------------------------------------------------------------- acesso digital (INEP)
_DIGITAL = ("**Acesso digital do município** (proxy): entre as escolas públicas municipais e estaduais do município "
            "(Censo Escolar, INEP), a fração dos alunos em escolas com internet para os alunos, banda larga, "
            "computadores para os alunos e laboratório de informática. O **índice** (0 a 100) é a média dessas quatro "
            "frações; os 5.570 municípios ficam em **5 faixas de mesmo tamanho** (quintis), de Muito baixo a Muito alto.")
TEXTOS.update({
    "geo_digital": f"""
**O que mostra:** alunos distintos do período por 100 mil habitantes, em cada faixa de acesso digital do município
de residência.

{_DIGITAL}

**Como ler:** uma escada crescente indica que a Escola chega menos onde a infraestrutura digital é pior. As escolas
são um *proxy*: medem a infraestrutura pública local, não o acesso de cada domicílio. No tooltip, a participação da
faixa nos alunos e na população e a taxa de conclusão.
""",
    "sx_digital": f"""
**O que mostra:** penetração (alunos por 100 mil habitantes) por faixa de acesso digital do município.

{_DIGITAL}
""",
    "geo_digital_uf": f"""
**O que mostra:** cada ponto é uma UF: índice médio de acesso digital dos seus municípios (ponderado pela população)
× alunos por 100 mil habitantes. A linha tracejada é a tendência.

{_DIGITAL}

**Como ler:** UFs abaixo da linha alcançam menos do que o esperado para a sua infraestrutura digital: há espaço para
crescer com divulgação e parcerias, mesmo sem mudar a conectividade.
""",
    "geo_mapa_mun_digital": f"""
**O que mostra:** o índice de acesso digital de cada município da UF escolhida (0 a 100; mais escuro = melhor).

{_DIGITAL}

Compare com o mapa de alunos por 100 mil hab. (mesmo seletor): municípios claros nos dois mapas são os de maior
desafio; claros só no de alunos têm infraestrutura e ainda pouca procura.
""",
})
TEXTOS["cu_dist_faixa_digital"] = TEXTOS["cu_dist_faixa_etaria"] + "\n" + _DIGITAL

# ---------------------------------------------------------------------- esplanada
_ADESAO = ("**Adesão** = servidores distintos com matrícula no período ÷ servidores do órgão no SIAPE (Portal da "
           "Transparência; sem temporários, residentes e Mais Médicos). A instituição é a informada pelo aluno no "
           "cadastro da Escola e pode estar desatualizada (servidor que mudou de órgão). Depende do tamanho do período: "
           "compare órgãos sempre no mesmo período.")
TEXTOS.update({
    "es_ranking": f"""
**O que mostra:** todos os órgãos do Executivo Federal no SIAPE, inclusive os sem nenhum servidor matriculado.

- {_ADESAO}
- **Matrículas por servidor**: intensidade de uso (inclui quem fez vários cursos).
- **YoY**: servidores com matrícula no período vs as mesmas datas do ano anterior.
- **Pasta**: o ministério ao qual o órgão é vinculado (para os ministérios, ele mesmo).

Unidades internas informadas pelos alunos (ex.: Receita Federal, Tesouro) somam no órgão do SIAPE a que pertencem.
""",
    "es_mais": f"""
**O que mostra:** os 15 órgãos com maior adesão entre os que têm ao menos 100 servidores, coloridos pela natureza.

{_ADESAO}
""",
    "es_menos": f"""
**O que mostra:** os 15 órgãos com menor adesão entre os que têm ao menos 100 servidores (inclui os sem nenhum
matriculado). São os candidatos naturais a ações de divulgação junto às áreas de gestão de pessoas.

{_ADESAO}
""",
    "es_dispersao": f"""
**O que mostra:** cada ponto é um órgão: número de servidores (escala log) × adesão. A linha tracejada é a adesão
média do Executivo Federal.

**Como ler:** pontos à direita e abaixo da linha são órgãos grandes com adesão baixa, onde uma ação de divulgação
alcança mais pessoas. {_ADESAO}
""",
    "es_tipos": f"""
**O que mostra:** adesão somando os órgãos de cada natureza: ministérios e órgãos da Presidência, autarquias e
fundações, agências reguladoras, universidades e institutos federais (classificação pelo nome do órgão).

{_ADESAO}
""",
    "es_pastas": f"""
**O que mostra:** adesão por pasta: cada ministério somado às autarquias, fundações e agências vinculadas a ele
(pastas com ao menos 300 servidores). {_ADESAO}
""",
    "es_cursos": """
**O que mostra:** os 15 cursos com mais matrículas de servidores do Executivo Federal no período. No tooltip, o
**índice de preferência** (fatia do curso no Executivo Federal ÷ fatia do curso na Escola inteira) e quantos órgãos
tiveram matrículas no curso.
""",
    "es_cursos_tab": """
**Característicos da Esplanada:** cursos com volume relevante (10% maiores no Executivo Federal) e maior índice de
preferência: temas que interessam mais aos servidores federais do que ao público geral.

**Pouco procurados pela Esplanada:** entre os 50 cursos mais procurados da Escola, os de menor índice: populares no
público geral, mas pouco usados pelo Executivo Federal (oportunidade ou simples diferença de público).
""",
    "es_tematicas": """
**O que mostra:** a distribuição das matrículas por temática: barras = servidores do Executivo Federal; traço = Escola
inteira, no mesmo período e filtros.

**Como ler:** barra além do traço = tema mais procurado pela Esplanada do que pelo público geral.
""",
    "es_perfil": """
**O que mostra:** o perfil das matrículas do Executivo Federal (barras) comparado ao da Escola inteira (traço), por
faixa etária, sexo ou região de residência.
""",
    "es_participacao": """
**O que mostra:** a fatia das matrículas da Escola feitas por servidores do Executivo Federal, mês a mês (36 meses).

**Como ler:** subida = os servidores federais crescem mais (ou caem menos) que o público geral. Picos costumam vir de
capacitações obrigatórias ou campanhas internas dos órgãos.
""",
    "es_org_mensal": """
**O que mostra:** as matrículas mensais dos servidores do órgão escolhido nos últimos 24 meses. No tooltip, os
servidores distintos de cada mês.
""",
})
