"""Coleta dos dados de referência (IBGE e catálogo) com a rede simulada, e indicadores do sumário."""
import datetime as dt
import io
import json

import pandas as pd
import pytest

import catalogo
import ibge
import nucleo as nc


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


# ----------------------------------------------------------------------------------------- IBGE
def test_sidra_serie_interpreta_resposta(monkeypatch):
    resposta = [{"resultados": [
        {"classificacoes": [{"categoria": {"2776": "Branca"}}],
         "series": [{"localidade": {"id": "53"}, "serie": {"2022": "1126334"}}]},
        {"classificacoes": [{"categoria": {"2777": "Preta"}}],
         "series": [{"localidade": {"id": "53"}, "serie": {"2022": "-"}}]},   # valor ausente no SIDRA
    ]}]
    monkeypatch.setattr(ibge, "_json", lambda url: resposta)
    df = ibge._sidra_serie(9605, "2022", 93, "N3[53]", "86[all]")
    assert df.cod.tolist() == [53, 53]
    assert df.categoria.tolist() == ["Branca", "Preta"]
    assert df.valor.iloc[0] == 1126334 and pd.isna(df.valor.iloc[1])


def test_ibge_offline_nao_acessa_rede(monkeypatch):
    monkeypatch.setattr(ibge, "_get", lambda *a, **k: pytest.fail("não deveria acessar a rede"))
    ibge.atualizar(forcar=True, log=lambda *a: None)


# ------------------------------------------------------------------------------------- catálogo
def test_catalogo_rejeita_cabecalho_inesperado(monkeypatch, tmp_path):
    monkeypatch.setattr(catalogo, "offline", lambda: False)
    monkeypatch.setattr(catalogo, "DIR", tmp_path)
    monkeypatch.setattr(catalogo, "ARQ", tmp_path / "catalogo_cursos.csv")
    catalogo.ARQ.write_text(catalogo.CABECALHO + "\n1|Curso antigo\n", encoding="utf-8")
    monkeypatch.setattr(catalogo.urllib.request, "urlopen", lambda *a, **k: _Resp(b"<html>erro</html>"))
    assert catalogo.atualizar(log=lambda *a: None) is False
    assert "Curso antigo" in catalogo.ARQ.read_text(encoding="utf-8")      # cópia local preservada


def test_catalogo_detecta_mudanca(monkeypatch, tmp_path):
    monkeypatch.setattr(catalogo, "offline", lambda: False)
    monkeypatch.setattr(catalogo, "DIR", tmp_path)
    monkeypatch.setattr(catalogo, "ARQ", tmp_path / "catalogo_cursos.csv")
    novo = (catalogo.CABECALHO + "\n1|Curso novo\n").encode()
    monkeypatch.setattr(catalogo.urllib.request, "urlopen", lambda *a, **k: _Resp(novo))
    assert catalogo.atualizar(log=lambda *a: None) is True
    assert catalogo.atualizar(log=lambda *a: None) is False                # mesmo conteúdo


def test_catalogo_api_pagina_ate_o_fim(monkeypatch, tmp_path):
    monkeypatch.setattr(catalogo, "offline", lambda: False)
    monkeypatch.setattr(catalogo, "ARQ_API", tmp_path / "api.csv")
    monkeypatch.setattr(catalogo.time, "sleep", lambda s: None)
    paginas = []

    def falso(req, timeout=60):
        pagina = int(req.full_url.split("page=")[1])
        paginas.append(pagina)
        dados = [{"id_curso": pagina * 10 + i, "tx_slug": f"curso-{pagina}-{i}", "media_avaliacao": 4.5,
                  "total_avaliacoes": 3, "tx_idioma": "Português", "tx_nome_curso": f"C{pagina}{i}"} for i in range(2)]
        return _Resp(json.dumps({"data": dados, "meta": {"last_page": 3}}).encode())
    monkeypatch.setattr(catalogo.urllib.request, "urlopen", falso)
    catalogo.atualizar_api(log=lambda *a: None)
    assert paginas == [1, 2, 3]
    df = pd.read_csv(catalogo.ARQ_API, sep="|")
    assert len(df) == 6 and set(df.columns) >= {"id_curso", "tx_slug", "media_avaliacao"}


# ---------------------------------------------------------------------- indicadores do sumário
def test_indicadores_batem_com_pandas(base, verdade):
    df = pd.DataFrame(verdade["registros"])
    df["dia"] = pd.to_datetime(df.dt_matricula).dt.date
    ini, fim = dt.date(2025, 1, 1), dt.date(2025, 12, 31)
    f = nc.Filtros(inicio=ini, fim=fim)
    k = nc.indicadores(f, ini, fim)
    j = df[(df.dia >= ini) & (df.dia <= fim)]
    assert k.matriculas == len(j)
    assert k.pessoas == j.codigo_pessoa.nunique()
    assert k.mulheres == j[j.sexo == "feminino"].codigo_pessoa.nunique()
    assert k.negros == j[j.raca.isin(["Preta", "Parda"])].codigo_pessoa.nunique()
    assert k.concluidas == (j.sit_matricula == "Concluida").sum()
    assert k.encerradas == (j.sit_matricula != "Não Concluído").sum()


def test_referencia_populacional(base):
    ref = nc.referencia_populacional(nc.Filtros(inicio=dt.date(2025, 1, 1), fim=dt.date(2025, 12, 31)))
    assert ref["municipios"] == 10
    assert ref["pct_negros_censo"] == pytest.approx(0.58, abs=0.001)          # 10% pretos + 48% pardos
    so_rr = nc.referencia_populacional(nc.Filtros(inicio=dt.date(2025, 1, 1), fim=dt.date(2025, 12, 31), ufs=["RR"]))
    assert so_rr["populacao"] == 448_000 and so_rr["municipios"] == 2
    assert so_rr["pct_pop_nne"] == pytest.approx(1.0)
