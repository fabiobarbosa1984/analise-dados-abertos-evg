"""
Geografia e alcance: mapas por UF e por município, alunos por 100 mil habitantes (IBGE), índice de alcance
por região, penetração por quintil de PIB per capita e por porte do município, PIB × alcance por UF e
municípios com maior potencial de novos alunos.
"""
import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
ant_ini, ant_fim = f.anterior()

# população de referência respeitando filtros geográficos
cond_pop, par_pop = [], []
if f.ufs:
    cond_pop.append(f"uf IN ({','.join('?' * len(f.ufs))})")
    par_pop += f.ufs
if f.regioes:
    cond_pop.append(f"regiao IN ({','.join('?' * len(f.regioes))})")
    par_pop += f.regioes
where_pop = ("WHERE " + " AND ".join(cond_pop)) if cond_pop else ""

ibge_uf = nc.q("SELECT * FROM ibge_uf")
ano_pop, ano_pib = int(ibge_uf.ano_populacao.iloc[0]), int(ibge_uf.ano_pib.iloc[0])

w, p = f.where(periodo=(ant_ini, f.fim))
uf = nc.q(f"""SELECT uf_pessoa AS uf,
                     count(*) FILTER (WHERE dia_matricula >= ?)                      AS mat,
                     count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula >= ?) AS pes,
                     count(*) FILTER (WHERE dia_matricula < ?)                       AS mat_ant,
                     count(DISTINCT cod_ibge) FILTER (WHERE dia_matricula >= ?)      AS municipios_alcancados
              FROM matriculas {w} AND uf_pessoa IS NOT NULL GROUP BY 1""", [f.inicio] * 4 + p)
uf = ibge_uf.merge(uf, on="uf", how="left").fillna({"mat": 0, "pes": 0, "mat_ant": 0, "municipios_alcancados": 0})
if cond_pop:
    uf = uf[(uf.uf.isin(f.ufs) if f.ufs else True) & (uf.regiao.isin(f.regioes) if f.regioes else True)]
uf["pes_100k"] = uf.pes / uf.populacao * 1e5
uf["mat_100k"] = uf.mat / uf.populacao * 1e5
uf["cresc"] = uf.mat / uf.mat_ant.replace(0, np.nan) - 1
uf["cobertura"] = uf.municipios_alcancados / uf.municipios
br_pen = uf.pes.sum() / uf.populacao.sum() * 1e5

with st.grid(4, gap="small"):
    st.metric("Alunos por 100 mil habitantes", nc.n(br_pen, 0), border=True, height="stretch",
              help=f"Pessoas distintas matriculadas no período ÷ população estimada {ano_pop} (IBGE) × 100 mil.")
    st.metric("Municípios alcançados", f"{nc.n(uf.municipios_alcancados.sum())} de {nc.n(uf.municipios.sum())}",
              border=True, height="stretch", help="Municípios com ao menos um aluno no período.")
    maior, menor = uf.loc[uf.pes_100k.idxmax()], uf.loc[uf.pes_100k.idxmin()]
    st.metric("Maior alcance", f"{maior.uf} · {nc.n(maior.pes_100k)}", border=True, height="stretch",
              help="UF com mais alunos por 100 mil habitantes.")
    st.metric("Menor alcance", f"{menor.uf} · {nc.n(menor.pes_100k)}", border=True, height="stretch",
              help="UF com menos alunos por 100 mil habitantes.")

# ----------------------------------------------------------------------------- mapa UF
METRICAS = {"Alunos por 100 mil hab.": ("pes_100k", ",.0f", False),
            "Matrículas por 100 mil hab.": ("mat_100k", ",.0f", False),
            "Matrículas": ("mat", ",.0f", False), "Pessoas": ("pes", ",.0f", False),
            "Crescimento vs período anterior": ("cresc", "+.0%", True),
            "Cobertura de municípios": ("cobertura", ".0%", False)}
with st.container(border=True):
    c1, c2 = st.columns([2, 3], vertical_alignment="bottom")
    c1.subheader("Mapa por UF")
    escolha = c2.segmented_control("Indicador", list(METRICAS), default="Alunos por 100 mil hab.", key="geo_metrica",
                                   required=True, label_visibility="collapsed")
    campo, fmt, div = METRICAS[escolha]
    uf["valor_txt"] = uf[campo].map(lambda v: nc.pct(v, 0, sinal=True) if campo == "cresc" else
                                    nc.pct(v, 0) if campo == "cobertura" else nc.n(v))
    uf["pen_txt"], uf["mat_txt"], uf["pop_txt"] = uf.pes_100k.map(nc.n), uf.mat.map(nc.n), uf.populacao.map(nc.compacto)
    # valor extremo (tipicamente o DF) achataria as cores dos demais: limita a escala no 2º maior
    vals = uf[campo].dropna().sort_values(ascending=False)
    teto, extremo = None, None
    if not div and len(vals) > 2 and vals.iloc[1] > 0 and vals.iloc[0] > 1.6 * vals.iloc[1]:
        teto, extremo = vals.iloc[1], uf.loc[vals.index[0], "uf"]
    a, b = st.columns([3, 2])
    with a:
        nc.grafico(nc.mapa(uf, "cod_uf", campo, escolha, tooltip=[("uf_nome", "UF"), ("valor_txt", escolha),
                                                                   ("mat_txt", "Matrículas"), ("pen_txt", "Alunos/100 mil hab."),
                                                                   ("pop_txt", "População")],
                           divergente=div, formato=fmt, teto=teto),
                   f"Mapa do Brasil por UF: {escolha.lower()}", altura=470, key="geo_mapa_uf")
        if extremo:
            st.caption(f"{extremo} está muito acima das demais UFs ({uf.loc[vals.index[0], 'valor_txt']}); a escala de "
                       "cor foi limitada no segundo maior valor para mostrar as diferenças entre as outras.")
    with b:
        uf_ord = uf.dropna(subset=[campo])
        media = (uf.mat.sum() / uf.mat_ant.sum() - 1) if campo == "cresc" else br_pen if campo == "pes_100k" else None
        barras = nc.barras_h(uf_ord, "uf", campo, escolha, formato=fmt, max_label=40)
        if media is not None:
            barras = barras + alt.Chart(pd.DataFrame({"x": [media]})).mark_rule(strokeDash=[4, 4], opacity=0.6).encode(x="x:Q")
        nc.grafico(barras, f"Ranking das UFs por {escolha.lower()}", altura=470, key="geo_rank_uf")
    if media is not None:
        st.caption("Linha tracejada = média do Brasil (com os filtros atuais).")

# ----------------------------------------------------------------------------- regiões
with st.container(border=True):
    st.subheader("Regiões")
    rg = uf.groupby("regiao").agg(pes=("pes", "sum"), mat=("mat", "sum"), mat_ant=("mat_ant", "sum"),
                                  populacao=("populacao", "sum"), pib=("pib_per_capita", "mean")).reset_index()
    rg_pib = nc.q(f"""SELECT regiao, sum(pib_mil_reais) * 1000 / sum(populacao_censo2022) AS pib_pc
                      FROM ibge_municipio {where_pop} GROUP BY 1""", par_pop)
    rg = rg.merge(rg_pib, on="regiao", how="left")
    rg["pen"] = rg.pes / rg.populacao * 1e5
    rg["indice"] = rg.pen / br_pen
    rg["cresc"] = rg.mat / rg.mat_ant.replace(0, np.nan) - 1
    rg["part_alunos"], rg["part_pop"] = rg.pes / rg.pes.sum(), rg.populacao / rg.populacao.sum()
    st.dataframe(rg.sort_values("indice"), hide_index=True, key="geo_regioes", alt="Indicadores por região",
                 column_order=["regiao", "pes", "pen", "indice", "part_alunos", "part_pop", "cresc", "pib_pc"],
                 column_config={
                     "regiao": "Região", "pes": st.column_config.NumberColumn("Alunos", format="localized"),
                     "pen": st.column_config.NumberColumn("Alunos/100 mil hab.", format="%.0f"),
                     "indice": st.column_config.ProgressColumn("Índice de alcance", format="%.2f", min_value=0,
                                                               max_value=float(max(1.5, rg.indice.max())),
                                                               help="1,00 = média do Brasil. Abaixo de 1 = sub-representada."),
                     "part_alunos": st.column_config.NumberColumn("% dos alunos", format="percent"),
                     "part_pop": st.column_config.NumberColumn("% da população", format="percent"),
                     "cresc": st.column_config.NumberColumn("Crescimento", format="percent"),
                     "pib_pc": st.column_config.NumberColumn(f"PIB per capita ({ano_pib})", format="R$ %,.0f")})
    nc.explicar("geo_regioes")

# ----------------------------------------------------------------------------- desenvolvimento
st.subheader("Alcance por nível de desenvolvimento")
st.caption(f"Os 5.570 municípios foram divididos em 5 grupos de mesmo número de municípios pelo PIB per capita "
           f"(IBGE, PIB {ano_pib} ÷ população do Censo 2022). Q1 = os mais pobres.")
w_at, p_at = f.where()
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.markdown("**Alunos por 100 mil habitantes, por quintil de PIB per capita**")
    qd = nc.q(f"""SELECT quintil_pib_pc AS q, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {w_at}
                  AND quintil_pib_pc IS NOT NULL GROUP BY 1""", p_at)
    qp = nc.q(f"""SELECT quintil_pib_pc AS q, sum(populacao) AS habitantes, min(pib_per_capita) AS pib_min,
                         max(pib_per_capita) AS pib_max, count(*) AS municipios
                  FROM ibge_municipio {where_pop} GROUP BY 1""", par_pop)
    qd = qp.merge(qd, on="q", how="left").fillna({"pes": 0})
    qd["pen"] = qd.pes / qd.habitantes * 1e5
    qd["rotulo"] = qd.apply(lambda r: f"Q{int(r.q)}", axis=1)
    qd["faixa"] = qd.apply(lambda r: f"R$ {nc.compacto(r.pib_min)} a {nc.compacto(r.pib_max)}", axis=1)
    ch = alt.Chart(qd).mark_bar(cornerRadiusEnd=4, width={"band": 0.7}).encode(
        x=alt.X("rotulo:N", title="Quintil de PIB per capita do município (Q1 = mais pobres)", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("pen:Q", title="Alunos por 100 mil hab."),
        color=alt.value(nc.TEAL),
        tooltip=[alt.Tooltip("rotulo:N", title="Quintil"), alt.Tooltip("faixa:N", title="PIB per capita"),
                 alt.Tooltip("pen:Q", title="Alunos/100 mil hab.", format=",.0f"),
                 alt.Tooltip("municipios:Q", title="Municípios", format=",.0f")])
    rotulos = alt.Chart(qd).mark_text(dy=-8, fontSize=11).encode(
        x="rotulo:N", y="pen:Q", text=alt.Text("pen:Q", format=",.0f"))
    nc.grafico(ch + rotulos, "Alcance por quintil de PIB per capita do município", altura=280, key="geo_quintil")
    if len(qd) == 5 and qd.pen.iloc[-1] > 0:
        st.caption(f"Nos municípios mais pobres (Q1) o alcance é **{nc.pct(qd.pen.iloc[0] / qd.pen.iloc[-1], 0)}** "
                   "do observado nos mais ricos (Q5).")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Alunos por 100 mil habitantes, por porte do município**")
    pd_ = nc.q(f"""SELECT porte_municipio AS porte, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {w_at}
                   AND porte_municipio IS NOT NULL GROUP BY 1""", p_at)
    pp = nc.q(f"SELECT porte, sum(populacao) AS habitantes, count(*) AS municipios FROM ibge_municipio {where_pop} GROUP BY 1", par_pop)
    pd_ = pp.merge(pd_, on="porte", how="left").fillna({"pes": 0})
    pd_["pen"] = pd_.pes / pd_.habitantes * 1e5
    pd_["porte_txt"] = pd_.porte.str[3:]
    ordem_p = pd_.sort_values("porte").porte_txt.tolist()
    ch = alt.Chart(pd_).mark_bar(cornerRadiusEnd=4, width={"band": 0.7}, color=nc.TEAL).encode(
        x=alt.X("porte_txt:N", sort=ordem_p, title="Habitantes do município", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("pen:Q", title="Alunos por 100 mil hab."),
        tooltip=[alt.Tooltip("porte_txt:N", title="Porte"), alt.Tooltip("pen:Q", title="Alunos/100 mil hab.", format=",.0f"),
                 alt.Tooltip("municipios:Q", title="Municípios", format=",.0f")])
    rotulos = alt.Chart(pd_).mark_text(dy=-8, fontSize=11).encode(
        x=alt.X("porte_txt:N", sort=ordem_p), y="pen:Q", text=alt.Text("pen:Q", format=",.0f"))
    nc.grafico(ch + rotulos, "Alcance por porte populacional do município", altura=280, key="geo_porte")

with st.container(border=True):
    st.markdown("**PIB per capita × alcance, por UF**")
    sc = uf.copy()
    sc["pib_txt"] = sc.pib_per_capita.map(lambda v: "R$ " + nc.n(v))
    pts = alt.Chart(sc).mark_circle(size=90, color=nc.TEAL, opacity=0.85, stroke="white", strokeWidth=1).encode(
        x=alt.X("pib_per_capita:Q", title=f"PIB per capita da UF (R$, {ano_pib}, escala log)",
                scale=alt.Scale(type="log", nice=False, padding=24), axis=alt.Axis(format=",.0f", tickCount=6)),
        y=alt.Y("pes_100k:Q", title="Alunos por 100 mil hab."),
        tooltip=[alt.Tooltip("uf_nome:N", title="UF"), alt.Tooltip("pib_txt:N", title="PIB per capita"),
                 alt.Tooltip("pen_txt:N", title="Alunos/100 mil hab.")])
    rot = pts.mark_text(dx=10, align="left", fontSize=11).encode(text="uf:N")
    tend = pts.transform_regression("pib_per_capita", "pes_100k", method="log").mark_line(
        strokeDash=[4, 4], color=nc.CINZA, opacity=0.8)
    nc.grafico(tend + pts + rot, "Relação entre PIB per capita e alcance das UFs", altura=340, key="geo_scatter")
    st.caption("UFs acima da linha tracejada alcançam mais pessoas do que o esperado para o seu nível de renda; "
               "abaixo dela estão as maiores oportunidades.")

# ----------------------------------------------------------------------------- acesso digital
st.subheader(":material/wifi: Acesso digital dos municípios")
ano_censo = nc.q1("SELECT max(ano_censo) AS a FROM acesso_digital_municipio").a
dg = nc.acesso_digital_por_faixa(f)
if dg.empty:
    st.info("Sem dados de acesso digital (Censo Escolar/INEP) na base. Rode `docker compose exec bi-evg python bi/atualizar.py --referencias`.",
            icon=":material/info:")
else:
    st.caption(f"Proxy da infraestrutura digital local: escolas públicas municipais e estaduais do município (Censo "
               f"Escolar {ano_censo}, INEP), com internet para alunos, banda larga, computadores para alunos e "
               "laboratório de informática. Os municípios estão em 5 faixas de mesmo tamanho pelo índice (0 a 100).")
    a, b = st.columns(2)
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Alunos por 100 mil habitantes, por faixa de acesso digital**")
        nc.grafico_faixa_digital(dg, "geo_digital", altura=280)
        st.caption(nc.frase_faixa_digital(dg))
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Acesso digital × alcance, por UF**")
        idx_uf = nc.q("""SELECT m.uf, sum(d.indice_digital * m.populacao) / sum(m.populacao) AS indice
                         FROM ibge_municipio m JOIN acesso_digital_municipio d USING (cod_ibge) GROUP BY 1""")
        sd = uf.merge(idx_uf, on="uf")
        sd["ind_txt"] = sd.indice.map(lambda v: nc.n(v, 1))
        pts = alt.Chart(sd).mark_circle(size=90, color=nc.TEAL, opacity=0.85, stroke="white", strokeWidth=1).encode(
            x=alt.X("indice:Q", title="Índice de acesso digital médio da UF (ponderado pela população)",
                    scale=alt.Scale(zero=False, padding=20)),
            y=alt.Y("pes_100k:Q", title="Alunos por 100 mil hab."),
            tooltip=[alt.Tooltip("uf_nome:N", title="UF"), alt.Tooltip("ind_txt:N", title="Índice digital"),
                     alt.Tooltip("pen_txt:N", title="Alunos/100 mil hab.")])
        rot = pts.mark_text(dx=10, align="left", fontSize=11).encode(text="uf:N")
        tend = pts.transform_regression("indice", "pes_100k").mark_line(strokeDash=[4, 4], color=nc.CINZA, opacity=0.8)
        nc.grafico(tend + pts + rot, "Relação entre o acesso digital das escolas públicas e o alcance das UFs",
                   altura=300, key="geo_digital_uf")
        st.caption("Abaixo da linha: UFs que alcançam menos do que o esperado para a sua infraestrutura digital.")

# ----------------------------------------------------------------------------- municípios
st.subheader("Municípios")
opcoes_uf = sorted(uf.uf.tolist())
padrao = f.ufs[0] if f.ufs else menor.uf
sel = st.selectbox("UF para detalhar", opcoes_uf, index=opcoes_uf.index(padrao), key="geo_uf_mun",
                   format_func=lambda u: f"{u} · {ibge_uf.set_index('uf').loc[u, 'uf_nome']}")
cod_uf = int(ibge_uf.set_index("uf").loc[sel, "cod_uf"])
wm, pm = f.where(ignorar=("ufs", "regioes"), extra="uf_pessoa = ?")
mun = nc.q(f"""SELECT cod_ibge, count(*) AS mat, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {wm}
               AND cod_ibge IS NOT NULL GROUP BY 1""", pm + [sel])
base_mun = nc.q("""SELECT cod_ibge, municipio, populacao, pib_per_capita, quintil_pib_pc, porte, d.indice_digital,
                         d.faixa_digital FROM ibge_municipio LEFT JOIN acesso_digital_municipio d USING (cod_ibge)
                  WHERE uf = ?""", [sel])
mun = base_mun.merge(mun, on="cod_ibge", how="left").fillna({"mat": 0, "pes": 0})
mun["pen"] = mun.pes / mun.populacao * 1e5
mun["pen_txt"], mun["pes_txt"], mun["pop_txt"] = mun.pen.map(nc.n), mun.pes.map(nc.n), mun.populacao.map(nc.n)
mun["dig_txt"] = mun.indice_digital.map(lambda v: nc.n(v, 1))
media_uf = mun.pes.sum() / mun.populacao.sum() * 1e5

a, b = st.columns([3, 2])
with a, st.container(border=True, height="stretch"):
    c1, c2 = st.columns([3, 2], vertical_alignment="center")
    c1.markdown(f"**Municípios · {nc.md(sel)}**")
    camada = c2.segmented_control("Mapa", ["Alunos/100 mil hab.", "Acesso digital"], default="Alunos/100 mil hab.",
                                  key="geo_mapa_mun_camada", required=True, label_visibility="collapsed")
    mapa_mun = mun.assign(pen_cap=mun.pen.clip(upper=mun.pen.quantile(0.97)))
    dicas = [("municipio", "Município"), ("pen_txt", "Alunos/100 mil hab."), ("pes_txt", "Alunos"),
             ("pop_txt", "População"), ("dig_txt", "Índice de acesso digital")]
    if camada == "Acesso digital":
        nc.grafico(nc.mapa(mapa_mun, "cod_ibge", "indice_digital", "Índice de acesso digital (0 a 100)",
                           nivel="municipio", filtro_uf=cod_uf, tooltip=dicas, formato=",.0f"),
                   f"Mapa dos municípios de {sel} pelo índice de acesso digital das escolas públicas", altura=460,
                   key="geo_mapa_mun_digital")
    else:
        nc.grafico(nc.mapa(mapa_mun, "cod_ibge", "pen_cap", "Alunos/100 mil hab.", nivel="municipio", filtro_uf=cod_uf,
                           tooltip=dicas),
                   f"Mapa dos municípios de {sel} por alunos por 100 mil habitantes", altura=460, key="geo_mapa_mun")
    st.caption(f"Média da UF: {nc.n(media_uf)} alunos por 100 mil hab. "
               f"{nc.n((mun.pes == 0).sum())} municípios sem nenhum aluno no período. "
               "Escala limitada no percentil 97 para destacar diferenças.")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Oportunidades: municípios grandes com baixo alcance**")
    pop_min = st.select_slider("População mínima", [5_000, 10_000, 20_000, 50_000, 100_000], value=20_000,
                               key="geo_popmin", format_func=nc.compacto)
    op = mun[mun.populacao >= pop_min].copy()
    op["indice"] = op.pen / media_uf
    op["potencial"] = ((media_uf - op.pen).clip(lower=0) * op.populacao / 1e5).round()
    st.dataframe(op.sort_values("potencial", ascending=False).head(15), hide_index=True, height=380, key="geo_oport",
                 alt=f"Municípios de {sel} com maior potencial de novos alunos",
                 column_order=["municipio", "populacao", "pes", "pen", "potencial"],
                 column_config={"municipio": st.column_config.TextColumn("Município", width="medium"),
                                "populacao": st.column_config.NumberColumn("População", format="localized"),
                                "pes": st.column_config.NumberColumn("Alunos", format="localized"),
                                "pen": st.column_config.NumberColumn("Por 100 mil", format="%.0f"),
                                "potencial": st.column_config.NumberColumn(
                                    "Inclusão de alunos", format="localized",
                                    help="Pessoas a mais (número absoluto, não taxa) para o município chegar à média "
                                         "de alunos por 100 mil hab. da UF.")})
    nc.explicar("geo_oport")

with st.expander(f"Todos os municípios de {sel}"):
    st.dataframe(mun.sort_values("pen", ascending=False), hide_index=True, key="geo_mun_todos", alt="Tabela de municípios",
                 column_order=["municipio", "populacao", "porte", "quintil_pib_pc", "pib_per_capita", "faixa_digital",
                               "indice_digital", "mat", "pes", "pen"],
                 column_config={"municipio": "Município", "populacao": st.column_config.NumberColumn("População", format="localized"),
                                "porte": "Porte", "quintil_pib_pc": st.column_config.NumberColumn("Quintil PIB", format="%d"),
                                "pib_per_capita": st.column_config.NumberColumn("PIB per capita", format="R$ %,.0f"),
                                "faixa_digital": "Acesso digital",
                                "indice_digital": st.column_config.NumberColumn("Índice digital", format="%.1f"),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "pes": st.column_config.NumberColumn("Alunos", format="localized"),
                                "pen": st.column_config.NumberColumn("Alunos/100 mil", format="%.0f")})
    st.download_button("Baixar CSV", nc.csv_download(mun),
                       f"municipios_{sel}.csv", icon=":material/download:")
