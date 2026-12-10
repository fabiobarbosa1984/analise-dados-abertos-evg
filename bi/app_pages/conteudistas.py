"""
Parceiros Conteudistas (instituições que produzem os cursos): quem são os principais, volume, crescimento (vs período
anterior, YoY e MoM), concentração ao longo do tempo, perfil do público alcançado (gênero, raça, interior,
Norte/Nordeste, municípios mais pobres) e penetração por região; detalhe de um parceiro conteudista com comparações
YoY/MoM, mapa de penetração por UF e seus cursos.

O parceiro conteudista vem da própria base de matrículas (coluna ``conteudista``), então todos os cursos entram,
inclusive os que não estão no catálogo público. Indicadores de perfil são calculados sobre as matrículas
(não sobre pessoas distintas), exceto alunos por 100 mil habitantes, que conta pessoas distintas.
"""
import datetime as dt

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import conteudista as cnt
import nucleo as nc
import relatorio_conteudista as rel
from config import CONTEUDISTA_ENAP

f = nc.filtros()
nc.cabecalho_filtros(f)
ultimo = nc.info()["ultimo_dia"]
ant_ini, ant_fim = f.anterior()

CHAVE = "coalesce(conteudista, '(sem conteudista)')"
#: Nome da própria Enap como conteudista (para separar a produção própria da dos parceiros).
ENAP = CONTEUDISTA_ENAP

# indicadores por grupo (o mesmo SELECT serve para cada conteudista e para a plataforma inteira)
SELECT_PERFIL = f"""
       count(*)                                                                         AS mat,
       count(DISTINCT cod_curso)                                                        AS cursos,
       count(DISTINCT codigo_pessoa)                                                    AS pessoas,
       count(DISTINCT codigo_pessoa) FILTER (WHERE uf_pessoa IS NOT NULL)               AS pessoas_uf,
       count(DISTINCT m.cod_ibge)                                                       AS municipios,
       avg((ordem_pessoa = 1)::INT)                                                     AS pct_novos,
       avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA})                                AS tx_conc,
       avg((sexo = 'feminino')::INT) FILTER (WHERE sexo IN ('feminino', 'masculino'))   AS pct_fem,
       avg((raca IN ('Preta', 'Parda'))::INT) FILTER (WHERE raca IN {nc.RACAS_DECLARADAS}) AS pct_negros,
       avg((NOT i.capital)::INT) FILTER (WHERE i.capital IS NOT NULL)                   AS pct_interior,
       avg((m.regiao IN ('Norte', 'Nordeste'))::INT) FILTER (WHERE m.regiao IS NOT NULL) AS pct_nne,
       avg((quintil_pib_pc <= 2)::INT) FILTER (WHERE quintil_pib_pc IS NOT NULL)        AS pct_q12,
       avg((vinculo = 'Servidor público')::INT)                                         AS pct_serv,
       avg((esfera = 'Federal' AND poder = 'Executivo')::INT)                           AS pct_espl"""
JOIN_IBGE = "matriculas m LEFT JOIN (SELECT cod_ibge, capital FROM ibge_municipio) i USING (cod_ibge)"

w, p = f.where()
rk = nc.q(f"SELECT {CHAVE} AS conteudista, {SELECT_PERFIL} FROM {JOIN_IBGE} {w} GROUP BY 1", p)
if rk.empty:
    st.info("Nenhuma matrícula com os filtros atuais.", icon=":material/info:")
    st.stop()
plat = nc.q1(f"SELECT {SELECT_PERFIL} FROM {JOIN_IBGE} {w}", p)

wa, pa = f.where(periodo=(ant_ini, ant_fim))
ant = nc.q(f"SELECT {CHAVE} AS conteudista, count(*) AS mat_ant FROM matriculas {wa} GROUP BY 1", pa)
estreia = nc.q(f"SELECT {CHAVE} AS conteudista, min(dia_matricula) AS estreia FROM matriculas GROUP BY 1")

rk = rk.merge(ant, on="conteudista", how="left").merge(estreia, on="conteudista", how="left")
rk["mat_ant"] = rk.mat_ant.fillna(0)
rk = rk.sort_values("mat", ascending=False).reset_index(drop=True)
rk["pos"] = np.arange(1, len(rk) + 1)
rk["share"] = rk.mat / rk.mat.sum()
rk["var"] = rk.mat / rk.mat_ant.where(rk.mat_ant > 0) - 1
rk["mat_curso"] = rk.mat / rk.cursos
pop = nc.referencia_populacional(f)["populacao"]
rk["alcance"] = rk.pessoas_uf / float(pop) * 1e5 if pop else np.nan
rk["rotulo"] = rk.conteudista.map(lambda s: s if len(s) <= 48 else s[:46] + "…")

vp = nc.variacoes_por(f, CHAVE, ultimo)
rot_mes = nc.rotulo_mes(vp.attrs["mes"])
rk = nc.com_variacoes(rk, "conteudista", vp, "mat")

# tendência: matrículas nos 12 últimos meses fechados
mes = vp.attrs["mes"]
sp_ini = (pd.Timestamp(mes.atual[0]) - pd.DateOffset(months=11)).date()
ws, ps = f.where(periodo=(sp_ini, mes.atual[1]))
sp = nc.q(f"""SELECT {CHAVE} AS conteudista, date_trunc('month', dia_matricula)::DATE AS m, count(*) AS c
              FROM matriculas {ws} GROUP BY ALL""", ps)
meses = pd.date_range(sp_ini, mes.atual[1], freq="MS")
sp["m"] = pd.to_datetime(sp.m)
sp_mat = sp.pivot_table(index="conteudista", columns="m", values="c", fill_value=0).reindex(columns=meses, fill_value=0)
rk["tendencia"] = rk.conteudista.map(lambda c: sp_mat.loc[c].tolist() if c in sp_mat.index else [0] * len(meses))

# ----------------------------------------------------------------------------- KPIs
ativos_ant = int((ant.mat_ant > 0).sum())
novos = rk[(pd.to_datetime(rk.estreia) >= pd.Timestamp(f.inicio)) & (pd.to_datetime(rk.estreia) <= pd.Timestamp(f.fim))]
enap = rk[rk.conteudista == ENAP]
share_parceiros = 1 - (enap.share.sum() if len(enap) else 0)
mat_ant_total = ant.mat_ant.sum()
enap_ant = ant[ant.conteudista == ENAP].mat_ant.sum()
share_parc_ant = 1 - enap_ant / mat_ant_total if mat_ant_total else None
comparaveis = rk[rk.n_ano_ant >= 100]
crescem = int((comparaveis.yoy > 0).sum())

with st.grid(5, gap="small"):
    st.metric("Parceiros Conteudistas ativos", nc.n(len(rk)), f"{len(rk) - ativos_ant:+d}".replace("+0", "0"),
              delta_description="vs período anterior", border=True, height="stretch",
              help="Parceiros Conteudistas com ao menos uma matrícula no período.")
    st.metric("Novos parceiros", nc.n(len(novos)), border=True, height="stretch",
              help="Parceiros Conteudistas cuja primeira matrícula na história da Escola ocorreu dentro do período.")
    st.metric("Matrículas em cursos de parceiros", nc.pct(share_parceiros),
              None if share_parc_ant is None else nc.pp(share_parceiros - share_parc_ant),
              delta_description="vs período anterior", border=True, height="stretch",
              help=f"Fatia das matrículas em cursos cujo parceiro conteudista não é a própria Enap ({ENAP}).")
    st.metric("Concentração nos 5 maiores", nc.pct(rk.share.head(5).sum()), border=True, height="stretch",
              help="Fatia das matrículas do período nos cinco parceiros conteudistas com mais matrículas.")
    st.metric("Crescem vs ano anterior", f"{crescem} de {len(comparaveis)}", border=True, height="stretch",
              help="Parceiros Conteudistas com mais matrículas que no mesmo período do ano anterior, entre os que tinham "
                   "pelo menos 100 matrículas naquele período.")

# ----------------------------------------------------------------------------- ranking
with st.container(border=True):
    st.subheader("Ranking de parceiros conteudistas")
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    busca = c1.text_input("Buscar parceiro conteudista", key="ct_busca", placeholder="Ex.: Receita Federal",
                          icon=":material/search:")
    ordem = c2.selectbox("Ordenar por", ["Matrículas", "Crescimento YoY", "Queda YoY", f"MoM {rot_mes}",
                                         "Alunos por 100 mil hab.", "Taxa de conclusão", "% mulheres",
                                         "% pretos e pardos", "% interior", "% Norte/Nordeste", "% servidores públicos",
                                         "% Executivo Federal"], key="ct_ordem")
    vis = rk
    if busca:
        vis = vis[vis.conteudista.str.lower().str.contains(busca.lower(), regex=False)]
    col_ordem, asc = {"Matrículas": ("mat", False), "Crescimento YoY": ("yoy", False), "Queda YoY": ("yoy", True),
                      f"MoM {rot_mes}": ("mom_mes", False), "Alunos por 100 mil hab.": ("alcance", False),
                      "Taxa de conclusão": ("tx_conc", False), "% mulheres": ("pct_fem", False),
                      "% pretos e pardos": ("pct_negros", False), "% interior": ("pct_interior", False),
                      "% Norte/Nordeste": ("pct_nne", False), "% servidores públicos": ("pct_serv", False),
                      "% Executivo Federal": ("pct_espl", False)}[ordem]
    minimo = 500
    if ordem != "Matrículas":
        vis = vis[vis.mat >= minimo]
        st.caption(f"Ordenações por taxa ou variação consideram só parceiros conteudistas com pelo menos {nc.n(minimo)} "
                   "matrículas no período.")
    vis = vis.sort_values(col_ordem, ascending=asc, na_position="last")
    pct_col = {c: st.column_config.NumberColumn(t, format="percent", help=h) for c, t, h in [
        ("tx_conc", "Conclusão", "Concluídas ÷ matrículas encerradas."),
        ("pct_novos", "Novos alunos", "% das matrículas que foram a primeira da pessoa na Escola (porta de entrada)."),
        ("pct_fem", "Mulheres", "Entre quem informou feminino/masculino."),
        ("pct_negros", "Pretos e pardos", "Entre quem declarou cor/raça."),
        ("pct_interior", "Interior", "Matrículas de alunos fora das capitais."),
        ("pct_nne", "Norte/Nordeste", "Matrículas de alunos do Norte e do Nordeste."),
        ("pct_q12", "Munic. mais pobres", "Matrículas de alunos em municípios dos dois quintis de menor PIB per capita."),
        ("pct_serv", "Servidores públicos", "Matrículas com vínculo de servidor público informado (instituição, poder ou esfera)."),
        ("pct_espl", "Executivo Federal", "Matrículas de servidores do Executivo Federal (esfera federal e poder executivo).")]}
    st.dataframe(
        vis, hide_index=True, height=520, key="ct_tabela", alt="Ranking de parceiros conteudistas do período",
        column_order=["pos", "conteudista", "mat", "share", "var", "yoy", "n_mes", "mom_mes", "yoy_mes", "tendencia",
                      "cursos", "mat_curso", "pessoas", "alcance", "municipios", "tx_conc", "pct_novos", "pct_fem",
                      "pct_negros", "pct_interior", "pct_nne", "pct_q12", "pct_serv", "pct_espl", "estreia"],
        column_config={
            "pos": st.column_config.NumberColumn("#", format="%d", width="small", pinned=True),
            "conteudista": st.column_config.TextColumn("Parceiro Conteudista", width="large", pinned=True),
            "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
            "share": st.column_config.ProgressColumn("Participação", format="percent", min_value=0,
                                                     max_value=float(rk.share.max())),
            "var": st.column_config.NumberColumn("vs anterior", format="percent",
                                                 help="Período vs período imediatamente anterior de mesma duração."),
            "yoy": st.column_config.NumberColumn("YoY", format="percent", help="Período vs mesmas datas do ano anterior."),
            "n_mes": st.column_config.NumberColumn(f"Mat. {rot_mes}", format="localized",
                                                   help="Matrículas no último mês fechado."),
            "mom_mes": st.column_config.NumberColumn(f"MoM {rot_mes}", format="percent",
                                                     help="Último mês fechado vs mês anterior."),
            "yoy_mes": st.column_config.NumberColumn(f"YoY {rot_mes}", format="percent",
                                                     help="Último mês fechado vs mesmo mês do ano anterior."),
            "tendencia": st.column_config.LineChartColumn("Últimos 12 meses", width="medium"),
            "cursos": st.column_config.NumberColumn("Cursos ativos", format="localized",
                                                    help="Cursos do parceiro conteudista com matrícula no período."),
            "mat_curso": st.column_config.NumberColumn("Matr./curso", format="localized"),
            "pessoas": st.column_config.NumberColumn("Pessoas", format="localized"),
            "alcance": st.column_config.NumberColumn("Alunos/100 mil hab.", format="%.1f",
                                                     help="Pessoas distintas com UF informada ÷ população (IBGE) × 100 mil."),
            "municipios": st.column_config.NumberColumn("Municípios", format="localized",
                                                        help="Municípios com ao menos um aluno."),
            "estreia": st.column_config.DateColumn("1ª matrícula", format="DD/MM/YYYY",
                                                   help="Primeira matrícula do parceiro conteudista na história da Escola."),
            **pct_col,
        })
    nc.explicar("ct_ranking")
    st.download_button("Baixar ranking (CSV)", nc.csv_download(vis.drop(columns=["tendencia", "rotulo"])), f"conteudistas_{f.inicio:%Y%m%d}_{f.fim:%Y%m%d}.csv",
                       icon=":material/download:")

# ----------------------------------------------------------------------------- volume e crescimento
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Maiores parceiros conteudistas")
    top = rk.head(15).assign(share_txt=lambda d: d.share.map(nc.pct), var_txt=lambda d: d.yoy.map(lambda v: nc.pct(v, sinal=True)))
    nc.grafico(nc.barras_h(top, "rotulo", "mat", "Matrículas no período", max_label=300,
                           tooltip_extra=[alt.Tooltip("share_txt:N", title="Participação"),
                                          alt.Tooltip("var_txt:N", title="YoY")]),
               "Quinze parceiros conteudistas com mais matrículas no período", altura=440, key="ct_top")
with b, st.container(border=True, height="stretch"):
    st.subheader("Volume × crescimento")
    disp = rk[(rk.n_ano_ant >= 100) & rk.yoy.notna()].head(40).copy()
    if disp.empty:
        st.caption("Sem parceiros conteudistas com base de comparação no ano anterior.")
    else:
        disp["yoy_vis"] = disp.yoy.clip(upper=3)
        disp["mat_txt"], disp["yoy_txt"] = disp.mat.map(nc.n), disp.yoy.map(lambda v: nc.pct(v, sinal=True))
        yoy_plat = nc.variacao(rk.mat.sum(), rk.n_ano_ant.sum())
        eixo_x = alt.X("mat:Q", title="Matrículas no período (escala log)", scale=alt.Scale(type="log"),
                       axis=alt.Axis(format="~s"))
        pontos = alt.Chart(disp).mark_circle(opacity=0.75, stroke="white", strokeWidth=1, color=nc.TEAL).encode(
            x=eixo_x, y=alt.Y("yoy_vis:Q", title="Variação YoY", axis=alt.Axis(format="+.0%")),
            size=alt.Size("cursos:Q", title="Cursos ativos", scale=alt.Scale(range=[40, 700])),
            tooltip=[alt.Tooltip("conteudista:N", title="Parceiro Conteudista"), alt.Tooltip("mat_txt:N", title="Matrículas"),
                     alt.Tooltip("yoy_txt:N", title="YoY"), alt.Tooltip("cursos:Q", title="Cursos ativos")])
        # rótulos só nos 6 maiores; os da metade direita (escala log) ficam à esquerda do ponto, para não
        # sair do gráfico
        lab = disp.head(8).copy()
        # evita rótulos sobrepostos: descarta o rótulo de um ponto muito próximo de outro já rotulado
        lx, ly, manter = np.log10(lab.mat.to_numpy()), lab.yoy_vis.to_numpy(), []
        faixa_y = max(float(disp.yoy_vis.max() - disp.yoy_vis.min()), 0.01)
        for i in range(len(lab)):
            if all(abs(lx[i] - lx[k]) > 0.25 or abs(ly[i] - ly[k]) / faixa_y > 0.05 for k in manter):
                manter.append(i)
        lab = lab.iloc[manter[:6]]
        lab["rotulo_curto"] = lab.rotulo.map(lambda s: s if len(s) <= 24 else s[:23] + "…")
        meio = np.sqrt(disp.mat.min() * disp.mat.max())
        rotulos = [alt.Chart(lab[lado]).mark_text(align=alinha, dx=dx, fontSize=11, opacity=0.85).encode(
            x=eixo_x, y="yoy_vis:Q", text="rotulo_curto:N")
            for lado, alinha, dx in [(lab.mat < meio, "left", 9), (lab.mat >= meio, "right", -11)]]
        zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=nc.CINZA).encode(y="y:Q")
        camadas = [zero, pontos, *rotulos]
        if yoy_plat is not None:
            camadas.insert(1, alt.Chart(pd.DataFrame({"y": [yoy_plat]})).mark_rule(color=nc.CINZA, strokeDash=[5, 4])
                           .encode(y="y:Q"))
        nc.grafico(alt.layer(*camadas), "Matrículas no período e variação YoY dos 40 maiores parceiros conteudistas",
                   altura=440, key="ct_dispersao")
        if yoy_plat is not None:
            st.caption(f"Linha tracejada: variação YoY da plataforma ({nc.pct(yoy_plat, sinal=True)}). "
                       "Variações acima de +300% aparecem no topo do gráfico.")

# ----------------------------------------------------------------------------- concentração no tempo
with st.container(border=True):
    st.subheader("Participação dos maiores parceiros conteudistas ao longo dos anos")
    principais = rk.conteudista.head(6).tolist()
    wt, pt = f.where(periodo=False)
    anual = nc.q(f"SELECT ano, {CHAVE} AS conteudista, count(*) AS n FROM matriculas {wt} GROUP BY 1, 2", pt)
    anual = anual[anual.ano >= 2018]
    anual["grupo"] = anual.conteudista.where(anual.conteudista.isin(principais), "Outros")
    anual = anual.groupby(["ano", "grupo"], as_index=False).n.sum()
    anual["share"] = anual.n / anual.groupby("ano").n.transform("sum")
    anual["share_txt"], anual["n_txt"] = anual.share.map(nc.pct), anual.n.map(nc.n)
    anual["ordem"] = anual.grupo.map({g: i for i, g in enumerate(principais + ["Outros"])})
    curtos = {g: (g if len(g) <= 40 else g[:38] + "…") for g in principais}
    anual["grupo_rot"] = anual.grupo.map(lambda g: curtos.get(g, g))
    dominio = [curtos[g] for g in principais] + ["Outros"]
    cores = ["#008F8A", "#F47230", "#6A4CE2", "#F2A600", "#EE7FAC", "#257DE0"][:len(principais)] + ["#C9CED3"]
    ch = alt.Chart(anual).mark_bar(stroke="white", strokeWidth=1).encode(
        x=alt.X("ano:O", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("share:Q", title="Participação nas matrículas do ano", stack="normalize", axis=alt.Axis(format=".0%")),
        color=alt.Color("grupo_rot:N", scale=alt.Scale(domain=dominio, range=cores), title=None,
                        legend=alt.Legend(columns=3, labelLimit=260)),
        order=alt.Order("ordem:Q"),
        tooltip=[alt.Tooltip("ano:O", title="Ano"), alt.Tooltip("grupo:N", title="Parceiro Conteudista"),
                 alt.Tooltip("n_txt:N", title="Matrículas"), alt.Tooltip("share_txt:N", title="Participação")])
    nc.grafico(ch, "Participação anual dos seis maiores parceiros conteudistas do período nas matrículas", altura=330,
               key="ct_concentracao")
    st.caption(f"Os seis maiores do período selecionado; o ano de {ultimo.year} vai até {ultimo:%d/%m}. "
               "Os demais filtros da barra lateral valem; o período não, para mostrar a série desde 2018.")

# ----------------------------------------------------------------------------- perfil e penetração
INDICADORES = [("pct_fem", "Mulheres"), ("pct_negros", "Pretos e pardos"), ("pct_interior", "Interior"),
               ("pct_nne", "Norte/Nordeste"), ("pct_q12", "Munic. mais pobres"), ("pct_serv", "Servidores"),
               ("pct_novos", "Novos alunos"),
               ("tx_conc", "Conclusão")]
top15 = rk[rk.mat >= minimo].head(15)
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Perfil do público alcançado")
    if top15.empty:
        st.caption(f"Nenhum parceiro conteudista com pelo menos {nc.n(minimo)} matrículas no período.")
    else:
        longo = top15.melt(id_vars=["conteudista", "rotulo", "mat"], value_vars=[c for c, _ in INDICADORES],
                           var_name="ind", value_name="valor")
        longo["indicador"] = longo.ind.map(dict(INDICADORES))
        longo["media"] = longo.ind.map(lambda c: plat[c])
        longo["dif"] = (longo.valor - longo.media) * 100
        longo["dif_vis"] = longo.dif.clip(-20, 20)
        longo["txt"] = longo.valor.map(lambda v: nc.pct(v, 0))
        longo["dif_txt"], longo["media_txt"] = longo.dif.map(lambda v: nc.pp(v / 100)), longo.media.map(nc.pct)
        ordem_linhas = top15.rotulo.tolist()
        ordem_cols = [t for _, t in INDICADORES]
        base = alt.Chart(longo).encode(
            x=alt.X("indicador:N", sort=ordem_cols, title=None, axis=alt.Axis(orient="top", labelAngle=0, labelLimit=90, grid=False)),
            y=alt.Y("rotulo:N", sort=ordem_linhas, title=None, axis=alt.Axis(labelLimit=230, grid=False)))
        cel = base.mark_rect(stroke="white", strokeWidth=2, cornerRadius=3).encode(
            color=alt.Color("dif_vis:Q", title="Diferença vs plataforma (p.p.)",
                            scale=nc.escala_divergente(-20, 0, 20),
                            legend=alt.Legend(orient="bottom", gradientLength=240, titleLimit=400)),
            tooltip=[alt.Tooltip("conteudista:N", title="Parceiro Conteudista"), alt.Tooltip("indicador:N", title="Indicador"),
                     alt.Tooltip("txt:N", title="Valor"), alt.Tooltip("media_txt:N", title="Plataforma"),
                     alt.Tooltip("dif_txt:N", title="Diferença")])
        txt = base.mark_text(fontSize=11).encode(
            text="txt:N", color=alt.condition("abs(datum.dif_vis) > 13", alt.value("white"), alt.value("#1F2937")))
        nc.grafico(cel + txt, "Perfil do público dos 15 maiores parceiros conteudistas comparado à média da plataforma",
                   altura=470, key="ct_perfil")
with b, st.container(border=True, height="stretch"):
    st.subheader("Penetração por região")
    if not top15.empty:
        wr, pr = f.where(extra="regiao IS NOT NULL")
        reg = nc.q(f"""SELECT {CHAVE} AS conteudista, regiao, count(DISTINCT codigo_pessoa) AS pessoas
                       FROM matriculas {wr} GROUP BY 1, 2""", pr)
        popr = nc.q("SELECT regiao, sum(populacao)::DOUBLE AS habitantes FROM ibge_uf GROUP BY 1")
        reg = reg[reg.conteudista.isin(top15.conteudista)].merge(popr, on="regiao")
        reg["fatia"] = reg.pessoas / reg.groupby("conteudista").pessoas.transform("sum")
        reg["fatia_pop"] = reg.habitantes / popr.habitantes.sum()
        reg["indice"] = reg.fatia / reg.fatia_pop * 100
        reg["indice_vis"] = reg.indice.clip(0, 200)
        reg = reg.merge(top15[["conteudista", "rotulo"]], on="conteudista")
        reg["txt"] = reg.indice.map(lambda v: nc.n(v))
        reg["fatia_txt"], reg["pop_txt"] = reg.fatia.map(nc.pct), reg.fatia_pop.map(nc.pct)
        regioes = ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"]
        base = alt.Chart(reg).encode(
            x=alt.X("regiao:N", sort=regioes, title=None, axis=alt.Axis(orient="top", labelAngle=0, grid=False)),
            y=alt.Y("rotulo:N", sort=top15.rotulo.tolist(), title=None, axis=alt.Axis(labelLimit=230, grid=False)))
        cel = base.mark_rect(stroke="white", strokeWidth=2, cornerRadius=3).encode(
            color=alt.Color("indice_vis:Q", title="Índice (100 = proporcional à população)",
                            scale=nc.escala_divergente(0, 100, 200),
                            legend=alt.Legend(orient="bottom", gradientLength=240, titleLimit=400)),
            tooltip=[alt.Tooltip("conteudista:N", title="Parceiro Conteudista"), alt.Tooltip("regiao:N", title="Região"),
                     alt.Tooltip("fatia_txt:N", title="% dos alunos do parceiro conteudista"),
                     alt.Tooltip("pop_txt:N", title="% da população"), alt.Tooltip("txt:N", title="Índice")])
        txt = base.mark_text(fontSize=11).encode(
            text="txt:N", color=alt.condition("abs(datum.indice_vis - 100) > 65", alt.value("white"), alt.value("#1F2937")))
        nc.grafico(cel + txt, "Índice de representatividade regional dos alunos dos 15 maiores parceiros conteudistas",
                   altura=470, key="ct_regioes")

# ----------------------------------------------------------------------------- detalhe
st.subheader(":material/handshake: Detalhe do parceiro conteudista")
c_sel, c_pdf = st.columns([4, 1], vertical_alignment="bottom")
sel = c_sel.selectbox("Parceiro Conteudista", rk.conteudista.tolist(), key="ct_sel",
                      format_func=lambda c: f"{c} ({nc.compacto(rk.set_index('conteudista').mat[c])} matrículas)")
r = rk.set_index("conteudista").loc[sel]

# cursos do conteudista (período atual e anterior), com os dados do catálogo (eixos e avaliação)
cat_info = nc.cursos(nc.versao_db())
com_catalogo = "eixos_lista" in cat_info.columns
wc, pc = f.where(periodo=(ant_ini, f.fim), extra=f"{CHAVE} = ?")
cc = nc.q(f"""SELECT cod_curso, arg_max(nome_curso, dt_matricula) AS curso,
                     count(*) FILTER (WHERE dia_matricula >= ?) AS mat,
                     count(*) FILTER (WHERE dia_matricula < ?) AS mat_ant,
                     avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA} AND dia_matricula >= ?) AS tx_conc
              FROM matriculas {wc} GROUP BY 1""", [f.inicio] * 3 + pc + [sel])
cc = cc[cc.mat > 0].sort_values("mat", ascending=False)
if com_catalogo:
    cc = cc.merge(cat_info[["cod_curso", "id_catalogo", "avaliacao_media", "avaliacoes"]], on="cod_curso", how="left")
    nota = cnt.avaliacao_media(cc)
    nota_plat = cnt.avaliacao_media(cat_info)
else:
    cc["avaliacao_media"] = np.nan
    nota = nota_plat = {"media": np.nan, "avaliacoes": 0, "cursos": 0}

with st.grid(6, gap="small"):
    st.metric("Matrículas no período", nc.compacto(r.mat), None if pd.isna(r["var"]) else nc.pct(r["var"], sinal=True),
              delta_description="vs período anterior", border=True, height="stretch")
    st.metric("YoY do período", nc.pct(r.yoy, sinal=True) if pd.notna(r.yoy) else "—", border=True, height="stretch",
              help="Período vs mesmas datas do ano anterior.")
    st.metric(f"MoM {rot_mes}", nc.pct(r.mom_mes, sinal=True) if pd.notna(r.mom_mes) else "—",
              None if pd.isna(r.yoy_mes) else f"YoY {nc.pct(r.yoy_mes, sinal=True)}", delta_color="off",
              border=True, height="stretch", help="Último mês fechado vs mês anterior (e, abaixo, vs mesmo mês do ano anterior).")
    st.metric("Taxa de conclusão", nc.pct(r.tx_conc),
              None if pd.isna(r.tx_conc) or pd.isna(plat.tx_conc) else nc.pp(r.tx_conc - plat.tx_conc),
              delta_description="vs plataforma", border=True, height="stretch")
    st.metric("Alunos por 100 mil hab.", nc.n(r.alcance, 1), border=True, height="stretch",
              help="Pessoas distintas com UF informada ÷ população do recorte (IBGE) × 100 mil.")
    dif_nota = nota["media"] - nota_plat["media"]
    st.metric("Avaliação dos cursos", "—" if pd.isna(nota["media"]) else f"{nc.n(nota['media'], 2)} / 5",
              None if pd.isna(dif_nota) else ("+" if dif_nota >= 0 else "") + nc.n(dif_nota, 2),
              delta_description=f"vs plataforma ({nc.n(nota_plat['media'], 2)})", border=True, height="stretch",
              help=f"Média de todas as notas (1 a 5) dadas pelos alunos aos cursos do parceiro conteudista com matrícula no "
                   f"período: {nc.n(nota['avaliacoes'])} avaliações em {nc.n(nota['cursos'])} cursos do catálogo. "
                   f"A plataforma é a média de todas as avaliações do catálogo ({nc.n(nota_plat['avaliacoes'])}). "
                   "As notas são acumuladas desde o lançamento de cada curso (não dependem do período).")

nc.bloco_comparacoes(f, "ct", extra=f"{CHAVE} = ?", extra_params=[sel], titulo=f"YoY e MoM · {sel}")

# perfil dos alunos (o mesmo do PDF) e eixos temáticos dos cursos
PERFIL = [("Mulheres", "pct_fem"), ("Pretos e pardos", "pct_negros"), ("Moram no interior", "pct_interior"),
          ("Norte e Nordeste", "pct_nne"), ("Menor PIB per capita", "pct_q12"),
          ("Servidores públicos", "pct_serv"), ("Executivo Federal", "pct_espl")]
perfil = [(rotulo, r[c], plat[c]) for rotulo, c in PERFIL]
a, b = st.columns([1, 1])
with a, st.container(border=True, height="stretch"):
    st.markdown("**Quem são os alunos** · % das matrículas")
    pf = pd.DataFrame(perfil, columns=["ind", "valor", "media"])
    pf["serie_c"], pf["serie_p"] = "Este parceiro conteudista", "Média da Escola"
    pf["txt"] = [f"{nc.pct(v, 0)}  ({nc.pp(v - m, 0)})" if pd.notna(v) and pd.notna(m) else nc.pct(v, 0)
                 for v, m in zip(pf.valor, pf.media, strict=True)]
    pf["v_txt"], pf["m_txt"] = pf.valor.map(nc.pct), pf.media.map(nc.pct)
    pf["dif_txt"] = (pf.valor - pf.media).map(nc.pp)
    pf["x0"], pf["x1"], pf["xt"] = 0.0, 1.0, 1.0
    cores = alt.Scale(domain=["Este parceiro conteudista", "Média da Escola"], range=[nc.TEAL, "#1F2937"])
    y = alt.Y("ind:N", sort=[t for t, _ in PERFIL], title=None, axis=alt.Axis(labelLimit=160, grid=False))
    escala = alt.Scale(domain=[0, 1.32], nice=False)
    x = alt.X("valor:Q", title=None, scale=escala,
              axis=alt.Axis(format=".0%", values=[0, 0.25, 0.5, 0.75, 1], grid=False))
    tip = [alt.Tooltip("ind:N", title="Indicador"), alt.Tooltip("v_txt:N", title="Este parceiro conteudista"),
           alt.Tooltip("m_txt:N", title="Média da Escola"), alt.Tooltip("dif_txt:N", title="Diferença")]
    base = alt.Chart(pf).encode(y=y)
    trilho = base.mark_rule(color="#E5E7EB", strokeWidth=3).encode(x=alt.X("x0:Q", scale=escala), x2="x1:Q")
    media = base.mark_tick(thickness=2.5, size=20).encode(
        x=alt.X("media:Q", scale=escala), color=alt.Color("serie_p:N", scale=cores, title=None,
                                                         legend=alt.Legend(orient="bottom")), tooltip=tip)
    ponto = base.mark_circle(size=150, opacity=1, stroke="white", strokeWidth=1.5).encode(
        x=x, color=alt.Color("serie_c:N", scale=cores, title=None), tooltip=tip)
    rotulos = base.mark_text(align="left", dx=10, fontSize=11, color="#1F2937").encode(
        x=alt.X("xt:Q", scale=escala), text="txt:N")
    nc.grafico(trilho + media + ponto + rotulos,
               f"Perfil dos alunos de {sel} comparado à média da Escola", altura=330, key="ct_quem")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Principais eixos temáticos** · % das matrículas em cursos do catálogo")
    if not com_catalogo:
        st.caption("Catálogo de cursos indisponível nesta base.")
    else:
        wp, pp_ = f.where()
        mat_plat = nc.q(f"SELECT cod_curso, count(*) AS mat FROM matriculas {wp} GROUP BY 1", pp_)
        ex_c, no_cat, tot = cnt.fatias_por_eixo(cc[["cod_curso", "mat"]], cat_info)
        ex_p, _, _ = cnt.fatias_por_eixo(mat_plat, cat_info)
        if ex_c.empty:
            st.caption("Nenhum curso do parceiro conteudista no período está no catálogo público, que é a fonte dos eixos.")
        else:
            nc.barras_comparadas(cnt.comparar_eixos(ex_c, ex_p, top=8), "Eixo temático", "ct_eixos",
                                 rotulo="Este parceiro conteudista", rotulo_n="Matrículas do parceiro conteudista",
                                 rotulo_ref="Escola", valores=True, max_label=230)
            st.caption(f"{nc.pct(no_cat / tot)} das matrículas do parceiro conteudista no período são de cursos do catálogo; "
                       "um curso pode ter mais de um eixo, por isso as fatias somam mais de 100%.")

# servidores públicos: esfera (frente à Escola) e instituições que mais fazem os cursos
SERVIDOR = "vinculo = 'Servidor público'"
ESFERAS = ["Federal", "Estadual", "Municipal", "Não informada"]
ws_c, ps_c = f.where(extra=f"{CHAVE} = ? AND {SERVIDOR}")
ws_p, ps_p = f.where(extra=SERVIDOR)
SQL_ESFERA = "SELECT coalesce(esfera, 'Não informada') AS cat, count(*) AS n FROM matriculas {w} GROUP BY 1"
esf_c = nc.q(SQL_ESFERA.format(w=ws_c), ps_c + [sel])
esf_p = nc.q(SQL_ESFERA.format(w=ws_p), ps_p)
serv_total = float(esf_c.n.sum()) if len(esf_c) else 0.0
a, b = st.columns([1, 1])
with a, st.container(border=True, height="stretch"):
    st.markdown("**Servidores públicos por esfera** · % das matrículas de servidores")
    if serv_total == 0:
        st.caption("Nenhuma matrícula de servidor público nos cursos do parceiro conteudista no período.")
    else:
        d = (esf_c.rename(columns={"n": "n_c"})
             .merge(esf_p.rename(columns={"n": "n_p"}), on="cat", how="outer").fillna(0))
        d["pct_c"], d["pct_p"] = d.n_c / d.n_c.sum(), d.n_p / max(d.n_p.sum(), 1)
        nc.barras_comparadas(d, "Esfera", "ct_esferas", ordem=[e for e in ESFERAS if e in set(d.cat)],
                             rotulo="Este parceiro conteudista", rotulo_n="Matrículas de servidores",
                             rotulo_ref="Escola", valores=True)
        st.caption(f"**{nc.pct(r.pct_serv)}** das matrículas do parceiro conteudista no período são de servidores "
                   f"públicos (Escola: {nc.pct(plat.pct_serv)}) e **{nc.pct(r.pct_espl)}** do Executivo Federal "
                   f"(Escola: {nc.pct(plat.pct_espl)}).")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Instituições dos servidores que mais fazem os cursos**")
    wi, pi = f.where(extra=f"{CHAVE} = ? AND {SERVIDOR} AND instituicao IS NOT NULL")
    inst = nc.q(f"""SELECT instituicao, mode(esfera) AS esfera, count(*) AS n FROM matriculas {wi}
                    GROUP BY 1 ORDER BY n DESC, instituicao LIMIT 10""", pi + [sel])
    if inst.empty:
        st.caption("Sem instituição informada pelos servidores no período.")
    else:
        inst["pct"] = inst.n / serv_total
        st.dataframe(inst, hide_index=True, key="ct_instituicoes", alt=f"Instituições dos servidores nos cursos de {sel}",
                     column_config={"instituicao": st.column_config.TextColumn("Instituição", width="large"),
                                    "esfera": "Esfera",
                                    "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                    "pct": st.column_config.ProgressColumn("% dos servidores", format="percent",
                                                                           min_value=0, max_value=float(inst.pct.max()))})
        nc.explicar("ct_instituicoes")

a, b = st.columns([1, 1])
with a, st.container(border=True, height="stretch"):
    st.markdown("**Alunos por 100 mil habitantes, por UF**")
    wu, pu = f.where(extra=f"{CHAVE} = ?")
    # pessoas por UF no SQL; população juntada no pandas (evita ambiguidade de colunas com os filtros)
    uf = nc.q(f"""SELECT uf_pessoa AS uf, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {wu}
                  GROUP BY 1""", pu + [sel])
    uf = uf.merge(nc.q("SELECT uf, cod_uf, uf_nome, populacao::DOUBLE AS habitantes FROM ibge_uf"), on="uf")
    uf["alcance"] = uf.pes / uf.habitantes * 1e5
    if uf.empty:
        st.caption("Sem alunos com UF informada.")
    else:
        uf["alc_txt"], uf["pes_txt"] = uf.alcance.map(lambda v: nc.n(v, 1)), uf.pes.map(nc.n)
        nc.grafico(nc.mapa(uf, "cod_uf", "alcance", "Alunos/100 mil hab.", teto=nc.teto_extremo(uf.alcance),
                           formato=",.1f", tooltip=[("uf_nome", "UF"), ("alc_txt", "Alunos/100 mil hab."),
                                                    ("pes_txt", "Alunos")]),
                   f"Mapa de penetração por UF dos cursos de {sel}", altura=400, key="ct_mapa")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Cursos do parceiro conteudista no período**")
    cc["var"] = cc.mat / cc.mat_ant.where(cc.mat_ant > 0) - 1
    cc["share"] = cc.mat / cc.mat.sum()
    st.dataframe(cc, hide_index=True, height=400, key="ct_cursos_tab", alt=f"Cursos de {sel} no período",
                 column_order=["curso", "mat", "share", "var", "tx_conc", "avaliacao_media"],
                 column_config={"curso": st.column_config.TextColumn("Curso", width="large"),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "share": st.column_config.ProgressColumn("Fatia", format="percent", min_value=0,
                                                                         max_value=float(cc.share.max()) if len(cc) else 1.0),
                                "var": st.column_config.NumberColumn("vs anterior", format="percent"),
                                "tx_conc": st.column_config.NumberColumn("Conclusão", format="percent"),
                                "avaliacao_media": st.column_config.NumberColumn(
                                    "Avaliação", format="%.2f", help="Nota média dos alunos (1 a 5), do catálogo.")})
    nc.explicar("ct_cursos")

# ----------------------------------------------------------------------------- PDF para o conteudista
# Números calculados aqui (consultas com cache); o PDF só é montado quando o botão é clicado.
w_sel, p_sel = f.where(extra=f"{CHAVE} = ?")
conclusoes = nc.q1(f"SELECT count(*) FILTER (WHERE concluiu) AS c FROM matriculas {w_sel}", p_sel + [sel]).c
m24_ini = (pd.Timestamp(mes.atual[1]).replace(day=1) - pd.DateOffset(months=23)).date()
wm, pm = f.where(periodo=(m24_ini, mes.atual[1]), extra=f"{CHAVE} = ?")
m24 = nc.q(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n FROM matriculas {wm}
               GROUP BY 1""", pm + [sel])
m24["m"] = pd.to_datetime(m24.m)
m24 = (m24.set_index("m").reindex(pd.date_range(m24_ini, mes.atual[1], freq="MS"), fill_value=0)
       .rename_axis("m").reset_index())
wh, ph = f.where(periodo=False, extra=f"{CHAVE} = ?")
hist = nc.q1(f"""SELECT min(dia_matricula) AS estreia, count(*) AS mat, count(DISTINCT codigo_pessoa) AS pessoas,
                        count(*) FILTER (WHERE concluiu) AS conclusoes FROM matriculas {wh}""", ph + [sel])
dados_pdf = {
    "nome": sel, "periodo_txt": f"{f.inicio:%d/%m/%Y} a {f.fim:%d/%m/%Y}", "filtros_txt": f.descricao(),
    "ultimo_dia": ultimo, "mat": r.mat, "share": r.share, "pos": int(r.pos), "total_conteudistas": len(rk),
    "pessoas": r.pessoas, "pct_novos": r.pct_novos, "conclusoes": conclusoes, "tx_conc": r.tx_conc,
    "tx_conc_plat": plat.tx_conc, "municipios": r.municipios, "cursos": r.cursos, "yoy": r.yoy,
    "mensal": m24, "cursos_tab": cc[["curso", "mat"]], "uf": uf[["cod_uf", "uf", "alcance"]], "malha": nc._malha("uf"),
    "perfil": perfil,
    "historico": {"estreia": hist.estreia, "mat": hist.mat, "pessoas": hist.pessoas, "conclusoes": hist.conclusoes},
}


def _cursos_do_parceiro() -> tuple[pd.DataFrame, int, int]:
    """Todos os cursos do parceiro, com concluintes no recorte e a posição entre todos os cursos da Escola (para
    comparar com a Escola inteira, ignora os filtros de conteúdo: parceiro, curso, temática e eixo)."""
    wt, pt = f.where(ignorar=("conteudistas", "cursos", "tematicas", "eixos"))
    escola = nc.q(f"""SELECT cod_curso, count(DISTINCT codigo_pessoa) FILTER (WHERE concluiu) AS concluintes
                      FROM matriculas {wt} GROUP BY 1""", pt)
    proprios = cat_info[cat_info.conteudista.fillna("(sem conteudista)") == sel]
    proprios = proprios.reindex(columns=["cod_curso", "nome_curso", "data_lancamento", "primeira_matricula",
                                         "avaliacao_media", "avaliacoes", "no_catalogo"])
    return cnt.lista_de_cursos(proprios, escola)


def _gerar_pdf(dados=dados_pdf) -> bytes:
    lista, total, omitidos = _cursos_do_parceiro()
    return rel.pdf_conteudista({**dados, "gerado_em": dt.datetime.now(), "cursos_lista": lista,
                                "total_cursos_escola": total, "cursos_omitidos": omitidos})


c_pdf.download_button("Exportar PDF", _gerar_pdf, file_name=rel.nome_arquivo(sel, ultimo), mime="application/pdf",
                      icon=":material/picture_as_pdf:", key="ct_pdf", width="stretch", on_click="ignore",
                      help="Relatório para enviar ao parceiro conteudista: uma página com os principais números do período, "
                           "evolução mensal, cursos, alcance por UF, perfil dos alunos e trajetória na Escola e, no "
                           "fim, a tabela de todos os cursos do parceiro (lançamento, concluintes, posição na Escola "
                           "e nota). "
                           "Respeita os filtros da barra lateral (listados no rodapé).")
