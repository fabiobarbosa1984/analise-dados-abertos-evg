"""
Comparações YoY / MoM: janelas de datas (funções puras, com casos de borda de calendário), variações mensais
e o cálculo em SQL conferido contra pandas na base sintética.
"""
import datetime as dt

import pandas as pd
import pytest

import nucleo as nc

D = dt.date


# ----------------------------------------------------------------------------------------- calendário
@pytest.mark.parametrize("d, esperado", [
    (D(2026, 3, 31), D(2026, 2, 28)),       # fevereiro curto
    (D(2024, 3, 31), D(2024, 2, 29)),       # bissexto
    (D(2026, 1, 15), D(2025, 12, 15)),      # virada de ano
    (D(2026, 5, 31), D(2026, 4, 30)),
    (D(2026, 7, 1), D(2026, 6, 1)),
])
def test_mes_anterior(d, esperado):
    assert nc.mes_anterior(d) == esperado


@pytest.mark.parametrize("d, esperado", [
    (D(2026, 2, 10), D(2026, 2, 28)), (D(2024, 2, 1), D(2024, 2, 29)), (D(2026, 12, 31), D(2026, 12, 31)),
    (D(2026, 4, 1), D(2026, 4, 30)),
])
def test_fim_do_mes(d, esperado):
    assert nc.fim_do_mes(d) == esperado


def test_janelas_no_meio_do_mes():
    j = {x.tipo: x for x in nc.janelas_comparacao(D(2026, 11, 28))}
    assert list(j) == ["mtd", "mes", "ytd", "12m"]
    assert j["mtd"].atual == (D(2026, 11, 1), D(2026, 11, 28))
    assert j["mtd"].mom == (D(2026, 10, 1), D(2026, 10, 28))
    assert j["mtd"].yoy == (D(2025, 11, 1), D(2025, 11, 28))
    assert j["mes"].atual == (D(2026, 10, 1), D(2026, 10, 31))
    assert j["mes"].mom == (D(2026, 9, 1), D(2026, 9, 30))
    assert j["mes"].yoy == (D(2025, 10, 1), D(2025, 10, 31))
    assert j["ytd"].atual == (D(2026, 1, 1), D(2026, 11, 28)) and j["ytd"].mom is None
    assert j["ytd"].yoy == (D(2025, 1, 1), D(2025, 11, 28))
    assert j["12m"].atual == (D(2025, 11, 29), D(2026, 11, 28))
    assert j["12m"].yoy == (D(2024, 11, 29), D(2025, 11, 28))


def test_janelas_no_fim_do_mes_nao_repetem_o_mes():
    """Se o último dia completo fecha o mês, o "mês até a data" seria igual ao mês fechado: não aparece."""
    j = {x.tipo: x for x in nc.janelas_comparacao(D(2026, 10, 31))}
    assert list(j) == ["mes", "ytd", "12m"]
    assert j["mes"].atual == (D(2026, 10, 1), D(2026, 10, 31))


def test_janelas_em_janeiro_e_ano_bissexto():
    j = {x.tipo: x for x in nc.janelas_comparacao(D(2026, 1, 10))}
    assert j["mtd"].mom == (D(2025, 12, 1), D(2025, 12, 10))
    assert j["mes"].atual == (D(2025, 12, 1), D(2025, 12, 31))
    j = {x.tipo: x for x in nc.janelas_comparacao(D(2024, 3, 30))}
    assert j["mtd"].mom == (D(2024, 2, 1), D(2024, 2, 29))      # 30/03 -> 29/02
    j = {x.tipo: x for x in nc.janelas_comparacao(D(2025, 2, 28))}
    assert j["mes"].yoy == (D(2024, 2, 1), D(2024, 2, 29))      # fevereiro inteiro do ano bissexto


def test_janelas_cobrem_mesmo_numero_de_dias():
    for ultimo in [D(2026, 11, 28), D(2026, 3, 15), D(2025, 12, 31)]:
        for j in nc.janelas_comparacao(ultimo):
            dias = (j.atual[1] - j.atual[0]).days
            assert abs((j.yoy[1] - j.yoy[0]).days - dias) <= 1, j      # só o 29/02 muda a conta
            assert j.yoy[1] < j.atual[0] or j.tipo == "12m" and j.yoy[1] == j.atual[0] - dt.timedelta(days=1)


# ----------------------------------------------------------------------------------------- variações
def test_variacoes_mensais_contagens():
    meses = pd.date_range("2024-01-01", periods=14, freq="MS")
    df = pd.DataFrame({"m": meses, "n": [10, 20, 0, 40, 50, 60, 70, 80, 90, 100, 110, 120, 15, 30]})
    df = df.drop(index=2)                     # mês sem matrícula some da consulta: tem de voltar como zero
    v = nc.variacoes_mensais(df)
    assert len(v) == 14
    assert v.loc[1, "mom"] == pytest.approx(1.0)                  # 20 vs 10
    assert v.loc[2, "n"] == 0 and v.loc[2, "mom"] == pytest.approx(-1.0)
    assert pd.isna(v.loc[3, "mom"])                                # base zero: sem variação, não +∞
    assert v.loc[12, "yoy"] == pytest.approx(0.5)                  # jan/25 = 15 vs jan/24 = 10
    assert v.loc[13, "yoy"] == pytest.approx(0.5)                  # 30 vs 20
    assert v.loc[:11, "yoy"].isna().all()


def test_variacoes_mensais_taxa_em_diferenca():
    df = pd.DataFrame({"m": pd.date_range("2024-01-01", periods=13, freq="MS"), "n": [0.5] * 12 + [0.6]})
    v = nc.variacoes_mensais(df, taxa=True)
    assert v.loc[12, "yoy"] == pytest.approx(0.1) and v.loc[12, "mom"] == pytest.approx(0.1)


def test_variacoes_mensais_vazia():
    v = nc.variacoes_mensais(pd.DataFrame({"m": [], "n": []}))
    assert v.empty and {"mom", "yoy"} <= set(v.columns)


def test_com_variacoes():
    rk = pd.DataFrame({"k": ["a", "b", "c"], "mat": [120, 50, 7]})
    vp = pd.DataFrame({"chave": ["a", "b"], "n_ano_ant": [100, 0], "n_mes": [30, 5],
                       "n_mes_ant": [20, 5], "n_mes_yoy": [60, 0]})
    out = nc.com_variacoes(rk, "k", vp, "mat").set_index("k")
    assert out.loc["a", "yoy"] == pytest.approx(0.2)
    assert out.loc["a", "mom_mes"] == pytest.approx(0.5) and out.loc["a", "yoy_mes"] == pytest.approx(-0.5)
    assert pd.isna(out.loc["b", "yoy"]) and out.loc["b", "mom_mes"] == 0      # base zero vs variação zero
    assert out.loc["c", "n_mes"] == 0 and pd.isna(out.loc["c", "yoy"])        # sem linha em vp


# ----------------------------------------------------------------------------------------- SQL vs pandas
@pytest.fixture(scope="module")
def registros(base, verdade):
    df = pd.DataFrame(verdade["registros"])
    df["dia"] = pd.to_datetime(df.dt_matricula).dt.date
    return df


def _conta(df, a, b):
    return int(((df.dia >= a) & (df.dia <= b)).sum())


def test_tabela_comparacoes_bate_com_pandas(registros):
    ultimo = registros.dia.max()
    f = nc.Filtros(inicio=ultimo - dt.timedelta(days=29), fim=ultimo)
    tab = nc.tabela_comparacoes(f, ultimo, "Matrículas")
    for j, linha in zip(nc.janelas_comparacao(ultimo), tab.to_dict("records"), strict=True):
        assert linha["Atual"] == _conta(registros, *j.atual)
        assert linha["Ano anterior"] == _conta(registros, *j.yoy)
        assert linha["YoY"] == pytest.approx(nc.variacao(linha["Atual"], linha["Ano anterior"]), nan_ok=True)
        if j.mom:
            assert linha["Mês anterior"] == _conta(registros, *j.mom)
            assert linha["MoM"] == pytest.approx(nc.variacao(linha["Atual"], linha["Mês anterior"]), nan_ok=True)
        else:
            assert pd.isna(linha["Mês anterior"]) and pd.isna(linha["MoM"])


def test_tabela_comparacoes_respeita_filtros_e_extra(registros):
    ultimo = registros.dia.max()
    f = nc.Filtros(inicio=ultimo, fim=ultimo, sexos=["feminino"])
    j = nc.janelas_comparacao(ultimo)[-1]
    tab = nc.tabela_comparacoes(f, ultimo, "Pessoas", extra="conteudista = ?", extra_params=["Enap"])
    sub = registros[(registros.sexo == "feminino") & (registros.conteudista == "Enap")
                    & (registros.dia >= j.atual[0]) & (registros.dia <= j.atual[1])]
    assert tab.iloc[-1].Atual == sub.codigo_pessoa.nunique()


def test_taxa_de_conclusao_varia_em_pontos(registros):
    ultimo = registros.dia.max()
    tab = nc.tabela_comparacoes(nc.Filtros(inicio=ultimo, fim=ultimo), ultimo, "Taxa de conclusão")
    linha = tab.iloc[-1]
    assert 0 <= linha["Atual"] <= 1
    assert linha["YoY"] == pytest.approx(linha["Atual"] - linha["Ano anterior"])


def test_serie_mensal_e_variacoes_por(registros):
    ultimo = registros.dia.max()
    f = nc.Filtros(inicio=ultimo - dt.timedelta(days=364), fim=ultimo)
    mes = next(j for j in nc.janelas_comparacao(ultimo) if j.tipo == "mes")
    sm = nc.serie_mensal(f, mes.atual[1], 36)
    assert pd.to_datetime(sm.m).max() == pd.Timestamp(mes.atual[0])
    alvo = sm[pd.to_datetime(sm.m) == pd.Timestamp(mes.atual[0])].iloc[0]
    assert alvo["Matrículas"] == _conta(registros, *mes.atual)

    vp = nc.variacoes_por(f, "conteudista", ultimo).set_index("chave")
    assert vp.attrs["mes"] == mes
    for cont, g in registros.groupby("conteudista"):
        assert vp.loc[cont, "n_mes"] == _conta(g, *mes.atual)
        assert vp.loc[cont, "n_mes_ant"] == _conta(g, *mes.mom)
        assert vp.loc[cont, "n_mes_yoy"] == _conta(g, *mes.yoy)
        assert vp.loc[cont, "n_ano_ant"] == _conta(g, *f.ano_anterior())
