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
