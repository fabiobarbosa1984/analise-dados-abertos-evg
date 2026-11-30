"""
Sumário executivo: visão de uma página para a direção.

Blocos: resultados do período (com comparação ao período anterior e ao mesmo período do ano anterior),
inclusão e alcance, destaques automáticos, quadro comparativo, comparações YoY/MoM, evolução, cursos, eixos temáticos,
penetração territorial (UF, capitais × interior, renda do município), gênero e raça/cor.
Todos os números respeitam os filtros da barra lateral.
"""
import datetime as dt

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

import nucleo as nc

f = nc.filtros()
v = nc.versao_db()
ant_ini, ant_fim = f.anterior()
aa_ini, aa_fim = f.ano_anterior()
st.caption(f":material/filter_alt: {f.descricao()}  ·  comparado a **{ant_ini:%d/%m/%Y}–{ant_fim:%d/%m/%Y}** "
           f"(período anterior) e **{aa_ini:%d/%m/%Y}–{aa_fim:%d/%m/%Y}** (ano anterior)")

ref = nc.referencia_populacional(f)
k, ka, ky = nc.indicadores(f, f.inicio, f.fim), nc.indicadores(f, ant_ini, ant_fim), nc.indicadores(f, aa_ini, aa_fim)
d, da, dy = nc.derivados(k, ref), nc.derivados(ka, ref), nc.derivados(ky, ref)
if not k.matriculas:
    st.info("Nenhuma matrícula com os filtros atuais.", icon=":material/info:")
    st.stop()
cursos_df = nc.cursos(v)
com_catalogo = "eixo_principal" in cursos_df.columns


def dv(a, b):
    """Delta relativo formatado para st.metric."""
    x = nc.variacao(a, b)
    return None if x is None else nc.pct(x, sinal=True)


def dpp(a, b):
    """Delta em pontos percentuais formatado para st.metric."""
    return None if a is None or b is None else nc.pp(a - b)


def yoy(a, b, pp=False):
    if pp:
        return f"vs ano anterior: {dpp(a, b) or '—'}"
    return f"vs ano anterior: {dv(a, b) or '—'}"


desc = "vs período anterior"

# ----------------------------------------------------------------------------- resultados
st.subheader("Resultados do período")
with st.grid(6, gap="small"):
    st.metric("Matrículas", nc.compacto(k.matriculas), dv(k.matriculas, ka.matriculas), delta_description=desc,
              border=True, height="stretch", help=yoy(k.matriculas, ky.matriculas))
    st.metric("Pessoas", nc.compacto(k.pessoas), dv(k.pessoas, ka.pessoas), delta_description=desc, border=True,
              height="stretch", help="Pessoas distintas matriculadas. " + yoy(k.pessoas, ky.pessoas))
    st.metric("Novos alunos", nc.compacto(k.novos), dv(k.novos, ka.novos), delta_description=desc, border=True,
              height="stretch", help="Primeira matrícula da pessoa na Escola. " + yoy(k.novos, ky.novos))
    st.metric("Concluídas", nc.compacto(k.concluidas), dv(k.concluidas, ka.concluidas), delta_description=desc,
              border=True, height="stretch",
              help="Matrículas do período já concluídas (certificáveis). " + yoy(k.concluidas, ky.concluidas))
    st.metric("Taxa de conclusão", nc.pct(d["taxa_conclusao"]), dpp(d["taxa_conclusao"], da["taxa_conclusao"]),
              delta_description=desc, border=True, height="stretch",
              help="Concluídas ÷ encerradas. " + yoy(d["taxa_conclusao"], dy["taxa_conclusao"], pp=True))
    st.metric("Cursos procurados", nc.n(k.cursos), dv(k.cursos, ka.cursos), delta_description=desc, border=True,
              height="stretch", help="Cursos com ao menos uma matrícula. " + yoy(k.cursos, ky.cursos))

st.subheader("Inclusão e alcance")
with st.grid(6, gap="small"):
    st.metric("Mulheres", nc.pct(d["pct_mulheres"]), dpp(d["pct_mulheres"], da["pct_mulheres"]), delta_description=desc,
              border=True, height="stretch", delta_color="off",
              help="% de mulheres entre quem informou sexo feminino/masculino. "
                   + yoy(d["pct_mulheres"], dy["pct_mulheres"], pp=True))
    st.metric("Pretos e pardos", nc.pct(d["pct_negros"]), dpp(d["pct_negros"], da["pct_negros"]), border=True,
              height="stretch", delta_color="off", delta_description=f"Censo 2022: {nc.pct(ref['pct_negros_censo'])}",
              help="% entre quem declarou cor/raça; delta vs período anterior. Referência: população do Censo 2022.")
    st.metric("Alunos por 100 mil hab.", nc.n(d["alcance_100k"]), dv(d["alcance_100k"], da["alcance_100k"]),
              delta_description=desc, border=True, height="stretch",
              help="Pessoas distintas ÷ população estimada (IBGE) × 100 mil. "
                   + yoy(d["alcance_100k"], dy["alcance_100k"]))
    st.metric("Municípios alcançados", nc.pct(d["pct_municipios"]), dv(k.municipios, ka.municipios),
              delta_description=f"{nc.n(k.municipios)} de {nc.n(ref['municipios'])}", border=True, height="stretch",
              help="Municípios com ao menos um aluno no período; delta = variação no nº de municípios.")
    st.metric("Alunos do interior", nc.pct(d["pct_interior"]), dpp(d["pct_interior"], da["pct_interior"]),
              delta_description=f"população: {nc.pct(ref['pct_pop_interior'])}", border=True, height="stretch",
              delta_color="off", help="% dos alunos (com município identificado) que moram fora das 27 capitais.")
    st.metric("Norte e Nordeste", nc.pct(d["pct_nne"]), dpp(d["pct_nne"], da["pct_nne"]),
              delta_description=f"população: {nc.pct(ref['pct_pop_nne'])}", border=True, height="stretch",
              delta_color="off", help="% dos alunos (com UF informada) que moram no Norte ou Nordeste.")

# ----------------------------------------------------------------------------- dados de apoio
w, p = f.where()
wa, pa = f.where(periodo=(ant_ini, f.fim))
por_curso = nc.q(f"""SELECT cod_curso, count(*) FILTER (WHERE dia_matricula >= ?) AS n,
                            count(*) FILTER (WHERE dia_matricula < ?) AS n_ant
                     FROM matriculas {wa} GROUP BY 1""", [f.inicio, f.inicio] + pa)
info_cursos = cursos_df.set_index("cod_curso")
por_curso = por_curso.join(info_cursos, on="cod_curso")
por_curso["var"] = por_curso.n / por_curso.n_ant.replace(0, np.nan) - 1
por_curso["ganho"] = por_curso.n - por_curso.n_ant
por_curso["share"] = por_curso.n / max(por_curso.n.sum(), 1)

uf = nc.q(f"SELECT uf_pessoa AS uf, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {w} AND uf_pessoa IS NOT NULL GROUP BY 1", p)
uf_ant = nc.q(f"""SELECT uf_pessoa AS uf, count(DISTINCT codigo_pessoa) AS pes_ant FROM matriculas
                  {f.where(periodo=(ant_ini, ant_fim))[0]} AND uf_pessoa IS NOT NULL GROUP BY 1""",
              f.where(periodo=(ant_ini, ant_fim))[1])
uf = nc.q("SELECT * FROM ibge_uf").merge(uf, on="uf", how="left").merge(uf_ant, on="uf", how="left").fillna({"pes": 0, "pes_ant": 0})
if f.ufs:
    uf = uf[uf.uf.isin(f.ufs)]
if f.regioes:
    uf = uf[uf.regiao.isin(f.regioes)]
uf["alcance"] = uf.pes / uf.populacao * 1e5
uf["alcance_ant"] = uf.pes_ant / uf.populacao * 1e5
br = uf.pes.sum() / uf.populacao.sum() * 1e5

cond_pop, par_pop = [], []
if f.ufs:
    cond_pop.append(f"uf IN ({','.join('?' * len(f.ufs))})")
    par_pop += f.ufs
if f.regioes:
    cond_pop.append(f"regiao IN ({','.join('?' * len(f.regioes))})")
    par_pop += f.regioes
where_pop = ("WHERE " + " AND ".join(cond_pop)) if cond_pop else ""
cap = nc.q(f"""SELECT i.capital, count(DISTINCT codigo_pessoa) AS pes
               FROM matriculas m JOIN (SELECT cod_ibge, capital FROM ibge_municipio) i USING (cod_ibge) {w} GROUP BY 1""", p)
cap_pop = nc.q(f"SELECT capital, sum(populacao) AS habitantes FROM ibge_municipio {where_pop} GROUP BY 1", par_pop)
cap = cap_pop.merge(cap, on="capital", how="left").fillna({"pes": 0})
cap["alcance"] = cap.pes / cap.habitantes * 1e5
cap["grupo"] = cap.capital.map({True: "Capitais", False: "Interior"})

qt = nc.q(f"""SELECT quintil_pib_pc AS q, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {w}
              AND quintil_pib_pc IS NOT NULL GROUP BY 1""", p)
qt = nc.q(f"SELECT quintil_pib_pc AS q, sum(populacao) AS habitantes FROM ibge_municipio {where_pop} GROUP BY 1",
          par_pop).merge(qt, on="q", how="left").fillna({"pes": 0})
qt["alcance"] = qt.pes / qt.habitantes * 1e5
qt["rotulo"] = "Q" + qt.q.astype(int).astype(str)

racas = nc.q(f"""SELECT CASE raca WHEN 'Indigena' THEN 'Indígena' ELSE raca END AS raca, count(DISTINCT codigo_pessoa) AS n
                 FROM matriculas {w} AND raca IN ('Branca','Preta','Parda','Amarela','Indigena') GROUP BY 1""", p)
censo = nc.q(f"""SELECT r.raca, sum(r.populacao) AS pop FROM ibge_raca_uf r JOIN ibge_uf u USING (uf)
                 {where_pop.replace('uf IN', 'u.uf IN').replace('regiao IN', 'u.regiao IN')} GROUP BY 1""", par_pop)
racas = racas.merge(censo, on="raca", how="outer").fillna(0)
racas["pct_alunos"] = racas.n / max(racas.n.sum(), 1)
racas["pct_pop"] = racas["pop"] / max(racas["pop"].sum(), 1)
racas["indice"] = racas.pct_alunos / racas.pct_pop.replace(0, np.nan) * 100

# ----------------------------------------------------------------------------- destaques automáticos
destaques = []
mesma_janela = (ant_ini, ant_fim) == (aa_ini, aa_fim)   # ex.: 12 meses -> anterior = ano anterior
if mesma_janela:
    comparacao = f"{nc.pct(nc.variacao(k.matriculas, ka.matriculas), sinal=True)} frente aos 12 meses anteriores."
else:
    comparacao = (f"{nc.pct(nc.variacao(k.matriculas, ka.matriculas), sinal=True)} frente ao período anterior e "
                  f"{nc.pct(nc.variacao(k.matriculas, ky.matriculas), sinal=True)} frente ao mesmo período do ano anterior.")
destaques.append(f"**{nc.n(k.matriculas)} matrículas** de **{nc.n(k.pessoas)} pessoas**: " + comparacao)
destaques.append(f"**{nc.n(k.novos)} novos alunos** ({nc.pct(d['pct_novos'])} das matrículas) chegaram à Escola pela primeira vez.")
top = por_curso.sort_values("n", ascending=False)
if len(top):
    t0 = top.iloc[0]
    destaques.append(f"Curso mais procurado: **{t0.nome_curso}** ({nc.n(t0.n)} matrículas, {nc.pct(t0.share)} do total).")
cresc = por_curso[por_curso.n >= 100].sort_values("ganho", ascending=False)
if len(cresc) and cresc.iloc[0].ganho > 0:
    c0 = cresc.iloc[0]
    if len(top) and c0.cod_curso == top.iloc[0].cod_curso:
        destaques[-1] = destaques[-1][:-2] + f"), que também teve o maior crescimento (+{nc.n(c0.ganho)})."
    else:
        destaques.append(f"Maior crescimento: **{c0.nome_curso}** (+{nc.n(c0.ganho)} matrículas vs período anterior).")
if len(uf) > 1:
    mx, mn = uf.loc[uf.alcance.idxmax()], uf.loc[uf.alcance.idxmin()]
    destaques.append(f"Penetração: **{nc.n(d['alcance_100k'])} alunos por 100 mil habitantes**. Maior: {mx.uf} ({nc.n(mx.alcance)}); "
                     f"menor: **{mn.uf} ({nc.n(mn.alcance)})**.")
if set(cap.grupo) == {"Capitais", "Interior"}:
    ci, cc = cap.set_index("grupo").alcance["Interior"], cap.set_index("grupo").alcance["Capitais"]
    if cc:
        destaques.append(f"No **interior** a penetração é **{nc.pct(ci / cc, 0)}** da observada nas capitais "
                         f"({nc.n(ci)} × {nc.n(cc)} por 100 mil hab.).")
if len(qt) == 5 and qt.sort_values("q").alcance.iloc[-1] > 0:
    qs = qt.sort_values("q")
    destaques.append(f"Nos **20% de municípios mais pobres** o alcance é **{nc.pct(qs.alcance.iloc[0] / qs.alcance.iloc[-1], 0)}** "
                     f"do verificado nos 20% mais ricos.")
if d["pct_mulheres"] is not None:
    txt = f"**Mulheres são {nc.pct(d['pct_mulheres'])}** dos alunos ({dpp(d['pct_mulheres'], da['pct_mulheres'])} vs anterior)"
    if d["gap_conclusao_genero"] is not None:
        txt += f"; a taxa de conclusão delas difere em {nc.pp(d['gap_conclusao_genero'])} em relação à dos homens"
    destaques.append(txt + ".")
if d["pct_negros"] is not None and ref["pct_negros_censo"]:
    txt = (f"**Pretos e pardos são {nc.pct(d['pct_negros'])}** dos alunos que declararam cor/raça, contra "
           f"{nc.pct(ref['pct_negros_censo'])} na população (Censo 2022)")
    if d["gap_conclusao_raca"] is not None:
        txt += f"; a taxa de conclusão difere em {nc.pp(d['gap_conclusao_raca'])} em relação a pessoas brancas"
    destaques.append(txt + ".")
destaques.append(f"**{nc.n(k.municipios)} municípios** ({nc.pct(d['pct_municipios'])}) tiveram ao menos um aluno "
                 f"({'+' if k.municipios >= ka.municipios else ''}{nc.n(k.municipios - ka.municipios)} vs período anterior).")

with st.container(border=True):
    st.subheader(":material/lightbulb: Destaques do período")
    st.markdown("\n".join(f"- {x}" for x in destaques))

# ----------------------------------------------------------------------------- quadro comparativo
linhas = [
    ("Matrículas", k.matriculas, ka.matriculas, ky.matriculas, "n"),
    ("Pessoas", k.pessoas, ka.pessoas, ky.pessoas, "n"),
    ("Novos alunos", k.novos, ka.novos, ky.novos, "n"),
    ("Matrículas concluídas", k.concluidas, ka.concluidas, ky.concluidas, "n"),
    ("Taxa de conclusão", d["taxa_conclusao"], da["taxa_conclusao"], dy["taxa_conclusao"], "p"),
    ("Cursos procurados", k.cursos, ka.cursos, ky.cursos, "n"),
    ("% mulheres", d["pct_mulheres"], da["pct_mulheres"], dy["pct_mulheres"], "p"),
    ("% pretos e pardos", d["pct_negros"], da["pct_negros"], dy["pct_negros"], "p"),
    ("Alunos por 100 mil hab.", d["alcance_100k"], da["alcance_100k"], dy["alcance_100k"], "n"),
    ("Municípios alcançados", k.municipios, ka.municipios, ky.municipios, "n"),
    ("% alunos no interior", d["pct_interior"], da["pct_interior"], dy["pct_interior"], "p"),
    ("% alunos Norte/Nordeste", d["pct_nne"], da["pct_nne"], dy["pct_nne"], "p"),
]


def fmt(x, tipo):
    return nc.pct(x) if tipo == "p" else nc.n(x)


def var(a, b, tipo):
    if tipo == "p":
        return None if a is None or b is None else nc.pp(a - b)
    x = nc.variacao(a, b)
    return None if x is None else nc.pct(x, sinal=True)


comp = pd.DataFrame([{"Indicador": nome, "Período": fmt(a, t), "Anterior": fmt(b, t), "Var. vs anterior": var(a, b, t),
                      "Ano anterior": fmt(c, t), "Var. vs ano anterior": var(a, c, t)} for nome, a, b, c, t in linhas])
with st.container(border=True):
    st.subheader("Quadro comparativo")
    st.dataframe(comp, hide_index=True, key="sx_comparativo_tab", alt="Quadro comparativo dos principais indicadores")
    nc.explicar("sx_comparativo")
    c1, c2 = st.columns(2)
    c1.download_button("Baixar quadro (CSV)", comp.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       f"sumario_{f.inicio:%Y%m%d}_{f.fim:%Y%m%d}.csv", icon=":material/download:", width="stretch")
    tabela_md = "\n".join(["| " + " | ".join(comp.columns) + " |", "|" + "---|" * len(comp.columns)]
                          + ["| " + " | ".join(str(x) if x is not None else "—" for x in r) + " |"
                             for r in comp.itertuples(index=False)])
    resumo_md = (f"# Sumário executivo — Escola Virtual.Gov\n\nPeríodo: {f.descricao()}\n\n## Destaques\n\n"
                 + "\n".join(f"- {x}" for x in destaques).replace("**", "")
                 + "\n\n## Quadro comparativo\n\n" + tabela_md + "\n")
    c2.download_button("Baixar resumo (texto)", resumo_md.encode("utf-8"), f"sumario_{f.inicio:%Y%m%d}_{f.fim:%Y%m%d}.md",
                       icon=":material/description:", width="stretch",
                       help="Destaques e quadro em Markdown, pronto para colar em e-mail ou documento.")

# ----------------------------------------------------------------------------- YoY / MoM
nc.bloco_comparacoes(f, "sx")

# ----------------------------------------------------------------------------- evolução e cursos
a, b = st.columns([1, 1])
with a, st.container(border=True, height="stretch"):
    st.subheader("Evolução mensal")
    ini24 = (pd.Timestamp(f.fim) - pd.DateOffset(months=23)).replace(day=1).date()
    wf, pf = f.where(periodo=(nc.menos_um_ano(ini24), f.fim))
    ev = nc.q(f"SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n FROM matriculas {wf} GROUP BY 1", pf)
    ev["m"] = pd.to_datetime(ev.m)
    atual = ev[ev.m >= pd.Timestamp(ini24)].assign(serie="Últimos 24 meses")
    passado = ev[ev.m < pd.Timestamp(ini24)].assign(serie="Um ano antes", m=lambda x: x.m + pd.DateOffset(years=1))
    ev2 = pd.concat([atual, passado])
    ev2["rot"] = ev2.n.map(nc.n)
    dom = ["Últimos 24 meses", "Um ano antes"]
    ch = alt.Chart(ev2).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=30)).encode(
        x=alt.X("yearmonth(m):T", title=None, axis=alt.Axis(format="%b/%y")),
        y=alt.Y("n:Q", title="Matrículas", axis=alt.Axis(format=",.0f")),
        color=alt.Color("serie:N", scale=alt.Scale(domain=dom, range=[nc.TEAL, nc.CINZA]), title=None),
        strokeDash=alt.StrokeDash("serie:N", scale=alt.Scale(domain=dom, range=[[1, 0], [5, 4]]), legend=None),
        tooltip=[alt.Tooltip("yearmonth(m):T", title="Mês", format="%m/%Y"), alt.Tooltip("serie:N", title="Série"),
                 alt.Tooltip("rot:N", title="Matrículas")])
    nc.grafico(ch, "Matrículas mensais nos últimos 24 meses comparadas ao ano anterior", altura=300, key="sx_evolucao")
with b, st.container(border=True, height="stretch"):
    st.subheader("Cursos mais procurados")
    t10 = top.head(10).copy()
    cols = ["nome_curso", "n", "var"] + (["eixo_principal", "avaliacao_media", "url"] if com_catalogo else [])
    st.dataframe(t10[cols], hide_index=True, key="sx_top", alt="Dez cursos com mais matrículas no período",
                 column_config={"nome_curso": st.column_config.TextColumn("Curso", width="large"),
                                "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "var": st.column_config.NumberColumn("vs anterior", format="percent"),
                                "eixo_principal": "Eixo temático",
                                "avaliacao_media": st.column_config.NumberColumn("Avaliação", format="%.1f ⭐"),
                                "url": st.column_config.LinkColumn("Página", display_text="abrir")})
    nc.explicar("sx_top_cursos")

a, b = st.columns([1, 1])
with a, st.container(border=True, height="stretch"):
    st.subheader("Maiores ganhos de matrículas")
    st.dataframe(cresc.head(8)[["nome_curso", "n", "ganho", "var"]], hide_index=True, key="sx_cresc",
                 alt="Cursos que mais ganharam matrículas",
                 column_config={"nome_curso": st.column_config.TextColumn("Curso", width="large"),
                                "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "ganho": st.column_config.NumberColumn("Ganho", format="%+d"),
                                "var": st.column_config.NumberColumn("Variação", format="percent")})
    nc.explicar("sx_crescimento")
with b, st.container(border=True, height="stretch"):
    st.subheader("Eixos temáticos")
    if com_catalogo:
        ex = nc.q(f"""SELECT x.eixo, count(*) FILTER (WHERE dia_matricula >= ?) AS n, count(*) FILTER (WHERE dia_matricula < ?) AS n_ant
                      FROM matriculas m JOIN curso_catalogo cc USING (cod_curso)
                      JOIN (SELECT id_catalogo, unnest(eixos_lista) AS eixo FROM catalogo) x USING (id_catalogo)
                      {wa} GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", [f.inicio, f.inicio] + pa)
        ex["var"] = ex.n / ex.n_ant.replace(0, np.nan) - 1
        ex["var_txt"] = ex["var"].map(lambda x: nc.pct(x, 0, sinal=True))
        base = alt.Chart(ex).encode(y=alt.Y("eixo:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
                                    x=alt.X("n:Q", title="Matrículas", axis=alt.Axis(format=",.0f")),
                                    tooltip=[alt.Tooltip("eixo:N", title="Eixo"), alt.Tooltip("n:Q", title="Matrículas", format=",.0f"),
                                             alt.Tooltip("var_txt:N", title="vs anterior")])
        ch = base.mark_bar(color=nc.TEAL, cornerRadiusEnd=4, height={"band": 0.72}) + \
            base.mark_text(align="left", dx=4, fontSize=11).encode(text="var_txt:N")
        nc.grafico(ch, "Matrículas por eixo temático com variação frente ao período anterior", altura=320, key="sx_eixos")
    else:
        st.info("Catálogo de cursos indisponível nesta base.", icon=":material/info:")

# ----------------------------------------------------------------------------- território
st.subheader(":material/map: Penetração territorial")
a, b = st.columns([3, 2])
with a, st.container(border=True, height="stretch"):
    st.markdown("**Alunos por 100 mil habitantes, por UF**")
    uf["alc_txt"], uf["pes_txt"] = uf.alcance.map(nc.n), uf.pes.map(nc.n)
    uf["var_txt"] = (uf.alcance / uf.alcance_ant.replace(0, np.nan) - 1).map(lambda x: nc.pct(x, 0, sinal=True))
    teto = nc.teto_extremo(uf.alcance)
    nc.grafico(nc.mapa(uf, "cod_uf", "alcance", "Alunos/100 mil hab.", teto=teto,
                       tooltip=[("uf_nome", "UF"), ("alc_txt", "Alunos/100 mil hab."), ("pes_txt", "Alunos"),
                                ("var_txt", "vs anterior")]),
               "Mapa de penetração por UF", altura=400, key="sx_mapa")
    if teto:
        st.caption(f"Escala limitada em {nc.n(teto)}: {uf.loc[uf.alcance.idxmax(), 'uf']} fica muito acima das demais.")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Regiões**")
    rg = uf.groupby("regiao").agg(pes=("pes", "sum"), populacao=("populacao", "sum"), pes_ant=("pes_ant", "sum")).reset_index()
    rg["alcance"] = rg.pes / rg.populacao * 1e5
    rg["indice"] = rg.alcance / br
    rg["part_alunos"], rg["part_pop"] = rg.pes / rg.pes.sum(), rg.populacao / rg.populacao.sum()
    rg["var"] = rg.pes / rg.pes_ant.replace(0, np.nan) - 1
    st.dataframe(rg.sort_values("indice"), hide_index=True, key="sx_regioes_tab", alt="Penetração por região",
                 column_order=["regiao", "alcance", "indice", "part_alunos", "part_pop", "var"],
                 column_config={"regiao": "Região", "alcance": st.column_config.NumberColumn("Por 100 mil", format="%.0f"),
                                "indice": st.column_config.ProgressColumn("Índice", format="%.2f", min_value=0,
                                                                          max_value=float(max(1.5, rg.indice.max()))),
                                "part_alunos": st.column_config.NumberColumn("% alunos", format="percent"),
                                "part_pop": st.column_config.NumberColumn("% população", format="percent"),
                                "var": st.column_config.NumberColumn("Var. alunos", format="percent")})
    nc.explicar("sx_regioes")
    menores = uf.nsmallest(5, "alcance")[["uf", "alcance"]]
    st.caption("Menor penetração: " + ", ".join(f"{r.uf} ({nc.n(r.alcance)})" for r in menores.itertuples()))

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.markdown("**Capitais × interior**")
    cap["rot"] = cap.alcance.map(nc.n)
    ch = alt.Chart(cap).mark_bar(cornerRadiusEnd=4, width={"band": 0.6}).encode(
        x=alt.X("grupo:N", title=None, axis=alt.Axis(labelAngle=0), sort=["Capitais", "Interior"]),
        y=alt.Y("alcance:Q", title="Alunos por 100 mil hab."),
        color=alt.Color("grupo:N", scale=alt.Scale(domain=["Capitais", "Interior"], range=[nc.TEAL, nc.LARANJA]), legend=None),
        tooltip=[alt.Tooltip("grupo:N", title="Grupo"), alt.Tooltip("rot:N", title="Alunos/100 mil hab."),
                 alt.Tooltip("pes:Q", title="Alunos", format=",.0f"), alt.Tooltip("habitantes:Q", title="População", format=",.0f")])
    txt = alt.Chart(cap).mark_text(dy=-8, fontSize=12).encode(x=alt.X("grupo:N", sort=["Capitais", "Interior"]), y="alcance:Q", text="rot:N")
    nc.grafico(ch + txt, "Penetração nas capitais e no interior", altura=260, key="sx_capital")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Por renda do município (quintil de PIB per capita)**")
    qt["rot"] = qt.alcance.map(nc.n)
    ch = alt.Chart(qt).mark_bar(cornerRadiusEnd=4, width={"band": 0.7}, color=nc.TEAL).encode(
        x=alt.X("rotulo:N", title="Q1 = 20% mais pobres · Q5 = 20% mais ricos", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("alcance:Q", title="Alunos por 100 mil hab."),
        tooltip=[alt.Tooltip("rotulo:N", title="Quintil"), alt.Tooltip("rot:N", title="Alunos/100 mil hab.")])
    txt = alt.Chart(qt).mark_text(dy=-8, fontSize=12).encode(x="rotulo:N", y="alcance:Q", text="rot:N")
    nc.grafico(ch + txt, "Penetração por quintil de PIB per capita do município", altura=260, key="sx_quintil")

dg = nc.acesso_digital_por_faixa(f)
if not dg.empty:
    with st.container(border=True):
        st.markdown("**Por acesso digital do município (escolas públicas, Censo Escolar/INEP)**")
        nc.grafico_faixa_digital(dg, "sx_digital", altura=240)
        st.caption(nc.frase_faixa_digital(dg))

# ----------------------------------------------------------------------------- gênero e raça
ano_ini = f.fim.year - 5
wy, py = f.where(periodo=(dt.date(ano_ini, 1, 1), f.fim))
por_ano = nc.q(f"""SELECT ano,
                          count(DISTINCT codigo_pessoa) FILTER (WHERE sexo = 'feminino') /
                          nullif(count(DISTINCT codigo_pessoa) FILTER (WHERE sexo IN ('feminino','masculino')), 0) AS mulheres,
                          count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ('Preta','Parda')) /
                          nullif(count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ('Branca','Preta','Parda','Amarela','Indigena')), 0) AS negros
                   FROM matriculas {wy} GROUP BY 1 ORDER BY 1""", py)
por_ano["ano_txt"] = por_ano.ano.astype(str) + np.where(por_ano.ano == f.fim.year, "*", "")

st.subheader(":material/diversity_3: Gênero")
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.markdown("**Participação feminina por ano**")
    por_ano["m_txt"] = por_ano.mulheres.map(nc.pct)
    base = alt.Chart(por_ano).encode(x=alt.X("ano_txt:N", title=None, axis=alt.Axis(labelAngle=0)),
                                     y=alt.Y("mulheres:Q", title="% mulheres", axis=alt.Axis(format=".0%"),
                                             scale=alt.Scale(zero=False, padding=20)),
                                     tooltip=[alt.Tooltip("ano_txt:N", title="Ano"), alt.Tooltip("m_txt:N", title="Mulheres")])
    ch = base.mark_line(color=nc.LARANJA, strokeWidth=2) + base.mark_point(color=nc.LARANJA, filled=True, size=60) + \
        base.mark_text(dy=-12, fontSize=11).encode(text="m_txt:N")
    nc.grafico(ch, "Percentual de mulheres entre os alunos por ano", altura=260, key="sx_genero_ano")
    st.caption(f"* ano corrente até {f.fim:%d/%m}. Conclusão no período: mulheres {nc.pct(k.conc_mulheres)}, "
               f"homens {nc.pct(k.conc_homens)}.")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Onde as mulheres estão mais e menos presentes (eixos temáticos)**")
    if com_catalogo:
        ge = nc.q(f"""SELECT x.eixo, count(DISTINCT codigo_pessoa) FILTER (WHERE sexo = 'feminino') /
                             nullif(count(DISTINCT codigo_pessoa) FILTER (WHERE sexo IN ('feminino','masculino')), 0) AS pct_f,
                             count(DISTINCT codigo_pessoa) AS pessoas
                      FROM matriculas m JOIN curso_catalogo cc USING (cod_curso)
                      JOIN (SELECT id_catalogo, unnest(eixos_lista) AS eixo FROM catalogo) x USING (id_catalogo)
                      {w} GROUP BY 1 HAVING pessoas >= 500""", p)
        ge["dif"] = ge.pct_f - (d["pct_mulheres"] or 0)
        ge = pd.concat([ge.nlargest(5, "dif"), ge.nsmallest(5, "dif")]).drop_duplicates("eixo")
        ge["lado"] = np.where(ge.dif >= 0, "Mais mulheres que a média", "Menos mulheres que a média")
        ge["txt"] = ge.pct_f.map(nc.pct)
        ge["rot"] = ge.apply(lambda r: f"{nc.pp(r.dif, 0)} ({nc.pct(r.pct_f, 0)})", axis=1)
        ordem_e = ge.sort_values("dif", ascending=False).eixo.tolist()
        y_e = alt.Y("eixo:N", sort=ordem_e, title=None, axis=alt.Axis(labelLimit=220))
        x_e = alt.X("dif:Q", title="Diferença para a média (p.p.)", scale=alt.Scale(domain=[min(0, ge.dif.min()) * 1.6, max(0, ge.dif.max()) * 1.6], nice=False),
                    axis=alt.Axis(labelExpr="format(datum.value*100, '+.0f')", tickCount=6))
        base = alt.Chart(ge).encode(y=y_e, x=x_e, tooltip=[alt.Tooltip("eixo:N", title="Eixo"),
                                                            alt.Tooltip("txt:N", title="% mulheres"),
                                                            alt.Tooltip("pessoas:Q", title="Pessoas", format=",.0f")])
        barras = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.7}).encode(
            color=alt.Color("lado:N", scale=alt.Scale(domain=["Mais mulheres que a média", "Menos mulheres que a média"],
                                                      range=[nc.LARANJA, nc.TEAL]), title=None))
        txt_pos = base.transform_filter("datum.dif >= 0").mark_text(align="left", dx=4, fontSize=11).encode(text="rot:N")
        txt_neg = base.transform_filter("datum.dif < 0").mark_text(align="right", dx=-4, fontSize=11).encode(text="rot:N")
        nc.grafico(barras + txt_pos + txt_neg, "Eixos temáticos com mais e menos participação feminina", altura=320,
                   key="sx_genero_eixo")
        st.caption(f"Ao lado de cada barra: diferença para a média ({nc.pct(d['pct_mulheres'])} de mulheres) e, entre "
                   "parênteses, o percentual de mulheres no eixo.")
    else:
        st.info("Catálogo de cursos indisponível nesta base.", icon=":material/info:")

st.subheader(":material/groups: Raça e cor")
a, b, c = st.columns(3)
with a, st.container(border=True, height="stretch"):
    st.markdown("**Representatividade vs Censo 2022**")
    racas["txt"] = racas.indice.map(lambda x: nc.n(x))
    # eixo limitado em 200: um grupo pequeno muito sobrerrepresentado (ex.: amarelos) não achata os demais;
    # o rótulo mantém o valor real
    lim = 200.0
    racas["indice_eixo"] = racas.indice.clip(upper=lim)
    ch = alt.Chart(racas).mark_bar(cornerRadiusEnd=4, height={"band": 0.7}, color=nc.VIOLETA).encode(
        y=alt.Y("raca:N", sort=["Parda", "Branca", "Preta", "Indígena", "Amarela"], title=None),
        x=alt.X("indice_eixo:Q", title="Índice (100 = proporcional à população)", scale=alt.Scale(domain=[0, lim * 1.12])),
        tooltip=[alt.Tooltip("raca:N", title="Cor/raça"), alt.Tooltip("txt:N", title="Índice"),
                 alt.Tooltip("pct_alunos:Q", title="% alunos", format=".1%"), alt.Tooltip("pct_pop:Q", title="% população", format=".1%")])
    regra = alt.Chart(pd.DataFrame({"x": [100]})).mark_rule(strokeDash=[4, 4], opacity=0.7).encode(x="x:Q")
    txt = alt.Chart(racas).mark_text(align="left", dx=4, fontSize=11).encode(
        y=alt.Y("raca:N", sort=["Parda", "Branca", "Preta", "Indígena", "Amarela"]), x="indice_eixo:Q", text="txt:N")
    nc.grafico(regra + ch + txt, "Índice de representatividade por cor ou raça frente ao Censo 2022", altura=240, key="sx_raca_indice")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Pretos e pardos por ano**")
    por_ano["n_txt"] = por_ano.negros.map(nc.pct)
    base = alt.Chart(por_ano).encode(x=alt.X("ano_txt:N", title=None, axis=alt.Axis(labelAngle=0)),
                                     y=alt.Y("negros:Q", title="% pretos e pardos", axis=alt.Axis(format=".0%"),
                                             scale=alt.Scale(zero=False, padding=20)),
                                     tooltip=[alt.Tooltip("ano_txt:N", title="Ano"), alt.Tooltip("n_txt:N", title="Pretos e pardos")])
    linha = base.mark_line(color=nc.VIOLETA, strokeWidth=2) + base.mark_point(color=nc.VIOLETA, filled=True, size=60) + \
        base.mark_text(dy=-12, fontSize=11).encode(text="n_txt:N")
    censo_r = alt.Chart(pd.DataFrame({"y": [ref["pct_negros_censo"]], "t": [f"Censo 2022: {nc.pct(ref['pct_negros_censo'])}"]}))
    regra = censo_r.mark_rule(strokeDash=[4, 4], color=nc.CINZA).encode(y="y:Q") + \
        censo_r.mark_text(align="left", x=4, dy=-6, fontSize=11, color=nc.CINZA).encode(y="y:Q", text="t:N")
    nc.grafico(regra + linha, "Percentual de pretos e pardos entre os alunos por ano, comparado ao Censo 2022",
               altura=240, key="sx_raca_ano")
with c, st.container(border=True, height="stretch"):
    st.markdown("**Conclusão por sexo e cor/raça**")
    grp = nc.q(f"""SELECT g, avg(concluiu::INT) AS taxa, count(*) AS encerradas FROM (
                     SELECT CASE sexo WHEN 'feminino' THEN 'Mulheres' WHEN 'masculino' THEN 'Homens' END AS g, concluiu FROM matriculas {w} AND {nc.FINALIZADA}
                     UNION ALL
                     SELECT CASE WHEN raca IN ('Preta','Parda') THEN 'Pretos e pardos' WHEN raca = 'Branca' THEN 'Brancos'
                                 WHEN raca = 'Indigena' THEN 'Indígenas' WHEN raca = 'Amarela' THEN 'Amarelos' END, concluiu
                     FROM matriculas {w} AND {nc.FINALIZADA}) WHERE g IS NOT NULL GROUP BY 1 HAVING count(*) >= 100""", p + p)
    grp["txt"] = grp.taxa.map(nc.pct)
    ordem = ["Mulheres", "Homens", "Brancos", "Pretos e pardos", "Indígenas", "Amarelos"]
    ch = alt.Chart(grp).mark_bar(cornerRadiusEnd=4, height={"band": 0.7}).encode(
        y=alt.Y("g:N", sort=ordem, title=None), x=alt.X("taxa:Q", title="Taxa de conclusão", axis=alt.Axis(format=".0%")),
        color=alt.condition(alt.FieldOneOfPredicate("g", ["Mulheres", "Homens"]), alt.value(nc.LARANJA), alt.value(nc.VIOLETA)),
        tooltip=[alt.Tooltip("g:N", title="Grupo"), alt.Tooltip("txt:N", title="Conclusão"),
                 alt.Tooltip("encerradas:Q", title="Encerradas", format=",.0f")])
    media = alt.Chart(pd.DataFrame({"x": [d["taxa_conclusao"]]})).mark_rule(strokeDash=[4, 4], opacity=0.6).encode(x="x:Q")
    txt = alt.Chart(grp).mark_text(align="left", dx=4, fontSize=11).encode(y=alt.Y("g:N", sort=ordem), x="taxa:Q", text="txt:N")
    nc.grafico(media + ch + txt, "Taxa de conclusão por sexo e por cor ou raça", altura=240, key="sx_conclusao_grupos")

st.caption("Fontes: dados abertos da Escola Virtual.Gov (matrículas e catálogo de cursos) e IBGE (estimativas de "
           "população, Censo 2022, PIB dos municípios). Detalhes em *Sobre os dados*.")
