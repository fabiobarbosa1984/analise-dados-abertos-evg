"""Cálculos puros do detalhe do conteudista (eixos temáticos e avaliação média)."""
import math

import numpy as np
import pandas as pd
import pytest

import conteudista as ct

CAT = pd.DataFrame({
    "cod_curso": ["a", "b", "c", "d", "e", "f"],
    "eixos_lista": [np.array(["Gestão", "Inovação"]), ["Gestão"], None, np.array([], dtype=object), pd.NA,
                    np.nan],
})


def test_fatias_por_eixo_conta_curso_em_varios_eixos_e_ignora_fora_do_catalogo():
    mat = pd.DataFrame({"cod_curso": ["a", "b", "c", "d", "e", "f"], "mat": [60, 40, 100, 5, 1, 1]})
    x, no_cat, total = ct.fatias_por_eixo(mat, CAT)
    assert (no_cat, total) == (100, 207)
    assert x.eixo.tolist() == ["Gestão", "Inovação"]
    assert x.set_index("eixo").pct.to_dict() == pytest.approx({"Gestão": 1.0, "Inovação": 0.6})
    assert x.set_index("eixo").cursos.to_dict() == {"Gestão": 2, "Inovação": 1}


def test_fatias_por_eixo_sem_catalogo_devolve_vazio():
    x, no_cat, total = ct.fatias_por_eixo(pd.DataFrame({"cod_curso": ["c"], "mat": [10]}), CAT)
    assert x.empty and no_cat == 0 and total == 10
    x, _, total = ct.fatias_por_eixo(pd.DataFrame({"cod_curso": [], "mat": []}), CAT)
    assert x.empty and total == 0


def test_comparar_eixos_junta_referencia_e_limita():
    g = pd.DataFrame({"eixo": ["A", "B", "C"], "n": [9, 5, 1], "cursos": [3, 2, 1], "pct": [0.9, 0.5, 0.1]})
    r = pd.DataFrame({"eixo": ["A", "C"], "n": [1, 1], "cursos": [1, 1], "pct": [0.3, 0.2]})
    d = ct.comparar_eixos(g, r, top=2)
    assert d.cat.tolist() == ["A", "B"]
    assert d.pct_p.tolist() == pytest.approx([0.3, 0.0])
    assert {"cat", "pct_c", "pct_p", "n_c", "cursos"} <= set(d.columns)


def test_avaliacao_media_pondera_por_avaliacoes_e_conta_curso_uma_vez():
    c = pd.DataFrame({"id_catalogo": [1, 1, 2, 3, None],
                      "avaliacao_media": [5.0, 5.0, 4.0, 3.0, 1.0],
                      "avaliacoes": [30, 30, 10, 0, 100]})
    r = ct.avaliacao_media(c)
    assert r["media"] == pytest.approx((5 * 30 + 4 * 10) / 40)
    assert (r["avaliacoes"], r["cursos"]) == (40, 2)


def test_avaliacao_media_sem_notas_e_vazia():
    r = ct.avaliacao_media(pd.DataFrame({"id_catalogo": [1], "avaliacao_media": [np.nan], "avaliacoes": [0]}))
    assert math.isnan(r["media"]) and r["avaliacoes"] == 0 and r["cursos"] == 0


def test_lista_de_cursos_posicao_e_datas():
    escola = pd.DataFrame({"cod_curso": ["a", "b", "c", "d", "e"], "concluintes": [500, 300, 300, 10, 0]})
    cursos = pd.DataFrame({
        "cod_curso": ["b", "c", "e", "z"],
        "nome_curso": ["Curso B", "Curso C", "Curso E", "Curso Z"],
        "data_lancamento": [pd.Timestamp("2024-03-01"), None, None, None],
        "primeira_matricula": [pd.Timestamp("2024-03-05"), pd.Timestamp("2022-01-10"), pd.Timestamp("2026-11-01"), None],
        "avaliacao_media": [4.8, 0.0, np.nan, np.nan], "avaliacoes": [120, 0, 0, np.nan]})
    t, total, omitidos = ct.lista_de_cursos(cursos, escola)
    assert total == 5 and omitidos == 0
    assert t.curso.tolist() == ["Curso B", "Curso C", "Curso E", "Curso Z"]
    # empate em 300: os dois ficam em 2º; sem concluintes, sem posição
    assert t.posicao.iloc[0] == 2 and t.posicao.iloc[1] == 2 and pd.isna(t.posicao.iloc[2])
    assert t.concluintes.tolist() == [300, 300, 0, 0]
    assert t.data_origem.tolist()[:3] == ["lançamento", "1ª matrícula", "1ª matrícula"] and pd.isna(t.data_origem.iloc[3])
    assert str(t.data.iloc[0]) == "2024-03-01" and str(t.data.iloc[1]) == "2022-01-10"
    # nota 0 com 0 avaliações não é nota
    assert t.nota.iloc[0] == 4.8 and pd.isna(t.nota.iloc[1])


def test_lista_de_cursos_vazia():
    t, total, omitidos = ct.lista_de_cursos(pd.DataFrame(columns=["cod_curso", "nome_curso"]),
                                            pd.DataFrame({"cod_curso": ["a"], "concluintes": [3]}))
    assert t.empty and total == 1 and omitidos == 0


def test_lista_de_cursos_omite_antigos_fora_do_catalogo():
    """Curso fora do catálogo e sem matrícula no recorte sai; no catálogo ou com matrícula, fica."""
    escola = pd.DataFrame({"cod_curso": ["a", "b"], "concluintes": [5, 0]})
    cursos = pd.DataFrame({"cod_curso": ["a", "b", "c", "d"], "nome_curso": ["A", "B", "C", "D"],
                           "no_catalogo": [False, False, True, False],
                           "primeira_matricula": pd.to_datetime(["2020-01-01"] * 4)})
    t, _, omitidos = ct.lista_de_cursos(cursos, escola)
    assert sorted(t.curso) == ["A", "B", "C"] and omitidos == 1
