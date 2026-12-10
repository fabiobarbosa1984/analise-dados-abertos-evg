"""
Cálculos puros do detalhe do conteudista (página Conteudistas): eixos temáticos dos cursos e avaliação média
dos alunos. Recebem tabelas prontas (matrículas por curso e dados do catálogo) e não acessam a base.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _lista(v) -> list:
    """Eixos de um curso como lista (o DuckDB devolve ``ndarray``; fora do catálogo vem vazio/nulo)."""
    if v is None or (np.ndim(v) == 0 and pd.isna(v)):
        return []
    return [e for e in list(v) if isinstance(e, str) and e]


def fatias_por_eixo(mat: pd.DataFrame, catalogo: pd.DataFrame) -> tuple[pd.DataFrame, float, float]:
    """
    Matrículas por eixo temático do catálogo.

    ``mat``: ``cod_curso``, ``mat`` (matrículas no recorte). ``catalogo``: ``cod_curso``, ``eixos_lista``.
    Devolve ``(tabela, matriculas_no_catalogo, matriculas_total)``; a tabela tem ``eixo``, ``n`` (matrículas em
    cursos do eixo), ``cursos`` e ``pct`` (``n`` ÷ matrículas em cursos do catálogo). Um curso pode ter mais de
    um eixo, então as fatias somam mais de 100%.
    """
    vazio = pd.DataFrame(columns=["eixo", "n", "cursos", "pct"])
    total = float(mat["mat"].sum()) if len(mat) else 0.0
    d = mat[["cod_curso", "mat"]].merge(catalogo[["cod_curso", "eixos_lista"]], on="cod_curso", how="left")
    d["eixo"] = d.eixos_lista.map(_lista)
    d = d[d.eixo.map(len) > 0]
    no_catalogo = float(d["mat"].sum())
    if d.empty or no_catalogo <= 0:
        return vazio, no_catalogo, total
    x = d.explode("eixo").groupby("eixo").agg(n=("mat", "sum"), cursos=("cod_curso", "nunique")).reset_index()
    x["pct"] = x.n / no_catalogo
    return x.sort_values(["n", "eixo"], ascending=[False, True]).reset_index(drop=True), no_catalogo, total


def comparar_eixos(grupo: pd.DataFrame, referencia: pd.DataFrame, top: int = 8) -> pd.DataFrame:
    """
    Os ``top`` eixos do grupo (por matrículas) com a fatia da referência no mesmo eixo, no formato de
    ``nucleo.barras_comparadas``: ``cat``, ``pct_c``, ``pct_p``, ``n_c`` (+ ``cursos``).
    """
    g = grupo.head(top)[["eixo", "pct", "n", "cursos"]]
    d = g.merge(referencia[["eixo", "pct"]].rename(columns={"pct": "pct_p"}), on="eixo", how="left")
    return d.rename(columns={"eixo": "cat", "pct": "pct_c", "n": "n_c"}).fillna({"pct_p": 0.0})


def avaliacao_media(cursos: pd.DataFrame) -> dict:
    """
    Nota média dos alunos (1 a 5) ponderada pelo número de avaliações de cada curso, ou seja, a média de todas
    as avaliações. ``cursos``: ``id_catalogo``, ``avaliacao_media``, ``avaliacoes``; cursos repetidos (o mesmo
    curso do catálogo ligado a mais de um código) contam uma vez. Devolve ``media`` (NaN sem avaliações),
    ``avaliacoes`` e ``cursos`` (cursos com nota).
    """
    c = cursos.dropna(subset=["id_catalogo", "avaliacao_media"]).drop_duplicates("id_catalogo")
    c = c[c.avaliacoes.fillna(0) > 0]
    pesos = c.avaliacoes.astype(float)
    total = float(pesos.sum())
    media = float((c.avaliacao_media * pesos).sum() / total) if total > 0 else float("nan")
    return {"media": media, "avaliacoes": int(total), "cursos": int(len(c))}


def lista_de_cursos(cursos: pd.DataFrame, concluintes_escola: pd.DataFrame) -> tuple[pd.DataFrame, int, int]:
    """
    Todos os cursos de um parceiro conteudista, para a tabela do fim do PDF.

    ``cursos``: cursos do parceiro (``cod_curso``, ``nome_curso``, ``data_lancamento``, ``primeira_matricula``,
    ``avaliacao_media``, ``avaliacoes`` e, opcional, ``no_catalogo``). ``concluintes_escola``: todos os cursos da
    Escola com matrícula no recorte (``cod_curso``, ``concluintes`` = pessoas distintas que concluíram).

    Cursos antigos (fora do catálogo atual e sem matrícula no recorte) ficam de fora: são cursos encerrados, que só
    alongariam a tabela com zeros. Devolve ``(tabela, cursos_na_escola, cursos_omitidos)``. A tabela tem ``curso``, ``data`` (lançamento do catálogo; sem ele, a
    1ª matrícula), ``data_origem`` (``"lançamento"``, ``"1ª matrícula"`` ou nulo sem nenhuma das duas),``concluintes``, ``posicao`` (lugar
    entre os cursos da Escola por concluintes; empates dividem o lugar; vazio sem concluintes), ``nota`` e
    ``avaliacoes``; em ordem de concluintes e, no empate, de nome.
    """
    colunas = ["curso", "data", "data_origem", "concluintes", "posicao", "nota", "avaliacoes"]
    esc = concluintes_escola[["cod_curso", "concluintes"]].copy()
    esc["concluintes"] = esc.concluintes.fillna(0).astype(int)
    com = esc.concluintes > 0
    esc["posicao"] = pd.Series(pd.NA, index=esc.index, dtype="Int64")
    esc.loc[com, "posicao"] = esc.loc[com, "concluintes"].rank(method="min", ascending=False).astype("Int64")
    omitidos = 0
    if "no_catalogo" in cursos.columns and not cursos.empty:
        manter = cursos.no_catalogo.fillna(False).astype(bool) | cursos.cod_curso.isin(esc.cod_curso)
        omitidos = int((~manter).sum())
        cursos = cursos[manter]
    if cursos.empty:
        return pd.DataFrame(columns=colunas), len(esc), omitidos
    t = cursos.merge(esc, on="cod_curso", how="left")
    t["concluintes"] = t.concluintes.fillna(0).astype(int)
    vazia = pd.Series(pd.NaT, index=t.index)
    lanc = pd.to_datetime(t.get("data_lancamento", vazia), errors="coerce")
    prim = pd.to_datetime(t.get("primeira_matricula", vazia), errors="coerce")
    t["data"] = lanc.fillna(prim).dt.date
    t["data_origem"] = np.where(lanc.notna(), "lançamento", np.where(prim.notna(), "1ª matrícula", None))
    t["curso"] = t.nome_curso
    t["nota"] = pd.to_numeric(t.get("avaliacao_media", pd.Series(np.nan, index=t.index)), errors="coerce")
    t["avaliacoes"] = pd.to_numeric(t.get("avaliacoes", pd.Series(np.nan, index=t.index)), errors="coerce").fillna(0).astype(int)
    t.loc[t.avaliacoes == 0, "nota"] = np.nan       # nota sem avaliação não é nota
    t = t.sort_values(["concluintes", "curso"], ascending=[False, True]).reset_index(drop=True)
    return t[colunas], len(esc), omitidos
