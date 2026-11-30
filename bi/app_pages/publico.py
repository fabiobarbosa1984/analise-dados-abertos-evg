"""
Perfil do público: pirâmide etária, cor/raça comparada ao Censo 2022, conclusão e desistência por grupo
(equidade), servidores por esfera e poder, instituições, deficiência, estrangeiros e fidelização
(quantos cursos cada pessoa já fez e quantos novos alunos voltam em até 90 dias).
"""
import altair as alt
import pandas as pd
import streamlit as st

import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
w, p = f.where()

k = nc.q1(f"""
SELECT count(DISTINCT codigo_pessoa)                                                     AS pessoas,
       count(DISTINCT codigo_pessoa) FILTER (WHERE sexo = 'feminino')                    AS mulheres,
       median(idade) FILTER (WHERE idade BETWEEN 14 AND 100)                             AS idade_mediana,
       count(DISTINCT codigo_pessoa) FILTER (WHERE vinculo = 'Servidor público')         AS servidores,
       count(DISTINCT codigo_pessoa) FILTER (WHERE deficiencia IS NOT NULL AND deficiencia <> 'Nenhuma') AS pcd,
       count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ('Preta', 'Parda'))           AS negros,
       count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ('Branca','Preta','Parda','Amarela','Indigena')) AS raca_decl,
       count(DISTINCT codigo_pessoa) FILTER (WHERE nacionalidade IS NOT NULL AND nacionalidade <> 'BR') AS estrangeiros
FROM matriculas {w}""", p)
if not k.pessoas:
    st.info("Nenhuma matrícula com os filtros atuais.", icon=":material/info:")
    st.stop()

with st.grid(6, gap="small"):
    st.metric("Pessoas", nc.compacto(k.pessoas), border=True, height="stretch")
    st.metric("Mulheres", nc.pct(k.mulheres / k.pessoas), border=True, height="stretch")
    st.metric("Idade mediana", f"{nc.n(k.idade_mediana)} anos", border=True, height="stretch")
    st.metric("Servidores públicos", nc.pct(k.servidores / k.pessoas), border=True, height="stretch",
              help="Pessoas com instituição, poder ou esfera informados.")
    st.metric("Pretos e pardos", nc.pct(k.negros / k.raca_decl if k.raca_decl else None), border=True, height="stretch",
              help="Entre quem declarou cor/raça.")
    st.metric("Pessoas com deficiência", nc.pct(k.pcd / k.pessoas), border=True, height="stretch")

# ----------------------------------------------------------------------------- pirâmide etária
a, b = st.columns([3, 2])
with a, st.container(border=True, height="stretch"):
    st.subheader("Pirâmide etária")
    pir = nc.q(f"""SELECT faixa_etaria, sexo, count(DISTINCT codigo_pessoa) AS n FROM matriculas {w}
                   AND sexo IN ('feminino', 'masculino') AND faixa_etaria <> 'Não informada' GROUP BY ALL""", p)
    pir["pct"] = pir.n / pir.n.sum()
    pir["rotulo"] = pir.pct.map(nc.pct)
    ordem = sorted(pir.faixa_etaria.unique(), reverse=True)
    pir["x"] = pir.pct.where(pir.sexo == "masculino", -pir.pct)
    pir["Sexo"] = pir.sexo.map({"feminino": "Mulheres", "masculino": "Homens"})
    lim = float(pir.pct.max()) * 1.25
    base = alt.Chart(pir).encode(
        y=alt.Y("faixa_etaria:N", sort=ordem, title=None),
        x=alt.X("x:Q", title="← Mulheres · Homens →", scale=alt.Scale(domain=[-lim, lim]),
                axis=alt.Axis(labelExpr="format(abs(datum.value), '.0%')")),
        tooltip=[alt.Tooltip("Sexo:N"), alt.Tooltip("faixa_etaria:N", title="Faixa"),
                 alt.Tooltip("rotulo:N", title="% das pessoas"), alt.Tooltip("n:Q", title="Pessoas", format=",.0f")])
    barras = base.mark_bar(cornerRadiusEnd=4, height={"band": 0.75}).encode(
        color=alt.Color("Sexo:N", scale=alt.Scale(domain=["Mulheres", "Homens"], range=[nc.LARANJA, nc.TEAL]), title=None))
    txt = base.mark_text(fontSize=11, dx=alt.ExprRef("datum.x < 0 ? -22 : 22")).encode(text="rotulo:N")
    nc.grafico(barras + txt, "Pirâmide etária dos alunos por sexo", altura=280, key="pb_piramide")
    outros = nc.q1(f"SELECT count(DISTINCT codigo_pessoa) AS n FROM matriculas {w} AND sexo = 'outro'", p).n
    st.caption(f"Percentuais sobre o total de mulheres e homens. Outros {nc.n(outros)} alunos se declararam com sexo \"outro\".")

with b, st.container(border=True, height="stretch"):
    st.subheader("Cor ou raça × população (Censo 2022)")
    evg = nc.q(f"""SELECT CASE raca WHEN 'Indigena' THEN 'Indígena' ELSE raca END AS raca,
                          count(DISTINCT codigo_pessoa) AS n
                   FROM matriculas {w} AND raca IN ('Branca','Preta','Parda','Amarela','Indigena') GROUP BY 1""", p)
    cond_pop, par_pop = [], []
    if f.ufs:
        cond_pop.append(f"r.uf IN ({','.join('?' * len(f.ufs))})")
        par_pop += f.ufs
    if f.regioes:
        cond_pop.append(f"u.regiao IN ({','.join('?' * len(f.regioes))})")
        par_pop += f.regioes
    pop = nc.q(f"""SELECT r.raca, sum(r.populacao) AS n FROM ibge_raca_uf r JOIN ibge_uf u USING (uf)
                   {('WHERE ' + ' AND '.join(cond_pop)) if cond_pop else ''} GROUP BY 1""", par_pop)
    comp = pd.concat([evg.assign(fonte="Alunos EVG"), pop.assign(fonte="População (Censo 2022)")])
    comp["pct"] = comp.n / comp.groupby("fonte").n.transform("sum")
    comp["rotulo"] = comp.pct.map(nc.pct)
    ordem_r = ["Parda", "Branca", "Preta", "Indígena", "Amarela"]
    dom = ["Alunos EVG", "População (Censo 2022)"]
    base = alt.Chart(comp).encode(
        y=alt.Y("raca:N", sort=ordem_r, title=None), yOffset=alt.YOffset("fonte:N", sort=dom),
        x=alt.X("pct:Q", title=None, axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, float(comp.pct.max()) * 1.12])),
        tooltip=[alt.Tooltip("raca:N", title="Cor/raça"), alt.Tooltip("fonte:N", title="Fonte"),
                 alt.Tooltip("rotulo:N", title="%")])
    ch = base.mark_bar(cornerRadiusEnd=3, height={"band": 0.8}).encode(
        color=alt.Color("fonte:N", scale=alt.Scale(domain=dom, range=[nc.TEAL, nc.CINZA]), title=None)) \
        + base.mark_text(align="left", dx=3, fontSize=10).encode(text="rotulo:N")
    nc.grafico(ch, "Distribuição por cor ou raça dos alunos comparada à população do Censo 2022", altura=280, key="pb_raca")
    pv = comp.pivot_table(index="raca", columns="fonte", values="pct")
    if len(pv.columns) == 2:
        pv["indice"] = pv["Alunos EVG"] / pv["População (Censo 2022)"]
        menos = pv.indice.idxmin()
        st.caption(f"Grupo menos representado: **{menos}** ({nc.n(pv.loc[menos, 'indice'] * 100)} alunos para cada 100 "
                   "esperados pela população). Base: quem declarou cor/raça; população "
                   + ("das UFs/regiões filtradas." if cond_pop else "do Brasil."))

# ----------------------------------------------------------------------------- equidade
with st.container(border=True):
    st.subheader("Conclusão e desistência por grupo")
    dims = {"Sexo": "sexo", "Faixa etária": "faixa_etaria", "Cor/raça": "raca", "Deficiência": "CASE WHEN deficiencia = 'Nenhuma' THEN 'Sem deficiência' WHEN deficiencia IS NULL THEN NULL ELSE 'Com deficiência' END",
            "Região": "regiao", "Vínculo": "vinculo", "Esfera": "esfera", "Porte do município": "porte_municipio",
            "PIB per capita do município": "'Quintil ' || quintil_pib_pc::VARCHAR",
            "Acesso digital do município": "faixa_digital"}
    escolha = st.segmented_control("Grupo", list(dims), default="Faixa etária", key="pb_eq_dim", required=True)
    eq = nc.q(f"""SELECT {dims[escolha]} AS grupo, count(*) FILTER (WHERE {nc.FINALIZADA}) AS encerradas,
                         avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA}) AS conclusao,
                         avg((situacao = 'Desistente')::INT) FILTER (WHERE {nc.FINALIZADA}) AS desistencia
                  FROM matriculas {w} GROUP BY 1 HAVING grupo IS NOT NULL AND encerradas >= 100 ORDER BY 1""", p)
    geral = nc.q1(f"SELECT avg(concluiu::INT) FILTER (WHERE {nc.FINALIZADA}) AS tx FROM matriculas {w}", p).tx
    eq_l = eq.melt(["grupo", "encerradas"], ["conclusao", "desistencia"], var_name="taxa", value_name="v")
    eq_l["taxa"] = eq_l.taxa.map({"conclusao": "Conclusão", "desistencia": "Desistência"})
    eq_l["rotulo"] = eq_l.v.map(nc.pct)
    dom = ["Conclusão", "Desistência"]
    eq_l["rot0"] = eq_l.v.map(lambda x: nc.pct(x, 0))
    base_eq = alt.Chart(eq_l).encode(
        x=alt.X("grupo:N", title=None, axis=alt.Axis(labelAngle=0, labelLimit=140)), xOffset=alt.XOffset("taxa:N", sort=dom),
        y=alt.Y("v:Q", title=None, axis=alt.Axis(format=".0%")))
    valores = base_eq.mark_text(dy=-6, fontSize=10).encode(text="rot0:N")
    barras = alt.Chart(eq_l).mark_bar(cornerRadiusEnd=3, width={"band": 0.8}).encode(
        x=alt.X("grupo:N", title=None, axis=alt.Axis(labelAngle=0, labelLimit=140)), xOffset=alt.XOffset("taxa:N", sort=dom),
        y=alt.Y("v:Q", title=None, axis=alt.Axis(format=".0%")),
        color=alt.Color("taxa:N", scale=alt.Scale(domain=dom, range=[nc.TEAL, nc.LARANJA]), title=None),
        tooltip=[alt.Tooltip("grupo:N", title=escolha), alt.Tooltip("taxa:N", title="Taxa"),
                 alt.Tooltip("rotulo:N", title="Valor"), alt.Tooltip("encerradas:Q", title="Matrículas encerradas", format=",.0f")])
    media = alt.Chart(pd.DataFrame({"y": [geral]})).mark_rule(strokeDash=[4, 4], color=nc.TEAL, opacity=0.6).encode(y="y:Q")
    nc.grafico(barras + valores + media, f"Taxas de conclusão e desistência por {escolha.lower()}", altura=300,
               key="pb_equidade")
    if len(eq) > 1:
        melhor, pior = eq.loc[eq.conclusao.idxmax()], eq.loc[eq.conclusao.idxmin()]
        st.caption(f"Linha tracejada = conclusão média ({nc.pct(geral)}). Maior conclusão: **{melhor.grupo}** "
                   f"({nc.pct(melhor.conclusao)}); menor: **{pior.grupo}** ({nc.pct(pior.conclusao)}). "
                   "Só matrículas já encerradas; grupos com menos de 100 encerradas são omitidos.")

# ----------------------------------------------------------------------------- vínculo
a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Servidores por esfera e poder")
    ep = nc.q(f"""SELECT coalesce(esfera, '(não informada)') AS esfera, coalesce(poder, '(não informado)') AS poder,
                         count(DISTINCT codigo_pessoa) AS n
                  FROM matriculas {w} AND vinculo = 'Servidor público' GROUP BY ALL""", p)
    dom_p = ["Executivo", "Judiciario", "Legislativo", "(não informado)"]
    ch = alt.Chart(ep).mark_bar(stroke="white", strokeWidth=1.5, cornerRadiusEnd=2).encode(
        y=alt.Y("esfera:N", sort="-x", title=None), x=alt.X("n:Q", title="Pessoas", stack="zero", axis=alt.Axis(format=",.0f"),
                scale=alt.Scale(domain=[0, float(ep.groupby("esfera").n.sum().max()) * 1.15])),
        color=alt.Color("poder:N", scale=alt.Scale(domain=dom_p, range=[nc.TEAL, nc.LARANJA, nc.VIOLETA, nc.CINZA]), title=None),
        tooltip=[alt.Tooltip("esfera:N", title="Esfera"), alt.Tooltip("poder:N", title="Poder"),
                 alt.Tooltip("n:Q", title="Pessoas", format=",.0f")])
    tot_ep = ep.groupby("esfera", as_index=False).n.sum()
    tot_ep["txt"] = tot_ep.n.map(nc.n)
    total_txt = alt.Chart(tot_ep).mark_text(align="left", dx=4, fontSize=11).encode(
        y=alt.Y("esfera:N", sort="-x"), x="n:Q", text="txt:N")
    nc.grafico(ch + total_txt, "Servidores públicos por esfera e poder", altura=220, key="pb_esfera")
with b, st.container(border=True, height="stretch"):
    st.subheader("Instituições com mais alunos")
    inst = nc.q(f"""SELECT instituicao, count(DISTINCT codigo_pessoa) AS pessoas, count(*) AS mat
                    FROM matriculas {w} AND instituicao IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 15""", p)
    st.dataframe(inst, hide_index=True, height=300, key="pb_inst", alt="Instituições com mais alunos no período",
                 column_config={"instituicao": st.column_config.TextColumn("Instituição", width="large"),
                                "pessoas": st.column_config.NumberColumn("Pessoas", format="localized"),
                                "mat": st.column_config.NumberColumn("Matrículas", format="localized")})

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Tipos de deficiência")
    de = nc.q(f"""SELECT trim(t) AS tipo, count(DISTINCT codigo_pessoa) AS n FROM
                  (SELECT codigo_pessoa, unnest(string_split(deficiencia, ',')) AS t FROM matriculas {w}
                   AND deficiencia IS NOT NULL AND deficiencia <> 'Nenhuma') GROUP BY 1 ORDER BY 2 DESC""", p)
    nc.grafico(nc.barras_h(de, "tipo", "n", "Pessoas"), "Alunos por tipo de deficiência declarada", altura=220, key="pb_def")
    st.caption("Uma pessoa pode declarar mais de um tipo.")
with b, st.container(border=True, height="stretch"):
    st.subheader("Alunos estrangeiros")
    na = nc.q(f"""SELECT nacionalidade, count(DISTINCT codigo_pessoa) AS n FROM matriculas {w}
                  AND nacionalidade IS NOT NULL AND nacionalidade <> 'BR' GROUP BY 1 ORDER BY 2 DESC LIMIT 12""", p)
    nc.grafico(nc.barras_h(na, "nacionalidade", "n", "Pessoas"), "Países de origem dos alunos estrangeiros", altura=220,
               key="pb_nac")
    st.caption(f"{nc.n(k.estrangeiros)} estrangeiros no período. Códigos de país como vêm na origem (ex.: AO = Angola, "
               "MZ = Moçambique, VE = Venezuela, PT = Portugal).")

# ----------------------------------------------------------------------------- fidelização
with st.container(border=True):
    st.subheader("Fidelização")
    a, b = st.columns(2)
    with a:
        hist = nc.q(f"""WITH ativos AS (SELECT DISTINCT codigo_pessoa FROM matriculas {w})
                        SELECT CASE WHEN c = 1 THEN '1 curso' WHEN c = 2 THEN '2 cursos' WHEN c <= 5 THEN '3 a 5'
                                    WHEN c <= 10 THEN '6 a 10' ELSE 'Mais de 10' END AS faixa, count(*) AS pessoas
                        FROM (SELECT codigo_pessoa, count(*) AS c FROM matriculas JOIN ativos USING (codigo_pessoa)
                              WHERE dia_matricula <= ? GROUP BY 1) GROUP BY 1""", p + [f.fim])
        hist["pct"] = hist.pessoas / hist.pessoas.sum()
        ordem_f = ["1 curso", "2 cursos", "3 a 5", "6 a 10", "Mais de 10"]
        nc.grafico(nc.colunas(hist, "faixa", "pct", "% das pessoas", ordem=ordem_f, formato=".0%"),
                   "Quantos cursos os alunos do período já fizeram na Escola", altura=240, key="pb_fid")
        st.caption("Total de matrículas na vida (até o fim do período) das pessoas ativas no período.")
    with b:
        ret = nc.q(f"""WITH novos AS (SELECT codigo_pessoa, dt_matricula AS t0, mes FROM matriculas {w} AND ordem_pessoa = 1),
                       volta AS (SELECT n.codigo_pessoa, n.mes,
                                        bool_or(m.ordem_pessoa > 1 AND m.dt_matricula <= n.t0 + INTERVAL 90 DAY) AS voltou
                                 FROM novos n LEFT JOIN matriculas m ON m.codigo_pessoa = n.codigo_pessoa AND m.ordem_pessoa = 2
                                 GROUP BY ALL)
                       SELECT mes, count(*) AS novos, avg(coalesce(voltou, false)::INT) AS taxa FROM volta
                       WHERE mes <= ? GROUP BY 1 ORDER BY 1""",
                   p + [(pd.Timestamp(nc.info()["ultimo_dia"]) - pd.Timedelta(days=90)).date()])
        if ret.empty:
            st.info("Período recente demais: é preciso esperar 90 dias para medir o retorno.", icon=":material/schedule:")
        else:
            ret = nc.sem_grupo_parcial(ret, "mes", "month", f.inicio)   # coorte do 1º mês incompleta
            ret["rotulo"] = ret.taxa.map(nc.pct)
            ch = alt.Chart(ret).mark_line(color=nc.TEAL, strokeWidth=2, point=alt.OverlayMarkDef(size=40, color=nc.TEAL)).encode(
                x=alt.X("yearmonth(mes):T", title=None, axis=alt.Axis(format="%b/%y")),
                y=alt.Y("taxa:Q", title="Voltaram em até 90 dias", axis=alt.Axis(format=".0%")),
                tooltip=[alt.Tooltip("mes:T", title="Mês da 1ª matrícula", format="%m/%Y"),
                         alt.Tooltip("rotulo:N", title="Voltaram em 90 dias"), alt.Tooltip("novos:Q", title="Novos alunos", format=",.0f")])
            nc.grafico(ch, "Percentual de novos alunos que fizeram outra matrícula em até 90 dias", altura=240, key="pb_ret")
            st.caption("De quem fez a primeira matrícula em cada mês, quantos se inscreveram em outro curso em até 90 dias.")
