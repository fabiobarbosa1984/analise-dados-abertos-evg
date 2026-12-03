"""
Configuração central de caminhos e modo de operação.

Todos os módulos leem os caminhos daqui, o que permite apontar o BI para outra pasta de dados
(por exemplo, uma base sintética nos testes automatizados) sem alterar código.

Variáveis de ambiente
---------------------
BI_EVG_DADOS      Pasta de dados (padrão: ``<raiz do projeto>/data``). Contém a base DuckDB, downloads,
                  cache do IBGE, catálogo de cursos e logs.
BI_EVG_CAMPANHAS  Arquivo de campanhas (padrão: ``<raiz do projeto>/config/campanhas.csv``, o mesmo do contêiner).
BI_EVG_OFFLINE    Se ``1``, nenhum dado de referência (IBGE, catálogo) é baixado: usa-se apenas o que já
                  está em disco. Usado nos testes e útil em máquinas sem internet.
"""
from __future__ import annotations

import os
from pathlib import Path

#: Raiz do repositório (pasta que contém ``bi/``).
RAIZ = Path(__file__).resolve().parent.parent

#: Pasta de dados (não versionada).
DADOS = Path(os.environ.get("BI_EVG_DADOS", RAIZ / "data")).resolve()

#: Base analítica DuckDB servida ao painel.
DB = DADOS / "evg.duckdb"

#: Base em construção durante a atualização (substitui ``DB`` só se tudo der certo).
DB_BUILD = DADOS / "evg_build.duckdb"

DIR_DOWNLOAD = DADOS / "download"
DIR_TMP = DADOS / "tmp"
DIR_LOG = DADOS / "logs"
DIR_IBGE = DADOS / "ibge"
DIR_CATALOGO = DADOS / "catalogo"
ESTADO = DADOS / "estado.json"
#: Trava da carga (uma por vez, qualquer origem); ver ``trava_carga.py``.
ARQ_TRAVA = DADOS / "carga.lock"

#: Campanhas cadastradas pelo usuário (texto, separador ``;``).
ARQ_CAMPANHAS = Path(os.environ.get("BI_EVG_CAMPANHAS", RAIZ / "config" / "campanhas.csv")).resolve()

#: Tabelas de apoio versionadas e editáveis pelo usuário (padronização de conteudistas, órgãos do SIAPE, modelo de
#: campanhas).
TABELAS = RAIZ / "tabelas"

#: Padronização de nomes de conteudista (separador ``;``, colunas ``de`` e ``para``).
ARQ_PADRONIZACAO = TABELAS / "conteudistas_padronizacao.csv"

#: Nome padrão da Enap. Em curso que tem a Enap e um parceiro como conteudistas, prevalece o parceiro.
CONTEUDISTA_ENAP = "Enap - Escola Nacional de Administração Pública"

#: Logos e outros arquivos estáticos do painel.
ASSETS = Path(__file__).resolve().parent / "assets"


def offline() -> bool:
    """``True`` quando downloads de dados de referência estão desligados (``BI_EVG_OFFLINE=1``)."""
    return os.environ.get("BI_EVG_OFFLINE", "").strip() in {"1", "true", "sim", "yes"}
