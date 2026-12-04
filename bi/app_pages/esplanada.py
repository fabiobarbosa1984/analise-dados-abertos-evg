"""
Esplanada: uso da Escola pelos servidores do **Poder Executivo Federal** (matrículas com esfera "Federal" e poder
"Executivo"). Adesão por órgão = servidores distintos com matrícula no período ÷ servidores do órgão no SIAPE
(Portal da Transparência). A instituição informada pelo aluno é ligada ao órgão do SIAPE por ``siape.py``
(tabela ``orgao_correspondencia``); unidades internas somam no órgão a que pertencem.

Seções: indicadores e YoY/MoM; ranking de órgãos; quem mais e menos aderiu; adesão por natureza do órgão e por
pasta (ministério com vinculadas); cursos e temáticas mais e menos demandados (com índice de preferência vs a
plataforma); perfil; participação no total da Escola; detalhe de um órgão; instituições sem correspondência.
"""
import altair as alt
import pandas as pd
import streamlit as st

import nucleo as nc
import siape

f = nc.filtros()
nc.cabecalho_filtros(f)
ESPL = "esfera = 'Federal' AND poder = 'Executivo'"
JOIN = "LEFT JOIN orgao_correspondencia oc USING (instituicao)"
FIN = nc.FINALIZADA
TIPOS = ["Ministérios e órgãos da Presidência", "Autarquias e fundações", "Agências reguladoras",
         "Universidades e institutos federais"]
CORES_TIPO = alt.Scale(domain=TIPOS, range=[nc.TEAL, nc.LARANJA, nc.VIOLETA, "#F2A600"])
MIN_SERV = 100      # órgãos menores não entram nos rankings de adesão (taxas instáveis)

v = nc.versao_db()
siape_ok = nc.q1("SELECT count(*) AS n FROM siape_orgao").n > 0
if not siape_ok:
    st.warning("Sem os dados do SIAPE na base: a adesão por órgão não pode ser calculada. Rode "
               "`docker compose exec bi-evg python bi/atualizar.py --referencias` com internet.", icon=":material/warning:")


def bonito(nome: str) -> str:
    """Nomes do SIAPE em caixa alta viram título ("MINISTERIO DA FAZENDA" -> "Ministerio da Fazenda")."""
    if not isinstance(nome, str) or not nome.isupper():
        return nome
    peq = {"de", "da", "do", "das", "dos", "e", "em"}
    return " ".join(w.lower() if w.lower() in peq and i else w.capitalize() for i, w in enumerate(nome.split()))


@st.cache_data(show_spinner=False)
def orgaos(versao: float) -> pd.DataFrame:
    """Órgãos do SIAPE com nome de exibição (o da EVG quando houver), natureza e pasta (ministério de vinculação)."""
    org = nc.q("SELECT * FROM siape_orgao")
    if org.empty:
        return org.assign(nome=pd.Series(dtype=str), pasta=pd.Series(dtype=str))
    evg = nc.q(f"""SELECT oc.cod_org, oc.instituicao, oc.metodo, count(DISTINCT codigo_pessoa) AS p
                   FROM matriculas JOIN orgao_correspondencia oc USING (instituicao)
                   WHERE {ESPL} AND oc.cod_org IS NOT NULL GROUP BY ALL""")
    evg["auto"] = evg.metodo.isin(["nome", "semelhanca"])
    melhor = evg.sort_values(["auto", "p"], ascending=False).drop_duplicates("cod_org").set_index("cod_org").instituicao
    org["nome"] = [melhor.get(c) if c in melhor.index and melhor.get(c) else bonito(o)
                   for c, o in zip(org.cod_org, org.orgao, strict=True)]
    org["nome"] = org.nome.str.replace("Instituto Federal de Educação, Ciência e Tecnologia", "Instituto Federal",
                                       regex=False)
    # pasta: o órgão superior (ou o próprio órgão, se for da administração direta), com o nome de exibição
    chave = {" ".join(siape.normalizar(o)): nome for o, nome in zip(org.orgao, org.nome, strict=True)}
    sup = org.orgao_superior.where(~org.orgao_superior.fillna("Sem informação").str.startswith("Sem informa"), org.orgao)
    org["pasta"] = [chave.get(" ".join(siape.normalizar(s)), bonito(s)) for s in sup]
    return org


org = orgaos(v)
ref_siape = org.referencia.iloc[0] if len(org) else "—"
yi, yf = f.ano_anterior()
ant_ini, ant_fim = f.anterior()

# ----------------------------------------------------------------------------- dados por órgão
w, p = f.where(periodo=(min(yi, ant_ini), f.fim), extra=ESPL)
agg = nc.q(f"""SELECT oc.cod_org,
                      count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula BETWEEN ? AND ?) AS pes,
                      count(*) FILTER (WHERE dia_matricula BETWEEN ? AND ?)                      AS mat,
                      count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula BETWEEN ? AND ?) AS pes_yoy,
                      count(DISTINCT codigo_pessoa) FILTER (WHERE dia_matricula BETWEEN ? AND ?) AS pes_ant,
                      avg(concluiu::INT) FILTER (WHERE {FIN} AND dia_matricula BETWEEN ? AND ?)   AS tx_conc
               FROM matriculas {JOIN} {w} GROUP BY 1""",
           [f.inicio, f.fim, f.inicio, f.fim, yi, yf, ant_ini, ant_fim, f.inicio, f.fim] + p)
rk = org.merge(agg[agg.cod_org.notna()], on="cod_org", how="left").fillna({"pes": 0, "mat": 0, "pes_yoy": 0, "pes_ant": 0})
rk["adesao"] = rk.pes / rk.servidores.where(rk.servidores > 0)
rk["mat_serv"] = rk.mat / rk.servidores.where(rk.servidores > 0)
rk["yoy"] = rk.pes / rk.pes_yoy.where(rk.pes_yoy > 0) - 1
tot = nc.q1(f"""SELECT count(DISTINCT codigo_pessoa) AS pes, count(*) AS mat,
                       count(DISTINCT codigo_pessoa) FILTER (WHERE oc.cod_org IS NOT NULL) AS pes_org,
                       count(DISTINCT codigo_pessoa) FILTER (WHERE instituicao IS NULL) AS pes_sem_inst,
                       avg(concluiu::INT) FILTER (WHERE {FIN}) AS tx_conc
                FROM matriculas {JOIN} {f.where(extra=ESPL)[0]}""", f.where(extra=ESPL)[1])
tot_ant = nc.q1(f"SELECT count(DISTINCT codigo_pessoa) AS pes, count(*) AS mat FROM matriculas {f.where(periodo=(yi, yf), extra=ESPL)[0]}",
                f.where(periodo=(yi, yf), extra=ESPL)[1])
plat = nc.q1(f"SELECT avg(concluiu::INT) FILTER (WHERE {FIN}) AS tx, count(*) AS mat FROM matriculas {f.where()[0]}",
             f.where()[1])
if not tot.mat:
    st.info("Nenhuma matrícula de servidor do Executivo Federal com os filtros atuais.", icon=":material/info:")
    st.stop()

serv_total = rk.servidores.sum()
# adesão acima de 100%: a instituição declarada inclui gente de fora do órgão no SIAPE (ex.: unidades vinculadas que
# se declaram pelo ministério); no total, cada órgão conta no máximo os seus servidores
adesao_geral = rk.pes.clip(upper=rk.servidores).sum() / serv_total if serv_total else None
acima = rk[rk.adesao > 1].sort_values("pes", ascending=False)
st.caption(f"Servidores do Poder Executivo Federal (esfera federal e poder executivo informados na matrícula). "
           f"Adesão = servidores com matrícula no período ÷ servidores do órgão no SIAPE ({ref_siape}, Portal da "
           "Transparência, sem temporários e residentes). Polícia Federal, PRF, Banco Central e estatais não estão "
           "no SIAPE publicado; militares e empregados de estatais costumam vir sem o poder informado e ficam fora.")

with st.grid(5, gap="small"):
    st.metric("Servidores com matrícula", nc.n(tot.pes), nc.pct(nc.variacao(tot.pes, tot_ant.pes), sinal=True)
              if tot_ant.pes else None, delta_description="vs mesmo período do ano anterior", border=True,
              height="stretch", help="Pessoas distintas com matrícula no período.")
    st.metric("Adesão no Executivo Federal", nc.pct(adesao_geral), border=True, height="stretch",
              help=f"Servidores com matrícula, nos órgãos ligados ao SIAPE, ÷ {nc.n(serv_total)} servidores desses "
                   "órgãos (cada órgão conta no máximo os seus servidores). Depende do tamanho do período escolhido.")
    st.metric("Matrículas", nc.compacto(tot.mat), nc.pct(nc.variacao(tot.mat, tot_ant.mat), sinal=True)
              if tot_ant.mat else None, delta_description="YoY", border=True, height="stretch",
              help=f"{nc.pct(tot.mat / plat.mat if plat.mat else None)} de todas as matrículas da Escola no período.")
    ativos = int((rk.pes > 0).sum())
    st.metric("Órgãos com alunos", f"{ativos} de {len(rk)}", border=True, height="stretch",
              help="Órgãos do SIAPE com ao menos um servidor matriculado no período.")
    st.metric("Taxa de conclusão", nc.pct(tot.tx_conc),
              None if pd.isna(tot.tx_conc) or pd.isna(plat.tx) else nc.pp(tot.tx_conc - plat.tx),
              delta_description="vs plataforma", border=True, height="stretch")
st.caption(f"{nc.pct(tot.pes_org / tot.pes if tot.pes else None)} dos servidores com matrícula estão ligados a um "
           f"órgão do SIAPE; {nc.pct(tot.pes_sem_inst / tot.pes if tot.pes else None)} não informaram a instituição "
           "(lista das não identificadas no fim da página).")

nc.bloco_comparacoes(f, "es", extra=ESPL, titulo="Comparações ano a ano (YoY) e mês a mês (MoM) · Executivo Federal")

# ----------------------------------------------------------------------------- ranking
grandes = rk[(rk.servidores >= MIN_SERV) & ~(rk.adesao > 1)]
with st.container(border=True):
    st.subheader(":material/account_balance: Adesão por órgão")
    c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
    tipos_sel = c1.pills("Natureza do órgão", TIPOS, selection_mode="multi", default=TIPOS, key="es_tipos_sel")
    busca = c2.text_input("Buscar órgão ou pasta", key="es_busca", icon=":material/search:", placeholder="Ex.: saúde")
    ordem = c3.selectbox("Ordenar por", ["Adesão", "Servidores com matrícula", "Matrículas por servidor", "YoY",
                                         "Servidores no órgão"], key="es_ordem")
    vis = rk[rk.tipo_orgao.isin(tipos_sel or TIPOS)]
    if busca:
        b = busca.lower()
        vis = vis[vis.nome.str.lower().str.contains(b, regex=False) | vis.pasta.str.lower().str.contains(b, regex=False)]
    col = {"Adesão": "adesao", "Servidores com matrícula": "pes", "Matrículas por servidor": "mat_serv", "YoY": "yoy",
           "Servidores no órgão": "servidores"}[ordem]
    vis = vis.sort_values(col, ascending=False, na_position="last")
    st.dataframe(vis, hide_index=True, height=440, key="es_ranking", alt="Adesão dos órgãos do Executivo Federal",
                 column_order=["nome", "tipo_orgao", "pasta", "servidores", "pes", "adesao", "mat", "mat_serv", "yoy",
                               "tx_conc"],
                 column_config={"nome": st.column_config.TextColumn("Órgão", width="large", pinned=True),
                                "tipo_orgao": "Natureza", "pasta": st.column_config.TextColumn("Pasta", width="medium"),
                                "servidores": st.column_config.NumberColumn("Servidores (SIAPE)", format="localized"),
                                "pes": st.column_config.NumberColumn("Com matrícula", format="localized"),
                                "adesao": st.column_config.ProgressColumn("Adesão", format="percent", min_value=0,
                                                                          max_value=float(max(0.01, grandes.adesao.quantile(0.98)))
                                                                          if len(grandes) else 1.0),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "mat_serv": st.column_config.NumberColumn("Matrículas por servidor", format="%.2f"),
                                "yoy": st.column_config.NumberColumn("YoY (servidores)", format="percent"),
                                "tx_conc": st.column_config.NumberColumn("Conclusão", format="percent")})
    nc.explicar("es_ranking")
    st.download_button("Baixar (CSV)", nc.csv_download(vis),
                       f"esplanada_orgaos_{f.inicio:%Y%m%d}_{f.fim:%Y%m%d}.csv", icon=":material/download:")
    if len(acima):
        st.caption(":material/warning: Com mais servidores matriculados do que servidores no SIAPE (ficam fora dos "
                   "rankings de adesão): " + "; ".join(f"{r.nome} ({nc.n(r.pes)} × {nc.n(r.servidores)})"
                                                       for r in acima.head(8).itertuples())
                   + ". Em geral, alunos de unidades vinculadas ou de outras carreiras declaram o órgão superior.")


def barras_adesao(d: pd.DataFrame, titulo: str, key: str) -> None:
    d = d.assign(ades_txt=d.adesao.map(nc.pct), pes_txt=d.pes.map(nc.n), serv_txt=d.servidores.map(nc.n),
                 rot=d.nome.map(lambda s: s if len(s) <= 58 else s[:56] + "…"))
    d["rot"] = d.rot + d.groupby("rot").cumcount().map(lambda i: "" if i == 0 else f" ({i + 1})")   # rótulos únicos
    base = alt.Chart(d).encode(
        y=alt.Y("rot:N", sort=d.rot.tolist(), title=None, axis=alt.Axis(labelLimit=360)),
        x=alt.X("adesao:Q", title="Adesão (servidores com matrícula ÷ servidores)", axis=alt.Axis(format=".0%")),
        tooltip=[alt.Tooltip("nome:N", title="Órgão"), alt.Tooltip("tipo_orgao:N", title="Natureza"),
                 alt.Tooltip("ades_txt:N", title="Adesão"), alt.Tooltip("pes_txt:N", title="Com matrícula"),
                 alt.Tooltip("serv_txt:N", title="Servidores")])
    barras = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.72}).encode(
        color=alt.Color("tipo_orgao:N", scale=CORES_TIPO, title=None))
    txt = base.mark_text(align="left", dx=4, fontSize=11).encode(text="ades_txt:N")
    nc.grafico(barras + txt, titulo, altura=max(220, 24 * len(d) + 40), key=key)


a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader(":material/trending_up: Maior adesão")
    st.caption(f"Órgãos com pelo menos {MIN_SERV} servidores.")
    barras_adesao(grandes.nlargest(15, "adesao"), "Órgãos do Executivo Federal com maior adesão", "es_mais")
with b, st.container(border=True, height="stretch"):
    st.subheader(":material/trending_down: Menor adesão")
    st.caption(f"Órgãos com pelo menos {MIN_SERV} servidores.")
    barras_adesao(grandes.nsmallest(15, "adesao").iloc[::-1].sort_values("adesao"),
                  "Órgãos do Executivo Federal com menor adesão", "es_menos")

with st.container(border=True):
    st.subheader("Tamanho do órgão × adesão")
    sc = grandes[grandes.pes > 0].copy()
    sc["ades_txt"], sc["serv_txt"], sc["pes_txt"] = sc.adesao.map(nc.pct), sc.servidores.map(nc.n), sc.pes.map(nc.n)
    pts = alt.Chart(sc).mark_circle(size=70, opacity=0.8, stroke="white", strokeWidth=0.8).encode(
        x=alt.X("servidores:Q", title="Servidores no órgão (SIAPE, escala log)", scale=alt.Scale(type="log"),
                axis=alt.Axis(format=",.0f")),
        y=alt.Y("adesao:Q", title="Adesão", axis=alt.Axis(format=".0%")),
        color=alt.Color("tipo_orgao:N", scale=CORES_TIPO, title=None),
        tooltip=[alt.Tooltip("nome:N", title="Órgão"), alt.Tooltip("pasta:N", title="Pasta"),
                 alt.Tooltip("ades_txt:N", title="Adesão"), alt.Tooltip("pes_txt:N", title="Com matrícula"),
                 alt.Tooltip("serv_txt:N", title="Servidores")])
    media = alt.Chart(pd.DataFrame({"y": [adesao_geral or 0]})).mark_rule(strokeDash=[4, 4], color=nc.CINZA).encode(y="y:Q")
    nc.grafico(media + pts, "Adesão dos órgãos do Executivo Federal em função do número de servidores", altura=360,
               key="es_dispersao")
    st.caption(f"Linha tracejada: adesão média do Executivo Federal ({nc.pct(adesao_geral)}).")

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Por natureza do órgão")
    tp = rk.groupby("tipo_orgao").agg(servidores=("servidores", "sum"), pes=("pes", "sum"), mat=("mat", "sum"),
                                      orgaos=("cod_org", "count")).reindex(TIPOS).dropna(how="all").reset_index()
    tp["adesao"] = tp.pes / tp.servidores
    tp["ades_txt"], tp["serv_txt"] = tp.adesao.map(nc.pct), tp.servidores.map(nc.n)
    base = alt.Chart(tp).encode(
        x=alt.X("tipo_orgao:N", sort=TIPOS, title=None, axis=alt.Axis(labelAngle=0, labelLimit=140)),
        y=alt.Y("adesao:Q", title="Adesão", axis=alt.Axis(format=".0%")),
        tooltip=[alt.Tooltip("tipo_orgao:N", title="Natureza"), alt.Tooltip("ades_txt:N", title="Adesão"),
                 alt.Tooltip("serv_txt:N", title="Servidores"), alt.Tooltip("orgaos:Q", title="Órgãos")])
    nc.grafico(base.mark_bar(cornerRadiusEnd=4, width={"band": 0.6}).encode(
        color=alt.Color("tipo_orgao:N", scale=CORES_TIPO, legend=None))
               + base.mark_text(dy=-8, fontSize=12).encode(text="ades_txt:N"),
               "Adesão por natureza do órgão do Executivo Federal", altura=280, key="es_tipos")
with b, st.container(border=True, height="stretch"):
    st.subheader("Por pasta (ministério e vinculadas)")
    pa = rk.groupby("pasta").agg(servidores=("servidores", "sum"), pes=("pes", "sum"),
                                 orgaos=("cod_org", "count")).reset_index()
    pa = pa[pa.servidores >= 300]
    pa["adesao"] = pa.pes / pa.servidores
    pa = pa.sort_values("adesao", ascending=False)
    st.dataframe(pa, hide_index=True, height=330, key="es_pastas", alt="Adesão por pasta",
                 column_order=["pasta", "servidores", "pes", "adesao", "orgaos"],
                 column_config={"pasta": st.column_config.TextColumn("Pasta", width="large"),
                                "servidores": st.column_config.NumberColumn("Servidores", format="localized"),
                                "pes": st.column_config.NumberColumn("Com matrícula", format="localized"),
                                "adesao": st.column_config.ProgressColumn("Adesão", format="percent", min_value=0,
                                                                          max_value=float(max(0.01, pa.adesao.max()))
                                                                          if len(pa) else 1.0),
                                "orgaos": st.column_config.NumberColumn("Órgãos", format="%d")})
    nc.explicar("es_pastas")

# ----------------------------------------------------------------------------- cursos e temas
wc, pcs = f.where()
cur = nc.q(f"""SELECT cod_curso, count(*) FILTER (WHERE {ESPL}) AS n_e, count(*) AS n_p,
                      count(DISTINCT oc.cod_org) FILTER (WHERE {ESPL}) AS orgaos
               FROM matriculas {JOIN} {wc} GROUP BY 1""", pcs)
cur = cur.merge(nc.cursos(v)[["cod_curso", "nome_curso", "tematica", "conteudista"]], on="cod_curso", how="left")
cur["fatia_e"], cur["fatia_p"] = cur.n_e / max(cur.n_e.sum(), 1), cur.n_p / max(cur.n_p.sum(), 1)
cur["indice"] = cur.fatia_e / cur.fatia_p.where(cur.fatia_p > 0)
st.subheader(":material/school: Cursos e temas")
st.caption("**Índice de preferência** = fatia do curso nas matrículas do Executivo Federal ÷ fatia do curso em toda a "
           "Escola. Acima de 1: mais procurado pelos servidores federais do que pelo público em geral.")
COLS_CURSO = {"nome_curso": st.column_config.TextColumn("Curso", width="large"),
              "n_e": st.column_config.NumberColumn("Matrículas (Exec. Federal)", format="localized"),
              "fatia_e": st.column_config.NumberColumn("% do Exec. Federal", format="percent"),
              "indice": st.column_config.NumberColumn("Índice de preferência", format="%.2f"),
              "orgaos": st.column_config.NumberColumn("Órgãos", format="%d"),
              "tematica": "Temática", "conteudista": "Parceiro Conteudista"}
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.markdown("**Mais procurados pelo Executivo Federal**")
    top = cur.nlargest(15, "n_e")
    top = top.assign(rot=top.nome_curso.fillna("?").str.slice(0, 50), n_txt=top.n_e.map(nc.n),
                     ind_txt=top.indice.map(lambda x: nc.n(x, 2)))
    base = alt.Chart(top).encode(
        y=alt.Y("rot:N", sort=top.rot.tolist(), title=None, axis=alt.Axis(labelLimit=300)),
        x=alt.X("n_e:Q", title="Matrículas no período", axis=alt.Axis(format=",.0f")),
        tooltip=[alt.Tooltip("nome_curso:N", title="Curso"), alt.Tooltip("n_txt:N", title="Matrículas"),
                 alt.Tooltip("ind_txt:N", title="Índice de preferência"), alt.Tooltip("orgaos:Q", title="Órgãos")])
    nc.grafico(base.mark_bar(color=nc.TEAL, cornerRadiusEnd=4, height={"band": 0.72})
               + base.mark_text(align="left", dx=4, fontSize=11).encode(text="n_txt:N"),
               "Cursos mais procurados pelos servidores do Executivo Federal", altura=420, key="es_cursos")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Característicos da Esplanada** (maior índice de preferência)")
    minimo = max(50, int(cur.n_e.quantile(0.9)))
    car = cur[cur.n_e >= minimo].nlargest(12, "indice")
    st.dataframe(car, hide_index=True, key="es_caracteristicos", alt="Cursos característicos do Executivo Federal",
                 column_order=["nome_curso", "n_e", "indice", "orgaos"], column_config=COLS_CURSO, height=210)
    st.markdown("**Pouco procurados pela Esplanada** (entre os 50 maiores da Escola)")
    menos = cur.nlargest(50, "n_p").nsmallest(10, "indice")
    st.dataframe(menos, hide_index=True, key="es_menos_cursos", alt="Cursos populares pouco procurados pelo Executivo Federal",
                 column_order=["nome_curso", "n_e", "indice"], column_config=COLS_CURSO, height=210)
    nc.explicar("es_cursos_tab")

tm = cur.groupby(cur.tematica.fillna("(sem temática)")).agg(n_c=("n_e", "sum"), n_p=("n_p", "sum")).reset_index()
tm = tm.rename(columns={"tematica": "cat"})
tm["pct_c"], tm["pct_p"] = tm.n_c / max(tm.n_c.sum(), 1), tm.n_p / max(tm.n_p.sum(), 1)
a, b = st.columns([3, 2])
with a, st.container(border=True, height="stretch"):
    st.markdown("**Temáticas: Executivo Federal × Escola**")
    nc.barras_comparadas(tm.nlargest(14, "n_c"), "Temática", "es_tematicas", rotulo="Executivo Federal",
                         rotulo_ref="Escola inteira")
    tm["dif"] = tm.pct_c - tm.pct_p
    st.caption("Mais procuradas que a média: " + ", ".join(tm.nlargest(3, "dif").cat) + ". Menos: "
               + ", ".join(tm.nsmallest(3, "dif").cat) + ".")
with b, st.container(border=True, height="stretch"):
    st.markdown("**Perfil: Executivo Federal × Escola**")
    escolha = st.segmented_control("Perfil", ["Faixa etária", "Sexo", "Região"], default="Faixa etária",
                                   key="es_perfil_dim", required=True)
    campo = {"Faixa etária": "faixa_etaria", "Sexo": "sexo", "Região": "regiao"}[escolha]
    pf = nc.q(f"""SELECT {campo} AS cat, count(*) FILTER (WHERE {ESPL}) AS n_c, count(*) AS n_p FROM matriculas {wc}
                  GROUP BY 1 HAVING cat IS NOT NULL AND cat NOT IN ('Não informada')""", pcs)
    pf["pct_c"], pf["pct_p"] = pf.n_c / max(pf.n_c.sum(), 1), pf.n_p / max(pf.n_p.sum(), 1)
    nc.barras_comparadas(pf, escolha, "es_perfil", ordem=sorted(pf.cat) if campo == "faixa_etaria" else None,
                         rotulo="Executivo Federal", rotulo_ref="Escola inteira")

with st.container(border=True):
    st.markdown("**Participação do Executivo Federal nas matrículas da Escola, por mês**")
    ini36 = (pd.Timestamp(f.fim) - pd.DateOffset(months=35)).replace(day=1).date()
    w3, p3 = f.where(periodo=(ini36, f.fim))
    pm = nc.q(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) FILTER (WHERE {ESPL}) AS n_e,
                         count(*) AS n FROM matriculas {w3} GROUP BY 1 ORDER BY 1""", p3)
    pm["fatia"] = pm.n_e / pm.n.where(pm.n > 0)
    pm["f_txt"], pm["n_txt"] = pm.fatia.map(nc.pct), pm.n_e.map(nc.n)
    ch = alt.Chart(pm).mark_line(color=nc.TEAL, strokeWidth=2, point=alt.OverlayMarkDef(size=30)).encode(
        x=alt.X("m:T", title=None, axis=alt.Axis(format="%b/%y")),
        y=alt.Y("fatia:Q", title="% das matrículas da Escola", axis=alt.Axis(format=".0%"), scale=alt.Scale(zero=False)),
        tooltip=[alt.Tooltip("m:T", title="Mês", format="%m/%Y"), alt.Tooltip("f_txt:N", title="Participação"),
                 alt.Tooltip("n_txt:N", title="Matrículas do Exec. Federal")])
    nc.grafico(ch, "Participação mensal dos servidores do Executivo Federal nas matrículas da Escola", altura=240,
               key="es_participacao")

# ----------------------------------------------------------------------------- detalhe do órgão
st.subheader(":material/apartment: Detalhe do órgão")
com_alunos = rk[rk.pes > 0].sort_values("pes", ascending=False)
if com_alunos.empty:
    st.caption("Nenhum órgão do SIAPE com servidores matriculados no período.")
else:
    nomes = dict(zip(com_alunos.cod_org, com_alunos.nome, strict=True))
    cod = st.selectbox("Órgão", list(nomes), format_func=lambda c: nomes[c], key="es_orgao",
                       help="Órgãos com servidores matriculados no período, do maior para o menor.")
    r = rk.set_index("cod_org").loc[cod]
    rank = grandes.set_index("cod_org").adesao.rank(ascending=False, method="min")
    pos = int(rank[cod]) if cod in rank.index and pd.notna(rank[cod]) else None
    with st.grid(5, gap="small"):
        st.metric("Servidores (SIAPE)", nc.n(r.servidores), border=True, height="stretch",
                  help=f"{r.tipo_orgao} · pasta: {r.pasta}")
        st.metric("Com matrícula no período", nc.n(r.pes), None if pd.isna(r.yoy) else nc.pct(r.yoy, sinal=True),
                  delta_description="YoY", border=True, height="stretch")
        st.metric("Adesão", nc.pct(r.adesao), None if adesao_geral is None or pd.isna(r.adesao)
                  else nc.pp(r.adesao - adesao_geral), delta_description="vs Executivo Federal", border=True,
                  height="stretch")
        st.metric("Posição em adesão", f"{pos}º de {len(grandes)}" if pos else "—", border=True, height="stretch",
                  help=f"Entre os órgãos com pelo menos {MIN_SERV} servidores.")
        st.metric("Matrículas por servidor", nc.n(r.mat_serv, 2), border=True, height="stretch")
    wo, po = f.where(extra=f"{ESPL} AND oc.cod_org = ?")
    a, b = st.columns([3, 2])
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Cursos mais procurados pelo órgão no período**")
        oc_cur = nc.q(f"""SELECT cod_curso, count(*) AS n, count(DISTINCT codigo_pessoa) AS pes,
                                 avg(concluiu::INT) FILTER (WHERE {FIN}) AS tx
                          FROM matriculas {JOIN} {wo} GROUP BY 1 ORDER BY 2 DESC LIMIT 20""", po + [cod])
        oc_cur = oc_cur.merge(nc.cursos(v)[["cod_curso", "nome_curso", "tematica"]], on="cod_curso", how="left")
        oc_cur["pct"] = oc_cur.pes / r.servidores if r.servidores else None
        st.dataframe(oc_cur, hide_index=True, height=380, key="es_org_cursos", alt=f"Cursos mais procurados: {nomes[cod]}",
                     column_order=["nome_curso", "n", "pct", "tx", "tematica"],
                     column_config={"nome_curso": st.column_config.TextColumn("Curso", width="large"),
                                    "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                    "pct": st.column_config.NumberColumn("% dos servidores", format="percent"),
                                    "tx": st.column_config.NumberColumn("Conclusão", format="percent"),
                                    "tematica": "Temática"})
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Matrículas por mês (últimos 24 meses)**")
        ini24 = (pd.Timestamp(f.fim) - pd.DateOffset(months=23)).replace(day=1).date()
        wo2, po2 = f.where(periodo=(ini24, f.fim), extra=f"{ESPL} AND oc.cod_org = ?")
        om = nc.q(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n,
                             count(DISTINCT codigo_pessoa) AS pes FROM matriculas {JOIN} {wo2} GROUP BY 1 ORDER BY 1""",
                  po2 + [cod])
        om["mes"] = om.m.map(lambda x: f"{nc.MESES[pd.Timestamp(x).month - 1][:3]}/{pd.Timestamp(x):%y}")
        om["n_txt"], om["p_txt"] = om.n.map(nc.n), om.pes.map(nc.n)
        ch = alt.Chart(om).mark_bar(color=nc.TEAL, cornerRadiusEnd=3, width={"band": 0.7}).encode(
            x=alt.X("mes:O", sort=None, title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("n:Q", title="Matrículas", axis=alt.Axis(format=",.0f")),
            tooltip=[alt.Tooltip("mes:N", title="Mês"), alt.Tooltip("n_txt:N", title="Matrículas"),
                     alt.Tooltip("p_txt:N", title="Servidores")])
        nc.grafico(ch, f"Matrículas mensais dos servidores de {nomes[cod]}", altura=330, key="es_org_mensal")
    insts = nc.q("SELECT instituicao, metodo FROM orgao_correspondencia WHERE cod_org = ? ORDER BY 1", [cod])
    st.caption("Instituições informadas pelos alunos e somadas neste órgão: "
               + "; ".join(f"{i}" + (" (correspondência manual)" if m == "manual" else "")
                           for i, m in insts.itertuples(index=False)))

# ----------------------------------------------------------------------------- sem correspondência
with st.expander("Instituições federais sem órgão correspondente no SIAPE", icon=":material/link_off:"):
    wn, pn = f.where(extra=f"{ESPL} AND oc.cod_org IS NULL AND instituicao IS NOT NULL")
    sem = nc.q(f"""SELECT instituicao, count(DISTINCT codigo_pessoa) AS pes, count(*) AS mat
                   FROM matriculas {JOIN} {wn} GROUP BY 1 ORDER BY 2 DESC""", pn)
    st.caption("Órgãos fora do SIAPE publicado (PF, PRF, Banco Central, estatais) ou com nomes antigos (ex.: "
               "ministérios extintos). Para ligar uma instituição a um órgão, acrescente uma linha em "
               "tabelas/orgaos_correspondencia.csv e rode `docker compose exec bi-evg python bi/atualizar.py --referencias`.")
    st.dataframe(sem, hide_index=True, height=300, key="es_sem_corr", alt="Instituições sem correspondência",
                 column_config={"instituicao": st.column_config.TextColumn("Instituição informada", width="large"),
                                "pes": st.column_config.NumberColumn("Servidores com matrícula", format="localized"),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized")})
