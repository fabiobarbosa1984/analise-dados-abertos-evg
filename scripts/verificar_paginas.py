"""
Abre as páginas do painel sobre a base configurada (por padrão, a REAL em data/) com o AppTest do Streamlit,
mede o tempo, lista exceções e, com --graficos, renderiza cada gráfico em PNG para inspeção visual.

Complementa os testes (que usam a base sintética): é aqui que aparecem nomes longos que se sobrepõem, escalas
estranhas e valores fora do esperado nos dados reais.

Uso (na raiz do projeto, com o ambiente ativado):
    python scripts/verificar_paginas.py                       # todas as páginas, filtros padrão
    python scripts/verificar_paginas.py esplanada curso       # só estas páginas (nome do arquivo sem .py)
    python scripts/verificar_paginas.py --graficos            # + PNG de cada gráfico em data/tmp/graficos/
    python scripts/verificar_paginas.py --filtro f_periodo="Todo o histórico" --filtro f_regioes=Norte

Saída: uma linha por página com tempo e erros; código de saída 1 se alguma página falhou.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BI = RAIZ / "bi"
sys.path.insert(0, str(BI))
os.chdir(BI)          # o app importa nucleo/explicacoes a partir de bi/

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(BI / "app.py")
PAGINAS = sorted(p.stem for p in (BI / "app_pages").glob("*.py") if not p.stem.startswith("_"))
LISTAS = {"f_regioes", "f_ufs", "f_sexos", "f_faixas", "f_racas", "f_vinculos", "f_esferas", "f_digitais",
          "f_tematicas", "f_conteudistas", "f_cursos", "f_eixos", "f_anos"}


def _capturar(destino: dict):
    original = st.altair_chart

    def captura(chart, **kw):
        destino[kw.get("key") or f"sem_key_{len(destino)}"] = chart.to_dict()
        return original(chart, **kw)
    st.altair_chart = captura


def abrir(pagina: str, filtros: dict) -> tuple[AppTest, float]:
    at = AppTest.from_file(APP, default_timeout=900)
    at.run()
    t0 = time.time()
    at.switch_page(f"app_pages/{pagina}.py").run()
    for chave, valor in filtros.items():
        tentativas = []
        for tipo in ("selectbox", "multiselect", "button_group"):
            try:
                getattr(at, tipo)(key=chave).set_value(valor)
                break
            except Exception as e:  # noqa: BLE001 - o AppTest acusa erro quando o tipo não corresponde
                tentativas.append(f"{tipo}: {type(e).__name__}")
        else:
            raise SystemExit(f"filtro não aplicado: {chave}={valor!r} (chave ou valor inexistente; "
                             f"{'; '.join(tentativas)})")
        at.run()
    return at, time.time() - t0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paginas", nargs="*", help=f"páginas a abrir (padrão: todas): {', '.join(PAGINAS)}")
    ap.add_argument("--graficos", action="store_true", help="renderiza os gráficos em PNG (exige vl-convert-python)")
    ap.add_argument("--filtro", action="append", default=[], metavar="CHAVE=VALOR",
                    help="widget da barra lateral (ex.: f_periodo=Últimos 90 dias; listas separadas por |)")
    args = ap.parse_args()

    filtros = {}
    for item in args.filtro:
        chave, _, valor = item.partition("=")
        filtros[chave] = valor.split("|") if chave in LISTAS else valor
    graficos: dict[str, dict] = {}
    if args.graficos:
        _capturar(graficos)

    falhas = 0
    for pagina in args.paginas or PAGINAS:
        if pagina not in PAGINAS:
            print(f"?? {pagina}: página inexistente")
            falhas += 1
            continue
        at, dt = abrir(pagina, filtros)
        erros = [e.value.splitlines()[0][:200] for e in at.exception]
        falhas += bool(erros)
        print(f"{'ERRO' if erros else 'ok  '} {pagina:<14} {dt:6.1f}s  {'; '.join(erros)}")

    if args.graficos and graficos:
        import vl_convert as vlc
        saida = RAIZ / "data" / "tmp" / "graficos"
        saida.mkdir(parents=True, exist_ok=True)
        for chave, spec in graficos.items():
            spec = dict(spec)
            if spec.get("width") in (None, "container") and "facet" not in spec:
                spec["width"] = 640
            try:
                (saida / f"{chave}.png").write_bytes(vlc.vegalite_to_png(spec, scale=1))
            except Exception as e:  # noqa: BLE001
                print(f"ERRO ao renderizar {chave}: {e}")
                falhas += 1
        print(f"{len(graficos)} gráficos em {saida}")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
