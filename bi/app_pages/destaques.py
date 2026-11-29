"""Quem está acima/abaixo da média histórica, novos cursos, alertas e quem subiu no ranking."""
import datetime as dt

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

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
