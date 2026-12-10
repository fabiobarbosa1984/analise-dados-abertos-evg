"""
Relatório em PDF do conteudista (``bi/relatorio_conteudista.py``) e o botão "Exportar PDF" da página Conteudistas.
"""
from __future__ import annotations

import datetime as dt
import json
import re

import pandas as pd
import pytest
from streamlit.delta_generator import DeltaGenerator
from streamlit.testing.v1 import AppTest

import relatorio_conteudista as rc
from conftest import RAIZ


def _paginas(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


def _dados(**mudancas) -> dict:
    malha = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"codarea": "53"},
         "geometry": {"type": "Polygon", "coordinates": [[[-48.3, -15.5], [-47.3, -15.5], [-47.3, -16.1], [-48.3, -16.1],
                                                          [-48.3, -15.5]]]}},
        {"type": "Feature", "properties": {"codarea": "52"},
         "geometry": {"type": "MultiPolygon", "coordinates": [[[[-53, -13], [-46, -13], [-46, -19], [-53, -19], [-53, -13]]]]}},
    ]}
    d = {
        "nome": "Controladoria-Geral da União – CGU", "periodo_txt": "01/12/2025 a 30/11/2026",
        "filtros_txt": "01/12/2025 a 30/11/2026 · região: Norte", "gerado_em": dt.datetime(2026, 12, 1, 10, 5),
        "ultimo_dia": dt.date(2026, 11, 30), "mat": 123456, "share": 0.042, "pos": 3, "total_conteudistas": 120,
        "pessoas": 98765, "pct_novos": 0.18, "conclusoes": 45678, "tx_conc": 0.52, "tx_conc_plat": 0.47,
        "municipios": 3210, "cursos": 14, "yoy": 0.123,
        "mensal": pd.DataFrame({"m": pd.date_range("2024-12-01", periods=24, freq="MS"), "n": range(100, 2500, 100)}),
        "cursos_tab": pd.DataFrame({"curso": [f"Curso {i}" for i in range(12)], "mat": range(1200, 0, -100)}),
        "uf": pd.DataFrame({"cod_uf": [53, 52], "uf": ["DF", "GO"], "alcance": [300.0, 120.0]}), "malha": malha,
        "perfil": [("Mulheres", 0.62, 0.58), ("Pretos e pardos", None, 0.44)],
        "historico": {"estreia": dt.date(2019, 3, 4), "mat": 1_234_567, "pessoas": 876_543, "conclusoes": 456_789},
    }
    d.update(mudancas)
    return d


def test_formatacao_pt_br():
    assert rc.fmt_n(1234.5, 1) == "1.234,5"
    assert rc.fmt_pct(0.123, 1) == "12,3%"
    assert rc.fmt_pct(0.05, 1, sinal=True) == "+5,0%"
    assert rc.fmt_compacto(1_234_567) == "1,2 mi" and rc.fmt_compacto(45_678) == "46 mil"
    assert rc.fmt_n(None) == rc.fmt_pct(float("nan")) == "—"
    assert rc.rotulo_mes(dt.date(2026, 3, 1)) == "mar/26"


def test_texto_seguro_e_encurtar():
    assert rc.texto("Ação – “teste”") == "Ação – “teste”"      # cabe nas fontes padrão (WinAnsi)
    assert "?" in rc.texto("emoji 🚀")                          # fora do WinAnsi vira ?, sem quebrar o PDF
    curto = rc.encurtar("Um nome de curso muito longo " * 5, 100)
    assert curto.endswith("…") and len(curto) < 60


def test_passo_eixo_redondo():
    assert rc.passo_eixo(14_900) == 5000
    assert rc.passo_eixo(2_300) == 1000
    assert rc.passo_eixo(0) == 1


def test_nome_arquivo_sem_acentos():
    assert rc.nome_arquivo("Ministério da Previdência Social", dt.date(2026, 11, 30)) == \
        "EVG_parceiro_conteudista_Ministerio_da_Previdencia_Social_2026-11-30.pdf"


def test_frase_principal_posicao_e_crescimento():
    frase = rc.frase_principal(_dados())
    assert "123.456 matrículas" in frase and "3ª posição" in frase and "cresceu" in frase
    # posição só aparece entre os 10 primeiros; queda não vira frase de abertura
    frase = rc.frase_principal(_dados(pos=40, yoy=-0.2))
    assert "posição" not in frase and "cresceu" not in frase


def test_pdf_tem_uma_pagina():
    pdf = rc.pdf_conteudista(_dados())
    assert pdf.startswith(b"%PDF") and _paginas(pdf) == 1


def test_perfil_com_servidores_cabe_acima_do_rodape(monkeypatch):
    """Com os 7 indicadores (inclusive servidores públicos e Executivo Federal), a última linha fica acima do rodapé."""
    perfil = [("Mulheres", 0.6, 0.58), ("Pretos e pardos", 0.4, 0.44), ("Moram no interior", 0.5, 0.55),
              ("Norte e Nordeste", 0.3, 0.33), ("Menor PIB per capita", 0.1, 0.09),
              ("Servidores públicos", 0.7, 0.56), ("Executivo Federal", 0.2, 0.12)]
    posicoes = {}
    original = rc._Pagina.txt

    def txt(self, x, y, texto, *args, **kw):
        posicoes[texto] = y
        return original(self, x, y, texto, *args, **kw)

    monkeypatch.setattr(rc._Pagina, "txt", txt)
    assert _paginas(rc.pdf_conteudista(_dados(perfil=perfil))) == 1
    rodape = min(y for t, y in posicoes.items() if str(t).startswith("Gerado em"))
    assert posicoes["Servidores públicos"] < posicoes["Executivo Federal"] < rodape - 12


def _lista(n: int, nome_longo: bool = False) -> pd.DataFrame:
    nome = "Curso com um nome bem comprido para ocupar duas linhas na coluna da tabela de cursos {}" if nome_longo         else "Curso {}"
    return pd.DataFrame({
        "curso": [nome.format(i) for i in range(n)],
        "data": [dt.date(2024, 1, 1 + i % 28) for i in range(n)],
        "data_origem": ["lançamento" if i % 3 else "1ª matrícula" for i in range(n)],
        "concluintes": list(range(n * 10, 0, -10)),
        "posicao": pd.array([i + 1 if i < n - 1 else None for i in range(n)], dtype="Int64"),
        "nota": [4.5 if i % 2 else float("nan") for i in range(n)], "avaliacoes": [10] * n})


def test_tabela_de_cursos_em_paginas_extras(monkeypatch):
    """A tabela de cursos vai para as páginas seguintes, com o cabeçalho repetido e nada sobre o rodapé."""
    assert _paginas(rc.pdf_conteudista(_dados(cursos_lista=_lista(5), total_cursos_escola=1113))) == 2
    posicoes = []
    original = rc._Pagina.txt

    def txt(self, x, y, texto, *args, **kw):
        posicoes.append((texto, y))
        return original(self, x, y, texto, *args, **kw)

    monkeypatch.setattr(rc._Pagina, "txt", txt)
    pdf = rc.pdf_conteudista(_dados(cursos_lista=_lista(120, nome_longo=True), total_cursos_escola=1113,
                                    cursos_omitidos=7))
    assert _paginas(pdf) >= 4
    assert sum(1 for s, _ in posicoes if s == "CURSO") == _paginas(pdf) - 1      # cabeçalho em toda página da tabela
    rodape = min(y for s, y in posicoes if str(s).startswith("Gerado em"))
    assert all(y < rodape - 8 for s, y in posicoes if str(s).endswith("º"))      # posições acima do rodapé


def test_tabela_de_cursos_vazia_mantem_uma_pagina():
    vazia = pd.DataFrame(columns=["curso", "data", "data_origem", "concluintes", "posicao", "nota", "avaliacoes"])
    assert _paginas(rc.pdf_conteudista(_dados(cursos_lista=vazia, total_cursos_escola=0))) == 1


def test_pdf_com_dados_vazios_nao_quebra():
    pdf = rc.pdf_conteudista(_dados(mensal=pd.DataFrame(columns=["m", "n"]), cursos_tab=pd.DataFrame(columns=["curso", "mat"]),
                                    uf=pd.DataFrame(columns=["cod_uf", "uf", "alcance"]), yoy=float("nan"),
                                    tx_conc=None, pct_novos=None, historico={}, perfil=[],
                                    nome="Conteudista com um nome extraordinariamente comprido " * 3))
    assert _paginas(pdf) == 1


def test_botao_exportar_gera_pdf(base, monkeypatch):
    """Abre a página Conteudistas na base sintética e executa o botão como se fosse clicado."""
    gerados = {}
    original = DeltaGenerator.download_button

    def captura(self, label, data, *a, **kw):
        if kw.get("key") == "ct_pdf":
            gerados[kw["file_name"]] = data()
        return original(self, label, data, *a, **kw)
    monkeypatch.setattr(DeltaGenerator, "download_button", captura)
    at = AppTest.from_file(str(RAIZ / "bi" / "app.py"), default_timeout=180)
    at.run()
    at.switch_page("app_pages/conteudistas.py").run()
    assert not at.exception, [e.value for e in at.exception]
    (nome, pdf), = gerados.items()
    assert nome.startswith("EVG_parceiro_conteudista_") and nome.endswith(".pdf")
    assert pdf.startswith(b"%PDF") and _paginas(pdf) >= 2      # resumo + tabela de cursos do parceiro


@pytest.mark.parametrize("arquivo", ["malha_uf.json"])
def test_malha_real_se_existir(arquivo):
    """Com a malha do IBGE baixada (ambiente do usuário), o mapa desenha todas as UFs."""
    caminho = RAIZ / "data" / "ibge" / arquivo
    if not caminho.exists():
        pytest.skip("malha do IBGE não baixada")
    malha = json.loads(caminho.read_text(encoding="utf-8"))
    uf = pd.DataFrame({"cod_uf": [int(f["properties"]["codarea"]) for f in malha["features"]]})
    uf["uf"], uf["alcance"] = uf.cod_uf.astype(str), uf.cod_uf * 3.0
    assert _paginas(rc.pdf_conteudista(_dados(malha=malha, uf=uf))) == 1
