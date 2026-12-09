"""
Visão geral: KPIs do período com variação vs período anterior e minigráficos semanais; comparações YoY e MoM;
evolução das matrículas comparada ao mesmo período do ano anterior (com faixas de campanhas); situação;
temáticas e cursos mais procurados; novos alunos × alunos que voltam; mapa de calor de dia da semana × hora.
"""
import altair as alt
import pandas as pd
import streamlit as st

import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
ant_ini, ant_fim = f.anterior()

# ----------------------------------------------------------------------------- KPIs
w, p = f.where(periodo=(ant_ini, f.fim))
k = nc.q1(f"""
SELECT count(*) FILTER (WHERE dia_matricula >= ?)                                   AS mat,
       count(*) FILTER (WHERE dia_matricula < ?)                                    AS mat_ant,
       count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula >= ?)              AS pes,
       count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula < ?)               AS pes_ant,
       count(*) FILTER (WHERE ordem_pessoa = 1 AND dia_matricula >= ?)              AS novos,
       count(*) FILTER (WHERE ordem_pessoa = 1 AND dia_matricula < ?)               AS novos_ant,
       count(DISTINCT codigo_pessoa) FILTER (WHERE concluiu AND dia_matricula >= ?) AS conc,
       count(DISTINCT codigo_pessoa) FILTER (WHERE concluiu AND dia_matricula < ?)  AS conc_ant,
       count(DISTINCT cod_ibge) FILTER (WHERE dia_matricula >= ?)                   AS munic,
       count(DISTINCT cod_ibge) FILTER (WHERE dia_matricula < ?)                    AS munic_ant,
       avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA} AND dia_matricula >= ?)     AS tx,
       avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA} AND dia_matricula < ?)      AS tx_ant
FROM matriculas {w}""", [f.inicio] * 12 + p)
TOTAL_MUNICIPIOS = nc.q1("SELECT count(*) AS n FROM ibge_municipio").n

w_atual, p_atual = f.where()
semanal = nc.q(f"""SELECT date_trunc('week', dia_matricula) AS semana, count(*) AS n,
                          count(DISTINCT codigo_pessoa) AS pessoas, count(*) FILTER (WHERE ordem_pessoa = 1) AS novos
                   FROM matriculas {w_atual} GROUP BY 1 ORDER BY 1""", p_atual)
desc_ant = f"vs {ant_ini:%d/%m/%y}–{ant_fim:%d/%m/%y}"


def delta(a, b):
    v = nc.variacao(a, b)
    return None if v is None else nc.pct(v, sinal=True)


with st.grid(6, gap="small"):
    st.metric("Concluintes", nc.compacto(k.conc), delta(k.conc, k.conc_ant), delta_description=desc_ant, border=True,
              height="stretch",
              help="Pessoas distintas que concluíram ao menos um curso, entre as matrículas feitas no período. "
                   "Matrículas recentes ainda podem estar em andamento: em períodos curtos ou recém-encerrados, o "
                   "número tende a crescer nas próximas cargas e a variação fica subestimada.")
    st.metric("Matrículas", nc.compacto(k.mat), delta(k.mat, k.mat_ant), delta_description=desc_ant, border=True,
              chart_data=semanal.n.tolist()[-52:], chart_type="area", height="stretch",
              help="Inscrições feitas no período (uma pessoa pode ter várias).")
    st.metric("Pessoas", nc.compacto(k.pes), delta(k.pes, k.pes_ant), delta_description=desc_ant, border=True,
              chart_data=semanal.pessoas.tolist()[-52:], chart_type="area", height="stretch",
              help="Pessoas distintas que se matricularam no período.")
    st.metric("Novos alunos", nc.compacto(k.novos), delta(k.novos, k.novos_ant), delta_description=desc_ant,
              border=True, chart_data=semanal.novos.tolist()[-52:], chart_type="area", height="stretch",
              help="Pessoas cuja primeira matrícula na Escola Virtual.Gov ocorreu no período.")
    tx_delta = None if pd.isna(k.tx) or pd.isna(k.tx_ant) else f"{(k.tx - k.tx_ant) * 100:+.1f}".replace(".", ",") + " p.p."
    st.metric("Taxa de conclusão", nc.pct(k.tx), tx_delta, delta_description=desc_ant, border=True, height="stretch",
              help="Concluídas ÷ matrículas já encerradas (exclui as em andamento) das inscrições feitas no período.")
    munic_delta = None if not k.munic_ant else f"{int(k.munic - k.munic_ant):+d} municípios"
    st.metric("Municípios alcançados", nc.n(k.munic), munic_delta, delta_description=desc_ant, border=True,
              height="stretch",
              help=f"Municípios com ao menos um aluno no período (residência informada), de {nc.n(TOTAL_MUNICIPIOS)} "
                   f"no Brasil ({nc.pct(k.munic / TOTAL_MUNICIPIOS) if TOTAL_MUNICIPIOS else '–'}).")

# ----------------------------------------------------------------------------- YoY / MoM
nc.bloco_comparacoes(f, "vg")

# ----------------------------------------------------------------------------- evolução
with st.container(border=True):
    c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
    c1.subheader("Evolução das matrículas")
    grao = c2.segmented_control("Agrupar por", ["Dia", "Semana", "Mês", "Ano"], default="Mês" if f.dias > 120 else "Dia",
                                key="vg_grao", label_visibility="collapsed", required=True)
    unidade = {"Dia": "day", "Semana": "week", "Mês": "month", "Ano": "year"}[grao]
    comparar = f.dias <= 800 and grao != "Ano"

    atual = nc.q(f"""SELECT date_trunc('{unidade}', dia_matricula)::DATE AS t, count(*) AS n
                     FROM matriculas {w_atual} GROUP BY 1 ORDER BY 1""", p_atual).assign(serie="Período selecionado")
    series = [atual]
    if comparar:
        aa_ini, aa_fim = f.ano_anterior()
        w_aa, p_aa = f.where(periodo=(aa_ini, aa_fim))
        anterior = nc.q(f"""SELECT date_trunc('{unidade}', dia_matricula + INTERVAL 1 YEAR)::DATE AS t, count(*) AS n
                            FROM matriculas {w_aa} GROUP BY 1 ORDER BY 1""", p_aa).assign(serie="Mesmo período do ano anterior")
        series.append(anterior)
    var_aa = nc.variacao(atual.n.sum(), anterior.n.sum()) if comparar and not anterior.empty else None
    # o 1º grupo pode começar antes do período (ex.: mês de 3 dias) e criaria uma queda falsa
    df = nc.sem_grupo_parcial(pd.concat(series), "t", unidade, f.inicio)
    atual = df[df.serie == "Período selecionado"]
    df["rotulo"] = df.n.map(nc.n)

    dominio = ["Período selecionado", "Mesmo período do ano anterior"]
    linhas = alt.Chart(df).mark_line(strokeWidth=2, interpolate="monotone" if grao != "Dia" else "linear").encode(
        x=alt.X("t:T", title=None),
        y=alt.Y("n:Q", title="Matrículas", axis=alt.Axis(format=",.0f")),
        color=alt.Color("serie:N", scale=alt.Scale(domain=dominio, range=[nc.TEAL, nc.CINZA]), title=None),
        strokeDash=alt.StrokeDash("serie:N", scale=alt.Scale(domain=dominio, range=[[1, 0], [5, 4]]), legend=None),
    )
    pontos = alt.Chart(df).mark_point(size=60, filled=True, opacity=0).encode(
        x="t:T", y="n:Q", color=alt.Color("serie:N", scale=alt.Scale(domain=dominio, range=[nc.TEAL, nc.CINZA]), legend=None),
        tooltip=[alt.Tooltip("t:T", title="Data", format="%d/%m/%Y"), alt.Tooltip("serie:N", title="Série"),
                 alt.Tooltip("rotulo:N", title="Matrículas")])
    camadas = [linhas, pontos]
    faixa = nc.faixas_campanha(f.inicio, f.fim, f)
    if faixa is not None:
        camadas.insert(0, faixa)
    nc.grafico(alt.layer(*camadas), "Evolução das matrículas no período, comparada ao mesmo período do ano anterior",
               altura=330, key="vg_evolucao")

    # destaques automáticos
    if not atual.empty:
        pico = atual.loc[atual.n.idxmax()]
        fmt = {"day": "%d/%m/%Y", "week": "semana de %d/%m/%Y", "month": "%m/%Y", "year": "%Y"}[unidade]
        txt = [f"Pico: **{pd.Timestamp(pico.t).strftime(fmt)}** com **{nc.n(pico.n)}** matrículas."]
        if var_aa is not None:
            txt.append(f"Em relação ao mesmo período do ano anterior: **{nc.pct(var_aa, sinal=True)}**.")
        if nc.ultimo_grupo_parcial(unidade, f.fim):
            txt.append(f"O último ponto ({grao.lower()} corrente) ainda está incompleto.")
        recorde = nc.q1(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n FROM matriculas
                            {f.where(periodo=False)[0]} GROUP BY 1 ORDER BY 2 DESC LIMIT 1""", f.where(periodo=False)[1])
        txt.append(f"Melhor mês da história (com os filtros atuais): **{pd.Timestamp(recorde.m):%m/%Y}** "
                   f"({nc.n(recorde.n)}).")
        if faixa is not None:
            txt.append("Faixas roxas = campanhas da plataforma inteira ou dirigidas ao recorte filtrado.")
        st.caption("  ·  ".join(txt))

# ----------------------------------------------------------------------------- composição
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Situação das matrículas")
    sit = nc.q(f"SELECT situacao, count(*) AS n FROM matriculas {w_atual} GROUP BY 1 ORDER BY 2 DESC", p_atual)
    sit["pct"] = sit.n / sit.n.sum()
    nc.grafico(nc.barras_h(sit, "situacao", "n", "Matrículas", tooltip_extra=[alt.Tooltip("pct:Q", title="% do total", format=".1%")]),
               "Matrículas por situação no período", altura=220, key="vg_situacao")
    st.caption("Situação atual das matrículas feitas no período. "
               "\"Em andamento\" = turma ainda aberta (status \"Não Concluído\" na origem).")
with b, st.container(border=True, height="stretch"):
    st.subheader("Temáticas mais procuradas")
    tem = nc.q(f"""SELECT coalesce(tematica, '(sem temática)') AS tematica, count(*) AS n FROM matriculas {w_atual}
                   GROUP BY 1 ORDER BY 2 DESC LIMIT 10""", p_atual)
    nc.grafico(nc.barras_h(tem, "tematica", "n", "Matrículas"), "Dez temáticas com mais matrículas no período",
               altura=300, key="vg_tematicas")

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Cursos mais procurados")
    top = nc.q(f"""SELECT any_value(nome_curso) AS curso, count(*) AS n FROM matriculas {w_atual}
                   GROUP BY cod_curso ORDER BY 2 DESC LIMIT 10""", p_atual)
    nc.grafico(nc.barras_h(top, "curso", "n", "Matrículas", max_label=300), "Dez cursos com mais matrículas no período",
               altura=320, key="vg_cursos")
    st.page_link("app_pages/cursos.py", label="Ver ranking completo", icon=":material/arrow_forward:")
with b, st.container(border=True, height="stretch"):
    st.subheader("Novos alunos × alunos que voltam")
    u = "month" if f.dias > 90 else "week"
    nr = nc.q(f"""SELECT date_trunc('{u}', dia_matricula)::DATE AS t,
                         count(*) FILTER (WHERE ordem_pessoa = 1) AS "Primeira matrícula",
                         count(*) FILTER (WHERE ordem_pessoa > 1) AS "Aluno que volta"
                  FROM matriculas {w_atual} GROUP BY 1 ORDER BY 1""", p_atual)
    nr = nc.sem_grupo_parcial(nr, "t", u, f.inicio)
    nr["rot"] = pd.to_datetime(nr.t).dt.strftime("%m/%y" if u == "month" else "%d/%m")
    nr = nr.melt(["t", "rot"], var_name="tipo", value_name="n")
    dom = ["Aluno que volta", "Primeira matrícula"]
    chart = alt.Chart(nr).mark_bar(cornerRadiusEnd=2, stroke="white", strokeWidth=1, width={"band": 0.8}).encode(
        x=alt.X("rot:O", sort=alt.SortField("t"), title=None, axis=alt.Axis(labelAngle=0, labelOverlap=True)),
        y=alt.Y("n:Q", title="Matrículas", stack="zero", axis=alt.Axis(format=",.0f")),
        color=alt.Color("tipo:N", scale=alt.Scale(domain=dom, range=[nc.TEAL, nc.LARANJA]), title=None),
        order=alt.Order("tipo:N", sort="descending"),
        tooltip=[alt.Tooltip("t:T", title="Período", format="%m/%Y" if u == "month" else "%d/%m/%Y"),
                 alt.Tooltip("tipo:N", title="Tipo"), alt.Tooltip("n:Q", title="Matrículas", format=",.0f")])
    nc.grafico(chart, "Matrículas de novos alunos e de alunos que já tinham feito outro curso", altura=320, key="vg_novos")
    st.caption(f"{nc.pct(k.novos / k.mat if k.mat else None)} das matrículas do período vieram de pessoas "
               "que nunca tinham feito um curso na Escola.")

# ----------------------------------------------------------------------------- quando
with st.container(border=True):
    st.subheader("Quando as pessoas se inscrevem")
    hm = nc.q(f"SELECT dia_semana, hora, count(*) AS n FROM matriculas {w_atual} GROUP BY ALL", p_atual)
    dias = {1: "Seg", 2: "Ter", 3: "Qua", 4: "Qui", 5: "Sex", 6: "Sáb", 7: "Dom"}
    hm["dia"] = hm.dia_semana.map(dias)
    hm["pct"] = hm.n / hm.n.sum()
    chart = alt.Chart(hm).mark_rect(cornerRadius=3, stroke="white", strokeWidth=1.5).encode(
        x=alt.X("hora:O", title="Hora do dia", axis=alt.Axis(grid=False, labelAngle=0)),
        y=alt.Y("dia:N", sort=list(dias.values()), title=None, axis=alt.Axis(grid=False)),
        color=alt.Color("n:Q", title="Matrículas", legend=alt.Legend(format=",.0f")),
        tooltip=[alt.Tooltip("dia:N", title="Dia"), alt.Tooltip("hora:O", title="Hora"),
                 alt.Tooltip("n:Q", title="Matrículas", format=",.0f"), alt.Tooltip("pct:Q", title="% do total", format=".2%")])
    nc.grafico(chart, "Mapa de calor das matrículas por dia da semana e hora", altura=230, key="vg_heatmap")
    if not hm.empty:
        top_h = hm.loc[hm.n.idxmax()]
        por_dia = hm.groupby("dia").n.sum()
        st.caption(f"Horário de pico: **{top_h.dia} às {int(top_h.hora)}h**. Dia mais forte: **{por_dia.idxmax()}**; "
                   f"mais fraco: **{por_dia.idxmin()}**. Útil para programar e-mails, posts e lançamentos.")
