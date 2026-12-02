---
name: nova-pagina
description: Roteiro para criar uma página ou seção nova no BI EVG (Streamlit) seguindo as convenções do projeto - registro no menu, keys, filtros, YoY/MoM, textos "Como ler", testes e documentação. Use quando o usuário pedir uma página, painel, aba ou análise nova.
---

# Nova página no BI EVG

Antes de escrever: leia as skills **developing-with-streamlit** (docs da versão instalada) e **dataviz**, e veja uma
página parecida como modelo (`bi/app_pages/conteudistas.py`, `curso.py` ou `esplanada.py`).

## Estrutura

1. Arquivo `bi/app_pages/<nome>.py` com docstring (o que a página mostra e de onde vêm os números).
2. Registro em `bi/app.py` (`st.Page(..., title=..., icon=":material/...:", help=...)`), na posição lógica do menu.
3. Início padrão:
   ```python
   import nucleo as nc
   f = nc.filtros()
   nc.cabecalho_filtros(f)
   ```
4. Consultas com `nc.q(sql, params)` / `nc.q1(...)` e `f.where(periodo=..., extra="...", ignorar=(...))`;
   parâmetros de `extra` depois dos do `where`. Valores do usuário sempre como `?`.
5. Indicadores no topo com `st.grid(N)` de `st.metric(..., border=True, height="stretch", help=...)`; deltas
   relativos com `nc.pct(..., sinal=True)`, de taxas com `nc.pp(...)`.
6. Comparações: `nc.bloco_comparacoes(f, "<pfx>", extra=..., extra_params=[...])` e o prefixo no laço
   `for _p in (...)` de `bi/explicacoes.py`.
7. Cada gráfico: `nc.grafico(chart, "texto alternativo", altura=..., key="<pfx>_<nome>")`, com texto em
   `explicacoes.TEXTOS["<pfx>_<nome>"]`. Tabelas importantes: `nc.explicar("<key>")` logo abaixo.
8. Todo widget com `key="<pfx>_..."`; tabelas com `column_config` (formatos `localized`, `percent`) e botão de
   download CSV (`sep=";"`, `decimal=","`, `utf-8-sig`).
9. Página com dado opcional (referência externa ausente): `st.info` explicando e `st.stop()`, sem exceção.

## Visual (o usuário recorta para e-mail)

Fundo branco, paleta do tema/constantes de `nucleo`, rótulos diretos com parcimônia, sem eixo y duplo, nomes
encurtados e únicos, meses em barras com eixo ordinal, comparação grupo × referência com `nc.barras_comparadas`.

## Testes e documentação

- `tests/test_paginas.py` já abre a página em 7 cenários de filtro; acrescente um teste de interação no arquivo de
  teste da área (mudar seletores e checar `not at.exception` e rótulos de métricas).
- Lógica nova calculável sem Streamlit vai para um módulo puro em `bi/` com testes próprios.
- Se precisar de dados novos na base sintética, edite `tests/sintetico.py` sem consumir o gerador aleatório (use
  valores derivados de `seq`, como em `INSTITUICOES`), para não mudar os demais dados.
- Documente: linha na tabela de páginas do `README.md`, seção em `docs/METODOLOGIA.md`, `docs/CHANGELOG.md` (nova
  versão) e `version` do `pyproject.toml`; decisão relevante em `docs/DECISOES.md`.
- Feche com a skill **verificar-painel**.
