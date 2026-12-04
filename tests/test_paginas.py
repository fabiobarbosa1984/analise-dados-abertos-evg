"""
Painel (Streamlit) rodando sobre a base sintética, via ``streamlit.testing.v1.AppTest``.

- todas as páginas abrem sem exceção, com e sem filtros;
- os filtros mudam de fato os números;
- regressão do erro "StreamlitDuplicateElementId" ao escolher alvo "Curso" numa campanha nova;
- todo gráfico desenhado tem texto no botão "Como ler" (explicacoes.TEXTOS);
- (opcional, com vl-convert-python) cada gráfico é renderizado pelo Vega sem erro.
"""
from __future__ import annotations

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

import explicacoes
from conftest import RAIZ

APP = str(RAIZ / "bi" / "app.py")
#: Todas as páginas em bi/app_pages (descobertas automaticamente: página nova entra nos testes sem cadastro).
PAGINAS = sorted(p.stem for p in (RAIZ / "bi" / "app_pages").glob("*.py") if not p.stem.startswith("_"))
CENARIOS = {
    "padrão": {},
    "todo o histórico": {"f_periodo": "Todo o histórico"},
    "por ano": {"f_periodo": "Por ano", "f_anos": [2025]},
    "nordeste e mulheres": {"f_regioes": ["Nordeste"], "f_sexos": ["feminino"]},
    "eixo temático": {"f_periodo": "Todo o histórico", "f_eixos": ["Diversidade, Inclusão e Equidade"]},
    "30 dias + UF": {"f_periodo": "Últimos 30 dias", "f_ufs": ["DF"]},
    "7 dias": {"f_periodo": "Últimos 7 dias"},
    "conteudista": {"f_conteudistas": ["CGU"]},
}


def _abrir(pagina: str | None = None, estado: dict | None = None) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=180)
    at.run()
    if pagina:
        at.switch_page(f"app_pages/{pagina}.py").run()
    for chave, valor in (estado or {}).items():
        for tipo in ("selectbox", "multiselect", "button_group"):
            try:
                getattr(at, tipo)(key=chave).set_value(valor)
                break
            except Exception:  # noqa: BLE001 - o AppTest acusa erro quando o tipo não corresponde
                continue
        else:
            raise AssertionError(f"widget não encontrado: {chave}")
        at.run()
    return at


@pytest.mark.parametrize("cenario", list(CENARIOS))
@pytest.mark.parametrize("pagina", PAGINAS)
def test_pagina_abre_sem_erro(base, pagina, cenario):
    at = _abrir(pagina, CENARIOS[cenario])
    assert not at.exception, [e.value for e in at.exception]


def test_toda_pagina_esta_no_menu():
    app = (RAIZ / "bi" / "app.py").read_text(encoding="utf-8")
    assert len(PAGINAS) >= 10
    for pagina in PAGINAS:
        assert f'"app_pages/{pagina}.py"' in app, f"{pagina}.py não está registrada no st.navigation do app.py"


def test_conteudistas_e_comparacoes(base):
    at = _abrir("conteudistas", {"f_periodo": "Todo o histórico"})
    assert not at.exception, [e.value for e in at.exception]
    assert "Parceiros Conteudistas ativos" in [m.label for m in at.metric]
    for indicador in ["Pessoas", "Taxa de conclusão"]:
        at.button_group(key="ct_cmp_metrica").set_value(indicador).run()
        assert not at.exception, (indicador, [e.value for e in at.exception])
    at.button_group(key="ct_cmp_tipo").set_value("MoM").run()
    at.selectbox(key="ct_sel").set_value("CGU").run()
    assert not at.exception, [e.value for e in at.exception]


def test_pagina_inicial_e_o_sumario(base):
    at = _abrir()
    assert not at.exception
    rotulos = [m.label for m in at.metric]
    assert "Matrículas" in rotulos and "Pretos e pardos" in rotulos and "Alunos do interior" in rotulos


def test_filtros_mudam_os_numeros(base):
    todos = _abrir(None, {"f_periodo": "Todo o histórico"})
    filtrado = _abrir(None, {"f_periodo": "Todo o histórico", "f_ufs": ["RR"]})

    def matriculas(at):
        return next(m.value for m in at.metric if m.label == "Matrículas")
    assert matriculas(todos) != matriculas(filtrado)


def test_regressao_campanha_alvo_curso(base):
    """Antes da correção, escolher alvo 'Curso' numa campanha nova gerava StreamlitDuplicateElementId."""
    at = _abrir("campanhas", {"cp_origem": "Nova"})
    for alvo in ["curso", "tematica", "conteudista", "uf", "regiao"]:
        at.selectbox(key="cp_tipo").set_value(alvo).run()
        assert not at.exception, (alvo, [e.value for e in at.exception])
        assert at.multiselect(key=f"cp_valor_{alvo}").options


def _graficos_desenhados(monkeypatch) -> dict:
    capturados: dict[str, dict] = {}
    original = st.altair_chart

    def captura(chart, **kw):
        capturados[kw.get("key") or f"sem_key_{len(capturados)}"] = chart.to_dict()
        return original(chart, **kw)
    monkeypatch.setattr(st, "altair_chart", captura)
    for pagina in PAGINAS:
        at = _abrir(pagina, {"f_periodo": "Todo o histórico"})
        assert not at.exception, (pagina, [e.value for e in at.exception])
    return capturados


def test_todo_grafico_tem_explicacao(base, monkeypatch):
    graficos = _graficos_desenhados(monkeypatch)
    assert len(graficos) >= 25
    sem_chave = [k for k in graficos if k.startswith("sem_key_")]
    sem_texto = [k for k in graficos if k not in explicacoes.TEXTOS]
    assert not sem_chave, f"gráficos sem key: {sem_chave}"
    assert not sem_texto, f"gráficos sem texto explicativo em explicacoes.py: {sem_texto}"


def test_textos_explicativos_bem_formados():
    for chave, texto in explicacoes.TEXTOS.items():
        assert len(texto.strip()) >= 40, chave
        assert "**" in texto, f"{chave}: destaque ao menos o 'o que mostra'"


def test_graficos_renderizam_no_vega(base, monkeypatch):
    vlc = pytest.importorskip("vl_convert", reason="instale vl-convert-python para este teste")
    for chave, spec in _graficos_desenhados(monkeypatch).items():
        spec = dict(spec)
        if spec.get("width") in (None, "container"):
            spec["width"] = 600
        try:
            vlc.vegalite_to_svg(spec)
        except Exception as e:  # noqa: BLE001
            pytest.fail(f"gráfico {chave} não renderiza: {e}")
