"""
Efeito de campanhas: cadastro (campanhas.csv) e análise de uma campanha pelo método de bi/campanha.py
(esperado por dia da semana, teste placebo e participação no total da plataforma).
Cada widget tem ``key`` própria: sem isso, seletores com o mesmo rótulo colidiam (StreamlitDuplicateElementId).
"""
import csv
import datetime as dt

import altair as alt
import pandas as pd
import streamlit as st

import campanha as cmp
import nucleo as nc

f = nc.filtros()
inf = nc.info()
ultimo = inf["ultimo_dia"]
v = nc.versao_db()

ALVOS = {"todos": ("Plataforma inteira", None), "curso": ("Curso", "nome_curso"), "tematica": ("Temática", "tematica"),
         "conteudista": ("Conteudista", "conteudista"), "uf": ("UF do aluno", "uf_pessoa"), "regiao": ("Região", "regiao")}


def opcoes_alvo(tipo: str) -> list[str]:
    if tipo == "curso":
        return nc.cursos(v).nome_curso.dropna().tolist()
    if tipo == "uf":
        return sorted(nc.opcoes("uf_pessoa", v))
    if tipo in ("tematica", "conteudista", "regiao"):
        return nc.opcoes(tipo, v)
    return []


def serie(tipo: str, valores: list[str], usar_filtros: bool) -> pd.Series:
    """Inscrições diárias do alvo (um ou mais valores do mesmo tipo: ex. vários cursos de uma campanha)."""
    cond, params = f.condicoes(periodo=False) if usar_filtros else ([], [])
    col = ALVOS[tipo][1]
    if col and valores:
        cond.append(f"{col} IN ({','.join('?' * len(valores))})")
        params += list(valores)
    where = ("WHERE " + " AND ".join(cond)) if cond else ""
    df = nc.q(f"SELECT dia_matricula AS dia, count(*) AS n FROM matriculas {where} GROUP BY 1 ORDER BY 1", params)
    return pd.Series(df.n.to_numpy(dtype=float), index=pd.to_datetime(df.dia))


st.markdown("Compare as inscrições durante uma campanha com o que seria **esperado** pelo padrão das semanas "
            "anteriores, e veja se o aumento é maior do que a variação normal do histórico.")

camps = nc.ler_campanhas()
with st.container(border=True):
    origem = st.segmented_control("Campanha", ["Cadastrada", "Nova"], default="Cadastrada" if len(camps) else "Nova",
                                  key="cp_origem", required=True)
    if origem == "Cadastrada" and len(camps):
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        idx = c1.selectbox("Escolha a campanha", range(len(camps)), format_func=lambda i: camps.nome[i], key="cp_escolha")
        cp = camps.iloc[idx]
        inicio, fim = cp.inicio.date(), cp.fim.date()
        tipo = nc.tipo_campanha(cp.tipo_filtro)
        valores = nc.valores_campanha(cp.valor_filtro)
        if c2.button("Excluir", icon=":material/delete:", key="cp_excluir", width="stretch"):
            linhas = nc.ARQ_CAMPANHAS.read_text(encoding="utf-8").splitlines()
            alvo = f"{cp.nome};"
            restantes, removida = [], False
            for linha in linhas:
                if not removida and linha.startswith(alvo):
                    removida = True
                    continue
                restantes.append(linha)
            nc.ARQ_CAMPANHAS.write_text("\n".join(restantes) + "\n", encoding="utf-8")
            st.toast(f"Campanha \"{cp.nome}\" excluída.", icon=":material/delete:")
            st.rerun()
        desc = f" · {cp.descricao}" if cp.descricao else ""
        st.caption(f"{inicio:%d/%m/%Y} a {fim:%d/%m/%Y} · alvo: {nc.descrever_alvo(cp)}" + desc)
    else:
        if origem == "Cadastrada":
            st.info("Nenhuma campanha cadastrada ainda. Defina uma abaixo.", icon=":material/info:")
        c = st.columns([2, 1, 1], vertical_alignment="bottom")
        nome = c[0].text_input("Nome da campanha", "Nova campanha", key="cp_nome")
        inicio = c[1].date_input("Início", ultimo - dt.timedelta(days=13), min_value=inf["primeiro_dia"], max_value=ultimo,
                                 format="DD/MM/YYYY", key="cp_inicio")
        fim = c[2].date_input("Fim", ultimo, min_value=inf["primeiro_dia"], format="DD/MM/YYYY", key="cp_fim")
        c = st.columns([1, 2], vertical_alignment="bottom")
        tipo = c[0].selectbox("Alvo da campanha", list(ALVOS), format_func=lambda t: ALVOS[t][0], key="cp_tipo")
        valores = c[1].multiselect(ALVOS[tipo][0], opcoes_alvo(tipo), key=f"cp_valor_{tipo}",
                                   help="Um ou mais alvos (ex.: os cursos de uma trilha). Nos gráficos do painel, a "
                                        "campanha só aparece onde o alvo coincide.") if tipo != "todos" else []
        descricao = st.text_input("Descrição (opcional)", key="cp_desc", placeholder="Ex.: e-mail marketing + redes sociais")
        if st.button("Salvar campanha", icon=":material/save:", key="cp_salvar", type="primary"):
            novo = not nc.ARQ_CAMPANHAS.exists()
            with open(nc.ARQ_CAMPANHAS, "a", encoding="utf-8", newline="") as arq:
                wr = csv.writer(arq, delimiter=";")
                if novo:
                    wr.writerow(["nome", "inicio", "fim", "tipo_filtro", "valor_filtro", "descricao"])
                wr.writerow([nome.replace(";", ","), inicio.isoformat(), fim.isoformat(), tipo,
                             f" {nc.SEPARADOR_ALVOS} ".join(v.replace(";", ",") for v in valores),
                             descricao.replace(";", ",")])
            st.toast("Campanha salva em campanhas.csv.", icon=":material/check_circle:")

    with st.expander("Parâmetros da análise"):
        p1, p2, p3 = st.columns(3)
        semanas = p1.slider("Semanas de linha de base", 2, 12, 4, key="cp_semanas",
                            help="Quantas semanas antes do início formam o \"normal\".")
        dias_pos = p2.slider("Dias pós-campanha", 0, 60, 14, key="cp_pos")
        usar_filtros = p3.toggle("Aplicar filtros da barra lateral", value=False, key="cp_usar_filtros",
                                 help="Restringe a análise ao público filtrado (exceto o período).")

if fim < inicio:
    st.error("O fim da campanha é anterior ao início.", icon=":material/error:")
    st.stop()

if tipo != "todos" and not valores:
    st.info("Escolha ao menos um alvo para a campanha.", icon=":material/info:")
    st.stop()
s = serie(tipo, valores, usar_filtros)
total = serie("todos", [], usar_filtros) if tipo != "todos" else None
# janelas "comuns" do placebo evitam só as outras campanhas que atingem o mesmo alvo (ou a plataforma inteira)
ctx = nc.contexto_campanhas(cursos_nomes=valores) if tipo == "curso" else {tipo: set(valores)}
outras = [(r.inicio, r.fim) for _, r in nc.campanhas_relevantes(camps, ctx).iterrows() if r.inicio.date() != inicio]
try:
    r = cmp.analisar(s, inicio, fim, semanas, dias_pos, total, outras, ultimo_dia=ultimo)
except ValueError as e:
    st.error(str(e), icon=":material/error:")
    st.stop()
if pd.Timestamp(fim) > pd.Timestamp(ultimo):
    st.warning(f"A campanha termina depois do último dia completo com dados ({ultimo:%d/%m/%Y}); o resultado é parcial.",
               icon=":material/schedule:")

with st.grid(4, gap="small"):
    st.metric("Inscrições na campanha", nc.n(r.real), border=True, height="stretch")
    st.metric("Esperado sem campanha", nc.n(r.esperado), border=True, height="stretch")
    st.metric("Efeito estimado", f"{r.efeito:+,.0f}".replace(",", "."), nc.pct(r.lift, sinal=True), border=True,
              height="stretch")
    st.metric("Chance de ser acaso", "—" if r.p_placebo is None else nc.pct(r.p_placebo, 0), border=True, height="stretch",
              help="Fração de janelas comuns do passado (mesmo tamanho, sem campanha) com aumento igual ou maior.")
if r.p_placebo is not None and r.p_placebo <= 0.05 and r.efeito > 0:
    st.success(cmp.interpretar(r), icon=":material/verified:", title="Efeito provável")
elif r.p_placebo is not None and r.p_placebo <= 0.15 and r.efeito > 0:
    st.info(cmp.interpretar(r), icon=":material/help:", title="Indício fraco")
else:
    st.warning(cmp.interpretar(r), icon=":material/remove:", title="Sem efeito distinguível")

g = r.serie.copy()
g["dia"] = pd.to_datetime(g.dia)
g["real_txt"], g["esp_txt"] = g.inscricoes.map(nc.n), g.esperado.map(nc.n)
with st.container(border=True):
    st.subheader("Inscrições diárias")
    faixa = alt.Chart(pd.DataFrame({"a": [pd.Timestamp(inicio)], "b": [pd.Timestamp(fim) + pd.Timedelta(days=1)]})).mark_rect(
        opacity=0.12, color=nc.VIOLETA).encode(x="a:T", x2="b:T")
    longo = g.melt(["dia", "periodo", "real_txt", "esp_txt"], ["inscricoes", "esperado"], var_name="serie", value_name="n")
    longo["serie"] = longo.serie.map({"inscricoes": "Inscrições reais", "esperado": "Esperado (linha de base)"})
    dom = ["Inscrições reais", "Esperado (linha de base)"]
    linhas = alt.Chart(longo.dropna(subset=["n"])).mark_line(strokeWidth=2).encode(
        x=alt.X("dia:T", title=None), y=alt.Y("n:Q", title="Inscrições por dia", axis=alt.Axis(format=",.0f")),
        color=alt.Color("serie:N", scale=alt.Scale(domain=dom, range=[nc.TEAL, nc.CINZA]), title=None),
        strokeDash=alt.StrokeDash("serie:N", scale=alt.Scale(domain=dom, range=[[1, 0], [5, 4]]), legend=None))
    hover = alt.Chart(g).mark_circle(size=50, color=nc.TEAL).encode(
        x="dia:T", y="inscricoes:Q",
        tooltip=[alt.Tooltip("dia:T", title="Dia", format="%a %d/%m/%Y"), alt.Tooltip("real_txt:N", title="Reais"),
                 alt.Tooltip("esp_txt:N", title="Esperado"), alt.Tooltip("periodo:N", title="Fase")])
    nc.grafico(faixa + linhas + hover, "Inscrições diárias reais e esperadas antes, durante e depois da campanha",
               altura=380, key="cp_serie")
    st.caption("Faixa roxa = campanha. A linha de base repete, para cada dia da semana, a média das semanas anteriores.")

a, b = st.columns(2)
with a, st.container(border=True, height="stretch"):
    st.subheader("Campanha × janelas comuns")
    if len(r.lifts_placebo):
        pl = pd.DataFrame({"lift": r.lifts_placebo})
        hist = alt.Chart(pl).mark_bar(color=nc.CINZA, cornerRadiusEnd=2).encode(
            x=alt.X("lift:Q", bin=alt.Bin(maxbins=30), title="Variação vs esperado", axis=alt.Axis(format="+.0%")),
            y=alt.Y("count():Q", title="Janelas"),
            tooltip=[alt.Tooltip("lift:Q", bin=True, title="Faixa", format="+.0%"), alt.Tooltip("count():Q", title="Janelas")])
        regra = alt.Chart(pd.DataFrame({"x": [r.lift], "t": [f"campanha: {nc.pct(r.lift, 0, sinal=True)}"]})).mark_rule(
            color=nc.TEAL, strokeWidth=3).encode(x="x:Q")
        rot = alt.Chart(pd.DataFrame({"x": [r.lift], "t": [f"campanha {nc.pct(r.lift, 0, sinal=True)}"]})).mark_text(
            align="left", dx=6, dy=-120, color=nc.TEAL, fontWeight="bold").encode(x="x:Q", text="t:N")
        nc.grafico(hist + regra + rot, f"Variação da campanha comparada a {r.n_placebos} janelas comuns do passado",
                   altura=280, key="cp_placebo")
        st.caption("Cada barra conta janelas de mesmo tamanho, sem campanha, nos 2 anos anteriores.")
    else:
        st.info("Histórico insuficiente para o teste placebo.", icon=":material/info:")
with b, st.container(border=True, height="stretch"):
    st.subheader("Resumo")
    linhas_res = [("Durante a campanha", r.real, r.esperado)]
    if r.real_pos is not None:
        linhas_res.append((f"Pós-campanha ({dias_pos} dias)", r.real_pos, r.esperado_pos))
    tab = pd.DataFrame(linhas_res, columns=["Período", "Real", "Esperado"])
    tab["Diferença"] = tab.Real - tab.Esperado
    tab["Variação"] = tab.Real / tab.Esperado - 1
    st.dataframe(tab, hide_index=True, key="cp_resumo", alt="Resumo da campanha",
                 column_config={"Real": st.column_config.NumberColumn(format="localized"),
                                "Esperado": st.column_config.NumberColumn(format="localized"),
                                "Diferença": st.column_config.NumberColumn(format="localized"),
                                "Variação": st.column_config.NumberColumn(format="percent")})
    if r.share_antes is not None:
        st.markdown(f"**Participação no total da plataforma:** {nc.pct(r.share_antes, 2)} antes → "
                    f"{nc.pct(r.share_durante, 2)} durante.")
        st.caption("Se a participação não sobe, o aumento pode ser um movimento geral da plataforma (sazonalidade).")
    st.caption("Análise observacional: abertura de turmas, prazos de inscrição e outros eventos simultâneos também "
               "geram picos. Cadastre todas as campanhas para que fiquem fora das janelas \"comuns\".")
