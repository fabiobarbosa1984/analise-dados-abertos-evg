"""
Dados de referência do IBGE (cache local em data/ibge/, renovado a cada 90 dias).

- Municípios e regiões (API de Localidades)
- População residente estimada (SIDRA 6579, ano mais recente) e Censo 2022 (SIDRA 4714)
- PIB municipal a preços correntes (SIDRA 5938, ano mais recente)
- População por cor ou raça, Censo 2022, por UF (SIDRA 9605)
- Malhas geográficas (GeoJSON) de UFs e municípios

Uso:  python bi/ibge.py [--forcar]
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DIR_IBGE as DIR  # noqa: E402
from config import offline

VALIDADE_DIAS = 90
API = "https://servicodados.ibge.gov.br/api"


def _get(url: str, tentativas: int = 4) -> bytes:
    for t in range(1, tentativas + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bi-evg-local/1.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if t == tentativas:
                raise
            time.sleep(5 * t)
    raise RuntimeError("inalcançável")


def _json(url: str):
    return json.loads(_get(url))


def _ultimo_periodo(tabela: int) -> str:
    return _json(f"{API}/v3/agregados/{tabela}/periodos")[-1]["id"]


def _sidra_serie(tabela: int, periodo: str, variavel: int, localidades: str, classificacao: str = "") -> pd.DataFrame:
    url = f"{API}/v3/agregados/{tabela}/periodos/{periodo}/variaveis/{variavel}?localidades={localidades}"
    if classificacao:
        url += f"&classificacao={classificacao}"
    linhas = []
    for res in _json(url)[0]["resultados"]:
        cat = next(iter(res["classificacoes"][0]["categoria"].values())) if res["classificacoes"] else None
        for s in res["series"]:
            valor = s["serie"].get(periodo)
            linhas.append({"cod": int(s["localidade"]["id"]), "categoria": cat,
                           "valor": pd.to_numeric(valor, errors="coerce")})
    return pd.DataFrame(linhas)


def _velho(p: Path) -> bool:
    return not p.exists() or (time.time() - p.stat().st_mtime) > VALIDADE_DIAS * 86400


def atualizar(forcar: bool = False, log=print) -> None:
    """Baixa (ou renova, se tiver mais de VALIDADE_DIAS) os arquivos do IBGE em ``data/ibge``."""
    DIR.mkdir(parents=True, exist_ok=True)
    if offline():
        log("IBGE: modo offline, usando os arquivos locais.")
        return

    arq = DIR / "municipios.csv"
    if forcar or _velho(arq):
        log("IBGE: municípios...")
        m = pd.DataFrame(_json(f"{API}/v1/localidades/municipios?view=nivelado"))
        m = m.rename(columns={"municipio-id": "cod_ibge", "municipio-nome": "municipio", "UF-sigla": "uf",
                              "UF-nome": "uf_nome", "regiao-nome": "regiao", "regiao-sigla": "regiao_sigla",
                              "regiao-intermediaria-nome": "regiao_intermediaria",
                              "regiao-imediata-nome": "regiao_imediata"})
        m = m[["cod_ibge", "municipio", "uf", "uf_nome", "regiao", "regiao_sigla",
               "regiao_intermediaria", "regiao_imediata"]]

        per_pop = _ultimo_periodo(6579)
        log(f"IBGE: população estimada {per_pop}...")
        pop = _sidra_serie(6579, per_pop, 9324, "N6[all]").rename(columns={"cod": "cod_ibge", "valor": "populacao"})
        log("IBGE: população Censo 2022...")
        censo = _sidra_serie(4714, "2022", 93, "N6[all]").rename(columns={"cod": "cod_ibge", "valor": "populacao_censo2022"})
        per_pib = _ultimo_periodo(5938)
        log(f"IBGE: PIB municipal {per_pib}...")
        pib = _sidra_serie(5938, per_pib, 37, "N6[all]").rename(columns={"cod": "cod_ibge", "valor": "pib_mil_reais"})

        m = (m.merge(pop[["cod_ibge", "populacao"]], how="left")
              .merge(censo[["cod_ibge", "populacao_censo2022"]], how="left")
              .merge(pib[["cod_ibge", "pib_mil_reais"]], how="left"))
        # PIB per capita aproximado: PIB do último ano disponível / população do Censo 2022
        m["pib_per_capita"] = m["pib_mil_reais"] * 1000 / m["populacao_censo2022"]
        m["ano_populacao"], m["ano_pib"] = int(per_pop), int(per_pib)
        m.to_csv(arq, index=False, encoding="utf-8")

    arq = DIR / "raca_uf_censo2022.csv"
    if forcar or _velho(arq):
        log("IBGE: cor ou raça por UF (Censo 2022)...")
        r = _sidra_serie(9605, "2022", 93, "N3[all]", "86[all]")
        r = r.rename(columns={"cod": "cod_uf", "categoria": "raca", "valor": "populacao"})
        r.to_csv(arq, index=False, encoding="utf-8")

    for nome, nivel in (("malha_uf.json", "UF"), ("malha_municipios.json", "municipio")):
        arq = DIR / nome
        if forcar or _velho(arq):
            log(f"IBGE: malha {nivel}...")
            arq.write_bytes(_get(f"{API}/v3/malhas/paises/BR?intrarregiao={nivel}"
                                 "&formato=application/vnd.geo%2Bjson&qualidade=minima"))


if __name__ == "__main__":
    atualizar(forcar="--forcar" in sys.argv)
    for f in sorted(DIR.iterdir()):
        print(f"{f.name}: {f.stat().st_size/1e6:.1f} MB")
