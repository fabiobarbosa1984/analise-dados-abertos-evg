"""
Sobre os dados: fontes, notas metodológicas, botão para atualizar os dados (se ainda não houve atualização no
dia), histórico das cargas diárias, percentual de campos vazios e detecção de dias anômalos (possível
indisponibilidade da plataforma).
"""
import altair as alt
import pandas as pd
import streamlit as st

import agendador
import nucleo as nc

inf = nc.info()
ibge_uf = nc.q("SELECT any_value(ano_populacao) AS ap, any_value(ano_pib) AS ab FROM ibge_uf").iloc[0]

with st.grid(4, gap="small"):
    st.metric("Arquivo carregado", pd.to_datetime(inf["data_arquivo"]).strftime("%d/%m/%Y"), border=True, height="stretch")
    st.metric("Última atualização", f"{inf['carregado_em']:%d/%m %H:%M}", border=True, height="stretch")
    st.metric("Dados desde", f"{pd.Timestamp(inf['primeiro_dia']):%d/%m/%Y}", border=True, height="stretch")
    st.metric("Último dia completo", f"{inf['ultimo_dia']:%d/%m/%Y}", border=True, height="stretch",
              help="O arquivo é gerado de madrugada; o dia corrente fica de fora das análises de período.")


def _disparar() -> None:
    st.session_state["sb_disparo"] = agendador.disparar_pelo_painel(st.context.ip_address)


@st.fragment(run_every="60s")
def _atualizacao() -> None:
    """Estado da atualização e botão para disparar a carga; o trecho se renova sozinho a cada minuto."""
    pode, motivo = agendador.situacao_atual()
    a, b = st.columns([4, 1], vertical_alignment="center")
    a.markdown(f"**Atualização dos dados** · {motivo}")
    b.button("Atualizar agora", key="sb_atualizar", icon=":material/sync:", disabled=not pode, width="stretch",
             on_click=_disparar,
             help="Baixa o arquivo mais recente dos dados abertos e recarrega a base (15 a 25 minutos). Só fica "
                  "disponível se os dados ainda não foram atualizados hoje e nenhuma atualização está rodando.")
    if (resultado := st.session_state.pop("sb_disparo", None)) is not None:
        iniciou, mensagem = resultado
        (st.success if iniciou else st.warning)(mensagem, icon=":material/info:")


if agendador.painel_pode_disparar():
    with st.container(border=True):
        _atualizacao()

st.markdown(f"""
### Fontes
- **Matrículas**: dados abertos da Escola Virtual.Gov (`dadosaberto.evg.gov.br`), snapshot diário completo de todas
  as matrículas. Atualizado automaticamente todos os dias a partir das 07:00 (ou assim que o painel volta a ser
  ligado, se estava desligado nesse horário) e, se preciso, pelo botão **Atualizar agora** acima.
- **IBGE**: municípios e regiões (API de Localidades), população estimada **{int(ibge_uf.ap)}** (SIDRA 6579),
  Censo 2022 (SIDRA 4714 e 9605: cor ou raça), PIB municipal **{int(ibge_uf.ab)}** (SIDRA 5938) e malhas
  territoriais. Renovados a cada 90 dias.

### Notas metodológicas
- **Taxa de conclusão** = concluídas ÷ matrículas já encerradas (exclui "Em andamento", que na origem aparece como
  "Não Concluído"). Para inscrições muito recentes a taxa tende a mudar, pois muitas turmas ainda estão abertas.
- **Pessoas** são contadas pelo código anonimizado `codigo_pessoa`; **novo aluno** = a primeira matrícula da pessoa
  na história da Escola.
- **Alunos por 100 mil habitantes** usa pessoas distintas no período e a população estimada pelo IBGE.
- **Quintis de PIB per capita**: os municípios são ordenados pelo PIB per capita e divididos em 5 grupos com o mesmo
  número de municípios. O PIB per capita é aproximado (PIB {int(ibge_uf.ab)} ÷ população do Censo 2022).
- **Servidor público**: matrícula com instituição, poder ou esfera informados.
- Municípios dos alunos foram ligados ao IBGE pelo nome + UF (inclui correções de grafias antigas como Açu → Assú).
""")

hc = nc.q("SELECT * FROM historico_cargas ORDER BY data_arquivo")
with st.container(border=True):
    st.subheader("Histórico de cargas")
    st.dataframe(hc.sort_values("data_arquivo", ascending=False), hide_index=True, key="sb_cargas", alt="Histórico de cargas",
                 column_config={"data_arquivo": "Arquivo", "etag": None,
                                "linhas": st.column_config.NumberColumn("Linhas", format="localized"),
                                "linhas_rejeitadas": st.column_config.NumberColumn("Rejeitadas", format="localized"),
                                "max_dt_matricula": st.column_config.DatetimeColumn("Última matrícula", format="DD/MM/YYYY HH:mm"),
                                "carregado_em": st.column_config.DatetimeColumn("Carregado em", format="DD/MM/YYYY HH:mm")})
    hs = nc.q("SELECT * FROM historico_situacao ORDER BY data_arquivo")
    if hs.data_arquivo.nunique() > 1:
        # um quadro por situação, cada um com a própria escala: concluídas e desistentes (milhões) não achatam as
        # demais (centenas de milhares), e a variação entre cargas fica visível em todas
        hs["data"] = pd.to_datetime(hs.data_arquivo, format="%Y%m%d")
        hs = hs.sort_values("data")
        prim, ult = hs.groupby("sit_matricula").n.first(), hs.groupby("sit_matricula").n.last()
        d0 = hs.data.min().strftime("%d/%m")
        paineis = {s: f"{s} · {nc.n(ult[s])} ({'+' if ult[s] >= prim[s] else '−'}{nc.n(abs(ult[s] - prim[s]))} desde {d0})"
                   for s in ult.sort_values(ascending=False).index}
        hs["painel"] = hs.sit_matricula.map(paineis)
        hs["n_txt"] = hs.n.map(nc.n)
        ch = alt.Chart(hs).mark_line(point=alt.OverlayMarkDef(size=40, filled=True, color=nc.TEAL), strokeWidth=2, color=nc.TEAL).encode(
            x=alt.X("data:T", title=None, axis=alt.Axis(format="%d/%m", labelAngle=0, tickCount="day")),
            y=alt.Y("n:Q", title=None, scale=alt.Scale(zero=False), axis=alt.Axis(format=",.0f", tickCount=4)),
            tooltip=[alt.Tooltip("data:T", title="Arquivo", format="%d/%m/%Y"),
                     alt.Tooltip("sit_matricula:N", title="Situação"), alt.Tooltip("n_txt:N", title="Matrículas")],
        ).properties(width=330, height=120).facet(
            facet=alt.Facet("painel:N", sort=list(paineis.values()), title=None,
                            header=alt.Header(labelFontSize=12, labelFontWeight="bold", labelAnchor="start",
                                              labelLimit=360, labelPadding=4)),
            columns=3, spacing={"row": 16, "column": 28}).resolve_scale(y="independent")
        nc.grafico(ch, "Evolução da quantidade de matrículas por situação a cada carga diária, um quadro por situação "
                   "com escala própria", key="sb_sit")
    else:
        st.caption("Com mais cargas diárias, aqui aparecerá a evolução das situações (ex.: conclusões) dia a dia.")

with st.container(border=True):
    st.subheader("Qualidade dos dados")
    cols = ["dt_matricula", "uf_pessoa", "municipio_pessoa", "cod_ibge", "sexo", "idade", "raca", "deficiencia",
            "instituicao", "esfera", "tematica", "conteudista"]
    exp = ", ".join(f"avg(({c} IS NULL)::INT) AS {c}" for c in cols)
    nulos = nc.q(f"SELECT {exp} FROM matriculas").T.reset_index()
    nulos.columns = ["coluna", "vazio"]
    st.dataframe(nulos, hide_index=True, key="sb_nulos", alt="Percentual de valores vazios por coluna",
                 column_config={"coluna": "Coluna",
                                "vazio": st.column_config.ProgressColumn("% vazio", format="percent", min_value=0, max_value=1)})
    st.caption("Campos de servidor (instituição, esfera) ficam vazios para quem não informou vínculo; cor/raça é opcional.")

with st.container(border=True):
    st.subheader("Dias anômalos (possível indisponibilidade)")
    st.caption("Dias com menos de 15% das matrículas esperadas para aquele dia da semana (média das 4 semanas "
               "anteriores). Costumam indicar plataforma fora do ar ou falha na exportação. Eles distorcem análises de "
               "campanha: evite usá-los como linha de base.")
    an = nc.q("""
        WITH d AS (SELECT dia_matricula AS dia, count(*) AS n FROM matriculas
                   WHERE dia_matricula >= current_date - INTERVAL 800 DAY AND dia_matricula <= ? GROUP BY 1),
        cal AS (SELECT range::DATE AS dia FROM range((SELECT min(dia) FROM d), (SELECT max(dia) FROM d) + INTERVAL 1 DAY,
                                                     INTERVAL 1 DAY)),
        s AS (SELECT cal.dia, coalesce(d.n, 0) AS n FROM cal LEFT JOIN d USING (dia)),
        e AS (SELECT dia, n, avg(n) OVER (PARTITION BY isodow(dia) ORDER BY dia ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS esperado
              FROM s)
        SELECT dia, n, esperado FROM e WHERE esperado >= 200 AND n < 0.15 * esperado ORDER BY dia DESC""",
              [nc.info()["ultimo_dia"]])
    if an.empty:
        st.success("Nenhum dia anômalo nos últimos ~2 anos.", icon=":material/check_circle:")
    else:
        st.dataframe(an, hide_index=True, key="sb_anomalias", alt="Dias com matrículas muito abaixo do esperado",
                     column_config={"dia": st.column_config.DateColumn("Dia", format="ddd DD/MM/YYYY"),
                                    "n": st.column_config.NumberColumn("Matrículas", format="localized"),
                                    "esperado": st.column_config.NumberColumn("Esperado", format="%.0f")})
        nc.explicar("sb_anomalias")
