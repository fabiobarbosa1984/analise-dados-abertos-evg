"""
Método de análise de campanhas com séries sintéticas de resposta conhecida.

Série-base: ~1.000 inscrições por dia útil e ~500 nos fins de semana (Poisson), de 2024 a 2026.
"""
import numpy as np
import pandas as pd
import pytest

import campanha as cmp

IDX = pd.date_range("2024-01-01", "2026-11-28")


@pytest.fixture()
def serie():
    rnd = np.random.default_rng(1)
    return pd.Series(rnd.poisson(1000 * np.where(IDX.day_of_week >= 5, 0.5, 1.0)), index=IDX).astype(float)


def test_sem_efeito_nao_e_detectado(serie):
    r = cmp.analisar(serie, "2026-06-01", "2026-06-14")
    assert abs(r.lift) < 0.03
    assert r.p_placebo > 0.2
    assert "não dá para distinguir" in cmp.interpretar(r)


def test_efeito_de_30_por_cento_e_detectado(serie):
    s = serie.copy()
    s["2026-06-01":"2026-06-14"] *= 1.3
    r = cmp.analisar(s, "2026-06-01", "2026-06-14")
    assert r.lift == pytest.approx(0.30, abs=0.03)
    assert r.p_placebo <= 0.05
    assert r.n_placebos >= 50
    assert "improvável" in cmp.interpretar(r)


def test_pos_campanha_respeita_dias_da_semana():
    """Regressão: o esperado do pós-campanha deve usar os dias da semana do PÓS, não os do início da campanha."""
    s = pd.Series(np.where(IDX.day_of_week >= 5, 0.0, 100.0), index=IDX)   # sem ruído: só dias úteis
    # campanha de segunda (01/06/2026) a quarta (03/06); pós de 4 dias começa na quinta: qui, sex, sáb, dom
    r = cmp.analisar(s, "2026-06-01", "2026-06-03", dias_pos=4)
    assert r.real_pos == 200          # quinta + sexta
    assert r.esperado_pos == pytest.approx(200)   # com o erro antigo dava 400 (seg-qui)


def test_dados_futuros_nao_entram(serie):
    """Campanha em curso: dias depois do último dia completo não entram como zero."""
    r = cmp.analisar(serie, "2026-11-20", "2026-12-05", ultimo_dia="2026-11-27")
    assert pd.Timestamp(r.serie.dia.max()) == pd.Timestamp("2026-11-27")
    assert r.real == serie["2026-11-20":"2026-11-27"].sum()
    assert len(r.serie.dropna(subset=["esperado"])) == 8


def test_participacao_no_total(serie):
    total = serie * 10
    alvo = serie.copy()
    alvo["2026-06-01":"2026-06-14"] *= 2
    r = cmp.analisar(alvo, "2026-06-01", "2026-06-14", total_plataforma=total)
    assert r.share_antes == pytest.approx(0.10, abs=0.005)
    assert r.share_durante == pytest.approx(0.20, abs=0.01)


def test_outras_campanhas_saem_das_janelas_comuns(serie):
    s = serie.copy()
    s["2026-03-02":"2026-03-15"] *= 2          # outra campanha forte no passado
    sem = cmp.analisar(s, "2026-06-01", "2026-06-14")
    com = cmp.analisar(s, "2026-06-01", "2026-06-14", datas_excluir_placebo=[("2026-03-02", "2026-03-15")])
    assert com.n_placebos < sem.n_placebos
    assert com.lifts_placebo.max() < sem.lifts_placebo.max()


@pytest.mark.parametrize("ini,fim,msg", [
    ("2026-06-14", "2026-06-01", "antes do início"),
    ("2024-01-10", "2024-01-20", "Histórico insuficiente"),
    ("2027-01-01", "2027-01-10", "depois do último dia"),
])
def test_erros_de_entrada(serie, ini, fim, msg):
    with pytest.raises(ValueError, match=msg):
        cmp.analisar(serie, ini, fim)
