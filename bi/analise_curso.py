"""
Cálculos da página **Análise de curso** e do gráfico dos 10 maiores cursos em Tendências.

Só funções puras (recebem e devolvem ``DataFrame``), cobertas por ``tests/test_analise_curso.py``. As consultas
ficam nas páginas.

- :func:`meses_completos`: série mensal sem buracos, sem o mês do lançamento nem o mês corrente incompletos;
- :func:`extremos_mensais`: meses de maior e de menor procura;
- :func:`sazonalidade`: índice médio de cada mês do calendário (100 = mês médio do ano);
- :func:`picos`: dias de maior procura, comparados ao ritmo normal das 4 semanas anteriores;
- :func:`maior_intervalo`: maior sequência de dias sem nenhuma matrícula;
- :func:`perfil_comparado`: diferença entre o público do curso e o da plataforma;
- :func:`series_top`: séries mensais dos maiores cursos, prontas para os pequenos múltiplos.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

MESES_CURTOS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]


def rotulo_mes(m) -> str:
    """``2026-03-01`` vira ``mar/26``."""
    m = pd.Timestamp(m)
    return f"{MESES_CURTOS[m.month - 1]}/{m:%y}"


def meses_completos(mensal: pd.DataFrame, ultimo_dia: dt.date, col: str = "n") -> pd.DataFrame:
    """
    Série mensal contínua (meses sem matrícula viram 0), do primeiro mês **completo** de vida do curso até o
    último mês fechado da base. Descarta o mês do lançamento (começa no meio) e o mês de ``ultimo_dia`` se ele
    ainda não terminou. ``mensal`` tem a coluna ``m`` (1º dia do mês) e ``col``.
    """
    vazio = pd.DataFrame({"m": pd.Series(dtype="datetime64[ns]"), col: pd.Series(dtype=float)})
    if mensal.empty or mensal[col].sum() == 0:
        return vazio
    s = mensal.assign(m=pd.to_datetime(mensal.m)).groupby("m")[col].sum()
    s = s[s > 0]
    fim_base = pd.Timestamp(ultimo_dia)
    ultimo_mes = fim_base.replace(day=1) if fim_base.is_month_end else (fim_base.replace(day=1) - pd.DateOffset(months=1))
    primeiro = s.index.min() + pd.DateOffset(months=1)
    if primeiro > ultimo_mes:
        return vazio
    idx = pd.date_range(primeiro, ultimo_mes, freq="MS")
    s = s.reindex(idx, fill_value=0)
    return pd.DataFrame({"m": s.index, col: s.values.astype(float)})


def extremos_mensais(completos: pd.DataFrame, col: str = "n") -> tuple[pd.Series | None, pd.Series | None]:
    """Mês de maior e de menor procura de uma série de :func:`meses_completos` (empate: o mais recente)."""
    if completos.empty:
        return None, None
    d = completos.iloc[::-1]
    return d.loc[d[col].idxmax()], d.loc[d[col].idxmin()]


def sazonalidade(completos: pd.DataFrame, col: str = "n") -> pd.DataFrame:
    """
    Índice de sazonalidade por mês do calendário, usando só **anos completos** (janeiro a dezembro dentro da
    série): em cada ano, matrículas do mês ÷ média mensal do ano × 100; depois, a média entre os anos.
    100 = mês típico; 130 = 30% acima. Devolve ``mes`` (1-12), ``rotulo``, ``indice``, ``minimo``, ``maximo``
    e ``anos`` (quantos anos entraram). Vazio se não houver ano completo.
    """
    colunas = ["mes", "rotulo", "indice", "minimo", "maximo", "anos"]
    if completos.empty:
        return pd.DataFrame(columns=colunas)
    d = completos.assign(ano=completos.m.dt.year, mes=completos.m.dt.month)
    meses_por_ano = d.groupby("ano").mes.nunique()
    anos = meses_por_ano[meses_por_ano == 12].index
    d = d[d.ano.isin(anos)]
    media = d.groupby("ano")[col].transform("mean")
    d = d[media > 0].assign(idx=lambda x: x[col] / media[media > 0] * 100)
    if d.empty:
        return pd.DataFrame(columns=colunas)
    out = d.groupby("mes").idx.agg(indice="mean", minimo="min", maximo="max").reset_index()
    out["anos"] = d.ano.nunique()
    out["rotulo"] = out.mes.map(lambda m: MESES_CURTOS[m - 1])
    return out[colunas]


def picos(diario: pd.DataFrame, k: int = 10, campanhas: pd.DataFrame | None = None) -> pd.DataFrame:
    """
    Os ``k`` dias com mais matrículas. ``vezes_normal`` = matrículas do dia ÷ média diária das 4 semanas
    anteriores (dias sem matrícula contam como zero); vazio quando não há 28 dias de histórico ou a média é
    zero. ``campanha`` lista as campanhas cadastradas que cobrem o dia.
    """
    colunas = ["dia", "n", "dia_semana", "media_4sem", "vezes_normal", "campanha"]
    if diario.empty:
        return pd.DataFrame(columns=colunas)
    s = diario.assign(dia=pd.to_datetime(diario.dia)).groupby("dia").n.sum()
    s = s.reindex(pd.date_range(s.index.min(), s.index.max(), freq="D"), fill_value=0)
    base = s.shift(1).rolling(28, min_periods=28).mean()
    d = pd.DataFrame({"dia": s.index, "n": s.values, "media_4sem": base.values})
    d = d[d.n > 0].sort_values(["n", "dia"], ascending=[False, False]).head(k).copy()
    d["vezes_normal"] = d.n / d.media_4sem.where(d.media_4sem > 0)
    d["dia_semana"] = d.dia.dt.dayofweek.map(lambda i: DIAS_SEMANA[i])
    if campanhas is not None and not campanhas.empty:
        d["campanha"] = d.dia.map(lambda x: ", ".join(campanhas.loc[(campanhas.inicio <= x) & (campanhas.fim >= x),
                                                                     "nome"]) or None)
    else:
        d["campanha"] = None
    return d[colunas].reset_index(drop=True)


def picos_espacados(serie: pd.DataFrame, k: int, distancia: int, col: str = "n") -> pd.DataFrame:
    """
    Até ``k`` linhas de maior ``col``, escolhidas da maior para a menor, descartando as que ficam a menos de
    ``distancia`` posições de um pico já escolhido (um mesmo evento costuma ocupar vários dias seguidos).
    Linhas com valor zero nunca são picos. Devolve na ordem do maior para o menor.
    """
    d = serie.reset_index(drop=True)
    escolhidos: list[int] = []
    for i in d[d[col] > 0].sort_values(col, ascending=False, kind="stable").index:
        if all(abs(i - j) >= distancia for j in escolhidos):
            escolhidos.append(i)
            if len(escolhidos) == k:
                break
    return d.loc[escolhidos]


def maior_intervalo(dias, ate: dt.date | None = None) -> tuple[int, pd.Timestamp | None, pd.Timestamp | None]:
    """
    Maior sequência de dias **sem** matrícula entre a primeira matrícula e ``ate`` (padrão: a última
    matrícula). Devolve (dias, primeiro dia sem matrícula, último dia sem matrícula); (0, None, None) se não há
    lacuna.
    """
    d = pd.Series(pd.to_datetime(pd.Series(dias)).dropna().unique()).sort_values().reset_index(drop=True)
    if d.empty:
        return 0, None, None
    if ate is not None and pd.Timestamp(ate) > d.iloc[-1]:
        d = pd.concat([d, pd.Series([pd.Timestamp(ate) + pd.Timedelta(days=1)])], ignore_index=True)
    lacunas = (d.diff().dt.days - 1).fillna(0)
    if lacunas.max() <= 0:
        return 0, None, None
    i = int(lacunas.idxmax())
    return int(lacunas[i]), d[i - 1] + pd.Timedelta(days=1), d[i] - pd.Timedelta(days=1)


def perfil_comparado(curso: dict, plataforma: dict, rotulos: dict[str, str]) -> pd.DataFrame:
    """
    Tabela longa para o gráfico de halteres: um par de linhas (curso e plataforma) por indicador, com a
    diferença em pontos percentuais. Indicadores sem valor nos dois lados são omitidos.
    """
    linhas = []
    for chave, rotulo in rotulos.items():
        c, p = curso.get(chave), plataforma.get(chave)
        if c is None or p is None or pd.isna(c) or pd.isna(p):
            continue
        linhas.append({"indicador": rotulo, "curso": float(c), "plataforma": float(p), "dif": float(c) - float(p)})
    return pd.DataFrame(linhas, columns=["indicador", "curso", "plataforma", "dif"])


def series_top(mensal: pd.DataFrame, nomes: dict, ordem: list, fundo: bool = True) -> pd.DataFrame:
    """
    Para os pequenos múltiplos: ``mensal`` (``cod_curso``, ``m``, ``n``) vira linhas ``painel`` (curso do
    quadro), ``serie`` (curso da linha) e ``tipo`` (``principal`` ou ``fundo``). Com ``fundo``, cada quadro
    também recebe as séries dos outros cursos, desenhadas em cinza para dar contexto. Meses sem matrícula
    viram zero. Os painéis recebem o número da posição (``1. Nome``) para manter a ordem.
    """
    if mensal.empty or not ordem:
        return pd.DataFrame(columns=["painel", "serie", "tipo", "m", "n", "pos"])
    m = pd.to_datetime(mensal.m)
    grade = pd.MultiIndex.from_product([ordem, pd.date_range(m.min(), m.max(), freq="MS")], names=["cod_curso", "m"])
    d = (mensal.assign(m=m).groupby(["cod_curso", "m"]).n.sum().reindex(grade, fill_value=0).reset_index())
    pos = {c: i + 1 for i, c in enumerate(ordem)}
    rot = {c: f"{pos[c]}. {nomes.get(c, c)}" for c in ordem}
    d["serie"] = d.cod_curso.map(rot)
    d["pos"] = d.cod_curso.map(pos)
    principal = d.assign(painel=d.serie, tipo="principal")
    partes = [principal]
    if fundo:
        cruz = d.merge(pd.DataFrame({"painel": [rot[c] for c in ordem]}), how="cross")
        partes.insert(0, cruz[cruz.painel != cruz.serie].assign(tipo="fundo"))
    out = pd.concat(partes, ignore_index=True)
    out["n"] = out.n.astype(float)
    return out[["painel", "serie", "tipo", "m", "n", "pos"]]


def participacao_top(mensal: pd.DataFrame, total: pd.DataFrame) -> pd.DataFrame:
    """Fatia mensal dos maiores cursos no total da plataforma (``m``, ``n_top``, ``n_total``, ``fatia``)."""
    t = total.assign(m=pd.to_datetime(total.m)).groupby("m").n.sum().rename("n_total")
    s = mensal.assign(m=pd.to_datetime(mensal.m)).groupby("m").n.sum().rename("n_top")
    d = pd.concat([s, t], axis=1).fillna(0).reset_index().rename(columns={"index": "m"})
    d["fatia"] = d.n_top / d.n_total.replace(0, np.nan)
    return d
