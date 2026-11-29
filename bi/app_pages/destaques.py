"""Quem está acima/abaixo da média histórica, os 10 cursos mais procurados ao longo do tempo, novos cursos,
alertas e quem subiu no ranking."""
import datetime as dt

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import analise_curso as ac
import nucleo as nc

f = nc.filtros()
st.caption(":material/filter_alt: Filtros aplicados exceto o período, que define apenas a **data de referência** "
           f"(fim da janela recente: {f.fim:%d/%m/%Y}). "
           + (f"Recorte: {f.descricao().split(' · ', 1)[1]}" if f.tem_recorte() else ""))

with st.container(border=True):
    c = st.columns([1.3, 1.3, 1, 1], vertical_alignment="bottom")
    dim = c[0].segmented_control("Analisar", ["Curso", "Temática", "Conteudista", "UF"], default="Curso",
                                 key="dq_dim", required=True)
    janela = c[1].segmented_control("Janela recente (dias)", [7, 14, 30, 90], default=30, key="dq_janela", required=True)
    minimo = c[2].number_input("Mínimo/semana", 1, 5000, 20 if dim == "Curso" else 50, step=5, key=f"dq_min_{dim}",
                               help="Ignora itens com menos que isso de matrículas por semana (na base e na janela).")
    sens = c[3].selectbox("Sensibilidade", ["Alta", "Normal", "Baixa"], index=1, key="dq_sens",
                          help="Quão forte precisa ser o desvio para classificar como alta/queda.")
z_lim, idx_lim = {"Alta": (2.0, 0.20), "Normal": (2.5, 0.30), "Baixa": (3.5, 0.50)}[sens]

ref = f.fim
rec_ini = ref - dt.timedelta(days=janela - 1)
base_ini, base_fim = rec_ini - dt.timedelta(days=364), rec_ini - dt.timedelta(days=1)
prev_ini, prev_fim = rec_ini - dt.timedelta(days=janela), rec_ini - dt.timedelta(days=1)
aa_ini, aa_fim = rec_ini - dt.timedelta(days=364), ref - dt.timedelta(days=364)   # mesmas semanas, 1 ano antes
k_sem = janela / 7

col = {"Curso": "cod_curso", "Temática": "coalesce(tematica, '(sem temática)')",
       "Conteudista": "coalesce(conteudista, '(sem conteudista)')", "UF": "coalesce(uf_pessoa, '(sem UF)')"}[dim]
w, p = f.where(periodo=(base_ini, ref))
dados = nc.q(f"""
WITH m AS (SELECT {col} AS item, dia_matricula FROM matriculas {w}),
semanal AS (
    SELECT item, datediff('day', ?, dia_matricula) // 7 AS sem, count(*) AS c
    FROM m WHERE dia_matricula <= ? GROUP BY ALL),
var AS (SELECT item, sum(c) AS s1, sum(c * c) AS s2 FROM semanal GROUP BY 1),
tot AS (
    SELECT item,
           count(*) FILTER (WHERE dia_matricula >= ?)                  AS rec,
           count(*) FILTER (WHERE dia_matricula BETWEEN ? AND ?)        AS prev,
           count(*) FILTER (WHERE dia_matricula BETWEEN ? AND ?)        AS aa,
           min(dia_matricula)                                           AS primeira_no_recorte
    FROM m GROUP BY 1)
SELECT t.*, coalesce(v.s1, 0) AS s1, coalesce(v.s2, 0) AS s2 FROM tot t LEFT JOIN var v USING (item)
""", p + [base_ini, base_fim, rec_ini, prev_ini, prev_fim, aa_ini, aa_fim])

# primeira matrícula do item na plataforma inteira (para saber há quantas semanas ele existe)
primeira = nc.q(f"SELECT {col} AS item, min(dia_matricula) AS primeira FROM matriculas GROUP BY 1")
dados = dados.merge(primeira, on="item", how="left")
dados["primeira"] = pd.to_datetime(dados.primeira)
inicio_ativo = dados.primeira.clip(lower=pd.Timestamp(base_ini))
dados["semanas_base"] = np.clip(np.ceil(((pd.Timestamp(base_fim) - inicio_ativo).dt.days + 1) / 7), 0, 52)

wb = dados.semanas_base.replace(0, np.nan)
dados["media_sem"] = dados.s1 / wb
dados["var_sem"] = ((dados.s2 - wb * dados.media_sem ** 2) / (wb - 1).clip(lower=1)).clip(lower=0)
dados["esperado"] = dados.media_sem * k_sem
desvio = np.sqrt(k_sem * np.maximum(dados.var_sem, dados.media_sem))  # variância semanal (mín. Poisson)
dados["z"] = (dados.rec - dados.esperado) / desvio.replace(0, np.nan)
dados["indice"] = dados.rec / dados.esperado.replace(0, np.nan)
dados["var_media"] = dados.indice - 1
dados["var_ano"] = dados.rec / dados.aa.replace(0, np.nan) - 1
dados["rec_sem"] = dados.rec / k_sem

novo = dados.semanas_base < 4
relevante = (dados.media_sem >= minimo) | (dados.rec_sem >= minimo)
dados["status"] = np.select(
    [novo, (dados.indice >= 1 + idx_lim) & (dados.z >= z_lim), (dados.indice <= 1 - idx_lim) & (dados.z <= -z_lim)],
    ["Novo", "Acima da média", "Abaixo da média"], "Dentro do normal")

# nomes e metadados
if dim == "Curso":
    dc = nc.cursos(nc.versao_db())[["cod_curso", "nome_curso", "tematica", "conteudista"]]
    dados = dados.merge(dc, left_on="item", right_on="cod_curso", how="left")
    dados["nome"] = dados.nome_curso
    insc = nc.q("SELECT cod_curso AS item, max(dt_fim_insc) AS insc_ate FROM matriculas GROUP BY 1")
    dados = dados.merge(insc, on="item", how="left")
else:
    dados["nome"] = dados.item

# sparkline: 26 semanas até a referência
sp_ini = ref - dt.timedelta(days=26 * 7 - 1)
w2, p2 = f.where(periodo=(sp_ini, ref))
sp = nc.q(f"""SELECT {col} AS item, datediff('day', ?, dia_matricula) // 7 AS s, count(*) AS c
              FROM matriculas {w2} GROUP BY ALL""", [sp_ini] + p2)
sp_mat = sp.pivot_table(index="item", columns="s", values="c", fill_value=0).reindex(columns=range(26), fill_value=0)
dados["tendencia"] = dados.item.map(lambda i: sp_mat.loc[i].tolist() if i in sp_mat.index else [0] * 26)

rel = dados[relevante & ~novo]
alta = rel[rel.status == "Acima da média"].sort_values("z", ascending=False)
queda = rel[rel.status == "Abaixo da média"].sort_values("z")
novos = dados[novo & (dados.rec > 0)].sort_values("rec", ascending=False)
parados = rel[(rel.rec == 0) & (rel.media_sem >= minimo)] if janela >= 14 else rel.iloc[0:0]

tot_rec, tot_esp = rel.rec.sum(), rel.esperado.sum()
with st.grid(5, gap="small"):
    st.metric("Ritmo geral vs média", nc.pct(nc.variacao(tot_rec, tot_esp), sinal=True), border=True, height="stretch",
              help=f"Matrículas na janela de {janela} dias comparadas à média das 52 semanas anteriores.")
    st.metric("Acima da média", nc.n(len(alta)), border=True, height="stretch", help=f"{dim}s com procura significativamente maior.")
    st.metric("Abaixo da média", nc.n(len(queda)), border=True, height="stretch", help=f"{dim}s com procura significativamente menor.")
    st.metric("Novos", nc.n(len(novos)), border=True, height="stretch", help="Começaram a receber matrículas há menos de 4 semanas.")
    st.metric("Sem matrículas na janela", nc.n(len(parados)), border=True, height="stretch",
              help="Tinham procura regular e não receberam nenhuma matrícula na janela recente.")
st.caption(f"Janela recente: {rec_ini:%d/%m/%Y} a {ref:%d/%m/%Y} · base: {base_ini:%d/%m/%Y} a {base_fim:%d/%m/%Y} "
           f"(52 semanas) · \"z\" mede quantos desvios-padrão a janela está acima/abaixo do normal daquele item.")

COLS = {
    "nome": st.column_config.TextColumn(dim, width="large", pinned=True),
    "rec": st.column_config.NumberColumn("Matrículas na janela", format="localized"),
    "esperado": st.column_config.NumberColumn("Esperado (média)", format="localized",
                                              help="Média semanal das 52 semanas anteriores × semanas da janela."),
    "var_media": st.column_config.NumberColumn("vs média", format="percent"),
    "var_ano": st.column_config.NumberColumn("vs ano anterior", format="percent",
                                             help="Mesmas semanas do ano anterior."),
    "z": st.column_config.NumberColumn("z", format="%.1f"),
    "tendencia": st.column_config.LineChartColumn("Últimas 26 semanas", width="medium"),
    "tematica": st.column_config.TextColumn("Temática"),
    "insc_ate": st.column_config.DateColumn("Inscrições até", format="DD/MM/YYYY",
                                            help="Maior data de fim de inscrição entre as turmas do curso."),
    "primeira": st.column_config.DateColumn("1ª matrícula", format="DD/MM/YYYY"),
    "media_sem": st.column_config.NumberColumn("Média/semana", format="%.0f"),
}


def tabela(df, cols, alt_txt, key, altura=None):
    cols = [c for c in cols if c in df.columns]
    st.dataframe(df[cols], hide_index=True, column_config=COLS, column_order=cols, alt=alt_txt, key=key,
                 height=altura or "auto")


a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader(":material/trending_up: Acima da média")
    if alta.empty:
        st.info("Nenhum item com procura significativamente acima do normal.", icon=":material/info:")
    else:
        tabela(alta.head(15), ["nome", "rec", "esperado", "var_media", "var_ano", "tendencia"],
               f"{dim}s com procura acima da média histórica", "dq_alta", 420)
    nc.explicar("dq_alta")
with b, st.container(border=True, height="stretch"):
    st.subheader(":material/trending_down: Abaixo da média")
    if queda.empty:
        st.info("Nenhum item com procura significativamente abaixo do normal.", icon=":material/info:")
    else:
        tabela(queda.head(15), ["nome", "rec", "esperado", "var_media", "var_ano", "tendencia", "insc_ate"],
               f"{dim}s com procura abaixo da média histórica", "dq_queda", 420)
        if dim == "Curso" and "insc_ate" in queda:
            fechados = (pd.to_datetime(queda.head(15).insc_ate) < pd.Timestamp(ref)).sum()
            if fechados:
                st.caption(f":material/lock: {fechados} destes cursos estão com o prazo de inscrição encerrado "
                           "(\"Inscrições até\" no passado): a queda pode ser só calendário de turma.")
    nc.explicar("dq_queda")

# ----------------------------------------------------------------------------- mapa de momento
with st.container(border=True):
    st.subheader("Mapa de momento")
    st.caption("Cada ponto é um item: à direita, mais volume na janela; acima da linha, procura maior que a média "
               "histórica. Os destaques dos dois lados estão coloridos.")
    sc = rel[rel.rec > 0].copy()
    sc["variacao"] = sc.var_media.clip(-1, 2)
    sc["rec_txt"], sc["var_txt"] = sc.rec.map(nc.n), sc.var_media.map(lambda v: nc.pct(v, sinal=True))
    sc["rotulo"] = sc.nome.fillna("").str.slice(0, 38)
    dom = ["Acima da média", "Abaixo da média", "Dentro do normal"]
    eixo_x = alt.X("rec:Q", scale=alt.Scale(type="log"), title="Matrículas na janela (escala log)",
                   axis=alt.Axis(format=",.0f"))
    eixo_y = alt.Y("variacao:Q", title="Variação vs média histórica (limitada a +200%)", axis=alt.Axis(format="+.0%"))
    pontos = alt.Chart(sc).mark_circle(size=70, stroke="white", strokeWidth=1).encode(
        x=eixo_x, y=eixo_y,
        color=alt.Color("status:N", scale=alt.Scale(domain=dom, range=[nc.ALTA, nc.QUEDA, nc.ESTAVEL]), title=None),
        opacity=alt.condition(alt.datum.status == "Dentro do normal", alt.value(0.35), alt.value(0.95)),
        tooltip=[alt.Tooltip("nome:N", title=dim), alt.Tooltip("rec_txt:N", title="Matrículas"),
                 alt.Tooltip("var_txt:N", title="vs média"), alt.Tooltip("z:Q", title="z", format=".1f")])
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(strokeDash=[4, 4], opacity=0.5).encode(y="y:Q")
    # rótulos só para os destaques de maior volume (espalhados no eixo X, evitam sobreposição)
    destaque = sc[sc.status != "Dentro do normal"]
    rotular = pd.concat([destaque[destaque.var_media > 0].nlargest(4, "rec"),
                         destaque[destaque.var_media < 0].nlargest(4, "rec")])
    # pontos no terço direito (em escala log) recebem o rótulo à esquerda, para não serem cortados
    if not sc.empty:
        lmin, lmax = np.log10(sc.rec.min()), np.log10(sc.rec.max())
        a_direita = np.log10(rotular.rec) > lmin + (lmax - lmin) * 0.66
    else:
        a_direita = pd.Series(dtype=bool)
    nomes_esq = alt.Chart(rotular[~a_direita]).mark_text(align="left", dx=7, fontSize=11).encode(
        x=eixo_x, y=eixo_y, text="rotulo:N")
    nomes_dir = alt.Chart(rotular[a_direita]).mark_text(align="right", dx=-7, fontSize=11).encode(
        x=eixo_x, y=eixo_y, text="rotulo:N")
    nc.grafico(zero + pontos + nomes_esq + nomes_dir, f"Volume e variação da procura por {dim.lower()}, com destaques",
               altura=420, key="dq_momento")

# ----------------------------------------------------------------------------- 10 maiores ao longo do tempo
with st.container(border=True):
    st.subheader(":material/stacked_line_chart: Os 10 cursos mais procurados ao longo do tempo")
    c = st.columns([1.7, 1.1, 1.1], vertical_alignment="bottom")
    horizonte = c[0].segmented_control("Horizonte", ["12 meses", "24 meses", "36 meses", "Toda a história"],
                                       default="24 meses", key="dq_top_horizonte", required=True,
                                       help="Os 10 cursos são os de mais matrículas neste horizonte, que termina no "
                                            "último mês fechado até a data de referência.")
    visao = c[1].segmented_control("Visão", ["Linhas", "Mapa de calor"], default="Linhas", key="dq_top_visao",
                                   required=True)
    escala = c[2].segmented_control("Escala", ["Comum", "Por curso"], default="Comum", key="dq_top_escala",
                                    required=True,
                                    help="Comum: todos na mesma escala (compara volumes). Por curso: cada curso na "
                                         "sua escala (compara o formato das curvas: picos, sazonalidade, tendência).")
    ref_ts = pd.Timestamp(ref)
    ultimo_mes = ref_ts.replace(day=1) if ref_ts.is_month_end else ref_ts.replace(day=1) - pd.DateOffset(months=1)
    fim_top = (ultimo_mes + pd.offsets.MonthEnd(0)).date()
    meses_h = {"12 meses": 12, "24 meses": 24, "36 meses": 36}.get(horizonte)
    ini_top = (ultimo_mes - pd.DateOffset(months=meses_h - 1)).date() if meses_h else dt.date(2000, 1, 1)
    wt, pt = f.where(periodo=(ini_top, fim_top))
    mt = nc.q(f"""SELECT cod_curso, date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n
                  FROM matriculas {wt} GROUP BY ALL""", pt)
    if mt.empty:
        st.info("Sem matrículas no horizonte escolhido.", icon=":material/info:")
    else:
        ordem10 = mt.groupby("cod_curso").n.sum().nlargest(10).index.tolist()
        nomes10 = nc.cursos(nc.versao_db()).set_index("cod_curso").nome_curso.reindex(ordem10).fillna("?")
        nomes10 = {c_: (n_ if len(n_) <= 62 else n_[:60] + "…") for c_, n_ in nomes10.items()}
        top = mt[mt.cod_curso.isin(ordem10)]
        fatia = top.n.sum() / mt.n.sum()
        st.caption(f"De {pd.Timestamp(mt.m.min()):%m/%Y} a {ultimo_mes:%m/%Y} (meses fechados). Os 10 cursos somam "
                   f"**{nc.pct(fatia)}** das matrículas do horizonte. Filtros da barra lateral valem, exceto o período.")
        x_m = alt.X("m:T", title=None, axis=alt.Axis(format="%b/%y", labelAngle=0, tickCount=6))
        if visao == "Linhas":
            d = ac.series_top(top, nomes10, ordem10, fundo=escala == "Comum")
            d["n_txt"] = d.n.map(nc.n)
            tip_t = [alt.Tooltip("serie:N", title="Curso"), alt.Tooltip("m:T", title="Mês", format="%m/%Y"),
                     alt.Tooltip("n_txt:N", title="Matrículas")]
            y_m = alt.Y("n:Q", title="Matrículas/mês", axis=alt.Axis(format=",.0f", tickCount=3))
            fundo = alt.Chart().mark_line(color="#D5DADD", strokeWidth=1).encode(
                x=x_m, y=y_m, detail="serie:N").transform_filter("datum.tipo == 'fundo'")
            linha = alt.Chart().mark_line(color=nc.TEAL, strokeWidth=2).encode(x=x_m, y=y_m).transform_filter(
                "datum.tipo == 'principal'")
            alvo = alt.Chart().mark_point(opacity=0, size=80).encode(x=x_m, y=y_m, tooltip=tip_t).transform_filter(
                "datum.tipo == 'principal'")
            paineis = [f"{i + 1}. {nomes10[c_]}" for i, c_ in enumerate(ordem10)]
            graf = alt.layer(fundo, linha, alvo, data=d).properties(width=440, height=110).facet(
                facet=alt.Facet("painel:N", sort=paineis, title=None,
                                header=alt.Header(labelFontSize=12, labelFontWeight="bold", labelAnchor="start",
                                                  labelLimit=440, labelPadding=4)),
                columns=2, spacing={"row": 18, "column": 28})
            if escala == "Por curso":
                graf = graf.resolve_scale(y="independent")
            nc.grafico(graf, "Matrículas mensais dos 10 cursos mais procurados, um quadro por curso", key="dq_top10")
        else:
            d = ac.series_top(top, nomes10, ordem10, fundo=False)
            d["pico"] = d.n / d.groupby("serie").n.transform("max").where(lambda s: s > 0)
            d["n_txt"], d["pico_txt"] = d.n.map(nc.n), d.pico.map(nc.pct)
            cor = ("pico:Q", "% do maior mês do curso", ".0%") if escala == "Por curso" else \
                ("n:Q", "Matrículas no mês", ",.0f")
            graf = alt.Chart(d).mark_rect(stroke="white", strokeWidth=1).encode(
                x=alt.X("yearmonth(m):O", title=None, axis=alt.Axis(format="%b/%y", labelAngle=-45, grid=False,
                                                                    labelOverlap=True)),
                y=alt.Y("serie:N", sort=[f"{i + 1}. {nomes10[c_]}" for i, c_ in enumerate(ordem10)], title=None,
                        axis=alt.Axis(labelLimit=360, grid=False)),
                color=alt.Color(cor[0], title=cor[1], scale=alt.Scale(scheme="teals"),
                                legend=alt.Legend(format=cor[2], orient="bottom", gradientLength=260)),
                tooltip=[alt.Tooltip("serie:N", title="Curso"), alt.Tooltip("m:T", title="Mês", format="%m/%Y"),
                         alt.Tooltip("n_txt:N", title="Matrículas"), alt.Tooltip("pico_txt:N", title="% do maior mês")])
            nc.grafico(graf, "Mapa de calor das matrículas mensais dos 10 cursos mais procurados", altura=330,
                       key="dq_top10_calor")
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        escolha = c1.selectbox("Abrir a análise de um destes cursos", ordem10, format_func=lambda c_: nomes10[c_],
                               key="dq_top_curso", label_visibility="collapsed")
        if c2.button("Analisar curso", icon=":material/query_stats:", key="dq_top_abrir", width="stretch"):
            st.session_state["_abrir_curso"] = escolha
            st.switch_page("app_pages/curso.py")

# ----------------------------------------------------------------------------- quem subiu no ranking
rk = rel[(rel.rec > 0) | (rel.prev > 0)].copy()
rk["pos"] = rk.rec.rank(ascending=False, method="min").astype(int)
rk["pos_ant"] = rk.prev.rank(ascending=False, method="min").astype(int)
rk["subiu"] = rk.pos_ant - rk.pos
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader(":material/arrow_upward: Mais subiram no ranking")
    st.caption(f"Entre os 50 primeiros da janela atual, comparados aos {janela} dias imediatamente anteriores.")
    sub = rk[rk.pos <= 50].sort_values("subiu", ascending=False).head(10)
    sub = sub.assign(mov=sub.apply(lambda r: f"{r.pos_ant}º → {r.pos}º", axis=1))
    st.dataframe(sub[["nome", "mov", "rec", "prev"]], hide_index=True, alt="Itens que mais subiram de posição",
                 column_config={"nome": COLS["nome"], "mov": "Posição", "rec": COLS["rec"],
                                "prev": st.column_config.NumberColumn("Janela anterior", format="localized")},
                 key="dq_subiu")
with b, st.container(border=True, height="stretch"):
    st.subheader(":material/arrow_downward: Mais caíram no ranking")
    st.caption("Entre os 50 primeiros da janela anterior.")
    des = rk[rk.pos_ant <= 50].sort_values("subiu").head(10)
    des = des.assign(mov=des.apply(lambda r: f"{r.pos_ant}º → {r.pos}º", axis=1))
    st.dataframe(des[["nome", "mov", "rec", "prev"]], hide_index=True, alt="Itens que mais caíram de posição",
                 column_config={"nome": COLS["nome"], "mov": "Posição", "rec": COLS["rec"],
                                "prev": st.column_config.NumberColumn("Janela anterior", format="localized")},
                 key="dq_caiu")

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader(":material/fiber_new: Novidades")
    if novos.empty:
        st.info("Nenhum item novo nas últimas 4 semanas.", icon=":material/info:")
    else:
        tabela(novos.head(15), ["nome", "primeira", "rec", "tendencia"], "Itens que começaram a receber matrículas recentemente", "dq_novos")
with b, st.container(border=True, height="stretch"):
    st.subheader(":material/notifications: Alertas: sem matrículas na janela")
    if parados.empty:
        st.success("Nenhum item com procura regular ficou sem matrículas.", icon=":material/check_circle:")
    else:
        tabela(parados.sort_values("media_sem", ascending=False), ["nome", "media_sem", "insc_ate", "tendencia"],
               "Itens que tinham procura regular e pararam de receber matrículas", "dq_parados")
        st.caption("Verifique se a turma foi encerrada, se o curso saiu do catálogo ou se há algum problema na página.")

with st.expander("Todos os itens (tabela completa)"):
    todas = dados[relevante].sort_values("rec", ascending=False)
    cols = ["nome", "status", "rec", "esperado", "var_media", "var_ano", "z", "tendencia"]
    st.dataframe(todas[cols], hide_index=True, column_config={**COLS, "status": "Situação"}, alt="Tabela completa",
                 key="dq_todas")
    st.download_button("Baixar CSV", todas.drop(columns=["tendencia"]).to_csv(index=False, sep=";", decimal=",")
                       .encode("utf-8-sig"), f"destaques_{dim.lower()}_{ref:%Y%m%d}.csv", icon=":material/download:")

with st.expander("Como os destaques são calculados"):
    st.markdown(f"""
- **Esperado**: média de matrículas por semana do item nas 52 semanas antes da janela (ou desde que ele começou,
  se for mais recente), multiplicada pelo tamanho da janela.
- **z**: diferença entre o observado e o esperado, dividida pela variabilidade normal do item (desvio-padrão das
  semanas). |z| ≥ {z_lim} significa que um desvio desse tamanho é raro para aquele item.
- **Acima/abaixo da média**: exige z além de ±{z_lim} **e** variação de pelo menos {idx_lim:.0%}, para não
  destacar cursos gigantes com variações pequenas nem cursos minúsculos com variações aleatórias.
- **vs ano anterior**: mesmas semanas de 52 semanas atrás, útil para separar sazonalidade (ex.: início de ano).
""")
