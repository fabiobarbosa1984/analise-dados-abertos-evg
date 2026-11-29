"""
Catálogo público de cursos da Escola Virtual.Gov (API EVG/Enap).

Fonte: https://api-evg.enap.gov.br/v1/cursos/exportar/csv  (CSV com separador "|", ~1 mil cursos)
Traz eixos temáticos, competências, certificador, carga horária, disponibilidade, tipo de oferta,
público-alvo, conteúdo programático e data de lançamento.

A base de matrículas usa códigos de curso anonimizados, por isso a ligação é feita pelo NOME do curso
(normalizado, sem acentos/pontuação). Cursos de matrícula que não aparecem no catálogo são programas
exclusivos ou cursos retirados do catálogo público.

Uso:  python bi/catalogo.py
"""
from __future__ import annotations

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import DIR_CATALOGO as DIR  # noqa: E402
from config import offline

ARQ = DIR / "catalogo_cursos.csv"
URL = "https://api-evg.enap.gov.br/v1/cursos/exportar/csv"
CABECALHO = ("ID do Curso|Nome do Curso|Eixos Temáticos|Competências|Certificador|Conteudista|Carga Horária (h)|"
             "Disponibilidade (Dias)|Tipo de Oferta|Apresentação|Público-Alvo|Conteúdo Programático|Data de Lançamento")


def atualizar(log=print) -> bool:
    """Baixa o catálogo. Devolve True se o conteúdo mudou. Mantém a cópia anterior se o download falhar."""
    DIR.mkdir(parents=True, exist_ok=True)
    if offline():
        log("Catálogo: modo offline, usando a cópia local.")
        return False
    dados = None
    for tentativa in range(1, 4):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "bi-evg-local/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                dados = r.read()
            break
        except Exception as e:  # noqa: BLE001
            if tentativa == 3:
                if ARQ.exists():
                    log(f"Catálogo: falha no download ({e}); usando a cópia local.")
                    return False
                raise
            time.sleep(5 * tentativa)
    texto = dados.decode("utf-8-sig")
    primeira = texto.split("\n", 1)[0].strip()
    if primeira != CABECALHO:
        msg = f"Catálogo: cabeçalho inesperado ({primeira[:120]!r})"
        if ARQ.exists():
            log(msg + "; mantendo a cópia local.")
            return False
        raise RuntimeError(msg)
    novo = hashlib.sha256(dados).hexdigest()
    antigo = hashlib.sha256(ARQ.read_bytes()).hexdigest() if ARQ.exists() else None
    if novo == antigo:
        log("Catálogo de cursos sem alterações.")
        return False
    # grava os bytes exatamente como vieram: write_text no Windows trocaria \n por \r\n e o hash
    # do arquivo salvo nunca bateria com o do próximo download (o catálogo pareceria sempre "alterado")
    tmp = ARQ.with_suffix(".tmp")
    tmp.write_bytes(dados)
    tmp.replace(ARQ)
    log(f"Catálogo de cursos atualizado ({texto.count(chr(10))} linhas).")
    return True


ARQ_API = DIR / "catalogo_api.csv"
URL_API = "https://api-evg.enap.gov.br/v1/cursos?limit=100&page={pagina}"   # a API aceita no máximo 100 por página


def atualizar_api(log=print) -> None:
    """Complementa o catálogo com slug (link da página), avaliação dos alunos e idioma (API pública paginada)."""
    import csv
    import json
    if offline():
        return
    registros, pagina = [], 1
    try:
        while True:
            req = urllib.request.Request(URL_API.format(pagina=pagina), headers={"User-Agent": "bi-evg-local/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read())
            registros += d["data"]
            if pagina >= d["meta"]["last_page"] or pagina > 50:
                break
            pagina += 1
            time.sleep(0.5)   # gentileza com a API
    except Exception as e:  # noqa: BLE001
        log(f"Catálogo (API): falha ({e}); " + ("usando a cópia local." if ARQ_API.exists() else "seguindo sem avaliações."))
        return
    campos = ["id_curso", "tx_slug", "media_avaliacao", "total_avaliacoes", "tx_idioma", "tx_nome_curso"]
    tmp = ARQ_API.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter="|", extrasaction="ignore")
        w.writeheader()
        for r in registros:
            w.writerow({k: r.get(k) for k in campos})
    tmp.replace(ARQ_API)
    log(f"Catálogo (API): {len(registros)} cursos com avaliação e link.")


if __name__ == "__main__":
    atualizar()
    atualizar_api()
    print(ARQ, f"{ARQ.stat().st_size / 1e6:.1f} MB")
    sys.exit(0)
