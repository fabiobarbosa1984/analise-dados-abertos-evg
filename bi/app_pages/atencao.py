"""
Pontos de atenção: problemas de qualidade da base e oportunidades de melhoria, detectados automaticamente.

As verificações ficam em :mod:`atencao` (uma função por ponto). Qualidade dos dados olha a base inteira;
oportunidades respeitam os filtros e o período da barra lateral. Cada ponto traz a constatação com números,
por que importa, o que fazer e exemplos para download; no fim, a lista das verificações que passaram e um
relatório em texto para e-mail.
"""
import re

import altair as alt
import pandas as pd
import streamlit as st

import atencao as at
import nucleo as nc

f = nc.filtros()
nc.cabecalho_filtros(f)
ref = nc.info()["ultimo_dia"]

with st.spinner("Verificando a base..."):
    qualidade, erros_q = at.executar(at.QUALIDADE, ref)
    oportunidades, erros_o = at.executar(at.OPORTUNIDADES, f, ref)
todos = qualidade + oportunidades
achados = [p for p in todos if not p.ok]
passaram = [p for p in todos if p.ok]

# ----------------------------------------------------------------------------- placar
contagem = {k: sum(1 for p in achados if p.prioridade == k) for k in at.PRIORIDADES}
with st.grid(4, gap="small"):
    for k, (rotulo, icone, _cor) in at.PRIORIDADES.items():
        st.metric(f"{icone} {rotulo}", contagem[k], border=True, height="stretch")
    st.metric(":material/check_circle: Verificações sem problema", len(passaram), border=True, height="stretch",
              help="Verificações executadas que não encontraram nada a apontar (lista no fim da página).")
nc.explicar("pa_intro", "Como esta página funciona")

c1, c2, c3 = st.columns([2, 2, 1], vertical_alignment="bottom")
tipo = c1.segmented_control("Mostrar", ["Tudo", at.QUALIDADE_DADOS, at.OPORTUNIDADE], default="Tudo",
                            key="pa_tipo", required=True)
prioridades = c2.pills("Prioridade", list(at.PRIORIDADES), default=list(at.PRIORIDADES), selection_mode="multi",
                       format_func=lambda k: at.PRIORIDADES[k][0], key="pa_prioridades")
c3.download_button("Relatório (texto)", at.relatorio_markdown(todos, f.descricao()).encode("utf-8"),
                   f"pontos_de_atencao_{ref:%Y%m%d}.md", icon=":material/description:", width="stretch",
                   help="Todos os pontos encontrados, em Markdown, para colar em e-mail ou documento.")


def _slug(texto: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", texto.lower()).strip("_")


def _formatar(df: pd.DataFrame) -> dict:
    """Formatação automática das colunas de exemplo: frações como %, contagens com separador de milhar."""
    cfg = {}
    for c in df.columns:
        nome = c.replace("_", " ").capitalize()
        s = df[c]
        if pd.api.types.is_bool_dtype(s):
            continue
        if pd.api.types.is_numeric_dtype(s):
            frac = s.dropna().between(-1.5, 1.5).all() and c not in ("semelhanca", "indice") and not \
                pd.api.types.is_integer_dtype(s)
            if c in ("conclusao", "desistencia", "media_plataforma", "yoy", "participacao", "pct", "pct_sem_hora",
                     "pct_raca_vazia", "pct_uf_vazia") or frac:
                cfg[c] = st.column_config.NumberColumn(nome, format="percent")
            elif c in ("ano",):
                cfg[c] = st.column_config.NumberColumn(nome, format="%d")
            elif c in ("semelhanca", "indice", "avaliacao_media"):
                cfg[c] = st.column_config.NumberColumn(nome, format="%.2f")
            else:
                cfg[c] = st.column_config.NumberColumn(nome, format="localized")
        else:
            cfg[c] = st.column_config.Column(nome)
    return cfg


def cartao(p: at.Ponto) -> None:
    rotulo, icone, cor = at.PRIORIDADES[p.prioridade]
    with st.container(border=True):
        cab1, cab2 = st.columns([4, 1], vertical_alignment="center")
        cab1.markdown(f"#### {p.titulo}")
        with cab2:
            st.badge(rotulo, icon=icone, color=cor)
        st.markdown(p.resumo)
        if p.impacto:
            st.markdown(f":material/priority_high: **Por que importa:** {p.impacto}")
        if p.recomendacao:
            st.markdown(f":material/task_alt: **O que fazer:** {p.recomendacao}")
        dados = None
        if p.exemplos is not None:
            dados = p.exemplos.copy()
            dados.attrs = {}    # tabelas anexas (ex.: evolução por ano) não vão para o st.dataframe
        if p.id == "completude" and dados is not None:
            graf = dados.assign(pct_txt=lambda d: d.pct.map(nc.pct))
            nc.grafico(nc.barras_h(graf, "campo", "pct", "% de matrículas sem a informação (últimos 12 meses)",
                                   formato=".0%", max_label=320,
                                   tooltip_extra=[alt.Tooltip("pct_txt:N", title="Sem informação")]),
                       "Percentual de matrículas sem cada informação nos últimos 12 meses", altura=250,
                       key="pa_completude")
        if dados is not None and not dados.empty:
            with st.expander(f"Ver dados ({nc.n(len(dados))} linhas)", icon=":material/table:"):
                st.dataframe(dados, hide_index=True, key=f"pa_tab_{p.id}", column_config=_formatar(dados),
                             alt=f"Dados de apoio: {p.titulo}")
                extra = p.exemplos.attrs.get("por_ano")
                if extra is not None and not extra.empty:
                    st.caption("Evolução por ano")
                    st.dataframe(extra, hide_index=True, key=f"pa_tab_{p.id}_ano", column_config=_formatar(extra))
                st.download_button("Baixar (CSV)", dados.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
                                   f"{_slug(p.titulo)}.csv", icon=":material/download:", key=f"pa_csv_{p.id}")


def secao(titulo: str, icone: str, pontos: list[at.Ponto], legenda: str) -> None:
    itens = sorted([p for p in pontos if not p.ok and p.prioridade in (prioridades or [])],
                   key=lambda p: at.ORDEM_PRIORIDADE[p.prioridade])
    st.subheader(f"{icone} {titulo}")
    st.caption(legenda)
    if not itens:
        st.success("Nada a apontar com a seleção atual.", icon=":material/check_circle:")
    for p in itens:
        cartao(p)


if tipo in ("Tudo", at.QUALIDADE_DADOS):
    secao(at.QUALIDADE_DADOS, ":material/database:", qualidade,
          "Sobre a base inteira, sem os filtros da barra lateral: tratam da confiabilidade do arquivo de dados abertos.")
if tipo in ("Tudo", at.OPORTUNIDADE):
    secao("Oportunidades de melhoria", ":material/lightbulb:", oportunidades,
          "Respeitam o período e os filtros da barra lateral (exceto onde indicado).")

# ----------------------------------------------------------------------------- o que está em ordem
with st.expander(f":material/check_circle: Verificações sem problema ({len(passaram)})"):
    if not passaram:
        st.caption("Todas as verificações encontraram algo a apontar.")
    for p in passaram:
        st.markdown(f"- **{p.titulo}** ({p.categoria.lower()}): {p.resumo}")
if erros_q or erros_o:
    with st.expander(f":material/report: Verificações que não puderam ser executadas ({len(erros_q) + len(erros_o)})"):
        for nome, erro in erros_q + erros_o:
            st.markdown(f"- `{nome}`: {erro}")
