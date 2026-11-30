"""Filtros globais: períodos, SQL parametrizado e efeito real dos filtros sobre a base sintética."""
import datetime as dt

import pandas as pd
import pytest

import nucleo as nc

ULT, PRI = dt.date(2026, 11, 27), dt.date(2006, 8, 1)


@pytest.mark.parametrize("modo,esperado", [
    ("Últimos 30 dias", (dt.date(2026, 10, 29), ULT)),
    ("Últimos 7 dias", (dt.date(2026, 11, 21), ULT)),
    ("Mês atual", (dt.date(2026, 11, 1), ULT)),
    ("Últimos 90 dias", (dt.date(2026, 8, 30), ULT)),
    ("Últimos 12 meses", (dt.date(2025, 11, 28), ULT)),
    ("Ano atual", (dt.date(2026, 1, 1), ULT)),
    ("Todo o histórico", (PRI, ULT)),
])
def test_intervalo_do_periodo(modo, esperado):
    assert nc.intervalo_do_periodo(modo, ULT, PRI) == esperado


def test_intervalo_por_ano_e_personalizado():
    assert nc.intervalo_do_periodo("Por ano", ULT, PRI, anos=[2024, 2025]) == (dt.date(2024, 1, 1), dt.date(2025, 12, 31))
    assert nc.intervalo_do_periodo("Por ano", ULT, PRI, anos=[2026]) == (dt.date(2026, 1, 1), ULT)  # não passa do último dia
    assert nc.intervalo_do_periodo("Personalizado", ULT, PRI, personalizado=(dt.date(2026, 1, 1), dt.date(2026, 1, 31))) \
        == (dt.date(2026, 1, 1), dt.date(2026, 1, 31))
    # seleção incompleta (só a data inicial) vai até o último dia
    assert nc.intervalo_do_periodo("Personalizado", ULT, PRI, personalizado=(dt.date(2026, 5, 1),)) == (dt.date(2026, 5, 1), ULT)


def test_periodos_de_comparacao():
    f = nc.Filtros(inicio=dt.date(2026, 10, 29), fim=ULT)
    assert f.dias == 30
    assert f.anterior() == (dt.date(2026, 9, 29), dt.date(2026, 10, 28))
    assert f.ano_anterior() == (dt.date(2025, 10, 29), dt.date(2025, 11, 27))


def test_where_parametrizado_sem_concatenar_valores():
    f = nc.Filtros(inicio=dt.date(2026, 1, 1), fim=ULT, ufs=["MA", "RR"], sexos=["feminino"], racas=["Parda"])
    sql, params = f.where()
    assert sql.startswith("WHERE ")
    assert "MA" not in sql and "feminino" not in sql            # valores só como parâmetros
    assert sql.count("?") == len(params)
    assert params == [dt.date(2026, 1, 1), ULT, "MA", "RR", "feminino", "Parda"]


def test_where_variantes():
    f = nc.Filtros(inicio=dt.date(2026, 1, 1), fim=ULT, anos=[2026], cursos=["c1"])
    sem_periodo, p0 = f.where(periodo=False)
    assert "dia_matricula" not in sem_periodo and p0 == ["c1"]
    outra, p1 = f.where(periodo=(dt.date(2025, 1, 1), dt.date(2025, 1, 31)))
    assert "ano IN" not in outra and p1[:2] == [dt.date(2025, 1, 1), dt.date(2025, 1, 31)]
    ign, p2 = f.where(ignorar=("cursos",), extra="cod_curso = ?")
    assert ign.count("cod_curso") == 1 and "c1" not in p2
    assert nc.Filtros(inicio=ULT, fim=ULT).where(periodo=False) == ("", [])


def test_descricao_e_recorte():
    f = nc.Filtros(inicio=dt.date(2026, 1, 1), fim=ULT, regioes=["Norte"], eixos=["Inovação"], rotulo_periodo="Ano atual")
    assert f.tem_recorte()
    assert f.descricao() == "Ano atual · eixo: Inovação · região: Norte"
    assert not nc.Filtros(inicio=ULT, fim=ULT).tem_recorte()
    muitos = nc.Filtros(inicio=ULT, fim=ULT, ufs=["A", "B", "C", "D"])
    assert "UF: 4 selecionados" in muitos.descricao()


def test_filtros_contam_igual_ao_pandas(base, verdade):
    """O SQL gerado pelos filtros tem que bater com uma contagem independente feita em pandas."""
    df = pd.DataFrame(verdade["registros"])
    df["dia"] = pd.to_datetime(df.dt_matricula).dt.date
    f = nc.Filtros(inicio=dt.date(2025, 6, 1), fim=dt.date(2026, 5, 31), ufs=["MA", "RR"], sexos=["feminino"])
    w, p = f.where()
    obtido = nc.q(f"SELECT count(*) AS n FROM matriculas {w}", p).n.iloc[0]
    esperado = ((df.dia >= f.inicio) & (df.dia <= f.fim) & df.uf_pessoa.isin(["MA", "RR"]) & (df.sexo == "feminino")).sum()
    assert obtido == esperado > 0


def test_filtro_por_eixo_tematico(base):
    f = nc.Filtros(inicio=dt.date(2024, 1, 1), fim=ULT, eixos=["Diversidade, Inclusão e Equidade"])
    w, p = f.where()
    cursos = set(nc.q(f"SELECT DISTINCT nome_curso FROM matriculas {w}", p).nome_curso)
    assert cursos == {"Introdução à Libras"}      # único curso desse eixo no catálogo sintético
