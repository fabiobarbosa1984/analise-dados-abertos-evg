"""
Ranking de cursos: tabela completa com posição, variação, conclusão e perfil; concentração da procura;
análise do catálogo oficial (eixos, ano de lançamento, avaliação, cursos sem procura) e atalho para a
página Análise de curso.
"""

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
ant_ini, ant_fim = f.anterior()

w, p = f.where(periodo=(ant_ini, f.fim))
rk = nc.q(f"""
SELECT cod_curso,
       arg_max(nome_curso, dt_matricula) AS curso, arg_max(tematica, dt_matricula) AS tematica,
       arg_max(conteudista, dt_matricula) AS conteudista,
       count(*) FILTER (WHERE dia_matricula >= ?)                                        AS mat,
       count(*) FILTER (WHERE dia_matricula < ?)                                         AS mat_ant,
       count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula >= ?)                   AS pessoas,
       avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA} AND dia_matricula >= ?)          AS tx_conc,
       avg((situacao = 'Desistente')::INT) FILTER (WHERE {nc.FINALIZADA} AND dia_matricula >= ?) AS tx_desist,
       avg((ordem_pessoa = 1)::INT) FILTER (WHERE dia_matricula >= ?)                    AS pct_novos,
       avg((sexo = 'feminino')::INT) FILTER (WHERE dia_matricula >= ?)                   AS pct_fem,
       avg((vinculo = 'Servidor público')::INT) FILTER (WHERE dia_matricula >= ?)        AS pct_serv,
       avg(idade) FILTER (WHERE dia_matricula >= ? AND idade BETWEEN 14 AND 100)         AS idade
FROM matriculas {w} GROUP BY 1""", [f.inicio] * 9 + p)
rk = rk[rk.mat > 0].sort_values("mat", ascending=False).reset_index(drop=True)
if rk.empty:
    st.info("Nenhuma matrícula com os filtros atuais.", icon=":material/info:")
    st.stop()
rk["pos"] = rk.mat.rank(ascending=False, method="min").astype(int)
pos_ant = rk.mat_ant.rank(ascending=False, method="min").astype(int)
rk["mov"] = (pos_ant - rk.pos).where(rk.mat_ant > 0)
rk["var"] = rk.mat / rk.mat_ant.where(rk.mat_ant > 0) - 1
rk["share"] = rk.mat / rk.mat.sum()

# YoY do período e MoM/YoY do último mês fechado
vp = nc.variacoes_por(f, "cod_curso", nc.info()["ultimo_dia"])
rot_mes = nc.rotulo_mes(vp.attrs["mes"])
rk = nc.com_variacoes(rk, "cod_curso", vp, "mat")

# dados do catálogo oficial (eixo, avaliação, lançamento, link), ligados pelo nome do curso
cat_info = nc.cursos(nc.versao_db())
com_catalogo = "eixo_principal" in cat_info.columns
CAMPOS_CAT = ["eixo_principal", "competencia", "avaliacao_media", "avaliacoes", "data_lancamento", "url", "no_catalogo"]
if com_catalogo:
    rk = rk.merge(cat_info[["cod_curso"] + CAMPOS_CAT], on="cod_curso", how="left")

# tendência mensal (12 meses até o fim do período)
sp_ini = (pd.Timestamp(f.fim) - pd.DateOffset(months=11)).replace(day=1).date()
w2, p2 = f.where(periodo=(sp_ini, f.fim))
sp = nc.q(f"""SELECT cod_curso, date_trunc('month', dia_matricula)::DATE AS m, count(*) AS c
              FROM matriculas {w2} GROUP BY ALL""", p2)
sp["m"] = pd.to_datetime(sp.m)
meses = pd.date_range(sp_ini, f.fim, freq="MS")
sp_mat = sp.pivot_table(index="cod_curso", columns="m", values="c", fill_value=0).reindex(columns=meses, fill_value=0)
rk["tendencia"] = rk.cod_curso.map(lambda c: sp_mat.loc[c].tolist() if c in sp_mat.index else [0] * len(meses))

# ----------------------------------------------------------------------------- resumo / concentração
acum = rk.share.cumsum()
n80 = int((acum < 0.8).sum() + 1)
top10 = rk.share.head(10).sum()
with st.grid(4, gap="small"):
    st.metric("Cursos com matrícula", nc.n(len(rk)), border=True, height="stretch")
    st.metric("Participação dos 10 maiores", nc.pct(top10), border=True, height="stretch",
              help="Fatia das matrículas do período concentrada nos 10 cursos mais procurados.")
    st.metric("Cursos que somam 80%", nc.n(n80), border=True, height="stretch",
              help="Quantos cursos, do maior para o menor, respondem por 80% das matrículas.")
    novos_rank = int((rk.mat_ant == 0).sum())
    st.metric("Estreantes no período", nc.n(novos_rank), border=True, height="stretch",
              help="Cursos sem matrícula no período anterior de mesma duração.")

with st.container(border=True):
    st.subheader("Ranking")
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    busca = c1.text_input("Buscar curso, temática ou conteudista", key="cr_busca", placeholder="Ex.: licitações",
                          icon=":material/search:")
    ordem = c2.selectbox("Ordenar por", ["Matrículas", "Maior crescimento", "Maior queda", "Maior crescimento YoY",
                                         "Maior queda YoY", "Taxa de conclusão",
                                         "Desistência", "% novos alunos"], key="cr_ordem")
    vis = rk
    if busca:
        b = busca.lower()
        vis = vis[vis.curso.str.lower().str.contains(b, regex=False) | vis.tematica.fillna("").str.lower().str.contains(b, regex=False)
                  | vis.conteudista.fillna("").str.lower().str.contains(b, regex=False)]
    minimo_var = max(30, int(rk.mat.quantile(0.5)))
    chave = {"Matrículas": ("mat", False), "Maior crescimento": ("var", False), "Maior queda": ("var", True),
             "Maior crescimento YoY": ("yoy", False), "Maior queda YoY": ("yoy", True),
             "Taxa de conclusão": ("tx_conc", False), "Desistência": ("tx_desist", False), "% novos alunos": ("pct_novos", False)}[ordem]
    if ordem != "Matrículas":
        vis = vis[vis.mat >= minimo_var]
        st.caption(f"Ordenações por taxa consideram só cursos com pelo menos {minimo_var} matrículas no período.")
    vis = vis.sort_values(chave[0], ascending=chave[1], na_position="last")
    st.dataframe(
        vis, hide_index=True, height=520, key="cr_tabela", alt="Ranking de cursos do período",
        column_order=["pos", "mov", "curso", "mat", "var", "yoy", "n_mes", "mom_mes", "yoy_mes", "share", "tendencia",
                      "pessoas", "tx_conc", "tx_desist",
                      "pct_novos", "pct_fem", "pct_serv", "idade"]
                     + (["eixo_principal", "avaliacao_media", "data_lancamento", "url"] if com_catalogo else [])
                     + ["tematica", "conteudista"],
        column_config={
            "pos": st.column_config.NumberColumn("#", format="%d", width="small", pinned=True),
            "mov": st.column_config.NumberColumn("Δ pos.", format="%+d", width="small",
                                                 help="Posições ganhas (+) ou perdidas (−) vs período anterior."),
            "curso": st.column_config.TextColumn("Curso", width="large", pinned=True),
            "tematica": "Temática", "conteudista": "Conteudista",
            "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
            "var": st.column_config.NumberColumn("vs anterior", format="percent"),
            "yoy": st.column_config.NumberColumn("YoY", format="percent",
                                                 help="Período vs mesmas datas do ano anterior."),
            "n_mes": st.column_config.NumberColumn(f"Mat. {rot_mes}", format="localized",
                                                   help="Matrículas no último mês fechado."),
            "mom_mes": st.column_config.NumberColumn(f"MoM {rot_mes}", format="percent",
                                                     help="Último mês fechado vs mês anterior."),
            "yoy_mes": st.column_config.NumberColumn(f"YoY {rot_mes}", format="percent",
                                                     help="Último mês fechado vs mesmo mês do ano anterior."),
            "share": st.column_config.ProgressColumn("Participação", format="percent", min_value=0,
                                                     max_value=float(rk.share.max())),
            "pessoas": st.column_config.NumberColumn("Pessoas", format="localized"),
            "tx_conc": st.column_config.NumberColumn("Conclusão", format="percent",
                                                     help="Concluídas ÷ matrículas encerradas."),
            "tx_desist": st.column_config.NumberColumn("Desistência", format="percent"),
            "pct_novos": st.column_config.NumberColumn("Novos alunos", format="percent",
                                                       help="% das matrículas que foram a 1ª da pessoa na Escola."),
            "pct_fem": st.column_config.NumberColumn("Mulheres", format="percent"),
            "pct_serv": st.column_config.NumberColumn("Servidores", format="percent"),
            "idade": st.column_config.NumberColumn("Idade média", format="%.0f"),
            "tendencia": st.column_config.LineChartColumn("Últimos 12 meses", width="medium"),
            "eixo_principal": st.column_config.TextColumn("Eixo temático", help="Primeiro eixo do catálogo oficial."),
            "avaliacao_media": st.column_config.NumberColumn("Avaliação", format="%.1f",
                                                             help="Média das avaliações dos alunos (API da Escola)."),
            "data_lancamento": st.column_config.DateColumn("Lançamento", format="DD/MM/YYYY"),
            "url": st.column_config.LinkColumn("Página", display_text="abrir"),
        })
    nc.explicar("cr_tabela")
    st.download_button("Baixar ranking (CSV)", vis.drop(columns=["tendencia"]).to_csv(index=False, sep=";", decimal=",")
                       .encode("utf-8-sig"), f"ranking_cursos_{f.inicio:%Y%m%d}_{f.fim:%Y%m%d}.csv",
                       icon=":material/download:")

with st.container(border=True):
    st.subheader("Concentração da procura")
    par = rk.assign(ordem=range(1, len(rk) + 1), acumulado=acum.values)
    curva = alt.Chart(par).mark_line(color=nc.TEAL, strokeWidth=2).encode(
        x=alt.X("ordem:Q", title="Cursos (do mais ao menos procurado)"),
        y=alt.Y("acumulado:Q", title="% acumulado das matrículas", axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, 1])),
        tooltip=[alt.Tooltip("ordem:Q", title="Até o curso nº"), alt.Tooltip("curso:N", title="Curso"),
                 alt.Tooltip("acumulado:Q", title="Acumulado", format=".1%")])
    regra = alt.Chart(pd.DataFrame({"y": [0.8]})).mark_rule(strokeDash=[4, 4], opacity=0.5).encode(y="y:Q")
    nc.grafico(regra + curva, f"Curva de concentração: {n80} cursos somam 80% das matrículas", altura=260, key="cr_pareto")
    st.caption(f"**{n80}** dos {len(rk)} cursos ({nc.pct(n80 / len(rk))}) concentram 80% das matrículas do período.")

# ----------------------------------------------------------------------------- catálogo oficial
if com_catalogo:
    st.subheader(":material/menu_book: Catálogo de cursos")
    ligados = rk.no_catalogo.fillna(False)
    st.caption(f"{nc.pct(rk.loc[ligados, 'mat'].sum() / rk.mat.sum())} das matrículas do período são de cursos do "
               f"catálogo público; o restante vem de programas exclusivos ou cursos retirados da vitrine.")
    wa, pa = f.where(periodo=(ant_ini, f.fim))
    a, b = st.columns(2)
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Matrículas por eixo temático**")
        ex = nc.q(f"""SELECT x.eixo, count(*) FILTER (WHERE dia_matricula >= ?) AS n, count(*) FILTER (WHERE dia_matricula < ?) AS n_ant,
                             count(DISTINCT cod_curso) FILTER (WHERE dia_matricula >= ?) AS cursos
                      FROM matriculas m JOIN curso_catalogo cc USING (cod_curso)
                      JOIN (SELECT id_catalogo, unnest(eixos_lista) AS eixo FROM catalogo) x USING (id_catalogo)
                      {wa} GROUP BY 1 ORDER BY 2 DESC""", [f.inicio] * 3 + pa)
        ex["var"] = ex.n / ex.n_ant.replace(0, np.nan) - 1
        ex["var_txt"] = ex["var"].map(lambda x: nc.pct(x, 0, sinal=True))
        base = alt.Chart(ex.head(15)).encode(
            y=alt.Y("eixo:N", sort="-x", title=None, axis=alt.Axis(labelLimit=230)),
            x=alt.X("n:Q", title="Matrículas no período", axis=alt.Axis(format=",.0f")),
            tooltip=[alt.Tooltip("eixo:N", title="Eixo"), alt.Tooltip("n:Q", title="Matrículas", format=",.0f"),
                     alt.Tooltip("var_txt:N", title="vs anterior"), alt.Tooltip("cursos:Q", title="Cursos")])
        nc.grafico(base.mark_bar(color=nc.TEAL, cornerRadiusEnd=4, height={"band": 0.72})
                   + base.mark_text(align="left", dx=4, fontSize=11).encode(text="var_txt:N"),
                   "Matrículas por eixo temático do catálogo com variação", altura=380, key="cr_eixos")
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Matrículas do período pelo ano de lançamento do curso**")
        sf = rk[ligados & rk.data_lancamento.notna()].copy()
        sf["safra"] = pd.to_datetime(sf.data_lancamento).dt.year
        safra = sf.groupby("safra").agg(n=("mat", "sum"), cursos=("cod_curso", "count")).reset_index()
        safra["pct"] = safra.n / safra.n.sum()
        safra["safra_txt"] = safra.safra.astype(str)
        ch = alt.Chart(safra).mark_bar(color=nc.VIOLETA, cornerRadiusEnd=3, width={"band": 0.8}).encode(
            x=alt.X("safra_txt:N", title="Ano de lançamento", axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("pct:Q", title="% das matrículas do período", axis=alt.Axis(format=".0%")),
            tooltip=[alt.Tooltip("safra_txt:N", title="Lançados em"), alt.Tooltip("pct:Q", title="% matrículas", format=".1%"),
                     alt.Tooltip("cursos:Q", title="Cursos com matrícula"), alt.Tooltip("n:Q", title="Matrículas", format=",.0f")])
        nc.grafico(ch, "Distribuição das matrículas pelo ano de lançamento do curso", altura=380, key="cr_safra")
        recentes = safra[safra.safra >= f.fim.year - 1].pct.sum()
        st.caption(f"Cursos lançados em {f.fim.year - 1} ou {f.fim.year} respondem por **{nc.pct(recentes)}** das matrículas "
                   "do período (entre os cursos do catálogo).")

    a, b = st.columns([3, 2])
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Avaliação dos alunos × taxa de conclusão**")
        av = rk[ligados & (rk.avaliacoes >= 30) & rk.tx_conc.notna()].copy()
        av["rot"] = av.curso.str.slice(0, 45)
        av["av_txt"] = av.avaliacao_media.map(lambda x: nc.n(x, 1))
        av["tx_txt"] = av.tx_conc.map(nc.pct)
        pts = alt.Chart(av).mark_circle(color=nc.TEAL, opacity=0.6, stroke="white", strokeWidth=0.5).encode(
            x=alt.X("tx_conc:Q", title="Taxa de conclusão no período", axis=alt.Axis(format=".0%")),
            y=alt.Y("avaliacao_media:Q", title="Avaliação média (1 a 5)", scale=alt.Scale(zero=False)),
            size=alt.Size("mat:Q", title="Matrículas", legend=None, scale=alt.Scale(range=[20, 600])),
            tooltip=[alt.Tooltip("curso:N", title="Curso"), alt.Tooltip("av_txt:N", title="Avaliação"),
                     alt.Tooltip("avaliacoes:Q", title="Nº de avaliações", format=",.0f"),
                     alt.Tooltip("tx_txt:N", title="Conclusão"), alt.Tooltip("mat:Q", title="Matrículas", format=",.0f")])
        nc.grafico(pts, "Avaliação média dos alunos versus taxa de conclusão por curso", altura=340, key="cr_avaliacao")
        grandes = av[av.mat >= av.mat.quantile(0.75)]
        atencao = pd.concat([grandes.nsmallest(3, "avaliacao_media"), grandes.nsmallest(3, "tx_conc")]).drop_duplicates("cod_curso")
        if len(atencao):
            st.caption("Pontos de atenção (cursos de grande volume com menor nota ou menor conclusão): "
                       + "; ".join(f"{r.curso} (nota {nc.n(r.avaliacao_media, 1)}, conclusão {nc.pct(r.tx_conc, 0)})"
                                   for r in atencao.itertuples()))
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Catálogo com pouca ou nenhuma procura no período**")
        cat_full = cat_info[cat_info.no_catalogo.fillna(False)][["cod_curso", "nome_curso", "eixo_principal", "data_lancamento", "url"]]
        cat_full = cat_full.merge(rk[["cod_curso", "mat"]], on="cod_curso", how="left").fillna({"mat": 0})
        lancados_antes = pd.to_datetime(cat_full.data_lancamento) < pd.Timestamp(f.inicio)
        ocioso = cat_full[lancados_antes & (cat_full.mat < 10)].sort_values(["mat", "data_lancamento"])
        st.metric("Cursos do catálogo com menos de 10 matrículas", nc.n(len(ocioso)),
                  help="Considera só cursos lançados antes do início do período.")
        st.dataframe(ocioso, hide_index=True, height=230, key="cr_ocioso_tab", alt="Cursos do catálogo com pouca procura",
                     column_order=["nome_curso", "mat", "eixo_principal", "data_lancamento", "url"],
                     column_config={"nome_curso": st.column_config.TextColumn("Curso", width="large"),
                                    "mat": st.column_config.NumberColumn("Matrículas", format="%d"),
                                    "eixo_principal": "Eixo", "data_lancamento": st.column_config.DateColumn("Lançamento", format="DD/MM/YYYY"),
                                    "url": st.column_config.LinkColumn("Página", display_text="abrir")})
        nc.explicar("cr_ocioso")

# ----------------------------------------------------------------------------- análise de um curso
st.divider()
with st.container(border=True):
    st.subheader(":material/query_stats: Analisar um curso")
    st.caption("A página **Análise de curso** reúne a ficha, a evolução desde o lançamento, os momentos de maior e "
               "menor procura, o público comparado à plataforma, o alcance territorial e a trajetória dos alunos.")
    nomes = dict(zip(rk.cod_curso, rk.curso, strict=True))
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    cod = c1.selectbox("Curso", list(nomes), format_func=lambda c: nomes[c], key="cr_detalhe",
                       help="Lista ordenada pelas matrículas no período. Digite para buscar.")
    if c2.button("Abrir análise do curso", icon=":material/arrow_forward:", key="cr_abrir", type="primary",
                 width="stretch"):
        st.session_state["_abrir_curso"] = cod
        st.switch_page("app_pages/curso.py")
