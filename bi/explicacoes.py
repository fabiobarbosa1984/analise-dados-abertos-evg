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
parecer uma queda. Faixas roxas marcam campanhas cadastradas.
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
**O que mostra:** cada ponto é um curso (ou temática, conteudista, UF). Eixo horizontal: matrículas na janela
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
    "cr_hist": "**O que mostra:** matrículas mensais do curso em toda a história; os meses do período selecionado ficam destacados.",
    "cr_faixa_etaria": "**O que mostra:** distribuição por faixa etária das matrículas do curso no período (percentual do total do curso).",
    "cr_regiao": "**O que mostra:** distribuição das matrículas do curso por região de residência do aluno.",
    "cr_vinculo": "**O que mostra:** proporção de matrículas de **servidores públicos** (instituição, poder ou esfera informados) e de pessoas sem vínculo informado.",
    "cr_co": """
**O que mostra:** outros cursos feitos pelas **mesmas pessoas** (em qualquer época) e o % dos alunos deste
curso que também os fizeram.

**Uso típico:** desenhar trilhas formativas e divulgação cruzada ("quem fez X também se interessa por Y").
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
**O que mostra:** municípios acima da população mínima escolhida, ordenados pelo **potencial**: quantos alunos a
mais o município teria se atingisse a penetração média da sua UF. Bom ponto de partida para ações regionais.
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
    "sb_sit": "**O que mostra:** como a quantidade de matrículas em cada situação evolui de uma carga diária para a outra (ex.: conclusões acumulando).",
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
for _p in ("vg", "sx", "ct"):
    TEXTOS[f"{_p}_cmp_tab"] = _CMP_TAB
    TEXTOS[f"{_p}_cmp_mensal"] = _CMP_MENSAL

# ---------------------------------------------------------------------- conteudistas
TEXTOS.update({
    "ct_ranking": f"""
**O que mostra:** todos os conteudistas (instituições que produzem os cursos) com matrícula no período.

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
**O que mostra:** os 15 conteudistas com mais matrículas no período. Passe o mouse para ver a participação e a
variação YoY.
""",
    "ct_dispersao": """
**O que mostra:** cada ponto é um dos 40 maiores conteudistas (com pelo menos 100 matrículas no mesmo período
do ano anterior). Horizontal: matrículas no período, em escala logarítmica para caber grandes e pequenos.
Vertical: variação YoY. Tamanho: número de cursos ativos.

**Como ler:**
- **direita e acima** da linha tracejada (YoY da plataforma): parceiros grandes que crescem mais que a média;
- **direita e abaixo**: grandes que perdem espaço e merecem atenção;
- **esquerda e acima**: parceiros menores em ascensão.

Variações acima de +300% ficam no topo do gráfico.
""",
    "ct_concentracao": """
**O que mostra:** quanto das matrículas de cada ano veio dos seis maiores conteudistas do período selecionado,
e quanto veio dos demais ("Outros").

**Como ler:** a faixa "Outros" crescendo indica **diversificação** dos parceiros; um conteudista ganhando
espaço ano a ano indica dependência crescente dele. O ano corrente está incompleto.
""",
    "ct_perfil": """
**O que mostra:** o perfil do público dos 15 maiores conteudistas (com pelo menos 500 matrículas). Cada célula
mostra o valor e é colorida pela **diferença em pontos percentuais frente à média da plataforma** no mesmo
recorte: teal acima, vermelho abaixo (a cor satura em ±20 p.p.).

**Como ler:** compare linhas para ver quais parceiros alcançam mais mulheres, pessoas pretas e pardas, o
interior, o Norte/Nordeste ou os municípios mais pobres. O perfil reflete principalmente o **público-alvo** dos
cursos (ex.: cursos para servidores municipais alcançam mais o interior), não só o esforço de divulgação.
""",
    "ct_regioes": """
**O que mostra:** o **índice de representatividade regional** dos alunos de cada um dos 15 maiores conteudistas:
a fatia dos seus alunos em cada região dividida pela fatia da população brasileira que vive nela, × 100.

**Como ler:** 100 = alcance proporcional à população. 150 = a região tem 50% mais peso entre os alunos do que na
população; 50 = metade. Teal indica sobre-representação e vermelho, sub-representação; a cor satura em 0 e 200.
Contam pessoas distintas com região informada.
""",
    "ct_mapa": """
**O que mostra:** alunos por 100 mil habitantes em cada UF, só nos cursos do conteudista escolhido, no período.
Tons mais escuros indicam maior penetração. Se uma UF estiver muito acima das demais, a escala é limitada no
segundo maior valor para não esconder as diferenças.
""",
    "ct_cursos": """
**O que mostra:** os cursos do conteudista com matrícula no período, sua fatia nas matrículas do conteudista,
a variação frente ao período anterior e a taxa de conclusão (concluídas ÷ encerradas).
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
