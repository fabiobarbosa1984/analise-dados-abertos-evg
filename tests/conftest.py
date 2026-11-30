"""
Configuração dos testes.

Antes de importar qualquer módulo do BI, aponta ``BI_EVG_DADOS`` para uma pasta temporária e liga o modo
offline. Assim os testes nunca tocam na base real nem acessam a internet. Em seguida gera dados sintéticos
(:mod:`sintetico`) e roda o **pipeline real** de atualização uma única vez por sessão (fixture ``base``).
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
_TMP = Path(tempfile.mkdtemp(prefix="bi_evg_testes_"))

# --- precisa acontecer ANTES de importar bi/* (config.py lê as variáveis na importação) ---
os.environ["BI_EVG_DADOS"] = str(_TMP / "data")
os.environ["BI_EVG_CAMPANHAS"] = str(_TMP / "campanhas.csv")
os.environ["BI_EVG_OFFLINE"] = "1"
sys.path.insert(0, str(RAIZ / "bi"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import sintetico  # noqa: E402


@pytest.fixture(scope="session")
def verdade() -> dict:
    """Gera os dados sintéticos e devolve as contagens esperadas."""
    dados = Path(os.environ["BI_EVG_DADOS"])
    dados.mkdir(parents=True, exist_ok=True)
    origem = _TMP / "origem"
    v = sintetico.gerar(origem)
    shutil.copytree(origem / "ibge", dados / "ibge", dirs_exist_ok=True)
    shutil.copytree(origem / "catalogo", dados / "catalogo", dirs_exist_ok=True)
    shutil.copytree(origem / "inep", dados / "inep", dirs_exist_ok=True)
    shutil.copytree(origem / "siape", dados / "siape", dirs_exist_ok=True)
    (_TMP / "campanhas.csv").write_text(
        "nome;inicio;fim;tipo_filtro;valor_filtro;descricao\n"
        "Campanha de teste;2026-06-01;2026-06-14;todos;;criada pelos testes\n", encoding="utf-8")
    return v


@pytest.fixture(scope="session")
def base(verdade) -> Path:
    """Roda o pipeline completo (extração, carga, IBGE, catálogo) sobre o arquivo sintético."""
    import atualizar
    argv = sys.argv
    sys.argv = ["atualizar.py", "--arquivo", str(verdade["arquivo"])]
    try:
        assert atualizar.main() == 0, "pipeline de atualização falhou (veja data/logs no diretório temporário)"
    finally:
        sys.argv = argv
    return atualizar.DB


@pytest.fixture()
def con(base):
    """Conexão somente-leitura à base sintética."""
    import duckdb
    c = duckdb.connect(str(base), read_only=True)
    yield c
    c.close()


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP, ignore_errors=True)
