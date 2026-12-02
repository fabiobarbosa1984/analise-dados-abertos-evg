---
name: verificar-painel
description: Verifica o BI EVG de ponta a ponta antes de entregar uma mudança - lint, testes na base sintética, páginas abertas na base real com tempo e erros, e inspeção visual dos gráficos renderizados em PNG. Use depois de alterar páginas, gráficos, consultas ou o pipeline, ou quando o usuário pedir para conferir o painel.
---

# Verificar o painel

Rode na raiz do projeto (`c:/Projetos/BI.EVG`), nesta ordem, parando para corrigir o que falhar.

1. **Lint e segurança**
   `.venv/Scripts/python.exe -m ruff check bi tests scripts`
   `.venv/Scripts/python.exe -m bandit -q -c pyproject.toml -r bi scripts` (deve continuar com 0 alta e só os
   B608 de confiança baixa já triados em `docs/SEGURANCA.md` §7; alerta novo = corrigir ou justificar lá)

2. **Testes da área alterada** (rápido), depois a **suíte completa** (~3,5 min; pode ir em segundo plano):
   `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_<area>.py`
   `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider`
   O teste `test_todo_grafico_tem_explicacao` falha se algum gráfico novo não tiver texto em `bi/explicacoes.py`;
   `test_graficos_renderizam_no_vega` falha se o Vega-Lite não conseguir desenhar.

3. **Base real** (se a mudança afeta páginas). Páginas alteradas, com os gráficos em PNG:
   `.venv/Scripts/python.exe scripts/verificar_paginas.py <pagina> [<pagina> ...] --graficos`
   Para testar filtros: `--filtro f_periodo="Todo o histórico"`, `--filtro f_regioes=Norte`,
   `--filtro f_digitais="1. Muito baixo"` (listas separadas por `|`).
   Se mudou o pipeline: `docker compose exec bi-evg python bi/atualizar.py --reprocessar` (contêiner ligado; reconstrua a imagem antes)
   ou `scripts\windows\atualizar.bat --reprocessar` (sem contêiner); ~12 min, em segundo plano. `--referencias`
   leva ~1 min. Faça isso antes de abrir as páginas.

4. **Olhe os PNGs** dos gráficos novos ou alterados em `data/tmp/graficos/<key>.png` (ferramenta Read). Procure:
   rótulos sobrepostos; nomes longos truncados para o mesmo texto (barras empilhadas no mesmo lugar); eixos com
   escala estranha; valores absurdos (ex.: taxa > 100%); legenda cortada; cores fora da paleta.

5. **Números plausíveis**: compare um ou dois valores com uma consulta direta no DuckDB
   (`duckdb.connect("data/evg.duckdb", read_only=True)`).

No resumo ao usuário, diga o que foi verificado (testes, páginas na base real, tempo de abertura) e o que os dados
reais revelaram.
