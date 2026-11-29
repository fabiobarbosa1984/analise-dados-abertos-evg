"""Formatação de números no padrão brasileiro e funções auxiliares puras do núcleo."""
import datetime as dt

import pandas as pd
import pytest

import nucleo as nc


@pytest.mark.parametrize("valor,casas,esperado", [
    (1234.5, 1, "1.234,5"), (1234567, 0, "1.234.567"), (0, 0, "0"), (-1500.25, 2, "-1.500,25"),
    (None, 0, "—"), (float("nan"), 0, "—"),
])
def test_n(valor, casas, esperado):
    assert nc.n(valor, casas) == esperado


@pytest.mark.parametrize("valor,kw,esperado", [
    (0.123, {}, "12,3%"), (0.5, {"casas": 0}, "50%"), (0.0456, {"sinal": True}, "+4,6%"),
    (-0.2, {"sinal": True}, "-20,0%"), (None, {}, "—"),
])
def test_pct(valor, kw, esperado):
    assert nc.pct(valor, **kw) == esperado


def test_pp():
    assert nc.pp(0.021) == "+2,1 p.p."
    assert nc.pp(-0.1012) == "-10,1 p.p."
    assert nc.pp(None) == "—"


@pytest.mark.parametrize("valor,esperado", [
    (2_225_059, "2,2 mi"), (345_678, "346 mil"), (9_999, "9.999"), (None, "—"),
])
def test_compacto(valor, esperado):
    assert nc.compacto(valor) == esperado


def test_variacao():
    assert nc.variacao(110, 100) == pytest.approx(0.10)
    assert nc.variacao(10, 0) is None          # sem base de comparação
    assert nc.variacao(10, None) is None
    assert nc.variacao(None, 10) is None


def test_menos_um_ano_bissexto():
    assert nc.menos_um_ano(dt.date(2024, 2, 29)) == dt.date(2023, 2, 28)
    assert nc.menos_um_ano(dt.date(2026, 11, 27)) == dt.date(2025, 11, 27)


def test_ultimo_dia_completo():
    # arquivo gerado de madrugada: o dia da última matrícula está incompleto
    assert nc.ultimo_dia_completo(pd.Timestamp("2026-11-28 02:59")) == dt.date(2026, 11, 27)
    assert nc.ultimo_dia_completo(pd.Timestamp("2026-11-28 23:10")) == dt.date(2026, 11, 28)


def test_grupos_parciais():
    df = pd.DataFrame({"t": pd.to_datetime(["2025-11-01", "2025-12-01", "2026-01-01"]), "n": [3, 10, 12]})
    # período começando em 28/11: o mês de novembro (3 dias) é parcial e sai
    assert nc.sem_grupo_parcial(df, "t", "month", dt.date(2025, 11, 28)).n.tolist() == [10, 12]
    assert nc.sem_grupo_parcial(df, "t", "day", dt.date(2025, 11, 28)).n.tolist() == [3, 10, 12]
    assert nc.ultimo_grupo_parcial("month", dt.date(2026, 11, 27)) is True
    assert nc.ultimo_grupo_parcial("month", dt.date(2026, 11, 30)) is False
    assert nc.ultimo_grupo_parcial("day", dt.date(2026, 11, 27)) is False


def test_derivados_divisao_segura():
    k = pd.Series({"concluidas": 0, "encerradas": 0, "novos": 5, "matriculas": 10, "mulheres": 3, "sexo_decl": 6,
                   "negros": 0, "raca_decl": 0, "pes_uf": 50, "municipios": 2, "pes_interior": 0, "pes_capitais": 0,
                   "pes_nne": 10, "conc_mulheres": float("nan"), "conc_homens": 0.5, "conc_negros": 0.4,
                   "conc_brancos": 0.5})
    d = nc.derivados(k, {"populacao": 100_000, "municipios": 4})
    assert d["taxa_conclusao"] is None
    assert d["pct_novos"] == 0.5
    assert d["pct_mulheres"] == 0.5
    assert d["pct_negros"] is None
    assert d["alcance_100k"] == pytest.approx(50.0)
    assert d["pct_municipios"] == 0.5
    assert d["pct_interior"] is None
    assert d["gap_conclusao_genero"] is None
    assert d["gap_conclusao_raca"] == pytest.approx(-0.1)


def test_teto_extremo():
    assert nc.teto_extremo(pd.Series([4453, 1517, 1400, 900])) == 1517
    assert nc.teto_extremo(pd.Series([1500, 1400, 1300])) is None
    assert nc.teto_extremo(pd.Series([10, 1])) is None   # poucos valores
