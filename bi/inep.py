"""
Acesso digital nos municípios, medido pelas escolas públicas (Microdados do Censo Escolar, INEP).

Proxy da infraestrutura digital local: entre as escolas **municipais e estaduais em funcionamento** de cada
município, a fração dos alunos (matrículas da educação básica) em escolas com:

- internet para uso dos alunos (``IN_INTERNET_ALUNOS``);
- banda larga (``IN_BANDA_LARGA``);
- computador, notebook ou tablet para os alunos (``QT_DESKTOP_ALUNO + QT_COMP_PORTATIL_ALUNO + QT_TABLET_ALUNO > 0``);
- laboratório de informática (``IN_LABORATORIO_INFORMATICA``).

**Índice de acesso digital** = média simples dos quatro percentuais × 100 (0 a 100). Os municípios são divididos
em cinco faixas (quintis) do índice, de "1. Muito baixo" a "5. Muito alto".

O microdado (~35 MB compactado) é baixado, agregado e apagado; fica só ``data/inep/acesso_digital_municipios.csv``,
renovado a cada 180 dias (o Censo Escolar é anual). Uso: ``python bi/inep.py [--forcar]``.
"""
from __future__ import annotations

import datetime as dt
import shutil
import sys
import time
import zipfile
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rede  # noqa: E402
from config import DADOS, offline  # noqa: E402

DIR = DADOS / "inep"
ARQ = DIR / "acesso_digital_municipios.csv"
URL = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_{ano}.zip"
VALIDADE_DIAS = 180
#: Tetos de tamanho (o ZIP real tem ~30 MB e o CSV de escolas ~200 MB).
LIMITE_ZIP, LIMITE_CSV = 2 * 1024**3, 4 * 1024**3
FAIXAS = ["1. Muito baixo", "2. Baixo", "3. Médio", "4. Alto", "5. Muito alto"]

SQL_AGREGAR = """
WITH e AS (
    SELECT TRY_CAST(CO_MUNICIPIO AS BIGINT) AS cod_ibge,
           greatest(coalesce(TRY_CAST(QT_MAT_BAS AS DOUBLE), 0), 1) AS peso,
           coalesce(TRY_CAST(IN_INTERNET_ALUNOS AS INT), 0) = 1 AS internet_alunos,
           coalesce(TRY_CAST(IN_BANDA_LARGA AS INT), 0) = 1 AS banda_larga,
           coalesce(TRY_CAST(QT_DESKTOP_ALUNO AS INT), 0) + coalesce(TRY_CAST(QT_COMP_PORTATIL_ALUNO AS INT), 0)
             + coalesce(TRY_CAST(QT_TABLET_ALUNO AS INT), 0) > 0 AS computador_alunos,
           coalesce(TRY_CAST(IN_LABORATORIO_INFORMATICA AS INT), 0) = 1 AS laboratorio
    FROM read_csv('{arq}', delim=';', header=true, encoding='latin-1', all_varchar=true, strict_mode=false)
    WHERE TP_DEPENDENCIA IN ('2', '3') AND TP_SITUACAO_FUNCIONAMENTO = '1')
SELECT cod_ibge, count(*) AS escolas, sum(peso)::BIGINT AS alunos,
       sum(peso * internet_alunos::INT) / sum(peso)   AS pct_internet_alunos,
       sum(peso * banda_larga::INT) / sum(peso)       AS pct_banda_larga,
       sum(peso * computador_alunos::INT) / sum(peso) AS pct_computador_alunos,
       sum(peso * laboratorio::INT) / sum(peso)       AS pct_laboratorio
FROM e WHERE cod_ibge IS NOT NULL GROUP BY 1
"""


def indice_e_faixas(df: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta ``indice_digital`` (0–100) e ``faixa_digital`` (quintis). Função pura, testada."""
    cols = ["pct_internet_alunos", "pct_banda_larga", "pct_computador_alunos", "pct_laboratorio"]
    out = df.copy()
    out["indice_digital"] = out[cols].mean(axis=1) * 100
    rank = out.indice_digital.rank(method="first")
    out["faixa_digital"] = pd.qcut(rank, 5, labels=FAIXAS).astype(str) if len(out) >= 5 else FAIXAS[2]
    return out


def agregar(arq_csv: Path, ano: int) -> pd.DataFrame:
    """Agrega o CSV de escolas do Censo Escolar por município (ver docstring do módulo)."""
    with duckdb.connect() as con:
        df = con.execute(SQL_AGREGAR.format(arq=arq_csv.as_posix().replace("'", "''"))).df()
    df = indice_e_faixas(df)
    df["ano_censo"] = ano
    return df


def _baixar(url: str, destino: Path) -> None:
    rede.baixar(url, destino, limite=LIMITE_ZIP, timeout=600)


def atualizar(forcar: bool = False, log=print) -> bool:
    """Baixa o Censo Escolar mais recente disponível e grava o agregado. Devolve ``True`` se atualizou."""
    DIR.mkdir(parents=True, exist_ok=True)
    if offline():
        return False
    if not forcar and ARQ.exists() and time.time() - ARQ.stat().st_mtime < VALIDADE_DIAS * 86400:
        return False
    tmp = DIR / "tmp"
    shutil.rmtree(tmp, ignore_errors=True)          # sobra de uma execução interrompida
    tmp.mkdir()
    try:
        for ano in range(dt.date.today().year - 1, dt.date.today().year - 4, -1):
            zip_ = tmp / f"censo_escolar_{ano}.zip"
            try:
                log(f"INEP: baixando Censo Escolar {ano}...")
                _baixar(URL.format(ano=ano), zip_)
            except Exception as e:  # noqa: BLE001
                log(f"INEP: {ano} indisponível ({e})")
                continue
            with zipfile.ZipFile(zip_) as z:
                nome = next((n for n in z.namelist()
                             if n.lower().endswith(f"microdados_ed_basica_{ano}.csv")), None)
                if nome is None:
                    raise RuntimeError(f"CSV de escolas não encontrado no Censo Escolar {ano}")
                csv = tmp / f"escolas_{ano}.csv"
            rede.extrair_membro(zip_, nome, csv, LIMITE_CSV)
            df = agregar(csv, ano)
            if len(df) < 5000:
                raise RuntimeError(f"Censo Escolar {ano}: só {len(df)} municípios agregados")
            df.to_csv(ARQ, index=False)
            log(f"INEP: acesso digital de {len(df)} municípios (Censo Escolar {ano}).")
            return True
        raise RuntimeError("nenhum Censo Escolar disponível nos últimos 3 anos")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    atualizar(forcar="--forcar" in sys.argv)
