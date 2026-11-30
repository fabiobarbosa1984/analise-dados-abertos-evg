"""
Análise de um curso: ficha (lançamento, catálogo, inscrições), desempenho no período (posição, YoY/MoM),
evolução de matrículas e conclusão em toda a história, momentos de maior e menor procura (meses, dias,
sazonalidade, horários), público comparado com a plataforma, conclusão por grupo, alcance territorial e
trajetória dos alunos (o que fizeram antes e depois), além das turmas.

Os filtros de curso, temática, conteudista e eixo da barra lateral só restringem a **lista** de cursos; os de
perfil e território (UF, sexo, cor/raça...) valem para os números. As seções de história usam todas as datas; as
marcadas "no período" usam o período da barra lateral. Cálculos puros em :mod:`analise_curso`.
"""
import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

import analise_curso as ac
import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
ref = nc.info()["ultimo_dia"]
IGN = ("cursos", "tematicas", "conteudistas", "eixos")    # filtros que só escolhem o curso
FIN = nc.FINALIZADA
TEXTO = "#1F2937"

# ----------------------------------------------------------------------------- escolha do curso
cat = nc.cursos(nc.versao_db())
com_catalogo = "no_catalogo" in cat.columns
lista = cat
if f.cursos:
    lista = lista[lista.cod_curso.isin(f.cursos)]
else:
    if f.tematicas:
        lista = lista[lista.tematica.isin(f.tematicas)]
    if f.conteudistas:
        lista = lista[lista.conteudista.isin(f.conteudistas)]
    if f.eixos and "eixos_lista" in lista:
        # cursos fora do catálogo têm eixos_lista vazia (pd.NA/None): não entram no filtro por eixo
        lista = lista[lista.eixos_lista.map(
            lambda e: hasattr(e, "__iter__") and not isinstance(e, str) and bool(set(e) & set(f.eixos)))]
if lista.empty:
    lista = cat
nomes = dict(zip(lista.cod_curso, lista.nome_curso, strict=True))
totais = dict(zip(lista.cod_curso, lista.total_matriculas, strict=True))
pedido = st.session_state.pop("_abrir_curso", None)          # vindo do botão do Ranking de cursos
if pedido in nomes:
    st.session_state["cu_curso"] = pedido
elif st.session_state.get("cu_curso") not in nomes:
    st.session_state.pop("cu_curso", None)
cod = st.selectbox("Curso", list(nomes), key="cu_curso",
                   format_func=lambda c: f"{nomes[c]} · {nc.compacto(totais[c])} matrículas",
                   help="Digite para buscar. Ordem: total de matrículas. Os filtros de curso, temática, conteudista "
                        "e eixo da barra lateral restringem esta lista; os de perfil e território valem para os números.")
dc = cat.set_index("cod_curso").loc[cod]

wh, ph = f.where(periodo=False, ignorar=IGN, extra="cod_curso = ?")
ph = ph + [cod]
tot = nc.q1(f"""SELECT count(*) AS mat, count(DISTINCT codigo_pessoa) AS pessoas,
                       avg(concluiu::INT) FILTER (WHERE {FIN}) AS tx_conc,
                       min(dia_matricula) AS primeira, max(dia_matricula) AS ultima,
                       count(DISTINCT cod_turma) AS turmas, max(dt_fim_insc) AS insc_ate
                FROM matriculas {wh}""", ph)
if not tot.mat:
    st.info("Nenhuma matrícula deste curso com os filtros de perfil e território atuais.", icon=":material/info:")
    st.stop()

# ----------------------------------------------------------------------------- ficha
st.markdown(f"### {dc.nome_curso}")
selos = []
if isinstance(dc.tematica, str):
    selos.append(f":blue-badge[:material/category: {dc.tematica}]")
if isinstance(dc.conteudista, str):
    selos.append(f":violet-badge[:material/handshake: {dc.conteudista}]")
if pd.notna(dc.carga_horaria):
    selos.append(f":gray-badge[:material/schedule: {nc.n(dc.carga_horaria)} h]")
if com_catalogo:
    selos.append(":green-badge[:material/menu_book: No catálogo]" if bool(dc.get("no_catalogo"))
                 else ":gray-badge[Fora do catálogo]")
insc = pd.Timestamp(tot.insc_ate) if pd.notna(tot.insc_ate) else None
if insc is not None:
    if insc.year > ref.year + 5:
        selos.append(":green-badge[:material/lock_open: Inscrições abertas (turma permanente)]")
    elif insc.date() >= ref:
        selos.append(f":green-badge[:material/lock_open: Inscrições abertas até {insc:%d/%m/%Y}]")
    else:
        selos.append(f":orange-badge[:material/lock: Inscrições encerradas em {insc:%d/%m/%Y}]")
st.markdown(" ".join(selos))

primeira = pd.Timestamp(tot.primeira)
lanc = pd.Timestamp(dc.data_lancamento) if com_catalogo and pd.notna(dc.get("data_lancamento")) else None
idade_anos = (pd.Timestamp(ref) - (lanc or primeira)).days / 365.25
with st.grid(5, gap="small"):
    st.metric("Lançamento", f"{(lanc or primeira):%d/%m/%Y}", border=True, height="stretch",
              help=("Data de lançamento no catálogo oficial. " if lanc is not None else "Curso sem data no catálogo: "
                    "vale a 1ª matrícula. ") + f"1ª matrícula na base: {primeira:%d/%m/%Y}; "
                   f"no ar há {nc.n(idade_anos, 1)} anos.")
    st.metric("Matrículas na história", nc.compacto(tot.mat), border=True, height="stretch",
              help=f"{nc.n(tot.mat)} matrículas de {primeira:%d/%m/%Y} a {pd.Timestamp(tot.ultima):%d/%m/%Y}.")
    st.metric("Alunos distintos", nc.compacto(tot.pessoas), border=True, height="stretch",
              help=f"Pessoas diferentes; em média {nc.n(tot.mat / tot.pessoas, 2)} matrículas por pessoa "
                   "(reinscrições em outras turmas).")
    st.metric("Conclusão na história", nc.pct(tot.tx_conc), border=True, height="stretch",
              help="Concluídas ÷ matrículas encerradas, em toda a história do curso.")
    if com_catalogo and pd.notna(dc.get("avaliacao_media")):
        st.metric("Avaliação dos alunos", f"{nc.n(dc.avaliacao_media, 2)} / 5", border=True, height="stretch",
                  help=f"Média de {nc.n(dc.avaliacoes)} avaliações (catálogo da Escola).")
    else:
        st.metric("Turmas", nc.n(tot.turmas), border=True, height="stretch")

if com_catalogo and bool(dc.get("no_catalogo")):
    with st.expander("Ficha do curso no catálogo oficial", icon=":material/menu_book:"):
        c1, c2 = st.columns([3, 1])
        c1.markdown(f"**Eixos temáticos:** {dc.eixos or '—'}  \n**Competência:** {dc.competencia or '—'}  \n"
                    f"**Público-alvo:** {dc.publico_alvo or '—'}")
        if isinstance(dc.apresentacao, str):
            c1.markdown(dc.apresentacao)
        if isinstance(dc.url, str):
            c2.link_button("Abrir na Escola Virtual", dc.url, icon=":material/open_in_new:", width="stretch")
        detalhes = [f"**Turmas:** {nc.n(tot.turmas)}"]
        if isinstance(dc.get("certificador"), str):
            detalhes.append(f"**Certificador:** {dc.certificador}")
        if pd.notna(dc.get("disponibilidade_dias")):
            detalhes.append(f"**Prazo para concluir:** {nc.n(dc.disponibilidade_dias)} dias")
        if isinstance(dc.get("tipo_oferta"), str):
            detalhes.append(f"**Oferta:** {dc.tipo_oferta}")
        c2.markdown("  \n".join(detalhes))
elif com_catalogo:
    st.caption(":material/info: Curso fora do catálogo público (programa exclusivo ou retirado da vitrine).")

# ----------------------------------------------------------------------------- no período
st.subheader(":material/date_range: No período selecionado")
ant_ini, ant_fim = f.anterior()
wr, pr = f.where(periodo=(ant_ini, f.fim), ignorar=IGN)
rk = nc.q(f"""SELECT cod_curso, count(*) FILTER (WHERE dia_matricula >= ?) AS mat,
                     count(*) FILTER (WHERE dia_matricula < ?) AS mat_ant
              FROM matriculas {wr} GROUP BY 1""", [f.inicio, f.inicio] + pr)
ativos = rk[rk.mat > 0].assign(pos=lambda d: d.mat.rank(ascending=False, method="min"))
ativos_ant = rk[rk.mat_ant > 0].assign(pos=lambda d: d.mat_ant.rank(ascending=False, method="min"))
lin = rk.set_index("cod_curso").reindex([cod]).fillna(0).iloc[0]
pos = ativos.set_index("cod_curso").pos.get(cod)
pos_ant = ativos_ant.set_index("cod_curso").pos.get(cod)
yi, yf = f.ano_anterior()
wy, py = f.where(periodo=(yi, yf), ignorar=IGN, extra="cod_curso = ?")
n_yoy = nc.q1(f"SELECT count(*) AS n FROM matriculas {wy}", py + [cod]).n

# perfil do curso e da plataforma no período (uma leitura só: "eh" marca as linhas do curso)
RACAS = ",".join(f"'{r}'" for r in nc.RACAS_DECLARADAS)
INDICADORES = {   # nome: (valor, base)
    "tx_conc": ("concluiu::INT", FIN),
    "tx_desist": ("(situacao = 'Desistente')::INT", FIN),
    "pct_novos": ("(ordem_pessoa = 1)::INT", "TRUE"),
    "pct_fem": ("(sexo = 'feminino')::INT", "sexo IN ('feminino', 'masculino')"),
    "pct_negros": ("(raca IN ('Preta', 'Parda'))::INT", f"raca IN ({RACAS})"),
    "pct_serv": ("(vinculo = 'Servidor público')::INT", "TRUE"),
    "pct_interior": ("(NOT capital)::INT", "capital IS NOT NULL"),
    "pct_nne": ("(regiao IN ('Norte', 'Nordeste'))::INT", "regiao IS NOT NULL"),
    "pct_pequenos": ("(porte_municipio IN ('1. Até 20 mil', '2. 20 a 100 mil'))::INT", "porte_municipio IS NOT NULL"),
    "idade": ("idade", "idade BETWEEN 14 AND 100"),
}
SITUACOES = ["Concluída", "Desistente", "Reprovado", "Trancada", "Em andamento"]
sel = [f"avg({v}) FILTER (WHERE {b}) AS p_{k}, avg({v}) FILTER (WHERE eh AND {b}) AS c_{k}"
       for k, (v, b) in INDICADORES.items()]
sel += [f"count(*) FILTER (WHERE situacao = '{s}') AS p_sit{i}, count(*) FILTER (WHERE eh AND situacao = '{s}') AS c_sit{i}"
        for i, s in enumerate(SITUACOES)]
wp, pp = f.where(ignorar=IGN)
pf = nc.q1(f"""SELECT count(*) FILTER (WHERE eh) AS mat, count(DISTINCT codigo_pessoa) FILTER (WHERE eh) AS pessoas,
                      {', '.join(sel)}
               FROM (SELECT m.*, i.capital, m.cod_curso = ? AS eh
                     FROM matriculas m LEFT JOIN (SELECT cod_ibge, capital FROM ibge_municipio) i USING (cod_ibge)
                     {wp})""", [cod] + pp)
cur = {k: pf[f"c_{k}"] for k in INDICADORES}
plat = {k: pf[f"p_{k}"] for k in INDICADORES}

with st.grid(5, gap="small"):
    st.metric("Matrículas no período", nc.n(lin.mat),
              None if not lin.mat_ant else nc.pct(nc.variacao(lin.mat, lin.mat_ant), sinal=True),
              delta_description="vs período anterior", border=True, height="stretch")
    st.metric("YoY do período", nc.pct(nc.variacao(lin.mat, n_yoy), sinal=True) if n_yoy else "—", border=True,
              height="stretch", help=f"Período vs mesmas datas do ano anterior ({nc.n(n_yoy)} matrículas).")
    st.metric("Posição no ranking", f"{int(pos)}º de {len(ativos)}" if pos is not None else "—",
              None if pos is None or pos_ant is None else int(pos_ant - pos), border=True, height="stretch",
              delta_description="posições vs período anterior",
              help="Entre os cursos com matrícula no período (com os filtros de perfil e território).")
    st.metric("Conclusão no período", nc.pct(cur["tx_conc"]),
              None if pd.isna(cur["tx_conc"]) or pd.isna(plat["tx_conc"]) else nc.pp(cur["tx_conc"] - plat["tx_conc"]),
              delta_description="vs plataforma", border=True, height="stretch",
              help="Concluídas ÷ encerradas, matrículas feitas no período. Recentes ainda podem concluir.")
    st.metric("Primeiro curso na Escola", nc.pct(cur["pct_novos"]),
              None if pd.isna(cur["pct_novos"]) or pd.isna(plat["pct_novos"]) else nc.pp(cur["pct_novos"] - plat["pct_novos"]),
              delta_description="vs plataforma", delta_color="off", border=True, height="stretch",
              help="% das matrículas do período que foram a 1ª da pessoa na Escola: o curso como porta de entrada.")

nc.bloco_comparacoes(f, "cu", extra="cod_curso = ?", extra_params=[cod], ignorar=IGN,
                     titulo="Comparações ano a ano (YoY) e mês a mês (MoM)")

# ----------------------------------------------------------------------------- evolução
mensal = nc.q(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) AS n,
                         count(*) FILTER (WHERE ordem_pessoa = 1) AS novos,
                         count(*) FILTER (WHERE concluiu) AS conc, count(*) FILTER (WHERE {FIN}) AS enc
                  FROM matriculas {wh} GROUP BY 1 ORDER BY 1""", ph)
mensal["m"] = pd.to_datetime(mensal.m)
wpl, ppl = f.where(periodo=False, ignorar=IGN)
plat_m = nc.q(f"""SELECT date_trunc('month', dia_matricula)::DATE AS m, count(*) FILTER (WHERE concluiu) AS conc,
                         count(*) FILTER (WHERE {FIN}) AS enc
                  FROM matriculas {wpl} GROUP BY 1""", ppl)
plat_m["m"] = pd.to_datetime(plat_m.m)

with st.container(border=True):
    st.subheader(":material/timeline: Evolução desde o lançamento")
    grao = st.segmented_control("Agrupar por", ["Mês", "Trimestre", "Ano"], default="Mês", key="cu_grao", required=True)
    freq = {"Mês": "MS", "Trimestre": "QS", "Ano": "YS"}[grao]
    PLURAL = {"Mês": "meses", "Trimestre": "trimestres", "Ano": "anos"}

    def agrupa(df):
        return df.set_index("m").resample(freq).sum(numeric_only=True).reset_index()
    ev = agrupa(mensal)
    ev["tx"] = ev.conc / ev.enc.where(ev.enc >= 20)
    ev = ev.merge(agrupa(plat_m).assign(tx_plat=lambda d: d.conc / d.enc.where(d.enc > 0))[["m", "tx_plat"]],
                  on="m", how="left")
    ev["no_periodo"] = (ev.m >= pd.Timestamp(f.inicio).to_period(freq[0]).start_time) & (ev.m <= pd.Timestamp(f.fim))
    fmt_t = {"Mês": "%m/%Y", "Trimestre": "%m/%Y", "Ano": "%Y"}[grao]
    ev["n_txt"], ev["tx_txt"], ev["plat_txt"] = ev.n.map(nc.n), ev.tx.map(nc.pct), ev.tx_plat.map(nc.pct)
    ev["novos_txt"] = (ev.novos / ev.n.where(ev.n > 0)).map(nc.pct)
    x = alt.X("m:T", title=None, axis=alt.Axis(format="%Y" if grao == "Ano" else "%b/%y"))
    tip = [alt.Tooltip("m:T", title=grao, format=fmt_t), alt.Tooltip("n_txt:N", title="Matrículas"),
           alt.Tooltip("novos_txt:N", title="Novos alunos"), alt.Tooltip("tx_txt:N", title="Conclusão"),
           alt.Tooltip("plat_txt:N", title="Conclusão da plataforma")]
    barras = alt.Chart(ev).mark_bar(cornerRadiusEnd=2, stroke="white", strokeWidth=0.5).encode(
        x=x, y=alt.Y("n:Q", title="Matrículas", axis=alt.Axis(format=",.0f")),
        color=alt.Color("periodo:N", scale=alt.Scale(domain=["No período selecionado", "Fora do período"],
                                                     range=[nc.TEAL, "#C9CFD4"]), title=None),
        tooltip=tip).transform_calculate(
        periodo="datum.no_periodo ? 'No período selecionado' : 'Fora do período'")
    camadas = [barras]
    if grao == "Mês" and (fx := nc.faixas_campanha(ev.m.min(), ev.m.max(), f, cod)) is not None:
        camadas.insert(0, fx)
    nc.grafico(alt.layer(*camadas), f"Matrículas por {grao.lower()} do curso {dc.nome_curso}", altura=260,
               key="cu_evolucao")

    cc = ev.dropna(subset=["tx"]).melt(id_vars=["m"], value_vars=["tx", "tx_plat"], var_name="serie", value_name="taxa")
    cc["serie"] = cc.serie.map({"tx": "Este curso", "tx_plat": "Plataforma"})
    cc["taxa_txt"] = cc.taxa.map(nc.pct)
    linha = alt.Chart(cc.dropna(subset=["taxa"])).mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=30)).encode(
        x=x, y=alt.Y("taxa:Q", title="Taxa de conclusão", axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, 1])),
        color=alt.Color("serie:N", scale=alt.Scale(domain=["Este curso", "Plataforma"], range=[nc.TEAL, nc.CINZA]),
                        title=None),
        strokeDash=alt.StrokeDash("serie:N", scale=alt.Scale(domain=["Este curso", "Plataforma"], range=[[1, 0], [4, 3]]),
                                  legend=None),
        tooltip=[alt.Tooltip("m:T", title=grao, format=fmt_t), alt.Tooltip("serie:N", title="Série"),
                 alt.Tooltip("taxa_txt:N", title="Conclusão")])
    nc.grafico(linha, f"Taxa de conclusão por {grao.lower()} de matrícula, curso versus plataforma", altura=220,
               key="cu_conclusao")
    st.caption(f"Conclusão pela data da matrícula, só em {PLURAL[grao]} com pelo menos 20 matrículas encerradas. "
               "Nos meses mais recentes parte dos alunos ainda está no prazo, e a taxa tende a subir.")

    anual = mensal.assign(ano=mensal.m.dt.year).groupby("ano").agg(
        n=("n", "sum"), novos=("novos", "sum"), conc=("conc", "sum"), enc=("enc", "sum")).reset_index()
    anual["var"] = anual.n / anual.n.shift(1).where(anual.n.shift(1) > 0) - 1
    anual["pct_novos"] = anual.novos / anual.n
    anual["tx"] = anual.conc / anual.enc.where(anual.enc > 0)
    anual["parcial"] = anual.ano.map(lambda a: "até " + f"{ref:%d/%m}" if a == ref.year else "")
    with st.expander("Resumo por ano", icon=":material/table:"):
        st.dataframe(anual.sort_values("ano", ascending=False), hide_index=True, key="cu_anual",
                     alt="Matrículas e conclusão do curso por ano",
                     column_order=["ano", "parcial", "n", "var", "pct_novos", "conc", "tx"],
                     column_config={"ano": st.column_config.NumberColumn("Ano", format="%d"),
                                    "parcial": st.column_config.TextColumn("Parcial"),
                                    "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                    "var": st.column_config.NumberColumn("vs ano anterior", format="percent"),
                                    "pct_novos": st.column_config.NumberColumn("Novos alunos", format="percent"),
                                    "conc": st.column_config.NumberColumn("Concluídas", format="localized"),
                                    "tx": st.column_config.NumberColumn("Conclusão", format="percent")})
        nc.explicar("cu_anual")

# ----------------------------------------------------------------------------- momentos
diario = nc.q(f"SELECT dia_matricula AS dia, count(*) AS n FROM matriculas {wh} GROUP BY 1 ORDER BY 1", ph)
diario["dia"] = pd.to_datetime(diario.dia)
completos = ac.meses_completos(mensal[["m", "n"]], ref)
maior, menor = ac.extremos_mensais(completos)
campanhas = nc.campanhas_relevantes(nc.ler_campanhas(), nc.contexto_campanhas(f, cod))   # gerais + deste curso
pk = ac.picos(diario, 10, campanhas)
lacuna, lac_de, lac_ate = ac.maior_intervalo(diario.dia, ate=ref)
saz = ac.sazonalidade(completos)

with st.container(border=True):
    st.subheader(":material/insights: Momentos de maior e menor procura")
    with st.grid(4, gap="small"):
        st.metric("Mês de maior procura", "—" if maior is None else ac.rotulo_mes(maior.m),
                  None if maior is None else f"{nc.n(maior.n)} matrículas", delta_color="off", delta_arrow="off",
                  border=True, height="stretch", help="Entre os meses completos desde o lançamento.")
        st.metric("Mês de menor procura", "—" if menor is None else ac.rotulo_mes(menor.m),
                  None if menor is None else (f"{nc.n(menor.n)} matrículas" if menor.n else "nenhuma matrícula"),
                  delta_color="off", delta_arrow="off", border=True, height="stretch",
                  help="Entre os meses completos desde o lançamento (sem o 1º mês e o mês corrente).")
        if pk.empty:
            st.metric("Dia recorde", "—", border=True, height="stretch")
        else:
            topo = pk.iloc[0]
            st.metric("Dia recorde", f"{topo.dia:%d/%m/%Y}", f"{nc.n(topo.n)} matrículas · {topo.dia_semana}",
                      delta_color="off", delta_arrow="off", border=True, height="stretch")
        st.metric("Maior intervalo sem matrículas", f"{nc.n(lacuna)} dias" if lacuna else "nenhum",
                  None if not lacuna else f"{lac_de:%d/%m/%y} a {lac_ate:%d/%m/%y}", delta_color="off",
                  delta_arrow="off", border=True, height="stretch",
                  help="Maior sequência de dias seguidos sem matrícula, entre a 1ª matrícula e o último dia da base. "
                       "Costuma indicar turma fechada ou curso fora do ar.")

    # série do período: diária (até ~13 meses) ou semanal
    per = diario[(diario.dia >= pd.Timestamp(f.inicio)) & (diario.dia <= pd.Timestamp(f.fim))]
    if per.empty:
        st.caption("Sem matrículas no período selecionado.")
    else:
        s = per.set_index("dia").n.reindex(pd.date_range(f.inicio, f.fim, freq="D"), fill_value=0)
        diaria = f.dias <= 400
        if diaria:
            sd = pd.DataFrame({"dia": s.index, "n": s.values, "mm": s.rolling(7, min_periods=1).mean().values})
            unidade = "dia"
        else:
            sw = s.resample("W-MON", label="left", closed="left").sum()
            sd = pd.DataFrame({"dia": sw.index, "n": sw.values, "mm": sw.values})
            unidade = "semana"
        sd["n_txt"], sd["mm_txt"] = sd.n.map(nc.n), sd.mm.map(lambda v: nc.n(v, 1))
        xd = alt.X("dia:T", title=None, axis=alt.Axis(format="%b/%y" if f.dias > 120 else "%d/%m"))
        tip_d = [alt.Tooltip("dia:T", title="Dia" if diaria else "Semana de", format="%d/%m/%Y (%a)"),
                 alt.Tooltip("n_txt:N", title="Matrículas")] + ([alt.Tooltip("mm_txt:N", title="Média de 7 dias")]
                                                                if diaria else [])
        camadas = []
        if (fx := nc.faixas_campanha(f.inicio, f.fim, f, cod)) is not None:
            camadas.append(fx)
        camadas.append(alt.Chart(sd).mark_line(color="#B7C0C7", strokeWidth=1).encode(
            x=xd, y=alt.Y("n:Q", title=f"Matrículas por {unidade}", axis=alt.Axis(format=",.0f")), tooltip=tip_d))
        if diaria:
            camadas.append(alt.Chart(sd).mark_line(color=nc.TEAL, strokeWidth=2).encode(x=xd, y="mm:Q", tooltip=tip_d))
        # 5 picos distintos: separados por ~1/15 da largura (evita marcar dias vizinhos do mesmo evento)
        top = ac.picos_espacados(sd, 5, max(3, len(sd) // 15)).assign(rot=lambda d: d.dia.dt.strftime("%d/%m"))
        camadas.append(alt.Chart(top).mark_point(color=nc.LARANJA, filled=True, size=60, stroke="white").encode(
            x=xd, y="n:Q", tooltip=tip_d))
        camadas.append(alt.Chart(top).mark_text(dy=-10, fontSize=11, color=TEXTO).encode(x=xd, y="n:Q", text="rot:N"))
        nc.grafico(alt.layer(*camadas), f"Matrículas por {unidade} no período, com os 5 maiores picos", altura=260,
                   key="cu_diario")

    a, b = st.columns(2)
    with a:
        st.markdown("**Sazonalidade: meses mais e menos procurados**")
        if saz.empty:
            st.caption("O curso ainda não tem um ano completo (janeiro a dezembro) para medir sazonalidade.")
        else:
            saz["lado"] = saz.indice.map(lambda v: "Acima do mês típico" if v >= 100 else "Abaixo do mês típico")
            saz["txt"] = saz.indice.map(nc.n)
            saz["faixa_txt"] = saz.apply(lambda r: f"{nc.n(r.minimo)} a {nc.n(r.maximo)}", axis=1)
            xs = alt.X("rotulo:N", sort=ac.MESES_CURTOS, title=None, axis=alt.Axis(labelAngle=0, grid=False))
            tip_s = [alt.Tooltip("rotulo:N", title="Mês"), alt.Tooltip("txt:N", title="Índice médio"),
                     alt.Tooltip("faixa_txt:N", title="Menor e maior entre os anos")]
            barras = alt.Chart(saz).mark_bar(width={"band": 0.7}, cornerRadius=3).encode(
                x=xs, y=alt.Y("indice:Q", title="Índice (100 = mês típico)", scale=alt.Scale(zero=False)),
                y2=alt.datum(100),
                color=alt.Color("lado:N", scale=alt.Scale(domain=["Acima do mês típico", "Abaixo do mês típico"],
                                                          range=[nc.ALTA, nc.QUEDA]), title=None),
                tooltip=tip_s)
            faixa = alt.Chart(saz).mark_rule(color=TEXTO, opacity=0.35).encode(x=xs, y="minimo:Q", y2="maximo:Q",
                                                                              tooltip=tip_s)
            cem = alt.Chart(pd.DataFrame({"y": [100]})).mark_rule(color=nc.CINZA).encode(y="y:Q")
            nc.grafico(faixa + barras + cem, "Índice de sazonalidade das matrículas do curso por mês do ano",
                       altura=260, key="cu_sazonal")
            fortes = saz.nlargest(2, "indice").rotulo.tolist()
            fracos = saz.nsmallest(2, "indice").rotulo.tolist()
            st.caption(f"Com base em {saz.anos.iloc[0]} ano(s) completo(s): procura mais forte em **{' e '.join(fortes)}**, "
                       f"mais fraca em **{' e '.join(fracos)}**. Bom para planejar divulgação e abertura de turmas.")
    with b:
        st.markdown("**Dias e horários das inscrições (período)**")
        wt, pt = f.where(ignorar=IGN, extra="cod_curso = ? AND dt_matricula::TIME <> TIME '00:00:00'")
        hm = nc.q(f"SELECT dia_semana, hora, count(*) AS n FROM matriculas {wt} GROUP BY ALL", pt + [cod])
        if hm.empty:
            st.caption("Sem horário registrado para as matrículas do período.")
        else:
            dias = {1: "Seg", 2: "Ter", 3: "Qua", 4: "Qui", 5: "Sex", 6: "Sáb", 7: "Dom"}
            hm["dia"] = hm.dia_semana.map(dias)
            hm["pct"] = hm.n / hm.n.sum()
            ch = alt.Chart(hm).mark_rect(cornerRadius=2, stroke="white", strokeWidth=1).encode(
                x=alt.X("hora:O", title="Hora do dia", axis=alt.Axis(grid=False, labelAngle=0, values=list(range(0, 24, 3)))),
                y=alt.Y("dia:N", sort=list(dias.values()), title=None, axis=alt.Axis(grid=False)),
                color=alt.Color("n:Q", title="Matrículas", scale=alt.Scale(scheme="teals"),
                                legend=alt.Legend(format=",.0f", orient="bottom", gradientLength=200)),
                tooltip=[alt.Tooltip("dia:N", title="Dia"), alt.Tooltip("hora:O", title="Hora"),
                         alt.Tooltip("n:Q", title="Matrículas", format=",.0f"),
                         alt.Tooltip("pct:Q", title="% do total", format=".1%")])
            nc.grafico(ch, "Matrículas do curso por dia da semana e hora no período", altura=230, key="cu_horario")
            th = hm.loc[hm.n.idxmax()]
            por_dia = hm.groupby("dia").n.sum()
            st.caption(f"Pico: **{th.dia} às {int(th.hora)}h**. Dia mais forte: **{por_dia.idxmax()}**; mais fraco: "
                       f"**{por_dia.idxmin()}**.")

    if not pk.empty:
        st.markdown("**Os 10 dias com mais matrículas na história**")
        st.dataframe(pk, hide_index=True, key="cu_picos", alt="Dias de maior procura do curso",
                     column_config={"dia": st.column_config.DateColumn("Dia", format="DD/MM/YYYY"),
                                    "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                    "dia_semana": "Dia da semana",
                                    "media_4sem": st.column_config.NumberColumn("Média diária nas 4 semanas antes",
                                                                                format="%.1f"),
                                    "vezes_normal": st.column_config.NumberColumn("Vezes o normal", format="%.1f×"),
                                    "campanha": "Campanha cadastrada no dia"})
        nc.explicar("cu_picos")

# ----------------------------------------------------------------------------- público
DIMS = {"faixa_etaria": "Faixa etária", "raca": "Cor/raça", "regiao": "Região de residência",
        "esfera": "Esfera (servidores)", "porte_municipio": "Porte do município", "sexo": "Sexo"}
ROTULOS = {"pct_fem": "Mulheres", "pct_negros": "Pretos e pardos", "pct_serv": "Servidores públicos",
           "pct_novos": "Primeiro curso na Escola", "pct_interior": "Moram fora das capitais",
           "pct_nne": "Norte e Nordeste", "pct_pequenos": "Municípios até 100 mil hab.",
           "tx_conc": "Taxa de conclusão", "tx_desist": "Taxa de desistência"}


def barras_vs(d: pd.DataFrame, titulo: str, key: str, ordem: list | None = None) -> None:
    """Barras = este curso; traço = plataforma (mesma categoria)."""
    d = d.assign(c_txt=d.pct_c.map(nc.pct), p_txt=d.pct_p.map(nc.pct), dif_txt=(d.pct_c - d.pct_p).map(nc.pp),
                 n_txt=d.n_c.map(nc.n))
    ordem = ordem or d.sort_values("pct_c", ascending=False).cat.tolist()
    y = alt.Y("cat:N", sort=ordem, title=None, axis=alt.Axis(labelLimit=150, grid=False))
    cores = alt.Scale(domain=["Este curso", "Plataforma"], range=[nc.TEAL, TEXTO])
    tip = [alt.Tooltip("cat:N", title=titulo), alt.Tooltip("c_txt:N", title="Este curso"),
           alt.Tooltip("p_txt:N", title="Plataforma"), alt.Tooltip("dif_txt:N", title="Diferença"),
           alt.Tooltip("n_txt:N", title="Matrículas do curso")]
    barras = alt.Chart(d).transform_calculate(serie="'Este curso'").mark_bar(
        cornerRadiusEnd=4, height={"band": 0.7}).encode(
        y=y, x=alt.X("pct_c:Q", title="% das matrículas", axis=alt.Axis(format=".0%")),
        color=alt.Color("serie:N", scale=cores, title=None), tooltip=tip)
    traco = alt.Chart(d).transform_calculate(serie="'Plataforma'").mark_tick(thickness=2.5, size=18).encode(
        y=y, x="pct_p:Q", color=alt.Color("serie:N", scale=cores, title=None), tooltip=tip)
    nc.grafico(barras + traco, f"{titulo}: matrículas do curso comparadas à plataforma",
               altura=max(110, 30 * len(d) + 30), key=key)


st.subheader(":material/groups: Quem faz o curso (período)")
if not pf.mat:
    st.info("Sem matrículas do curso no período selecionado: escolha um período maior na barra lateral.",
            icon=":material/info:")
else:
    a, b = st.columns([3, 2])
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Perfil do curso comparado à plataforma**")
        perfil = ac.perfil_comparado(cur, plat, ROTULOS)
        longo = perfil.melt(id_vars=["indicador", "dif"], value_vars=["curso", "plataforma"], var_name="serie",
                            value_name="valor")
        longo["serie"] = longo.serie.map({"curso": "Este curso", "plataforma": "Plataforma"})
        longo["valor_txt"], longo["dif_txt"] = longo.valor.map(nc.pct), longo.dif.map(nc.pp)
        yi_ = alt.Y("indicador:N", sort=list(ROTULOS.values()), title=None, axis=alt.Axis(labelLimit=220, grid=False))
        xv = alt.X("valor:Q", title=None, axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, 1]))
        tip_p = [alt.Tooltip("indicador:N", title="Indicador"), alt.Tooltip("serie:N", title="Série"),
                 alt.Tooltip("valor_txt:N", title="Valor"), alt.Tooltip("dif_txt:N", title="Curso − plataforma")]
        haste = alt.Chart(perfil).mark_rule(color="#C9CFD4", strokeWidth=3).encode(
            y=yi_, x=alt.X("curso:Q", scale=alt.Scale(domain=[0, 1])), x2="plataforma:Q")
        pontos = alt.Chart(longo).mark_circle(size=140, opacity=1, stroke="white", strokeWidth=1.5).encode(
            y=yi_, x=xv, color=alt.Color("serie:N", scale=alt.Scale(domain=["Este curso", "Plataforma"],
                                                                     range=[nc.TEAL, nc.CINZA]), title=None),
            tooltip=tip_p)
        rot = alt.Chart(perfil.assign(txt=perfil.apply(lambda r: f"{nc.pct(r.curso, 0)} ({nc.pp(r.dif, 0)})", axis=1),
                                      xpos=perfil[["curso", "plataforma"]].max(axis=1))).mark_text(
            align="left", dx=10, fontSize=11, color=TEXTO).encode(y=yi_, x="xpos:Q", text="txt:N")
        nc.grafico(haste + pontos + rot, "Indicadores de perfil do curso comparados à média da plataforma",
                   altura=330, key="cu_perfil")
        st.caption(f"{nc.n(pf.mat)} matrículas de {nc.n(pf.pessoas)} pessoas no período. Idade média: "
                   f"**{nc.n(cur['idade'])} anos** (plataforma: {nc.n(plat['idade'])}). Entre parênteses, a "
                   "diferença para a plataforma em pontos percentuais.")
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Situação das matrículas**")
        sit = pd.DataFrame({"cat": SITUACOES, "n_c": [pf[f"c_sit{i}"] for i in range(len(SITUACOES))],
                            "n_p": [pf[f"p_sit{i}"] for i in range(len(SITUACOES))]})
        sit["pct_c"], sit["pct_p"] = sit.n_c / sit.n_c.sum(), sit.n_p / sit.n_p.sum()
        barras_vs(sit, "Situação", "cu_situacao", ordem=SITUACOES)
        st.caption("Barras: este curso. Traço: média da plataforma no mesmo período e filtros. Matrículas feitas no "
                   "período; as mais recentes ainda estão em andamento.")

    # grupos (uma leitura com GROUPING SETS): distribuição e conclusão do curso vs plataforma
    gr = nc.q(f"""SELECT {', '.join(DIMS)}, {', '.join(f'grouping({c}) AS g_{c}' for c in DIMS)},
                         count(*) FILTER (WHERE eh) AS n_c, count(*) AS n_p,
                         count(*) FILTER (WHERE eh AND concluiu) AS conc_c, count(*) FILTER (WHERE eh AND {FIN}) AS enc_c,
                         count(*) FILTER (WHERE concluiu) AS conc_p, count(*) FILTER (WHERE {FIN}) AS enc_p
                  FROM (SELECT *, cod_curso = ? AS eh FROM matriculas {wp})
                  GROUP BY GROUPING SETS ({', '.join(f'({c})' for c in DIMS)})""", [cod] + pp)

    def grupo(col: str) -> pd.DataFrame:
        d = gr[(gr[f"g_{col}"] == 0) & gr[col].notna()].rename(columns={col: "cat"})
        d = d[d.cat != "Não informada"].copy()
        d["pct_c"], d["pct_p"] = d.n_c / d.n_c.sum(), d.n_p / d.n_p.sum()
        return d

    with st.container(border=True):
        st.markdown("**Distribuição do público do curso × plataforma**")
        st.caption("Barras: este curso. Traço: plataforma. Percentuais sobre as matrículas com a informação.")
        cols = st.columns(3)
        for i, (col, titulo) in enumerate(DIMS.items()):
            with cols[i % 3]:
                d = grupo(col)
                st.markdown(f"**{titulo}**")
                if d.n_c.sum() == 0:
                    st.caption("Sem informação.")
                    continue
                ordem = None
                if col in ("faixa_etaria", "porte_municipio"):
                    d = d.sort_values("cat")
                    d["cat"] = d.cat.str.replace(r"^\d\. ", "", regex=True)
                    ordem = d.cat.tolist()
                barras_vs(d, titulo, f"cu_dist_{col}", ordem=ordem)

    a, b = st.columns(2)
    with a, st.container(border=True, height="stretch"):
        st.markdown("**Conclusão por grupo de alunos (período)**")
        partes = []
        for col, titulo in [("sexo", "Sexo"), ("raca", "Cor/raça"), ("faixa_etaria", "Faixa etária"),
                            ("regiao", "Região")]:
            d = grupo(col)
            d = d[(d.enc_c >= 30) & (d.cat != "Não quero informar")]
            d = d.sort_values("cat") if col == "faixa_etaria" else d.sort_values("n_c", ascending=False)
            partes.append(d.assign(dim=titulo, tx_c=d.conc_c / d.enc_c, tx_p=d.conc_p / d.enc_p.where(d.enc_p > 0)))
        cg = pd.concat(partes, ignore_index=True)
        if cg.empty or pd.isna(cur["tx_conc"]):
            st.caption("Poucas matrículas encerradas no período para comparar grupos (mínimo de 30 por grupo).")
        else:
            cg["rot"] = cg.dim + " · " + cg.cat
            cg["c_txt"], cg["p_txt"] = cg.tx_c.map(nc.pct), cg.tx_p.map(nc.pct)
            cg["dif_txt"] = (cg.tx_c - cur["tx_conc"]).map(nc.pp)
            cg["enc_txt"] = cg.enc_c.map(nc.n)
            cg["lado"] = (cg.tx_c >= cur["tx_conc"]).map({True: "Acima da média do curso",
                                                           False: "Abaixo da média do curso"})
            yg = alt.Y("rot:N", sort=cg.rot.tolist(), title=None, axis=alt.Axis(labelLimit=220, grid=False))
            tip_g = [alt.Tooltip("rot:N", title="Grupo"), alt.Tooltip("c_txt:N", title="Conclusão no curso"),
                     alt.Tooltip("dif_txt:N", title="vs média do curso"),
                     alt.Tooltip("p_txt:N", title="Mesmo grupo na plataforma"),
                     alt.Tooltip("enc_txt:N", title="Matrículas encerradas")]
            pts = alt.Chart(cg).mark_circle(size=110, opacity=1, stroke="white", strokeWidth=1).encode(
                y=yg, x=alt.X("tx_c:Q", title="Taxa de conclusão no curso", axis=alt.Axis(format=".0%"),
                              scale=alt.Scale(zero=False, padding=12)),
                color=alt.Color("lado:N", scale=alt.Scale(domain=["Acima da média do curso", "Abaixo da média do curso"],
                                                          range=[nc.ALTA, nc.QUEDA]), title=None),
                tooltip=tip_g)
            ref_c = alt.Chart(pd.DataFrame({"x": [cur["tx_conc"]]})).mark_rule(
                strokeDash=[4, 3], color=nc.CINZA).encode(x="x:Q")
            nc.grafico(ref_c + pts, "Taxa de conclusão do curso por grupo de alunos",
                       altura=max(160, 24 * len(cg) + 40), key="cu_conc_grupos")
            st.caption(f"Linha tracejada: média do curso ({nc.pct(cur['tx_conc'])}). Só grupos com pelo menos 30 "
                       "matrículas encerradas.")
    wu, pu = f.where(ignorar=IGN, extra="cod_curso = ?")
    with b, st.container(border=True, height="stretch"):
        st.markdown("**Alunos por 100 mil habitantes, por UF (período)**")
        uf = nc.q(f"SELECT uf_pessoa AS uf, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {wu} GROUP BY 1",
                  pu + [cod])
        uf = uf.merge(nc.q("SELECT uf, cod_uf, uf_nome, populacao::DOUBLE AS habitantes FROM ibge_uf"), on="uf")
        if uf.empty:
            st.caption("Sem alunos com UF informada.")
        else:
            uf["alcance"] = uf.pes / uf.habitantes * 1e5
            uf["alc_txt"], uf["pes_txt"] = uf.alcance.map(lambda v: nc.n(v, 1)), uf.pes.map(nc.n)
            nc.grafico(nc.mapa(uf, "cod_uf", "alcance", "Alunos/100 mil hab.", teto=nc.teto_extremo(uf.alcance),
                               formato=",.1f", tooltip=[("uf_nome", "UF"), ("alc_txt", "Alunos/100 mil hab."),
                                                        ("pes_txt", "Alunos")]),
                       f"Mapa de penetração por UF do curso {dc.nome_curso}", altura=380, key="cu_mapa")

    mun = nc.q(f"""SELECT cod_ibge, count(DISTINCT codigo_pessoa) AS pes FROM matriculas {wu} AND cod_ibge IS NOT NULL
                   GROUP BY 1""", pu + [cod])
    mun = mun.merge(nc.q("SELECT cod_ibge, municipio, uf, populacao::DOUBLE AS habitantes FROM ibge_municipio"),
                    on="cod_ibge")
    mun["alcance"] = mun.pes / mun.habitantes * 1e5
    with st.expander(f"Municípios com alunos no período ({nc.n(len(mun))} de 5.570)", icon=":material/location_city:"):
        st.dataframe(mun.sort_values("pes", ascending=False), hide_index=True, key="cu_municipios", height=320,
                     alt="Municípios com alunos do curso",
                     column_order=["municipio", "uf", "pes", "habitantes", "alcance"],
                     column_config={"municipio": "Município", "uf": "UF",
                                    "pes": st.column_config.NumberColumn("Alunos", format="localized"),
                                    "habitantes": st.column_config.NumberColumn("Habitantes", format="localized"),
                                    "alcance": st.column_config.NumberColumn("Alunos/100 mil hab.", format="%.1f")})
        nc.explicar("cu_municipios")

# ----------------------------------------------------------------------------- trajetória
with st.container(border=True):
    st.subheader(":material/route: Trajetória dos alunos")
    st.caption("Toda a história e todos os alunos do curso (sem filtros): o que fizeram antes e depois da 1ª "
               "matrícula neste curso.")
    limite12 = ref - dt.timedelta(days=365)
    tj = nc.q1("""WITH a AS (SELECT codigo_pessoa, min(dt_matricula) AS t FROM matriculas WHERE cod_curso = ? GROUP BY 1),
                  o AS (SELECT a.codigo_pessoa, any_value(a.t) AS t,
                               count(m.cod_curso) FILTER (WHERE m.dt_matricula < a.t) AS antes,
                               count(m.cod_curso) FILTER (WHERE m.dt_matricula > a.t AND m.cod_curso <> ?) AS depois,
                               count(m.cod_curso) FILTER (WHERE m.dt_matricula > a.t AND m.cod_curso <> ?
                                                          AND m.dt_matricula <= a.t + INTERVAL 365 DAY) AS depois_12m
                        FROM a LEFT JOIN matriculas m USING (codigo_pessoa) GROUP BY 1)
                  SELECT count(*) AS alunos, avg((antes = 0)::INT) AS estreia, avg(depois) AS media_depois,
                         avg((depois_12m > 0)::INT) FILTER (WHERE t::DATE <= ?) AS continuou_12m,
                         avg((antes > 0)::INT) AS veteranos
                  FROM o""", [cod, cod, cod, limite12])
    with st.grid(4, gap="small"):
        st.metric("Começaram na Escola por este curso", nc.pct(tj.estreia), border=True, height="stretch",
                  help="% dos alunos para quem este foi o primeiro curso na Escola (porta de entrada).")
        st.metric("Já tinham feito outro curso", nc.pct(tj.veteranos), border=True, height="stretch")
        st.metric("Fizeram outro curso em até 12 meses", nc.pct(tj.continuou_12m), border=True, height="stretch",
                  help="Entre os alunos que começaram este curso há mais de 12 meses: % que se matriculou em outro "
                       "curso nos 12 meses seguintes.")
        st.metric("Cursos feitos depois, em média", nc.n(tj.media_depois, 1), border=True, height="stretch",
                  help="Matrículas em outros cursos após a 1ª matrícula neste (alunos recentes ainda têm pouco tempo).")
    cx = nc.q("""WITH a AS (SELECT codigo_pessoa, min(dt_matricula) AS t FROM matriculas WHERE cod_curso = ? GROUP BY 1)
                 SELECT m.cod_curso, any_value(m.nome_curso) AS curso,
                        count(DISTINCT m.codigo_pessoa) FILTER (WHERE m.dt_matricula < a.t) AS antes,
                        count(DISTINCT m.codigo_pessoa) FILTER (WHERE m.dt_matricula > a.t) AS depois
                 FROM matriculas m JOIN a USING (codigo_pessoa) WHERE m.cod_curso <> ? GROUP BY 1""", [cod, cod])
    a, b = st.columns(2)
    for col, campo, titulo, key in [(a, "antes", "Cursos mais feitos **antes** deste", "cu_antes"),
                                    (b, "depois", "Cursos mais feitos **depois** deste", "cu_depois")]:
        with col:
            st.markdown(titulo)
            t = cx.nlargest(10, campo).assign(pct=lambda d, c=campo: d[c] / tj.alunos)
            t = t[t[campo] > 0]
            if t.empty:
                st.caption("Nenhum.")
                continue
            st.dataframe(t[["curso", "pct", campo]], hide_index=True, key=key, alt=titulo.replace("**", ""),
                         column_config={"curso": st.column_config.TextColumn("Curso", width="large"),
                                        "pct": st.column_config.ProgressColumn("% dos alunos", format="percent",
                                                                               min_value=0, max_value=float(t.pct.max())),
                                        campo: st.column_config.NumberColumn("Alunos", format="localized")})
            nc.explicar(key)

# ----------------------------------------------------------------------------- turmas
with st.expander(f"Turmas ({nc.n(tot.turmas)})", icon=":material/calendar_month:"):
    turmas = nc.q(f"""SELECT any_value(nome_turma) AS turma, min(dt_inicio_insc) AS insc_de, max(dt_fim_insc) AS insc_ate,
                             count(*) AS mat, min(dia_matricula) AS primeira, max(dia_matricula) AS ultima,
                             avg(concluiu::INT) FILTER (WHERE {FIN}) AS tx,
                             count(*) FILTER (WHERE situacao = 'Em andamento') AS andamento
                      FROM matriculas WHERE cod_curso = ? GROUP BY cod_turma ORDER BY insc_de DESC NULLS LAST""", [cod])
    st.dataframe(turmas, hide_index=True, height=300, key="cu_turmas", alt="Turmas do curso",
                 column_config={"turma": st.column_config.TextColumn("Turma", width="large"),
                                "insc_de": st.column_config.DateColumn("Inscrições de", format="DD/MM/YYYY"),
                                "insc_ate": st.column_config.DateColumn("até", format="DD/MM/YYYY"),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized"),
                                "primeira": st.column_config.DateColumn("1ª matrícula", format="DD/MM/YYYY"),
                                "ultima": st.column_config.DateColumn("Última", format="DD/MM/YYYY"),
                                "tx": st.column_config.NumberColumn("Conclusão", format="percent"),
                                "andamento": st.column_config.NumberColumn("Em andamento", format="localized")})
