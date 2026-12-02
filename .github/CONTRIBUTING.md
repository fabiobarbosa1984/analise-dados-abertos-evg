# Como contribuir

Obrigado pelo interesse! Este projeto é um BI local sobre dados abertos da Escola Virtual.Gov e do IBGE.
Contribuições de código, documentação, metodologia e relatos de problemas são bem-vindas.

## Ambiente de desenvolvimento

```bash
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements-dev.txt
python -m pytest                                         # não precisa da base real nem de internet
```

Os testes geram dados sintéticos (`tests/sintetico.py`) e rodam o pipeline e o painel de verdade sobre eles.
Para desenvolver o painel com dados reais, rode `python bi/atualizar.py` uma vez (~15–25 min).

## Fluxo

1. Abra uma *issue* descrevendo o problema ou a proposta (use os modelos).
2. Crie um *branch* a partir de `main`, faça commits pequenos e descritivos.
3. Garanta `python -m pytest` verde, `python -m ruff check bi tests scripts` sem erros e nenhum alerta novo
   em `python -m bandit -c pyproject.toml -r bi scripts` (ver a triagem em `docs/SEGURANCA.md`). Se mexer em
   dependências, regere `docker/requirements.lock` e rode `python -m pip_audit -r docker/requirements.lock`.
4. Abra o *pull request* explicando o quê e o porquê; inclua capturas de tela quando mudar o painel.

## Convenções

- **Idioma:** código, comentários, documentação e interface em **português do Brasil**.
- **Documentação:** todo módulo, página e função pública tem docstring. Explique o *porquê*, não o óbvio.
- **SQL:** valores vindos do usuário entram sempre como parâmetros `?` (veja `nucleo.Filtros`). Nomes de
  coluna ou tabela variáveis só de listas fixas. Conexões ao banco no painel só por `nc.q`/`nc.q1` ou
  `seguranca.conectar_leitura` (nunca `duckdb.connect` direto).
- **Segurança da saída:** CSV para download só por `nc.csv_download`; texto vindo de dados ou do usuário dentro de
  `st.markdown`/`caption` passa por `nc.md`; campos de texto com `max_chars`.
- **Rede:** downloads só por `bi/rede.py` (HTTPS, `.gov.br`, teto de tamanho). Arquivo com dados pessoais é
  agregado e apagado na mesma execução.
- **Gráficos:** use `nc.grafico(..., key="...")` e cadastre o texto do botão *Como ler* em
  `bi/explicacoes.py` com a mesma chave (o teste `test_todo_grafico_tem_explicacao` cobra isso).
  Siga o padrão: o que mostra, como é calculado, como interpretar (e cuidados).
- **Widgets:** dê `key` única a todo widget (evita `StreamlitDuplicateElementId`).
- **Cores:** use as constantes de `nucleo.py` e a paleta do tema; ela foi validada para daltonismo.
- **Páginas novas:** crie o arquivo em `bi/app_pages/` e registre-o no `st.navigation` de `bi/app.py`; os
  testes descobrem as páginas sozinhos e falham se alguma não estiver no menu ou tiver gráfico sem "Como ler".
  Não introduza novas cores sem validar contraste e separação.
- **Números:** formate com `nc.n`, `nc.pct`, `nc.pp`, `nc.compacto` (padrão brasileiro).
- **Metodologia:** mudanças em definições de indicadores devem atualizar `docs/METODOLOGIA.md` e os textos
  explicativos correspondentes, e vir acompanhadas de teste.

## Testes: o que cobrir

- Lógica pura (formatação, filtros, campanha, geometria): testes unitários com casos de borda.
- Pipeline: compare o resultado com a "verdade" do gerador sintético; se a base real revelar um caso novo
  (ex.: outra grafia de município), acrescente-o ao `tests/sintetico.py`.
- Painel: toda página nova entra em `PAGINAS` de `tests/test_paginas.py`.

## Dados e privacidade

- Nunca versione a pasta `data/` nem a pasta `config/` (campanhas e senhas; já estão no `.gitignore`).
- Os dados de matrícula são anonimizados na origem; não tente reidentificar pessoas nem publique recortes
  tão pequenos que permitam isso.

## Conduta

Seja respeitoso e construtivo. Críticas a ideias e código são bem-vindas; ataques pessoais não.
