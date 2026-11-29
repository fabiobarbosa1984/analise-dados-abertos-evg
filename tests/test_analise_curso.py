"""
Análise de curso e gráfico dos 10 maiores (Tendências): funções puras de :mod:`analise_curso` com casos
construídos à mão, e interação das páginas na base sintética.
"""
import datetime as dt

import pandas as pd
import pytest

import analise_curso as ac


def _mensal(inicio: str, valores: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"m": pd.date_range(inicio, periods=len(valores), freq="MS"), "n": valores})


# ----------------------------------------------------------------------------------------- meses completos
def test_meses_completos_descarta_lancamento_e_mes_corrente():
    d = ac.meses_completos(_mensal("2024-01-01", [5, 10, 0, 20, 7]), dt.date(2024, 5, 15))
    # jan (lançamento) e mai (incompleto) saem; mar sem matrícula fica, com zero
    assert d.m.dt.month.tolist() == [2, 3, 4] and d.n.tolist() == [10, 0, 20]


def test_meses_completos_mantem_mes_que_acabou():
    d = ac.meses_completos(_mensal("2024-01-01", [5, 10, 7]), dt.date(2024, 3, 31))
    assert d.m.dt.month.tolist() == [2, 3]


def test_meses_completos_preenche_meses_ausentes():
    df = pd.DataFrame({"m": pd.to_datetime(["2024-01-01", "2024-02-01", "2024-06-01"]), "n": [1, 4, 9]})
    d = ac.meses_completos(df, dt.date(2024, 7, 31))
    assert d.n.tolist() == [4, 0, 0, 0, 9, 0]


def test_meses_completos_vazio_e_curso_novo():
    assert ac.meses_completos(pd.DataFrame({"m": [], "n": []}), dt.date(2024, 1, 1)).empty
    assert ac.meses_completos(_mensal("2024-05-01", [3]), dt.date(2024, 5, 20)).empty


def test_extremos_mensais_empate_fica_com_o_mais_recente():
    d = ac.meses_completos(_mensal("2024-01-01", [1, 8, 3, 8, 3, 1]), dt.date(2024, 6, 30))
    maior, menor = ac.extremos_mensais(d)
    assert maior.m == pd.Timestamp("2024-04-01") and maior.n == 8
    assert menor.m == pd.Timestamp("2024-06-01") and menor.n == 1
    assert ac.extremos_mensais(d.iloc[0:0]) == (None, None)


# ----------------------------------------------------------------------------------------- sazonalidade
def test_sazonalidade_so_anos_completos():
    # lançamento em dez/2021 (descartado); 2022 e 2023 completos; 2024 até março (incompleto)
    valores = [50] + [100] * 11 + [200] + [100] * 11 + [300] + [10, 10, 10]
    d = ac.meses_completos(_mensal("2021-12-01", valores), dt.date(2024, 3, 31))
    s = ac.sazonalidade(d)
    assert s.anos.iloc[0] == 2 and len(s) == 12
    media_ano = (100 * 11 + 200) / 12
    esperado_dez = (200 / media_ano * 100 + 300 / ((100 * 11 + 300) / 12) * 100) / 2
    assert s.set_index("mes").indice[12] == pytest.approx(esperado_dez)
    assert s.set_index("mes").indice[1] < 100 and s.rotulo.tolist()[0] == "jan"


def test_sazonalidade_media_100():
    d = ac.meses_completos(_mensal("2021-12-01", [1] + list(range(1, 13)) + [5]), dt.date(2023, 1, 31))
    assert ac.sazonalidade(d).indice.mean() == pytest.approx(100)


def test_sazonalidade_sem_ano_completo():
    d = ac.meses_completos(_mensal("2024-03-01", [5] * 8), dt.date(2024, 10, 31))
    assert ac.sazonalidade(d).empty


# ----------------------------------------------------------------------------------------- picos
def _diario(valores: dict[str, int], inicio="2024-01-01", dias=60, base=2) -> pd.DataFrame:
    s = pd.Series(base, index=pd.date_range(inicio, periods=dias, freq="D"))
    for d, v in valores.items():
        s[pd.Timestamp(d)] = v
    return pd.DataFrame({"dia": s.index, "n": s.values})


def test_picos_ordem_e_vezes_o_normal():
    camp = pd.DataFrame({"nome": ["Lançamento"], "inicio": [pd.Timestamp("2024-02-10")],
                         "fim": [pd.Timestamp("2024-02-12")]})
    p = ac.picos(_diario({"2024-02-11": 40, "2024-01-05": 30}), k=3, campanhas=camp)
    assert p.n.tolist()[:2] == [40, 30]
    primeiro = p.iloc[0]
    assert primeiro.dia_semana == "domingo" and primeiro.campanha == "Lançamento"
    assert primeiro.vezes_normal == pytest.approx(40 / 2)
    # 05/01 não tem 28 dias de histórico antes: sem "vezes o normal"
    assert pd.isna(p.iloc[1].vezes_normal) and pd.isna(p.iloc[1].campanha)


def test_picos_conta_dias_sem_matricula_como_zero():
    df = pd.DataFrame({"dia": pd.to_datetime(["2024-01-01", "2024-01-29", "2024-02-01"]), "n": [28, 10, 50]})
    p = ac.picos(df, k=1)
    # 4 semanas antes de 01/02: 04/01 a 31/01 = só os 10 de 29/01 -> média 10/28
    assert p.iloc[0].vezes_normal == pytest.approx(50 / (10 / 28))


def test_picos_espacados_pula_dias_vizinhos():
    sd = pd.DataFrame({"dia": pd.date_range("2024-01-01", periods=10), "n": [1, 9, 8, 7, 0, 0, 0, 6, 0, 0]})
    top = ac.picos_espacados(sd, 3, 3)
    assert top.n.tolist() == [9, 6]          # 8 e 7 estão colados no 9; zeros nunca são picos
    assert ac.picos_espacados(sd, 2, 1).n.tolist() == [9, 8]


def test_maior_intervalo():
    dias = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-10", "2024-01-12"])
    assert ac.maior_intervalo(dias) == (7, pd.Timestamp("2024-01-03"), pd.Timestamp("2024-01-09"))
    # até a data de referência: 13/01 a 31/01 sem matrícula é a maior lacuna
    assert ac.maior_intervalo(dias, ate=dt.date(2024, 1, 31))[0] == 19
    assert ac.maior_intervalo(pd.to_datetime(["2024-01-01", "2024-01-02"])) == (0, None, None)
    assert ac.maior_intervalo([]) == (0, None, None)


# ----------------------------------------------------------------------------------------- perfil e séries
def test_perfil_comparado_omite_vazios():
    d = ac.perfil_comparado({"a": 0.6, "b": None, "c": 0.1}, {"a": 0.5, "b": 0.3, "c": float("nan")},
                            {"a": "A", "b": "B", "c": "C"})
    assert d.indicador.tolist() == ["A"] and d.dif.iloc[0] == pytest.approx(0.1)


def test_series_top_com_fundo():
    mensal = pd.DataFrame({"cod_curso": ["x", "x", "y"], "m": pd.to_datetime(["2024-01-01", "2024-03-01", "2024-02-01"]),
                           "n": [5, 7, 3]})
    d = ac.series_top(mensal, {"x": "Curso X", "y": "Curso Y"}, ["x", "y"])
    principal = d[d.tipo == "principal"]
    assert sorted(principal.painel.unique()) == ["1. Curso X", "2. Curso Y"]
    assert len(principal) == 6                                        # 2 cursos × 3 meses (buracos com zero)
    assert principal[principal.serie == "1. Curso X"].n.tolist() == [5, 0, 7]
    fundo = d[d.tipo == "fundo"]
    assert len(fundo) == 6 and (fundo.painel != fundo.serie).all()
    assert (ac.series_top(mensal, {}, ["x", "y"], fundo=False).tipo == "principal").all()
    assert ac.series_top(mensal.iloc[0:0], {}, []).empty


def test_participacao_top():
    top = pd.DataFrame({"m": ["2024-01-01", "2024-01-01"], "n": [2, 3]})
    tot = pd.DataFrame({"m": ["2024-01-01", "2024-02-01"], "n": [10, 0]})
    d = ac.participacao_top(top, tot)
    assert d.fatia.iloc[0] == pytest.approx(0.5) and pd.isna(d.fatia.iloc[1])


# ----------------------------------------------------------------------------------------- páginas
def _abrir(pagina, estado=None):
    from test_paginas import _abrir as abrir
    return abrir(pagina, estado)


def test_pagina_curso_interacoes(base):
    at = _abrir("curso", {"f_periodo": "Todo o histórico"})
    assert not at.exception, [e.value for e in at.exception]
    rotulos = [m.label for m in at.metric]
    for r in ("Lançamento", "Posição no ranking", "Mês de maior procura", "Começaram na Escola por este curso"):
        assert r in rotulos
    for grao in ("Trimestre", "Ano"):
        at.button_group(key="cu_grao").set_value(grao).run()
        assert not at.exception, (grao, [e.value for e in at.exception])
    opcoes = at.selectbox(key="cu_curso").options
    at.selectbox(key="cu_curso").select_index(len(opcoes) - 1).run()     # o curso com menos matrículas
    assert not at.exception, [e.value for e in at.exception]


def test_curso_respeita_filtro_de_conteudista(base):
    at = _abrir("curso", {"f_conteudistas": ["CGU"]})
    assert not at.exception, [e.value for e in at.exception]
    import nucleo as nc
    dc = nc.cursos(nc.versao_db())
    esperados = set(dc[dc.conteudista == "CGU"].nome_curso)
    assert {o.split(" · ")[0] for o in at.selectbox(key="cu_curso").options} <= esperados


def test_ranking_abre_analise_do_curso(base):
    at = _abrir("cursos")
    escolhido = at.selectbox(key="cr_detalhe").options[1]
    at.selectbox(key="cr_detalhe").select_index(1).run()
    at.button(key="cr_abrir").click().run()
    assert not at.exception, [e.value for e in at.exception]
    sb = at.selectbox(key="cu_curso")
    assert sb.options[sb.index].startswith(escolhido + " · ")


@pytest.mark.parametrize("horizonte", ["12 meses", "Toda a história"])
def test_tendencias_top10(base, horizonte):
    at = _abrir("destaques")
    for visao in ("Linhas", "Mapa de calor"):
        for escala in ("Comum", "Por curso"):
            at.button_group(key="dq_top_horizonte").set_value(horizonte)
            at.button_group(key="dq_top_visao").set_value(visao)
            at.button_group(key="dq_top_escala").set_value(escala).run()
            assert not at.exception, (visao, escala, [e.value for e in at.exception])
    at.button(key="dq_top_abrir").click().run()
    assert not at.exception and at.selectbox(key="cu_curso").value
