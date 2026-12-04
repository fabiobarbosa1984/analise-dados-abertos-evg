"""
Núcleo compartilhado do painel: acesso à base, filtros globais, indicadores, formatação e gráficos.

Organização
-----------
- **Base de dados**: :func:`q` / :func:`q1` executam SQL somente-leitura com cache. A chave do cache inclui a
  data de modificação do arquivo da base, então uma atualização diária invalida tudo automaticamente.
- **Filtros**: :class:`Filtros` guarda as escolhas da barra lateral e gera cláusulas ``WHERE`` parametrizadas
  (nunca concatena valores do usuário no SQL). :func:`barra_filtros` desenha os controles.
- **Indicadores**: :func:`indicadores` calcula, para uma janela de datas, todas as métricas do sumário
  executivo; :func:`referencia_populacional` traz os denominadores do IBGE coerentes com os filtros.
- **Comparações YoY/MoM**: :func:`janelas_comparacao` define as janelas (mês até a data, mês fechado, ano
  até a data, 12 meses); :func:`bloco_comparacoes` desenha a tabela e o gráfico mensal de variação;
  :func:`variacoes_por` dá as colunas de YoY/MoM dos rankings.
- **Formatação**: números no padrão brasileiro (:func:`n`, :func:`pct`, :func:`compacto`).
- **Gráficos**: :func:`grafico` aplica o acabamento padrão (locale pt-BR, eixos discretos) e adiciona o
  botão "Como ler" com o texto de :mod:`explicacoes`. Há fábricas para barras, colunas e mapas.

As funções puras (sem Streamlit) ficam no topo de cada seção e são cobertas pelos testes em ``tests/``.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import threading
from dataclasses import dataclass, field
from io import StringIO

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

import explicacoes
import seguranca as seg
from config import ARQ_CAMPANHAS, ASSETS, DB, DIR_IBGE, RAIZ  # noqa: F401  (reexportados para as páginas)

# Cores semânticas. A paleta categórica completa (validada para daltonismo) está em .streamlit/config.toml.
TEAL, LARANJA, VIOLETA = "#008F8A", "#F47230", "#6A4CE2"
CINZA = "#8C969E"
ALTA, QUEDA, ESTAVEL = TEAL, LARANJA, CINZA

#: Condição SQL de matrícula já encerrada (base da taxa de conclusão).
FINALIZADA = "situacao <> 'Em andamento'"

#: Categorias de cor/raça com correspondência no Censo (exclui "Não quero informar" e vazio).
RACAS_DECLARADAS = ("Branca", "Preta", "Parda", "Amarela", "Indigena")


# ============================================================================ base de dados
def versao_db() -> float:
    """Data de modificação da base. Entra na chave do cache: base nova = cache novo."""
    return DB.stat().st_mtime if DB.exists() else 0.0


@st.cache_data(show_spinner=False, max_entries=500)
def _q(sql: str, params: tuple, versao: float) -> pd.DataFrame:
    # Conexão curta, somente leitura e sem acesso externo (seguranca.CONFIG_LEITURA): o painel nunca segura a
    # base, então a atualização diária consegue substituir o arquivo mesmo com o painel aberto.
    with seg.conectar_leitura(DB) as con:
        return con.execute(sql, list(params)).df()


def q(sql: str, params: list | tuple = ()) -> pd.DataFrame:
    """Executa SQL (somente leitura) com parâmetros ``?`` e devolve um DataFrame (com cache)."""
    return _q(sql, tuple(params), versao_db())


def q1(sql: str, params: list | tuple = ()) -> pd.Series:
    """Como :func:`q`, mas devolve só a primeira linha."""
    return q(sql, params).iloc[0]


@st.cache_data(show_spinner=False)
def info_base(versao: float) -> dict:
    """Metadados da carga atual: datas-limite, anos disponíveis e último dia completo."""
    with seg.conectar_leitura(DB) as con:
        carga = con.execute("SELECT * FROM historico_cargas ORDER BY carregado_em DESC LIMIT 1").df().iloc[0]
        lim = con.execute("SELECT min(dia_matricula), max(dt_matricula) FROM matriculas").fetchone()
        anos = [r[0] for r in con.execute(
            "SELECT DISTINCT ano FROM matriculas WHERE ano IS NOT NULL ORDER BY 1 DESC").fetchall()]
    max_dt = pd.Timestamp(lim[1])
    return {"data_arquivo": str(carga.data_arquivo), "carregado_em": pd.Timestamp(carga.carregado_em),
            "primeiro_dia": lim[0], "max_dt": max_dt, "ultimo_dia": ultimo_dia_completo(max_dt), "anos": anos}


def ultimo_dia_completo(max_dt: pd.Timestamp) -> dt.date:
    """
    O arquivo de dados abertos é gerado de madrugada, então o dia da última matrícula está incompleto.
    Considera-se completo o dia anterior, salvo se a última matrícula for do fim do dia (>= 20h).
    """
    return (max_dt - pd.Timedelta(days=1)).date() if max_dt.hour < 20 else max_dt.date()


def info() -> dict:
    """Atalho para :func:`info_base` com a versão atual da base."""
    return info_base(versao_db())


_COLUNAS_OPCOES = {"tematica", "conteudista", "uf_pessoa", "regiao", "sexo", "faixa_etaria", "vinculo",
                   "esfera", "poder", "raca", "situacao", "porte_municipio", "deficiencia", "faixa_digital"}


@st.cache_data(show_spinner=False)
def opcoes(coluna: str, versao: float) -> list:
    """Valores distintos de uma coluna de ``matriculas``, do mais ao menos frequente (lista de permissão)."""
    if coluna not in _COLUNAS_OPCOES:
        raise ValueError(f"coluna não permitida: {coluna}")
    with seg.conectar_leitura(DB) as con:
        sql = f"SELECT {coluna} FROM matriculas WHERE {coluna} IS NOT NULL GROUP BY 1 ORDER BY count(*) DESC"  # nosec B608  # coluna validada pela lista acima
        return [r[0] for r in con.execute(sql).fetchall()]          # (coluna validada pela lista acima)


@st.cache_data(show_spinner=False)
def eixos_tematicos(versao: float) -> list[str]:
    """Eixos temáticos do catálogo de cursos (um curso pode ter vários)."""
    with seg.conectar_leitura(DB) as con:
        if not _tem_tabela(con, "catalogo"):
            return []
        return [r[0] for r in con.execute(
            "SELECT e FROM (SELECT unnest(eixos_lista) AS e FROM catalogo) GROUP BY 1 ORDER BY count(*) DESC").fetchall()]


@st.cache_data(show_spinner=False)
def cursos(versao: float) -> pd.DataFrame:
    """Um registro por curso, com os dados do catálogo quando disponíveis (visão ``cursos_completo``)."""
    with seg.conectar_leitura(DB) as con:
        origem = "cursos_completo" if _tem_tabela(con, "cursos_completo") else "dim_curso"
        return con.execute(f"SELECT * FROM {origem} ORDER BY total_matriculas DESC").df()  # nosec B608  # nome fixo


def _tem_tabela(con: duckdb.DuckDBPyConnection, nome: str) -> bool:
    return con.execute("SELECT count(*) FROM duckdb_tables() WHERE table_name = ? UNION ALL "
                       "SELECT count(*) FROM duckdb_views() WHERE view_name = ?", [nome, nome]).df().iloc[:, 0].sum() > 0


def tem_catalogo() -> bool:
    """Indica se a base atual tem o catálogo de cursos ligado (tabela ``curso_catalogo``)."""
    return not cursos(versao_db()).get("eixo_principal", pd.Series(dtype=str)).empty


# ============================================================================ filtros globais
PERIODOS = ["Últimos 7 dias", "Últimos 30 dias", "Mês atual", "Últimos 90 dias", "Últimos 12 meses", "Ano atual",
            "Por ano", "Personalizado", "Todo o histórico"]
#: Período escolhido ao abrir o painel.
PERIODO_PADRAO = "Últimos 12 meses"


def intervalo_do_periodo(modo: str, ultimo: dt.date, primeiro: dt.date, anos: list[int] | None = None,
                         personalizado: tuple | None = None) -> tuple[dt.date, dt.date]:
    """
    Converte a escolha de período da barra lateral em (início, fim), inclusive.

    >>> intervalo_do_periodo("Últimos 30 dias", dt.date(2026, 11, 27), dt.date(2006, 8, 1))
    (datetime.date(2026, 10, 29), datetime.date(2026, 11, 27))
    """
    if modo == "Últimos 7 dias":
        return ultimo - dt.timedelta(days=6), ultimo
    if modo == "Últimos 30 dias":
        return ultimo - dt.timedelta(days=29), ultimo
    if modo == "Mês atual":
        return ultimo.replace(day=1), ultimo
    if modo == "Últimos 90 dias":
        return ultimo - dt.timedelta(days=89), ultimo
    if modo == "Últimos 12 meses":
        return ultimo - dt.timedelta(days=364), ultimo
    if modo == "Ano atual":
        return dt.date(ultimo.year, 1, 1), ultimo
    if modo == "Por ano":
        anos = anos or [ultimo.year]
        return dt.date(min(anos), 1, 1), min(dt.date(max(anos), 12, 31), ultimo)
    if modo == "Personalizado" and personalizado:
        if len(personalizado) == 2:
            return personalizado[0], personalizado[1]
        return personalizado[0], ultimo
    return primeiro, ultimo


@dataclass
class Filtros:
    """
    Seleção da barra lateral. Gera condições SQL parametrizadas sobre a tabela ``matriculas``.

    Listas vazias significam "sem restrição". ``cursos`` guarda códigos de curso; ``eixos`` usa os eixos
    temáticos do catálogo (um curso entra se tiver qualquer um dos eixos escolhidos).
    """
    inicio: dt.date
    fim: dt.date
    anos: list[int] = field(default_factory=list)
    tematicas: list[str] = field(default_factory=list)
    eixos: list[str] = field(default_factory=list)
    conteudistas: list[str] = field(default_factory=list)
    cursos: list[str] = field(default_factory=list)
    regioes: list[str] = field(default_factory=list)
    ufs: list[str] = field(default_factory=list)
    sexos: list[str] = field(default_factory=list)
    faixas: list[str] = field(default_factory=list)
    vinculos: list[str] = field(default_factory=list)
    esferas: list[str] = field(default_factory=list)
    racas: list[str] = field(default_factory=list)
    digitais: list[str] = field(default_factory=list)
    rotulo_periodo: str = ""

    #: atributo -> coluna de ``matriculas`` (filtros de igualdade simples)
    _MAPA = {"tematicas": "tematica", "conteudistas": "conteudista", "cursos": "cod_curso",
             "regioes": "regiao", "ufs": "uf_pessoa", "sexos": "sexo", "faixas": "faixa_etaria",
             "vinculos": "vinculo", "esferas": "esfera", "racas": "raca", "digitais": "faixa_digital"}
    _NOMES = {"tematicas": "temática", "eixos": "eixo", "conteudistas": "conteudista", "cursos": "curso",
              "regioes": "região", "ufs": "UF", "sexos": "sexo", "faixas": "faixa etária", "vinculos": "vínculo",
              "esferas": "esfera", "racas": "cor/raça", "digitais": "acesso digital do município"}

    @property
    def dias(self) -> int:
        """Duração do período em dias (inclusive)."""
        return (self.fim - self.inicio).days + 1

    def anterior(self) -> tuple[dt.date, dt.date]:
        """Período imediatamente anterior, de mesma duração."""
        return self.inicio - dt.timedelta(days=self.dias), self.inicio - dt.timedelta(days=1)

    def ano_anterior(self) -> tuple[dt.date, dt.date]:
        """Mesmas datas um ano antes (29/02 vira 28/02)."""
        return menos_um_ano(self.inicio), menos_um_ano(self.fim)

    def condicoes(self, periodo: bool | tuple = True, ignorar: tuple = ()) -> tuple[list[str], list]:
        """
        Lista de condições SQL e parâmetros.

        periodo: ``True`` = período selecionado; ``False`` = sem restrição de data;
                 tupla ``(ini, fim)`` = outra janela (ex.: período anterior).
        ignorar: nomes de atributos a desconsiderar (ex.: ``("cursos",)`` no detalhe de um curso).
        """
        cond, params = [], []
        if periodo is True:
            cond.append("dia_matricula BETWEEN ? AND ?")
            params += [self.inicio, self.fim]
            if self.anos:
                cond.append(f"ano IN ({','.join('?' * len(self.anos))})")
                params += list(self.anos)
        elif isinstance(periodo, tuple):
            cond.append("dia_matricula BETWEEN ? AND ?")
            params += list(periodo)
        for atributo, coluna in self._MAPA.items():
            valores = getattr(self, atributo)
            if valores and atributo not in ignorar:
                cond.append(f"{coluna} IN ({','.join('?' * len(valores))})")
                params += list(valores)
        if self.eixos and "eixos" not in ignorar:
            cond.append("cod_curso IN (SELECT cc.cod_curso FROM curso_catalogo cc JOIN catalogo c USING (id_catalogo) "
                        f"WHERE list_has_any(c.eixos_lista, [{','.join('?' * len(self.eixos))}]))")
            params += list(self.eixos)
        return cond, params

    def where(self, periodo: bool | tuple = True, extra: str | None = None, ignorar: tuple = ()) -> tuple[str, list]:
        """Cláusula ``WHERE ...`` completa (ou vazia) e seus parâmetros. ``extra`` acrescenta uma condição."""
        cond, params = self.condicoes(periodo, ignorar)
        if extra:
            cond.append(extra)
        return ("WHERE " + " AND ".join(cond)) if cond else "", params

    def tem_recorte(self) -> bool:
        """Há algum filtro além do período?"""
        return any(getattr(self, a) for a in self._NOMES)

    def descricao(self) -> str:
        """Resumo legível dos filtros (mostrado no topo das páginas)."""
        partes = [self.rotulo_periodo or f"{self.inicio:%d/%m/%Y} a {self.fim:%d/%m/%Y}"]
        for a, nome in self._NOMES.items():
            v = getattr(self, a)
            if v:
                partes.append(f"{nome}: {', '.join(map(str, v))}" if len(v) <= 3 else f"{nome}: {len(v)} selecionados")
        return " · ".join(partes)


def menos_um_ano(d: dt.date) -> dt.date:
    """Mesma data no ano anterior; 29/02 vira 28/02."""
    try:
        return d.replace(year=d.year - 1)
    except ValueError:
        return d.replace(year=d.year - 1, day=28)


def _limpar_filtros() -> None:
    for k in list(st.session_state):
        if k.startswith("f_"):
            del st.session_state[k]


def barra_filtros() -> Filtros:
    """Desenha os filtros globais na barra lateral e devolve o objeto :class:`Filtros`."""
    inf = info()
    ultimo, primeiro = inf["ultimo_dia"], inf["primeiro_dia"]
    v = versao_db()
    with st.sidebar:
        st.markdown("**Filtros**")
        modo = st.selectbox("Período", PERIODOS, index=PERIODOS.index(PERIODO_PADRAO), key="f_periodo",
                            help="Mês atual: do dia 1º até o último dia completo da base.")
        anos: list[int] = []
        personalizado = None
        if modo == "Por ano":
            anos = st.multiselect("Anos", inf["anos"], default=inf["anos"][:1], key="f_anos") or inf["anos"][:1]
        elif modo == "Personalizado":
            sel = st.date_input("Intervalo", (ultimo - dt.timedelta(days=89), ultimo), min_value=primeiro,
                                max_value=ultimo, format="DD/MM/YYYY", key="f_intervalo")
            personalizado = sel if isinstance(sel, tuple) else (sel,)
        ini, fim = intervalo_do_periodo(modo, ultimo, primeiro, anos, personalizado)
        rotulo = {"Por ano": "Ano(s) " + ", ".join(map(str, sorted(anos))), "Todo o histórico": "Todo o histórico"}.get(
            modo, f"{ini:%d/%m/%Y} a {fim:%d/%m/%Y}")

        dc = cursos(v)
        eixos = []
        if "eixo_principal" in dc:
            eixos = st.multiselect("Eixo temático (catálogo)", eixos_tematicos(v), key="f_eixos", placeholder="Todos",
                                   help="Eixos do catálogo oficial de cursos. Cursos fora do catálogo não entram.")
        tematicas = st.multiselect("Temática (base de matrículas)", opcoes("tematica", v), key="f_tematicas",
                                   placeholder="Todas")
        conteudistas = st.multiselect("Parceiro Conteudista", opcoes("conteudista", v), key="f_conteudistas", placeholder="Todos")
        base_cursos = dc
        if tematicas:
            base_cursos = base_cursos[base_cursos.tematica.isin(tematicas)]
        if conteudistas:
            base_cursos = base_cursos[base_cursos.conteudista.isin(conteudistas)]
        if eixos and "eixos_lista" in base_cursos:
            # cursos fora do catálogo têm eixos_lista vazia (pd.NA/None): não entram no filtro por eixo
            base_cursos = base_cursos[base_cursos.eixos_lista.map(
                lambda lista: hasattr(lista, "__iter__") and not isinstance(lista, str) and bool(set(lista) & set(eixos)))]
        nomes = dict(zip(base_cursos.cod_curso, base_cursos.nome_curso, strict=True))
        cursos_sel = st.multiselect("Curso", list(nomes), format_func=lambda c: nomes.get(c, c), key="f_cursos",
                                    placeholder="Todos")
        regioes = st.pills("Região", ["Norte", "Nordeste", "Centro-Oeste", "Sudeste", "Sul"],
                           selection_mode="multi", key="f_regioes")
        ufs = st.multiselect("UF do aluno", sorted(opcoes("uf_pessoa", v)), key="f_ufs", placeholder="Todas")
        digitais = st.multiselect(
            "Acesso digital do município", sorted(opcoes("faixa_digital", v)), key="f_digitais", placeholder="Todos",
            help="Faixa (quintil) do índice de acesso digital das escolas públicas municipais e estaduais do "
                 "município do aluno (Censo Escolar/INEP): internet para alunos, banda larga, computadores e "
                 "laboratório de informática.")
        with st.expander("Perfil do aluno"):
            sexos = st.pills("Sexo", opcoes("sexo", v), selection_mode="multi", key="f_sexos")
            faixas = st.multiselect("Faixa etária", sorted(opcoes("faixa_etaria", v)), key="f_faixas", placeholder="Todas")
            racas = st.multiselect("Cor/raça", opcoes("raca", v), key="f_racas", placeholder="Todas")
            vinculos = st.pills("Vínculo", opcoes("vinculo", v), selection_mode="multi", key="f_vinculos")
            esferas = st.pills("Esfera (servidores)", opcoes("esfera", v), selection_mode="multi", key="f_esferas")
        st.button("Limpar filtros", icon=":material/filter_alt_off:", on_click=_limpar_filtros, width="stretch")
        st.caption(f"Dados até {inf['max_dt']:%d/%m/%Y %H:%M} · arquivo de "
                   f"{pd.to_datetime(inf['data_arquivo']):%d/%m/%Y}")

    return Filtros(inicio=ini, fim=fim, anos=anos if modo == "Por ano" else [], tematicas=tematicas, eixos=eixos,
                   conteudistas=conteudistas, cursos=cursos_sel, regioes=regioes or [], ufs=ufs,
                   sexos=sexos or [], faixas=faixas, vinculos=vinculos or [], esferas=esferas or [],
                   racas=racas, digitais=digitais, rotulo_periodo=rotulo)


def filtros() -> Filtros:
    """Filtros da execução atual (gravados pelo ``app.py`` antes de rodar a página)."""
    return st.session_state["_filtros"]


def cabecalho_filtros(f: Filtros) -> None:
    """Linha discreta no topo da página com o resumo dos filtros ativos."""
    st.caption(f":material/filter_alt: {md(f.descricao())}")


# ============================================================================ indicadores
def indicadores(f: Filtros, ini: dt.date, fim: dt.date) -> pd.Series:
    """
    Métricas de uma janela de datas, respeitando os demais filtros. Usado no sumário executivo para
    comparar período atual, período anterior e mesmo período do ano anterior.

    Contagens de pessoas são de pessoas distintas na janela; percentuais de perfil usam como base quem
    informou o atributo (ex.: % mulheres sobre quem informou feminino/masculino).
    """
    w, p = f.where(periodo=(ini, fim))
    racas = ",".join(f"'{r}'" for r in RACAS_DECLARADAS)
    return q1(f"""
        SELECT count(*)                                                                   AS matriculas,
               count(DISTINCT codigo_pessoa)                                              AS pessoas,
               count(*) FILTER (WHERE ordem_pessoa = 1)                                   AS novos,
               count(*) FILTER (WHERE concluiu)                                           AS concluidas,
               count(*) FILTER (WHERE {FINALIZADA})                                       AS encerradas,
               count(DISTINCT cod_curso)                                                  AS cursos,
               count(DISTINCT codigo_pessoa) FILTER (WHERE sexo = 'feminino')             AS mulheres,
               count(DISTINCT codigo_pessoa) FILTER (WHERE sexo IN ('feminino', 'masculino')) AS sexo_decl,
               count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ('Preta', 'Parda'))    AS negros,
               count(DISTINCT codigo_pessoa) FILTER (WHERE raca IN ({racas}))             AS raca_decl,
               count(DISTINCT m.cod_ibge)                                                 AS municipios,
               count(DISTINCT codigo_pessoa) FILTER (WHERE i.capital)                     AS pes_capitais,
               count(DISTINCT codigo_pessoa) FILTER (WHERE NOT i.capital)                 AS pes_interior,
               count(DISTINCT codigo_pessoa) FILTER (WHERE regiao IN ('Norte', 'Nordeste')) AS pes_nne,
               count(DISTINCT codigo_pessoa) FILTER (WHERE uf_pessoa IS NOT NULL)         AS pes_uf,
               avg(concluiu::INT) FILTER (WHERE {FINALIZADA} AND sexo = 'feminino')       AS conc_mulheres,
               avg(concluiu::INT) FILTER (WHERE {FINALIZADA} AND sexo = 'masculino')      AS conc_homens,
               avg(concluiu::INT) FILTER (WHERE {FINALIZADA} AND raca IN ('Preta', 'Parda')) AS conc_negros,
               avg(concluiu::INT) FILTER (WHERE {FINALIZADA} AND raca = 'Branca')         AS conc_brancos
        FROM matriculas m LEFT JOIN (SELECT cod_ibge, capital FROM ibge_municipio) i USING (cod_ibge)
        {w}""", p)


def derivados(k: pd.Series, ref: dict) -> dict:
    """
    Taxas e percentuais a partir de :func:`indicadores` e de :func:`referencia_populacional`.
    Função pura (testada): divide com segurança e devolve ``None`` quando o denominador é zero.
    """
    def div(a, b):
        return None if not b or pd.isna(b) or pd.isna(a) else a / b
    return {
        "taxa_conclusao": div(k.concluidas, k.encerradas),
        "pct_novos": div(k.novos, k.matriculas),
        "pct_mulheres": div(k.mulheres, k.sexo_decl),
        "pct_negros": div(k.negros, k.raca_decl),
        "alcance_100k": None if div(k.pes_uf, ref.get("populacao")) is None else k.pes_uf / ref["populacao"] * 1e5,
        "pct_municipios": div(k.municipios, ref.get("municipios")),
        "pct_interior": div(k.pes_interior, k.pes_interior + k.pes_capitais),
        "pct_nne": div(k.pes_nne, k.pes_uf),
        "gap_conclusao_genero": None if pd.isna(k.conc_mulheres) or pd.isna(k.conc_homens) else k.conc_mulheres - k.conc_homens,
        "gap_conclusao_raca": None if pd.isna(k.conc_negros) or pd.isna(k.conc_brancos) else k.conc_negros - k.conc_brancos,
    }


def referencia_populacional(f: Filtros) -> dict:
    """
    Denominadores do IBGE coerentes com os filtros geográficos (UF/região): população, nº de municípios,
    participação das capitais e do Norte/Nordeste, e % de pretos e pardos no Censo 2022.
    """
    cond, par = [], []
    if f.ufs:
        cond.append(f"uf IN ({','.join('?' * len(f.ufs))})")
        par += f.ufs
    if f.regioes:
        cond.append(f"regiao IN ({','.join('?' * len(f.regioes))})")
        par += f.regioes
    w = ("WHERE " + " AND ".join(cond)) if cond else ""
    m = q1(f"""SELECT sum(populacao) AS populacao, count(*) AS municipios,
                      sum(populacao) FILTER (WHERE capital) AS pop_capitais,
                      sum(populacao) FILTER (WHERE regiao IN ('Norte', 'Nordeste')) AS pop_nne
               FROM ibge_municipio {w}""", par)
    r = q1(f"""SELECT sum(r.populacao) FILTER (WHERE r.raca IN ('Preta', 'Parda')) / sum(r.populacao) AS negros
               FROM ibge_raca_uf r JOIN ibge_uf u USING (uf) {w.replace('uf IN', 'u.uf IN').replace('regiao IN', 'u.regiao IN')}""",
           par)
    pop = m.populacao
    return {"populacao": pop, "municipios": m.municipios,
            "pct_pop_interior": None if not pop else 1 - (m.pop_capitais or 0) / pop,
            "pct_pop_nne": None if not pop else (m.pop_nne or 0) / pop,
            "pct_negros_censo": r.negros}



# ============================================================================ acesso digital (INEP)
#: Faixas (quintis) do índice de acesso digital das escolas públicas do município (ver ``inep.py``).
FAIXAS_DIGITAL = ["1. Muito baixo", "2. Baixo", "3. Médio", "4. Alto", "5. Muito alto"]


def _where_geo(f: Filtros, alias: str = "m") -> tuple[str, list]:
    """Condições de UF, região e faixa digital sobre ``ibge_municipio`` (alias ``alias``) + ``acesso_digital_municipio`` (d)."""
    cond, par = [], []
    if f.ufs:
        cond.append(f"{alias}.uf IN ({','.join('?' * len(f.ufs))})")
        par += f.ufs
    if f.regioes:
        cond.append(f"{alias}.regiao IN ({','.join('?' * len(f.regioes))})")
        par += f.regioes
    if f.digitais:
        cond.append(f"d.faixa_digital IN ({','.join('?' * len(f.digitais))})")
        par += f.digitais
    return ("WHERE " + " AND ".join(cond)) if cond else "", par


def acesso_digital_por_faixa(f: Filtros) -> pd.DataFrame:
    """
    Por faixa de acesso digital do município: população e municípios (IBGE × INEP), índice médio, alunos
    distintos e matrículas no período, alunos por 100 mil hab., participação nos alunos e na população e taxa de
    conclusão. Respeita todos os filtros.
    """
    w, p = f.where(extra="faixa_digital IS NOT NULL")
    al = q(f"""SELECT faixa_digital AS faixa, count(DISTINCT codigo_pessoa) AS pes, count(*) AS mat,
                      avg(concluiu::INT) FILTER (WHERE {FINALIZADA}) AS tx_conc
               FROM matriculas {w} GROUP BY 1""", p)
    wg, pg = _where_geo(f)
    pop = q(f"""SELECT d.faixa_digital AS faixa, sum(m.populacao)::DOUBLE AS habitantes, count(*) AS municipios,
                       min(d.indice_digital) AS ind_min, max(d.indice_digital) AS ind_max,
                       sum(d.indice_digital * m.populacao) / sum(m.populacao) AS indice
                FROM ibge_municipio m JOIN acesso_digital_municipio d USING (cod_ibge) {wg} GROUP BY 1""", pg)
    out = pop.merge(al, on="faixa", how="left").fillna({"pes": 0, "mat": 0}).sort_values("faixa").reset_index(drop=True)
    out["alcance"] = out.pes / out.habitantes.where(out.habitantes > 0) * 1e5
    out["part_alunos"] = out.pes / out.pes.sum() if out.pes.sum() else None
    out["part_pop"] = out.habitantes / out.habitantes.sum() if len(out) else None
    out["rotulo"] = out.faixa.str.replace(r"^\d\. ", "", regex=True)
    return out


def grafico_faixa_digital(dg: pd.DataFrame, key: str, altura: int = 260) -> None:
    """Colunas de alunos por 100 mil hab. em cada faixa de acesso digital (Muito baixo → Muito alto)."""
    d = dg.assign(alc_txt=dg.alcance.map(n), ind_txt=dg.apply(lambda r: f"{n(r.ind_min)} a {n(r.ind_max)}", axis=1),
                  pa_txt=dg.part_alunos.map(pct), pp_txt=dg.part_pop.map(pct), conc_txt=dg.tx_conc.map(pct))
    ordem = d.rotulo.tolist()
    x = alt.X("rotulo:N", sort=ordem, title="Acesso digital das escolas públicas do município",
              axis=alt.Axis(labelAngle=0))
    barras = alt.Chart(d).mark_bar(cornerRadiusEnd=4, width={"band": 0.7}, color=TEAL).encode(
        x=x, y=alt.Y("alcance:Q", title="Alunos por 100 mil hab."),
        tooltip=[alt.Tooltip("rotulo:N", title="Faixa"), alt.Tooltip("ind_txt:N", title="Índice (0 a 100)"),
                 alt.Tooltip("alc_txt:N", title="Alunos/100 mil hab."), alt.Tooltip("pa_txt:N", title="% dos alunos"),
                 alt.Tooltip("pp_txt:N", title="% da população"), alt.Tooltip("conc_txt:N", title="Conclusão"),
                 alt.Tooltip("municipios:Q", title="Municípios", format=",.0f")])
    txt = alt.Chart(d).mark_text(dy=-8, fontSize=12).encode(x=x, y="alcance:Q", text="alc_txt:N")
    grafico(barras + txt, "Alunos por 100 mil habitantes por faixa de acesso digital do município", altura=altura,
            key=key)


def frase_faixa_digital(dg: pd.DataFrame) -> str:
    """Resumo: alcance da faixa mais baixa vs a mais alta e participação nos alunos vs na população."""
    if len(dg) < 2 or not dg.alcance.iloc[-1]:
        return ""
    b = dg.iloc[0]
    return (f"Nos municípios com acesso digital **muito baixo** o alcance é **{pct(b.alcance / dg.alcance.iloc[-1], 0)}** "
            f"do observado nos de acesso **muito alto**; eles têm {pct(b.part_pop, 0)} da população e "
            f"{pct(b.part_alunos, 0)} dos alunos.")


# ============================================================================ comparações YoY / MoM
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]


def fim_do_mes(d: dt.date) -> dt.date:
    """Último dia do mês de ``d``."""
    proximo = (d.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    return proximo - dt.timedelta(days=1)


def mes_anterior(d: dt.date) -> dt.date:
    """Mesma data no mês anterior, limitada ao fim desse mês: ``31/03 -> 28/02`` (ou 29/02)."""
    fim_ant = d.replace(day=1) - dt.timedelta(days=1)
    return fim_ant.replace(day=min(d.day, fim_ant.day))


@dataclass(frozen=True)
class Janela:
    """
    Janela de comparação: período atual, mesmo período no mês anterior (MoM, quando faz sentido) e
    mesmo período no ano anterior (YoY). Todas as tuplas são (início, fim) inclusivos.
    """
    nome: str
    tipo: str          # "mtd" (mês até a data), "mes" (mês fechado), "ytd" (ano até a data), "12m"
    atual: tuple
    mom: tuple | None
    yoy: tuple


def janelas_comparacao(ultimo: dt.date) -> list[Janela]:
    """
    Janelas padrão de YoY/MoM, ancoradas no último dia completo da base:

    - **mês corrente até a data** (só se o mês não terminou): dias 1..D do mês vs 1..D do mês anterior e
      do mesmo mês um ano antes; compara "o mês até agora" sem esperar ele fechar;
    - **último mês fechado**: mês inteiro vs mês anterior inteiro e vs o mesmo mês do ano anterior;
    - **ano até a data** (YTD): 01/01..D vs o mesmo intervalo do ano anterior;
    - **últimos 12 meses**: 365 dias vs os 365 dias anteriores (não tem MoM).

    Comparar o mesmo intervalo de dias neutraliza o calendário; o YoY neutraliza também a sazonalidade do
    ano (férias, fim de exercício), por isso é a comparação mais robusta.

    >>> [j.tipo for j in janelas_comparacao(dt.date(2026, 11, 28))]
    ['mtd', 'mes', 'ytd', '12m']
    """
    janelas = []
    if ultimo != fim_do_mes(ultimo):
        ini = ultimo.replace(day=1)
        janelas.append(Janela(f"{MESES[ultimo.month - 1].capitalize()}/{ultimo.year} até o dia {ultimo.day}", "mtd",
                              (ini, ultimo), (mes_anterior(ini), mes_anterior(ultimo)),
                              (menos_um_ano(ini), menos_um_ano(ultimo))))
        fim_fechado = ini - dt.timedelta(days=1)
    else:
        fim_fechado = ultimo
    ini_fechado = fim_fechado.replace(day=1)
    fim_ant = ini_fechado - dt.timedelta(days=1)
    yoy_ini = menos_um_ano(ini_fechado)
    janelas.append(Janela(f"{MESES[fim_fechado.month - 1].capitalize()}/{fim_fechado.year} (mês fechado)", "mes",
                          (ini_fechado, fim_fechado), (fim_ant.replace(day=1), fim_ant), (yoy_ini, fim_do_mes(yoy_ini))))
    janelas.append(Janela(f"{ultimo.year} até {ultimo:%d/%m} (acumulado no ano)", "ytd",
                          (dt.date(ultimo.year, 1, 1), ultimo), None,
                          (dt.date(ultimo.year - 1, 1, 1), menos_um_ano(ultimo))))
    ini12 = ultimo - dt.timedelta(days=364)
    janelas.append(Janela("Últimos 12 meses", "12m", (ini12, ultimo), None,
                          (ini12 - dt.timedelta(days=365), ini12 - dt.timedelta(days=1))))
    return janelas


#: Indicadores disponíveis nas comparações YoY/MoM (expressões SQL sobre ``matriculas``).
METRICAS_COMPARACAO = {
    "Matrículas": "count(*)",
    "Pessoas": "count(DISTINCT codigo_pessoa)",
    "Novos alunos": "count(*) FILTER (WHERE ordem_pessoa = 1)",
    "Concluídas": "count(*) FILTER (WHERE concluiu)",
    "Taxa de conclusão": f"avg(concluiu::INT) FILTER (WHERE {FINALIZADA})",
}
#: Indicadores que são taxas (variação em pontos percentuais, não em %).
METRICAS_TAXA = {"Taxa de conclusão"}


def _cond(f: Filtros, periodo, extra: str | None, extra_params, ignorar) -> tuple[str, list]:
    cond, par = f.condicoes(periodo=periodo, ignorar=ignorar)
    if extra:
        cond.append(extra)
        par += list(extra_params)
    return ("WHERE " + " AND ".join(cond)) if cond else "", par


def metricas_janela(f: Filtros, ini: dt.date, fim: dt.date, extra: str | None = None, extra_params=(),
                    ignorar: tuple = ()) -> pd.Series:
    """Todos os indicadores de :data:`METRICAS_COMPARACAO` numa janela, com os filtros (exceto período)."""
    w, p = _cond(f, (ini, fim), extra, extra_params, ignorar)
    sel = ", ".join(f'{expr} AS "{nome}"' for nome, expr in METRICAS_COMPARACAO.items())
    return q1(f"SELECT {sel} FROM matriculas {w}", p)


def variacao_ou_pp(atual, base, taxa: bool):
    """Variação relativa (contagens) ou diferença absoluta em fração (taxas, para exibir em p.p.)."""
    if taxa:
        return None if atual is None or base is None or pd.isna(atual) or pd.isna(base) else atual - base
    return variacao(atual, base)


def tabela_comparacoes(f: Filtros, ultimo: dt.date, metrica: str, extra: str | None = None, extra_params=(),
                       ignorar: tuple = ()) -> pd.DataFrame:
    """Uma linha por janela de :func:`janelas_comparacao`: valor atual, MoM e YoY do indicador escolhido."""
    taxa = metrica in METRICAS_TAXA
    linhas = []
    for j in janelas_comparacao(ultimo):
        atual = metricas_janela(f, *j.atual, extra, extra_params, ignorar)[metrica]
        mom = metricas_janela(f, *j.mom, extra, extra_params, ignorar)[metrica] if j.mom else None
        yoy = metricas_janela(f, *j.yoy, extra, extra_params, ignorar)[metrica]
        linhas.append({"Período": j.nome, "Atual": atual, "Mês anterior": mom,
                       "MoM": variacao_ou_pp(atual, mom, taxa), "Ano anterior": yoy,
                       "YoY": variacao_ou_pp(atual, yoy, taxa),
                       "Datas": f"{j.atual[0]:%d/%m/%y} a {j.atual[1]:%d/%m/%y}"})
    return pd.DataFrame(linhas)


def variacoes_mensais(df: pd.DataFrame, col: str = "n", taxa: bool = False) -> pd.DataFrame:
    """
    Acrescenta MoM e YoY a uma série mensal (colunas ``m`` = 1º dia do mês e ``col``). Meses sem dado
    viram zero (contagens); variação sobre base zero fica vazia. Para taxas, a variação é a diferença.
    Função pura (testada).
    """
    if df.empty:
        return df.assign(base_mom=pd.Series(dtype=float), base_yoy=pd.Series(dtype=float),
                         mom=pd.Series(dtype=float), yoy=pd.Series(dtype=float))
    s = df.assign(m=pd.to_datetime(df.m)).set_index("m")[col].astype(float)
    s = s.asfreq("MS") if taxa else s.asfreq("MS", fill_value=0)
    out = pd.DataFrame({"m": s.index, col: s.values})
    out["base_mom"] = s.shift(1).values
    out["base_yoy"] = s.shift(12).values
    if taxa:
        out["mom"] = out[col] - out.base_mom
        out["yoy"] = out[col] - out.base_yoy
    else:
        out["mom"] = out[col] / out.base_mom.where(out.base_mom > 0) - 1
        out["yoy"] = out[col] / out.base_yoy.where(out.base_yoy > 0) - 1
    return out


def serie_mensal(f: Filtros, ate: dt.date, meses: int = 36, extra: str | None = None, extra_params=(),
                 ignorar: tuple = ()) -> pd.DataFrame:
    """Indicadores por mês (``meses`` meses terminando no mês de ``ate``), com os filtros exceto período."""
    ini = ate.replace(day=1)
    for _ in range(meses - 1):
        ini = (ini - dt.timedelta(days=1)).replace(day=1)
    w, p = _cond(f, (ini, ate), extra, extra_params, ignorar)
    sel = ", ".join(f'{expr} AS "{nome}"' for nome, expr in METRICAS_COMPARACAO.items())
    return q(f"SELECT date_trunc('month', dia_matricula)::DATE AS m, {sel} FROM matriculas {w} GROUP BY 1 ORDER BY 1", p)


def variacoes_por(f: Filtros, chave_sql: str, ultimo: dt.date, ignorar: tuple = ()) -> pd.DataFrame:
    """
    Para rankings: por ``chave_sql`` (ex.: ``cod_curso``), matrículas no mesmo período do ano anterior
    (base do YoY do período filtrado) e no último mês fechado, no mês anterior a ele (MoM) e no mesmo mês
    do ano anterior (YoY mensal). O objeto devolvido traz a janela do mês em ``df.attrs["mes"]``.
    """
    mes = next(j for j in janelas_comparacao(ultimo) if j.tipo == "mes")
    yi, yf = f.ano_anterior()
    janelas = {"n_ano_ant": (yi, yf), "n_mes": mes.atual, "n_mes_ant": mes.mom, "n_mes_yoy": mes.yoy}
    ini = min(a for a, _ in janelas.values())
    fim = max(b for _, b in janelas.values())
    w, p = _cond(f, (ini, fim), None, (), ignorar)
    sel = ", ".join(f"count(*) FILTER (WHERE dia_matricula BETWEEN ? AND ?) AS {nome}" for nome in janelas)
    par = [d for jan in janelas.values() for d in jan]
    df = q(f"SELECT {chave_sql} AS chave, {sel} FROM matriculas {w} GROUP BY 1", par + p)
    df.attrs["mes"] = mes
    return df


def com_variacoes(df: pd.DataFrame, chave: str, vp: pd.DataFrame, col_atual: str) -> pd.DataFrame:
    """
    Junta a um ranking as contagens de :func:`variacoes_por` e calcula (função pura, testada):

    - ``yoy``: período filtrado vs mesmo período do ano anterior;
    - ``mom_mes``: último mês fechado vs mês anterior;
    - ``yoy_mes``: último mês fechado vs mesmo mês do ano anterior.

    Base zero (não havia matrícula) deixa a variação vazia: "novo" não é "+∞%".
    """
    out = df.merge(vp.rename(columns={"chave": chave}), on=chave, how="left")
    for c in ("n_ano_ant", "n_mes", "n_mes_ant", "n_mes_yoy"):
        out[c] = out[c].fillna(0)

    def rel(a, b):
        return a / b.where(b > 0) - 1
    out["yoy"] = rel(out[col_atual], out.n_ano_ant)
    out["mom_mes"] = rel(out.n_mes, out.n_mes_ant)
    out["yoy_mes"] = rel(out.n_mes, out.n_mes_yoy)
    return out


def rotulo_mes(janela: Janela) -> str:
    """Rótulo curto do mês de uma janela: ``out/26``."""
    d = janela.atual[0]
    return f"{MESES[d.month - 1][:3]}/{d:%y}"


def bloco_comparacoes(f: Filtros, key: str, extra: str | None = None, extra_params=(), ignorar: tuple = (),
                      titulo: str = "Comparações ano a ano (YoY) e mês a mês (MoM)") -> None:
    """
    Seção padrão de YoY/MoM: tabela com as janelas de :func:`janelas_comparacao` e gráfico mensal da
    variação. As janelas são ancoradas no último dia completo da base (não no período da barra lateral);
    os demais filtros valem. ``key`` prefixa os widgets e as explicações (``{key}_cmp_tab``, ``{key}_cmp_mensal``).
    """
    ultimo = info()["ultimo_dia"]
    with st.container(border=True):
        st.subheader(md(titulo))
        c1, c2 = st.columns([3, 2], vertical_alignment="bottom")
        metrica = c1.segmented_control("Indicador", list(METRICAS_COMPARACAO), default="Matrículas",
                                       key=f"{key}_cmp_metrica", required=True)
        c2.caption(f"Janelas fixas até o último dia completo ({ultimo:%d/%m/%Y}), independentes do período "
                   "escolhido; os demais filtros da barra lateral valem.")
        taxa = metrica in METRICAS_TAXA
        tab = tabela_comparacoes(f, ultimo, metrica, extra, extra_params, ignorar)
        fmt_valor = st.column_config.NumberColumn(format="percent") if taxa else \
            st.column_config.NumberColumn(format="localized")
        if taxa:   # diferença de taxas exibida em pontos percentuais
            tab[["MoM", "YoY"]] = tab[["MoM", "YoY"]].astype(float) * 100
            fmt_var = st.column_config.NumberColumn(format="%+.1f p.p.")
        else:
            fmt_var = st.column_config.NumberColumn(format="percent")
        st.dataframe(tab, hide_index=True, key=f"{key}_cmp_tabela", alt=f"{metrica}: comparações YoY e MoM",
                     column_config={"Período": st.column_config.TextColumn(width="medium"),
                                    "Atual": fmt_valor, "Mês anterior": fmt_valor, "Ano anterior": fmt_valor,
                                    "MoM": fmt_var, "YoY": fmt_var, "Datas": "Datas (atual)"})
        explicar(f"{key}_cmp_tab")

        mes = next(j for j in janelas_comparacao(ultimo) if j.tipo == "mes")
        sm = serie_mensal(f, mes.atual[1], 36, extra, extra_params, ignorar)
        if sm.empty:
            return
        vm = variacoes_mensais(sm[["m", metrica]].rename(columns={metrica: "n"}), taxa=taxa)
        vm = vm[vm.m >= vm.m.max() - pd.DateOffset(months=23)]
        tipo = st.segmented_control("Variação mensal", ["YoY", "MoM"], default="YoY", key=f"{key}_cmp_tipo",
                                    required=True,
                                    help="YoY: mês vs mesmo mês do ano anterior. MoM: mês vs mês imediatamente anterior.")
        col, base = ("yoy", "base_yoy") if tipo == "YoY" else ("mom", "base_mom")
        d = vm.dropna(subset=[col]).copy()
        if d.empty:
            st.caption("Sem base de comparação suficiente para o gráfico.")
            return
        d["sinal"] = d[col].map(lambda v: "Alta" if v >= 0 else "Queda")
        d["val"] = d[col] * (100 if taxa else 1)
        d["rot_n"] = d.n.map(lambda v: pct(v) if taxa else n(v))
        d["rot_base"] = d[base].map(lambda v: pct(v) if taxa else n(v))
        d["rot_var"] = d[col].map(lambda v: pp(v) if taxa else pct(v, sinal=True))
        # eixo ordinal (um rótulo por barra): num eixo temporal a barra fica no 1º dia do mês e parece
        # pertencer ao mês seguinte
        d["mes"] = d.m.map(lambda x: f"{MESES[x.month - 1][:3]}/{x:%y}")
        eixo = "Variação (p.p.)" if taxa else "Variação"
        barras = alt.Chart(d).mark_bar(cornerRadiusEnd=3, width={"band": 0.7}).encode(
            x=alt.X("mes:O", sort=None, title=None, axis=alt.Axis(labelAngle=0, values=d.mes.tolist()[::-2][::-1])),
            y=alt.Y("val:Q", title=f"{eixo} {tipo}", axis=alt.Axis(format="+.1f" if taxa else "+.0%")),
            color=alt.Color("sinal:N", scale=alt.Scale(domain=["Alta", "Queda"], range=[ALTA, QUEDA]), title=None),
            tooltip=[alt.Tooltip("mes:N", title="Mês"),
                     alt.Tooltip("rot_n:N", title=metrica),
                     alt.Tooltip("rot_base:N", title="Mês anterior" if tipo == "MoM" else "Mesmo mês, ano anterior"),
                     alt.Tooltip("rot_var:N", title=tipo)])
        zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color=CINZA).encode(y="y:Q")
        grafico(zero + barras, f"Variação {tipo} mensal de {metrica.lower()} nos últimos 24 meses fechados",
                altura=260, key=f"{key}_cmp_mensal")


#: Passos da paleta divergente validada (vermelho -> neutro -> teal), para mapas de calor "abaixo/acima".
DIVERGENTE = ["#CC4F45", "#E47B6C", "#F2AA9C", "#F1EEEC", "#9CCFCB", "#5DB3AD", "#1E948E"]


def escala_divergente(minimo: float, meio: float, maximo: float) -> alt.Scale:
    """Escala divergente em 7 passos fixos, simétrica em torno de ``meio`` (sem tons intermediários "sujos")."""
    return alt.Scale(domain=[minimo, minimo + (meio - minimo) / 3 * 1, minimo + (meio - minimo) / 3 * 2, meio,
                             meio + (maximo - meio) / 3, meio + (maximo - meio) / 3 * 2, maximo],
                     range=DIVERGENTE, clamp=True)


# ============================================================================ formatação pt-BR
def n(v, casas: int = 0) -> str:
    """Número no padrão brasileiro: ``n(1234.5, 1) == '1.234,5'``. Vazio vira travessão."""
    if v is None or pd.isna(v):
        return "—"
    s = f"{v:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v, casas: int = 1, sinal: bool = False) -> str:
    """Fração como percentual: ``pct(0.123) == '12,3%'``; ``sinal=True`` força ``+``/``-``."""
    if v is None or pd.isna(v):
        return "—"
    s = f"{v * 100:+.{casas}f}%" if sinal else f"{v * 100:.{casas}f}%"
    return s.replace(".", ",")


def pp(v, casas: int = 1) -> str:
    """Diferença de frações em pontos percentuais: ``pp(0.021) == '+2,1 p.p.'``."""
    if v is None or pd.isna(v):
        return "—"
    return f"{v * 100:+.{casas}f}".replace(".", ",") + " p.p."


def compacto(v) -> str:
    """Número curto: ``1,2 mi``, ``345 mil``; abaixo de 10 mil mostra o valor inteiro."""
    if v is None or pd.isna(v):
        return "—"
    a = abs(v)
    if a >= 1e6:
        return n(v / 1e6, 1) + " mi"
    if a >= 1e4:
        return n(v / 1e3, 0) + " mil"
    return n(v)


def variacao(atual, anterior):
    """Variação relativa ``atual/anterior - 1``; ``None`` se não houver base de comparação."""
    if anterior is None or pd.isna(anterior) or anterior == 0 or atual is None or pd.isna(atual):
        return None
    return atual / anterior - 1


def sem_grupo_parcial(df: pd.DataFrame, col: str, unidade: str, inicio) -> pd.DataFrame:
    """Remove o 1º grupo (semana/mês/ano) se ele começa antes do início do período (estaria incompleto)."""
    if unidade == "day" or df.empty:
        return df
    return df[pd.to_datetime(df[col]) >= pd.Timestamp(inicio)]


def ultimo_grupo_parcial(unidade: str, fim) -> bool:
    """O grupo que contém ``fim`` ainda não terminou? (ex.: mês corrente)"""
    fim = pd.Timestamp(fim)
    return {"day": False, "week": fim.day_of_week != 6, "month": not fim.is_month_end,
            "year": not (fim.month == 12 and fim.day == 31)}[unidade]


# ============================================================================ gráficos (Altair)
#: Locale do Vega-Lite: separadores e nomes de meses/dias em português nos eixos.
LOCALE = {
    "number": {"decimal": ",", "thousands": ".", "grouping": [3], "currency": ["R$ ", ""]},
    "time": {"dateTime": "%A, %e de %B de %Y. %X", "date": "%d/%m/%Y", "time": "%H:%M:%S",
             "periods": ["AM", "PM"],
             "days": ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"],
             "shortDays": ["Dom", "Seg", "Ter", "Qua", "Qui", "Sex", "Sáb"],
             "months": ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho", "Julho", "Agosto",
                        "Setembro", "Outubro", "Novembro", "Dezembro"],
             "shortMonths": ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]},
}


def acabamento(chart: alt.TopLevelMixin, altura: int | None = None) -> alt.TopLevelMixin:
    """Aplica locale pt-BR, grade discreta e legenda no topo (função pura, usada também nos testes)."""
    if altura:
        chart = chart.properties(height=altura)
    return chart.configure(locale=LOCALE, background="#FFFFFF").configure_axis(grid=True, gridOpacity=0.35, domain=False, tickSize=0,
                                                          labelPadding=6, titlePadding=8) \
                .configure_view(stroke=None).configure_legend(orient="top", title=None) \
                .configure_axisYDiscrete(labelOverlap=False)


def grafico(chart: alt.TopLevelMixin, alt_text: str, altura: int | None = None, key: str | None = None):
    """
    Renderiza um gráfico com o acabamento padrão e, logo abaixo, o botão **Como ler** com a explicação
    cadastrada em :data:`explicacoes.TEXTOS` para a mesma ``key`` (metodologia e interpretação).
    """
    retorno = st.altair_chart(acabamento(chart, altura), alt=alt_text, key=key)
    explicar(key)
    return retorno


def explicar(key: str | None, rotulo: str = "Como ler") -> None:
    """Botão discreto que abre o texto explicativo de um gráfico ou tabela (se houver texto cadastrado)."""
    texto = explicacoes.TEXTOS.get(key or "")
    if texto:
        with st.popover(rotulo, icon=":material/help:", type="tertiary", key=f"ajuda_{key}"):
            st.markdown(texto)


def barras_h(df: pd.DataFrame, cat: str, val: str, titulo_val: str = "", cor: str = TEAL,
             tooltip_extra: list | None = None, max_label: int = 260, formato: str = ",.0f") -> alt.Chart:
    """Barras horizontais ordenadas, com o valor escrito ao lado de cada barra."""
    base = alt.Chart(df).encode(
        y=alt.Y(f"{cat}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=max_label)),
        x=alt.X(f"{val}:Q", title=titulo_val or None, axis=alt.Axis(format=formato)),
        tooltip=[alt.Tooltip(f"{cat}:N", title=cat.replace("_", " ").capitalize()),
                 alt.Tooltip(f"{val}:Q", title=titulo_val or val, format=formato)] + (tooltip_extra or []),
    )
    barras = base.mark_bar(color=cor, cornerRadiusEnd=4, height={"band": 0.72})
    rotulos = base.mark_text(align="left", dx=4, fontSize=11, opacity=0.8).encode(
        text=alt.Text(f"{val}:Q", format=formato))
    return barras + rotulos


def colunas(df: pd.DataFrame, cat: str, val: str, titulo_val: str = "", cor: str = TEAL, ordem=None,
            formato: str = ",.0f") -> alt.Chart:
    """Colunas verticais (ordem explícita opcional, ex.: faixas etárias)."""
    return alt.Chart(df).mark_bar(color=cor, cornerRadiusEnd=4, width={"band": 0.75}).encode(
        x=alt.X(f"{cat}:N", sort=ordem if ordem is not None else "-y", title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y(f"{val}:Q", title=titulo_val or None, axis=alt.Axis(format=formato)),
        tooltip=[alt.Tooltip(f"{cat}:N", title=cat), alt.Tooltip(f"{val}:Q", title=titulo_val or val, format=formato)],
    )


def barras_comparadas(d: pd.DataFrame, titulo: str, key: str, ordem: list | None = None, rotulo: str = "Este curso",
                      rotulo_n: str = "Matrículas", rotulo_ref: str = "Plataforma", valores: bool = False,
                      max_label: int = 150) -> None:
    """
    Distribuição de um grupo comparada a uma referência: barras = grupo (``pct_c``), traço = referência (``pct_p``),
    por categoria (``cat``); ``n_c`` vai para o tooltip. ``valores=True`` escreve o valor do grupo ao lado da
    barra (depois do traço, se ele for mais longe). Usada na Análise de curso, na Esplanada e em Parceiros Conteudistas.
    """
    d = d.assign(c_txt=d.pct_c.map(pct), p_txt=d.pct_p.map(pct), dif_txt=(d.pct_c - d.pct_p).map(pp),
                 n_txt=d.n_c.map(n), x_txt=d[["pct_c", "pct_p"]].max(axis=1))
    ordem = ordem or d.sort_values("pct_c", ascending=False).cat.tolist()
    y = alt.Y("cat:N", sort=ordem, title=None, axis=alt.Axis(labelLimit=max_label, grid=False))
    cores = alt.Scale(domain=[rotulo, rotulo_ref], range=[TEAL, "#1F2937"])
    tip = [alt.Tooltip("cat:N", title=titulo), alt.Tooltip("c_txt:N", title=rotulo),
           alt.Tooltip("p_txt:N", title=rotulo_ref), alt.Tooltip("dif_txt:N", title="Diferença"),
           alt.Tooltip("n_txt:N", title=rotulo_n)]
    escala = alt.Scale(domain=[0, float(d.x_txt.max()) * 1.15]) if valores and len(d) else alt.Undefined
    barras = alt.Chart(d).transform_calculate(serie=f"'{rotulo}'").mark_bar(
        cornerRadiusEnd=4, height={"band": 0.7}).encode(
        y=y, x=alt.X("pct_c:Q", title="% das matrículas", axis=alt.Axis(format=".0%"), scale=escala),
        color=alt.Color("serie:N", scale=cores, title=None), tooltip=tip)
    traco = alt.Chart(d).transform_calculate(serie=f"'{rotulo_ref}'").mark_tick(thickness=2.5, size=18).encode(
        y=y, x="pct_p:Q", color=alt.Color("serie:N", scale=cores, title=None), tooltip=tip)
    camadas = barras + traco
    if valores:
        camadas += alt.Chart(d).mark_text(align="left", dx=6, fontSize=11, color="#1F2937").encode(
            y=y, x="x_txt:Q", text="c_txt:N", tooltip=tip)
    grafico(camadas, f"{titulo}: {rotulo.lower()} comparado à {rotulo_ref.lower()}",
            altura=max(110, 30 * len(d) + 30), key=key)


def faixas_campanha(inicio, fim, f: Filtros | None, cod_curso: str | None = None) -> alt.Chart | None:
    """
    Faixas sombreadas com as campanhas que tocam o intervalo, para sobrepor em séries. Só entram as campanhas
    **relevantes** para o que o gráfico mostra (:func:`campanhas_relevantes`): as da plataforma inteira e as
    cujo alvo coincide com os filtros ``f`` ou com o curso ``cod_curso``. Sem ``f`` nem curso, só as gerais.
    """
    camp = ler_campanhas()
    if not camp.empty:
        camp = camp[(camp.fim >= pd.Timestamp(inicio)) & (camp.inicio <= pd.Timestamp(fim))]
        camp = campanhas_relevantes(camp, contexto_campanhas(f, cod_curso))
    if camp.empty:
        return None
    camp = camp.assign(fim_mais=camp.fim + pd.Timedelta(days=1), alvo=camp.apply(descrever_alvo, axis=1))
    return alt.Chart(camp).mark_rect(opacity=0.12, color=VIOLETA).encode(
        x="inicio:T", x2="fim_mais:T", tooltip=[alt.Tooltip("nome:N", title="Campanha"),
                                               alt.Tooltip("alvo:N", title="Alvo"),
                                               alt.Tooltip("inicio:T", title="Início", format="%d/%m/%Y"),
                                               alt.Tooltip("fim:T", title="Fim", format="%d/%m/%Y")])


# ============================================================================ mapas
def area_assinada(anel: list) -> float:
    """Área com sinal (fórmula do laço) em lon/lat: positiva = sentido anti-horário."""
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(anel, anel[1:] + anel[:1], strict=True)) / 2


def rebobinar(poligono: list) -> list:
    """
    Ajusta a orientação dos anéis de um polígono para o D3/Vega: externo no sentido HORÁRIO, furos no
    anti-horário. O IBGE publica no padrão GeoJSON (RFC 7946), que é o oposto; sem esta correção
    cada estado é desenhado como "o mundo inteiro menos o estado".
    """
    saida = []
    for i, anel in enumerate(poligono):
        externo = i == 0
        if (externo and area_assinada(anel) > 0) or (not externo and area_assinada(anel) < 0):
            anel = anel[::-1]
        saida.append(anel)
    return saida


def rebobinar_malha(malha: dict) -> dict:
    """Aplica :func:`rebobinar` a todos os polígonos de uma FeatureCollection (altera e devolve)."""
    for f in malha["features"]:
        g = f["geometry"]
        if g["type"] == "Polygon":
            g["coordinates"] = rebobinar(g["coordinates"])
        elif g["type"] == "MultiPolygon":
            g["coordinates"] = [rebobinar(p) for p in g["coordinates"]]
    return malha


@st.cache_data(show_spinner=False)
def _malha(nivel: str) -> dict:
    return rebobinar_malha(json.loads((DIR_IBGE / f"malha_{nivel}.json").read_text(encoding="utf-8")))


def mapa(df: pd.DataFrame, chave: str, valor: str, titulo_valor: str, nivel: str = "uf",
         tooltip: list[tuple[str, str]] | None = None, filtro_uf: int | None = None,
         divergente: bool = False, formato: str = ",.0f", teto: float | None = None) -> alt.Chart:
    """
    Mapa coroplético a partir da malha do IBGE.

    df: deve ter a coluna ``chave`` com o código IBGE (``cod_uf`` para UF, ``cod_ibge`` para município).
    tooltip: lista de (coluna, título) a exibir; use colunas já formatadas como texto.
    filtro_uf: desenha só os municípios dessa UF (código IBGE de 2 dígitos).
    teto: limita a escala de cor (um valor extremo não "apaga" as diferenças entre os demais).
    """
    malha = _malha("uf" if nivel == "uf" else "municipios")
    dados = df.set_index(chave).to_dict("index")
    feats = []
    for f in malha["features"]:
        cod = int(f["properties"]["codarea"])
        if filtro_uf and cod // 100000 != filtro_uf:
            continue
        props = {"cod": cod, **{k: (None if isinstance(v, float) and pd.isna(v) else v)
                                 for k, v in dados.get(cod, {}).items()}}
        feats.append({"type": "Feature", "geometry": f["geometry"], "properties": props})
    if divergente:
        escala = alt.Scale(domainMid=0, range="diverging")
    elif teto is not None:
        escala = alt.Scale(domain=[float(df[valor].min()), float(teto)], clamp=True)
    else:
        escala = alt.Undefined
    tips = [alt.Tooltip(f"properties.{c}:N", title=t) for c, t in (tooltip or [])]
    return alt.Chart(alt.Data(values=feats)).mark_geoshape(stroke="white", strokeWidth=0.4 if nivel != "uf" else 0.8).encode(
        color=alt.Color(f"properties.{valor}:Q", title=titulo_valor, scale=escala,
                        legend=alt.Legend(orient="bottom", format=formato, gradientLength=260, title=titulo_valor)),
        tooltip=tips,
    ).project(type="mercator")


def teto_extremo(valores: pd.Series, fator: float = 1.6) -> float | None:
    """Se o maior valor for ``fator`` vezes o 2º maior, devolve o 2º maior (para limitar a escala de cor)."""
    v = valores.dropna().sort_values(ascending=False)
    if len(v) > 2 and v.iloc[1] > 0 and v.iloc[0] > fator * v.iloc[1]:
        return float(v.iloc[1])
    return None


# ============================================================================ exportação e textos
def csv_download(df: pd.DataFrame, decimal: str = ",") -> bytes:
    """Bytes de um CSV para download (``;``, UTF-8 com BOM), protegido contra injeção de fórmula."""
    return seg.csv_seguro(df, decimal=decimal)


def md(texto) -> str:
    """Texto vindo dos dados ou do usuário, escapado para ``st.markdown``/``caption`` (sem links/imagens)."""
    return seg.escapar_markdown(texto)


# ============================================================================ campanhas
COLUNAS_CAMPANHA = ["nome", "inicio", "fim", "tipo_filtro", "valor_filtro", "descricao"]
#: Tamanhos máximos dos campos digitados e do arquivo (o arquivo é lido a cada página).
MAX_NOME_CAMPANHA, MAX_DESCRICAO_CAMPANHA, MAX_ALVO_CAMPANHA = 120, 300, 4000
MAX_BYTES_CAMPANHAS, MAX_CAMPANHAS = 1_000_000, 2000
_trava_campanhas = threading.Lock()


def ler_campanhas(arquivo=None) -> pd.DataFrame:
    """
    Lê ``campanhas.csv`` (separador ``;``, linhas iniciadas por ``#`` são comentários).
    Linhas com datas inválidas são ignoradas.
    """
    arquivo = arquivo or ARQ_CAMPANHAS
    if not arquivo.exists() or arquivo.stat().st_size > MAX_BYTES_CAMPANHAS:
        return pd.DataFrame(columns=COLUNAS_CAMPANHA)
    linhas = [lin for lin in arquivo.read_text(encoding="utf-8").splitlines() if lin.strip() and not lin.startswith("#")]
    if len(linhas) <= 1:
        return pd.DataFrame(columns=COLUNAS_CAMPANHA)
    df = pd.read_csv(StringIO("\n".join(linhas[:MAX_CAMPANHAS + 1])), sep=";", dtype=str).fillna("")
    for col in ("nome", "valor_filtro", "descricao"):
        if col in df:
            df[col] = df[col].map(seg.do_arquivo)
    df["inicio"] = pd.to_datetime(df["inicio"], errors="coerce")
    df["fim"] = pd.to_datetime(df["fim"], errors="coerce")
    return df.dropna(subset=["inicio", "fim"]).reset_index(drop=True)


def _gravar_campanhas(linhas: list[list[str]], arquivo) -> None:
    """Regrava o arquivo inteiro de forma atômica (arquivo temporário + troca), sem deixar um CSV pela metade."""
    tmp = arquivo.with_name(f".{arquivo.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as arq:
        csv.writer(arq, delimiter=";", lineterminator="\n").writerows(linhas)
    os.replace(tmp, arquivo)


def _linhas_campanhas(arquivo) -> list[list[str]]:
    """Linhas do arquivo (comentários ``#`` preservados como linha de um campo só)."""
    if not arquivo.exists():
        return [COLUNAS_CAMPANHA]
    if arquivo.stat().st_size > MAX_BYTES_CAMPANHAS:
        raise ValueError("campanhas.csv passou do tamanho máximo; arquive campanhas antigas.")
    texto = arquivo.read_text(encoding="utf-8")
    linhas = [[lin] if lin.startswith("#") else next(csv.reader([lin], delimiter=";"))
              for lin in texto.splitlines() if lin.strip()]
    return linhas or [COLUNAS_CAMPANHA]


def salvar_campanha(nome: str, inicio: dt.date, fim: dt.date, tipo: str, valores: list[str], descricao: str = "",
                    arquivo=None) -> dict:
    """
    Acrescenta uma campanha ao arquivo. Os textos são limpos (sem controles/quebras, tamanho máximo) e
    protegidos contra fórmula de planilha; a gravação é atômica e serializada entre sessões.
    """
    arquivo = arquivo or ARQ_CAMPANHAS
    nome = seg.texto_limpo(nome, MAX_NOME_CAMPANHA)
    if not nome:
        raise ValueError("Dê um nome à campanha.")
    if fim < inicio:
        raise ValueError("O fim da campanha é anterior ao início.")
    tipo = tipo_campanha(tipo)
    alvos = [seg.texto_limpo(v.replace(SEPARADOR_ALVOS, "/"), 300) for v in valores if seg.texto_limpo(v, 300)]
    alvo_txt = f" {SEPARADOR_ALVOS} ".join(alvos)[:MAX_ALVO_CAMPANHA] if tipo != "todos" else ""
    registro = {"nome": nome, "inicio": inicio.isoformat(), "fim": fim.isoformat(), "tipo_filtro": tipo,
                "valor_filtro": alvo_txt, "descricao": seg.texto_limpo(descricao, MAX_DESCRICAO_CAMPANHA)}
    with _trava_campanhas:
        linhas = _linhas_campanhas(arquivo)
        if sum(1 for lin in linhas if not lin[0].startswith("#")) > MAX_CAMPANHAS:
            raise ValueError(f"Limite de {MAX_CAMPANHAS} campanhas atingido.")
        linhas.append([seg.para_arquivo(registro[c]) for c in COLUNAS_CAMPANHA])
        _gravar_campanhas(linhas, arquivo)
    return registro


def excluir_campanha(campanha: pd.Series | dict, arquivo=None) -> bool:
    """Remove a primeira linha idêntica à campanha (todos os campos). Devolve ``True`` se removeu."""
    arquivo = arquivo or ARQ_CAMPANHAS
    alvo = [str(campanha["nome"]), pd.Timestamp(campanha["inicio"]).date().isoformat(),
            pd.Timestamp(campanha["fim"]).date().isoformat(), str(campanha.get("tipo_filtro", "") or ""),
            str(campanha.get("valor_filtro", "") or ""), str(campanha.get("descricao", "") or "")]
    with _trava_campanhas:
        linhas = _linhas_campanhas(arquivo)
        for i, lin in enumerate(linhas):
            if lin[0].startswith("#") or lin == COLUNAS_CAMPANHA:
                continue
            campos = [seg.do_arquivo(c) for c in lin] + [""] * (len(COLUNAS_CAMPANHA) - len(lin))
            datas = [str(pd.to_datetime(x, errors="coerce").date()) if x else "" for x in campos[1:3]]
            if [campos[0], *datas, *campos[3:6]] == alvo:
                del linhas[i]
                _gravar_campanhas(linhas, arquivo)
                return True
    return False


#: Separador de vários alvos numa campanha (ex.: ``Curso A | Curso B``).
SEPARADOR_ALVOS = "|"
ALVOS_CAMPANHA = {"todos": "Plataforma inteira", "curso": "Curso", "tematica": "Temática", "conteudista": "Parceiro Conteudista",
                  "uf": "UF do aluno", "regiao": "Região"}


def valores_campanha(valor) -> list[str]:
    """Alvos de uma campanha: ``"Curso A | Curso B"`` vira ``["Curso A", "Curso B"]`` (vazio vira lista vazia)."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return []
    return [v.strip() for v in str(valor).split(SEPARADOR_ALVOS) if v.strip()]


def tipo_campanha(tipo) -> str:
    """Tipo de alvo normalizado; vazio ou desconhecido vira ``"todos"``."""
    t = str(tipo or "").strip().lower()
    return t if t in ALVOS_CAMPANHA else "todos"


def descrever_alvo(camp: pd.Series) -> str:
    """Texto do alvo para tooltips e legendas: ``Curso: A, B``."""
    tipo = tipo_campanha(camp.get("tipo_filtro"))
    vals = valores_campanha(camp.get("valor_filtro"))
    return ALVOS_CAMPANHA[tipo] if tipo == "todos" or not vals else f"{ALVOS_CAMPANHA[tipo]}: {', '.join(vals)}"


def _chave(s: str) -> str:
    return " ".join(str(s).casefold().split())


def campanhas_relevantes(camp: pd.DataFrame, contexto: dict[str, set]) -> pd.DataFrame:
    """
    Filtra as campanhas que dizem respeito a um gráfico (função pura, testada). Campanha da plataforma inteira
    (``todos``) é sempre relevante; as demais, só se algum alvo estiver no ``contexto`` do mesmo tipo (ex.: uma
    campanha de curso aparece no gráfico daquele curso, ou quando os filtros incluem o curso, sua temática ou seu
    parceiro conteudista). Comparação sem diferença de maiúsculas e espaços.
    """
    if camp.empty:
        return camp
    ctx = {k: {_chave(v) for v in vals} for k, vals in contexto.items()}

    def relevante(r) -> bool:
        tipo = tipo_campanha(r.tipo_filtro)
        if tipo == "todos":
            return True
        return bool({_chave(v) for v in valores_campanha(r.valor_filtro)} & ctx.get(tipo, set()))
    return camp[camp.apply(relevante, axis=1)]


def contexto_campanhas(f: Filtros | None = None, cod_curso: str | None = None, cursos_nomes=None) -> dict[str, set]:
    """
    O que um gráfico mostra, para :func:`campanhas_relevantes`: nomes de curso, temáticas, parceiros conteudistas, UFs e
    regiões. Com ``cod_curso`` (ou ``cursos_nomes``), o curso, sua temática e seu parceiro conteudista; com filtros de
    curso, temática ou parceiro conteudista, os cursos do recorte e suas temáticas e parceiros conteudistas; UF e região vêm dos
    filtros. Sem nada, contexto vazio (só campanhas gerais).
    """
    ctx: dict[str, set] = {"curso": set(), "tematica": set(), "conteudista": set(), "uf": set(), "regiao": set()}
    dc = cursos(versao_db())
    sel = None
    if cod_curso is not None:
        sel = dc[dc.cod_curso == cod_curso]
    elif cursos_nomes:
        sel = dc[dc.nome_curso.isin(list(cursos_nomes))]
    elif f is not None and (f.cursos or f.tematicas or f.conteudistas):
        sel = dc
        if f.cursos:
            sel = sel[sel.cod_curso.isin(f.cursos)]
        if f.tematicas:
            sel = sel[sel.tematica.isin(f.tematicas)]
        if f.conteudistas:
            sel = sel[sel.conteudista.isin(f.conteudistas)]
    if sel is not None:
        ctx["curso"] = set(sel.nome_curso.dropna())
        ctx["tematica"] = set(sel.tematica.dropna())
        ctx["conteudista"] = set(sel.conteudista.dropna())
    if f is not None:
        ctx["uf"], ctx["regiao"] = set(f.ufs), set(f.regioes)
    return ctx
