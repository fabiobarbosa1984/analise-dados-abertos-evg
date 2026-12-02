"""
Controles de segurança do painel (funções puras, sem Streamlit; testadas em ``tests/test_seguranca.py``).

- **Conexões ao banco** sempre somente leitura e **sem acesso externo**: com ``enable_external_access = false``
  o DuckDB não lê nem grava arquivos fora da base, não usa a rede, não instala nem carrega extensões, e
  ``lock_configuration`` impede reverter isso por SQL.
- **Consulta SQL livre** (página Consulta SQL): além da conexão acima, aceita uma única instrução ``SELECT`` (ou
  ``EXPLAIN``), recusa funções que revelam a configuração do servidor, tem teto de tamanho do texto, de linhas
  devolvidas, de memória, de tempo (a consulta é interrompida) e de consultas simultâneas.
- **CSV exportado** sem "injeção de fórmula": célula de texto que começa com ``= + - @`` (ou tabulação/retorno)
  ganha um apóstrofo, e o Excel/LibreOffice a mostram como texto em vez de executar.
- **Textos digitados** (campanhas): sem caracteres de controle nem quebras de linha, com tamanho máximo.
- **Markdown**: textos que vêm de dados ou do usuário são escapados antes de ir para ``st.markdown``/``caption``,
  para não virarem links ou imagens externas.
"""
from __future__ import annotations

import os
import re
import threading
import unicodedata
from io import StringIO
from pathlib import Path

import duckdb
import pandas as pd

# ----------------------------------------------------------------------------- conexões
#: Configuração de TODA conexão do painel ao banco (somente leitura é passado à parte, em ``read_only``).
CONFIG_LEITURA = {
    "enable_external_access": False,        # sem arquivos fora da base, sem rede, sem extensões externas
    "autoinstall_known_extensions": False,
    "autoload_known_extensions": False,
    "lock_configuration": True,             # nenhum SET/PRAGMA pode desfazer o que está acima
}
if os.environ.get("BI_EVG_TEMP_DUCKDB"):   # contêiner com base somente leitura: transbordo de memória em /tmp
    CONFIG_LEITURA["temp_directory"] = os.environ["BI_EVG_TEMP_DUCKDB"]
#: Limites adicionais da Consulta SQL livre.
CONFIG_CONSULTA = {**CONFIG_LEITURA, "memory_limit": "2GB", "threads": 2}


def conectar_leitura(db: Path, config: dict | None = None) -> duckdb.DuckDBPyConnection:
    """Conexão somente leitura e sem acesso externo à base ``db``."""
    return duckdb.connect(str(db), read_only=True, config=dict(config or CONFIG_LEITURA))


# ----------------------------------------------------------------------------- consulta SQL livre
LIMITE_TEXTO_SQL = 20_000         # caracteres
LIMITE_LINHAS = 100_000           # linhas devolvidas (o resto é cortado, com aviso)
TEMPO_MAXIMO = 60                 # segundos; depois disso a consulta é interrompida
CONSULTAS_SIMULTANEAS = 2         # em todo o servidor
TIPOS_PERMITIDOS = {duckdb.StatementType.SELECT, duckdb.StatementType.EXPLAIN}
#: Funções/tabelas do sistema que expõem configuração, caminhos ou memória do servidor.
_FUNCOES_BLOQUEADAS = re.compile(
    r"duckdb_(settings|extensions|secrets|databases|temporary_files|memory|external_file_cache|log)"
    r"|current_setting|pragma_|which_secret|getenv", re.IGNORECASE)
_vagas = threading.BoundedSemaphore(CONSULTAS_SIMULTANEAS)


class ConsultaRecusada(ValueError):
    """A consulta não obedece às regras da página (mensagem pronta para o usuário)."""


def validar_consulta(sql: str) -> str:
    """Devolve o SQL (sem espaços/``;`` nas pontas) se for UMA instrução de leitura permitida."""
    sql = (sql or "").strip().rstrip(";").strip()
    if not sql:
        raise ConsultaRecusada("Escreva uma consulta.")
    if len(sql) > LIMITE_TEXTO_SQL:
        raise ConsultaRecusada(f"Consulta longa demais (máximo de {LIMITE_TEXTO_SQL:,} caracteres).".replace(",", "."))
    if _FUNCOES_BLOQUEADAS.search(sql):
        raise ConsultaRecusada("Funções de configuração do servidor não estão disponíveis nesta página.")
    try:
        with duckdb.connect(config=dict(CONFIG_LEITURA)) as con:      # só para analisar o texto
            instrucoes = con.extract_statements(sql)
    except duckdb.Error as e:
        raise ConsultaRecusada(f"Erro de sintaxe: {e}") from e
    if len(instrucoes) != 1:
        raise ConsultaRecusada("Envie uma instrução por vez.")
    if instrucoes[0].type not in TIPOS_PERMITIDOS:
        raise ConsultaRecusada("Só consultas de leitura (SELECT, WITH ... SELECT, DESCRIBE, EXPLAIN) são aceitas.")
    return sql


def executar_consulta(db: Path, sql: str, limite_linhas: int = LIMITE_LINHAS,
                      tempo_maximo: float = TEMPO_MAXIMO) -> tuple[pd.DataFrame, bool]:
    """
    Executa uma consulta livre com todos os controles. Devolve ``(resultado, cortado)``; ``cortado`` indica que
    havia mais de ``limite_linhas`` linhas. Erros de validação, tempo e ocupação viram :class:`ConsultaRecusada`.
    """
    sql = validar_consulta(sql)
    if not _vagas.acquire(timeout=5):
        raise ConsultaRecusada("O servidor já está executando outras consultas. Tente de novo em instantes.")
    try:
        with conectar_leitura(db, CONFIG_CONSULTA) as con:
            relogio = threading.Timer(tempo_maximo, con.interrupt)
            relogio.start()
            try:
                df = con.sql(sql).limit(limite_linhas + 1).df()
            except duckdb.InterruptException as e:
                raise ConsultaRecusada(f"A consulta passou de {tempo_maximo:.0f} segundos e foi interrompida.") from e
            finally:
                relogio.cancel()
    finally:
        _vagas.release()
    cortado = len(df) > limite_linhas
    return df.head(limite_linhas), cortado


# ----------------------------------------------------------------------------- CSV e textos
_INICIO_FORMULA = ("=", "+", "-", "@", "\t", "\r")
_NUMERO = re.compile(r"[+-]?\d+([.,]\d+)*([eE][+-]?\d+)?%?")


def celula_segura(valor):
    """Neutraliza fórmula de planilha numa célula de texto (``=SOMA(...)`` → ``'=SOMA(...)``); números ficam."""
    if isinstance(valor, str) and valor.startswith(_INICIO_FORMULA) and not _NUMERO.fullmatch(valor.strip()):
        return "'" + valor
    return valor


def csv_seguro(df: pd.DataFrame, decimal: str = ",") -> bytes:
    """CSV para o Excel brasileiro (``;``, vírgula decimal, UTF-8 com BOM) com as células de texto neutralizadas."""
    saida = df.copy()
    for col in saida.columns:
        if saida[col].dtype == object or pd.api.types.is_string_dtype(saida[col]):
            saida[col] = saida[col].map(celula_segura)
    buf = StringIO()
    saida.to_csv(buf, index=False, sep=";", decimal=decimal)
    return buf.getvalue().encode("utf-8-sig")


_CONTROLE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def texto_limpo(texto, maximo: int = 120) -> str:
    """Texto digitado pronto para guardar: NFC, sem controles/quebras/direção bidi, espaços simples, cortado."""
    s = unicodedata.normalize("NFC", str(texto or ""))
    s = _CONTROLE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:maximo].strip()


def para_arquivo(texto: str) -> str:
    """Valor gravado no CSV de campanhas: fórmula neutralizada (o arquivo pode ser aberto no Excel)."""
    return celula_segura(texto)


def do_arquivo(texto: str) -> str:
    """Inverso de :func:`para_arquivo` (o apóstrofo de proteção não aparece no painel)."""
    if isinstance(texto, str) and texto.startswith("'") and texto[1:].startswith(_INICIO_FORMULA):
        return texto[1:]
    return texto


_MARKDOWN = re.compile(r"([\\`*_{}\[\]()<>#+\-.!|~$:])")


def escapar_markdown(texto) -> str:
    """Escapa caracteres de markdown (links, imagens, ênfase, HTML) de um texto vindo de dados ou do usuário."""
    return _MARKDOWN.sub(r"\\\1", str(texto))
