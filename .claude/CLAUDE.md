# BI local · Matrículas da Escola Virtual.Gov (EVG/Enap)

Painel Streamlit + DuckDB sobre os dados abertos diários de matrículas da EVG (~24 milhões de linhas), cruzados com
IBGE, catálogo de cursos, Censo Escolar/INEP (acesso digital) e SIAPE (servidores federais). Em uso, roda num
contêiner Docker (que faz a carga diária); o desenvolvimento é local, em Windows. Este arquivo é a orientação para sessões do Claude; o porquê das escolhas está em
[docs/DECISOES.md](../docs/DECISOES.md).

## Quem usa e como prefere trabalhar

- O usuário é **gestor da Escola Virtual.Gov (Enap)**. Escreva **em português do Brasil**, para gestor: direto,
  com números e o que fazer. Prioridades dele: penetração territorial (por população IBGE), gênero, raça/cor,
  **conteudistas** (parceiros), **YoY e MoM** em tudo, servidores do Executivo Federal (Esplanada), acesso digital.
- Gosta que eu **proponha análises** e tome decisões razoáveis sozinho, mas **dizendo no fim** o que decidi e como
  reverter (ex.: "estendi a regra a 27 cursos; se preferir, é uma linha").
- Os gráficos são **recortados para e-mail e apresentações**: tema claro fixo, fundo branco, nada de tema escuro.
- **Git:** não faço commit nem push sem pedido. O push costuma ser bloqueado aqui; no fim, deixo os comandos
  `git add -A` / `git commit -m "..."` / `git push` para ele rodar. Repositório:
  github.com/fabiobarbosa1984/analise-dados-abertos-evg.
- Ao terminar uma entrega: resumo curto em português com o que mudou, **achados nos dados reais**, verificações
  feitas (testes, páginas abertas na base real) e pendências.

## Comandos (Windows; Python em `.venv\Scripts\python.exe`)

| Tarefa | Comando |
|---|---|
| Abrir o painel local (se o contêiner estiver ligado, use `--server.port 8502`) | `scripts\windows\abrir_painel.bat` ou `.venv\Scripts\python.exe -m streamlit run bi/app.py` |
| Carga (baixa o arquivo e recarrega, ~15–25 min) | com o contêiner ligado: `docker compose exec bi-evg python bi/atualizar.py`; sem ele: `scripts\windows\atualizar.bat` |
| Refazer colunas/tratamentos sem baixar (~12 min) | o mesmo comando com `--reprocessar` |
| Só referências (IBGE, catálogo, INEP, SIAPE), sem recarregar matrículas (~1 min) | o mesmo comando com `--referencias` |
| Lint | `.venv/Scripts/python.exe -m ruff check bi tests scripts` |
| Testes (base sintética, ~3,5 min, ~300 testes) | `.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider` |
| Páginas na base **real** (erros, tempo, PNG dos gráficos) | `.venv/Scripts/python.exe scripts/verificar_paginas.py [pagina ...] [--graficos]` |
| Segurança (análise estática; 109 B608 de confiança baixa já triados) | `.venv/Scripts/python.exe -m bandit -q -c pyproject.toml -r bi scripts` |
| Vulnerabilidades nas dependências da imagem | `.venv/Scripts/python.exe -m pip_audit --strict --require-hashes -r docker/requirements.lock` |
| Contêiner único (http://127.0.0.1:8501; a implantação é **um** contêiner só, por simplicidade) | `docker compose up -d --build` / `docker compose down` |

O PNG dos gráficos sai em `data/tmp/graficos/`: **abra e olhe** os gráficos novos (rótulos sobrepostos, nomes
truncados iguais, escalas) antes de dar por pronto.

## Mapa do código

- `bi/app.py`: navegação (`st.navigation`) e barra de filtros global. **Toda página nova precisa ser registrada aqui**
  (há teste que cobra).
- `bi/nucleo.py`: acesso à base (`q`, `q1`, cache por data do arquivo), `Filtros` (SQL parametrizado; `f.where()`),
  indicadores, YoY/MoM (`bloco_comparacoes`, `variacoes_por`, `com_variacoes`), acesso digital
  (`acesso_digital_por_faixa`, `grafico_faixa_digital`), campanhas (`faixas_campanha`, `campanhas_relevantes`),
  formatação pt-BR (`n`, `pct`, `pp`, `compacto`), gráficos (`grafico`, `barras_h`, `colunas`, `barras_comparadas`,
  `mapa`, `escala_divergente`).
- `bi/explicacoes.py`: texto do botão **"Como ler"** de cada gráfico/tabela, pela `key`.
- `bi/app_pages/*.py`: uma página por arquivo (sumário, visão geral, tendências, ranking de cursos, análise de curso,
  conteudistas, esplanada, público, geografia, pontos de atenção, campanhas, consulta SQL, sobre).
- `bi/atualizar.py`: pipeline (download, carga, `tratar_conteudistas`, enriquecimento IBGE/INEP, catálogo,
  `montar_orgaos`, troca atômica da base). `bi/ibge.py`, `bi/catalogo.py`, `bi/inep.py`, `bi/siape.py`: referências.
- `bi/seguranca.py` (conexão blindada `conectar_leitura`, SQL livre com limites, `csv_seguro`, `texto_limpo`,
  `escapar_markdown`), `bi/rede.py` (downloads só HTTPS/`.gov.br`, tetos, ZIP seguro), `bi/agendador.py` (carga
  diária no contêiner, recupera dias perdidos, botão "Atualizar agora" da página Sobre), `bi/trava_carga.py` (uma
  carga por vez), `bi/servidor.py` (entrada do contêiner: `st.App` com o middleware de
  `bi/protecao_http.py`, que faz o papel de proxy, e o agendador), `bi/saude.py` (healthcheck). Contêiner:
  `docker/Dockerfile` (+ `Dockerfile.dockerignore`), `compose.yaml` (um serviço), `docker/requirements.lock` (com hash; regerar ao mudar dependência,
  comando em `docs/CONTAINER.md`), `config/` (campanhas e `usuarios.txt`, não versionados). Segurança documentada
  em `docs/SEGURANCA.md`. Uso local continua em `bi/app.py`.
- `bi/atencao.py` (verificações da página Pontos de atenção), `bi/analise_curso.py` (cálculos puros da análise de
  curso), `bi/campanha.py` (efeito de campanhas), `bi/conteudista.py` (eixos e avaliação do conteudista): funções
  puras, testadas.
- Arquivos versionados editáveis pelo usuário, em `tabelas/`: `conteudistas_padronizacao.csv` (grafias de
  conteudista), `orgaos_correspondencia.csv` (instituição EVG → órgão SIAPE), `campanhas.exemplo.csv`. As campanhas
  cadastradas ficam em `config/campanhas.csv` (local, não versionado, o mesmo arquivo no contêiner).
- Organização da raiz: só `README.md`, `LICENSE`, `pyproject.toml`, `requirements*.txt`, `compose.yaml` e pastas
  (`tests/test_estrutura.py` cobra). Docs e histórico em `docs/` (`docs/CHANGELOG.md`), CONTRIBUTING/SECURITY em
  `.github/`, este arquivo em `.claude/`.
- `tests/`: `sintetico.py` gera os dados de teste (inclui IBGE, catálogo, INEP e SIAPE agregados);
  `conftest.py` roda o pipeline real sobre eles; `test_paginas.py` descobre as páginas sozinho.
- `docs/`: METODOLOGIA (definições), DICIONARIO_DE_DADOS, ARQUITETURA, OPERACAO, DECISOES.

## Convenções que os testes e o usuário cobram

- **Todo gráfico** via `nc.grafico(chart, "texto alternativo", altura=..., key="pfx_nome")` e **texto em
  `explicacoes.TEXTOS[key]`** (o que mostra · como é calculado · como interpretar; com `**`). Cada página usa um
  prefixo de key (`vg_`, `sx_`, `cu_`, `cr_`, `ct_`, `es_`, `geo_`, `pb_`, `pa_`, `dq_`...). Blocos YoY/MoM:
  acrescente o prefixo ao laço `for _p in (...)` de `explicacoes.py`.
- **Toda widget com `key` única.** Filtros globais começam com `f_`.
- SQL só com parâmetros `?` (nunca concatenar valores do usuário); use `f.where(periodo=..., extra=..., ignorar=...)`.
  Parâmetros de `extra` vão **depois** dos de `f.where`.
- Visual: paleta do `.streamlit/config.toml` e constantes `nc.TEAL`, `LARANJA`, `VIOLETA`, `CINZA`; sequencial em um
  tom, divergente com `nc.escala_divergente`; **nunca dois eixos y**; meses em barras usam eixo **ordinal**
  (`"mes:O"`), não temporal; rótulos com filtro de colisão; nomes longos encurtados **e únicos**.
  Barras com poucas categorias levam o **valor escrito** (o usuário lê os números no recorte); para caber, use
  `scale=alt.Scale(domain=[0, max * 1.15])`, nunca `padding` (cria eixo negativo sem sentido).
- Números sempre com `nc.n` / `nc.pct` / `nc.pp` / `nc.compacto`; taxas variam em p.p.; base zero → vazio.
- **Segurança** (controles documentados em `docs/SEGURANCA.md`; `tests/test_seguranca.py` cobra): conexão ao banco no painel só
  por `nc.q`/`nc.q1`/`seg.conectar_leitura`; CSV só por `nc.csv_download`; texto de dados/usuário em markdown por
  `nc.md`; `text_input`/`text_area` com `max_chars`; download só por `bi/rede.py`; nada carregado de domínio de
  terceiros no navegador (a CSP do proxy bloqueia: ícones `:material/...:` no `page_icon` buscam o Google). Nome de
  coluna variável em SQL só de dicionário fixo. Bandit sem alerta novo; nova exceção exige `# nosec Bxxx  # motivo`
  e entrada em `docs/SEGURANCA.md` §7.
- Lógica nova e testável vai para módulo puro (`analise_curso.py`, `atencao.py`, `siape.py`...) com teste em `tests/`.
- Toda entrega atualiza: `docs/CHANGELOG.md` (nova versão), `version` em `pyproject.toml`, `README.md` (tabela de
  páginas), `docs/METODOLOGIA.md` e, se mexer na base, `docs/DICIONARIO_DE_DADOS.md` / `docs/ARQUITETURA.md`;
  decisões de dados novas vão em `docs/DECISOES.md`.

## Checklist de uma mudança no painel

1. Ler a skill **developing-with-streamlit** (docs da versão instalada, 1.67) antes de mexer em Streamlit, e
   **dataviz** antes de criar gráfico. Skills do projeto: `/verificar-painel` e `/nova-pagina` (em `.claude/skills/`).
2. Implementar; `ruff`; testes da área (`pytest tests/test_x.py`).
3. `scripts/verificar_paginas.py <páginas> --graficos` na base real e **olhar os PNGs**.
4. Suíte completa; documentação; resumo final com achados e comandos de git.

## Armadilhas já encontradas

- **Git Bash no Windows:** heredocs com aspas, crases ou barras invertidas quebram ou viram caracteres de controle
  (`\b` virou backspace num regex). Para editar arquivos com texto complexo, use a ferramenta Write/Edit ou escreva um
  script Python no scratchpad e rode-o. Saída do console sai com acentos estragados (cp1252): é só exibição.
- Scripts que importam `nucleo` precisam de `bi/` no `sys.path`; o AppTest deve rodar com diretório atual em `bi/`
  (o `scripts/verificar_paginas.py` já faz isso). `at.dataframe(key=...)` não existe: use a lista `at.dataframe`.
- A base real (`data/evg.duckdb`, ~3,7 GB) é aberta só para leitura pelo painel; `--reprocessar` monta outra e troca
  no fim (espera até 5 min se o painel estiver aberto). Rode-o em segundo plano.
- O Write/Edit pode transformar escapes `\uXXXX` em caracteres invisíveis (bidi) e o bandit acusa B613: para
  esses escapes, gere o arquivo por script.
- O painel pode estar rodando em contêiner (`docker compose ps`); ele usa a mesma `data/` e faz a carga às 07:00.
  Com ele ligado, rode cargas por `docker compose exec bi-evg ...`, não pelo `atualizar.bat` (duas cargas
  disputariam a base). Não há mais tarefa agendada no Windows: a carga diária é do contêiner.
- A carga nunca roda por `multiprocessing` dentro do painel: o *spawn* reexecuta o script do Streamlit e falha.
  Use `agendador.rodar_carga` (`python bi/atualizar.py` em processo à parte).
- Gráficos com `facet` não aceitam `altura` em `nc.grafico` (defina `width`/`height` no gráfico interno).
- DuckDB: `count(DISTINCT x)` sobre 24 milhões é caro; agrupar por `hash()` é ~10× mais rápido que por VARCHAR.
- Dados baixados são não confiáveis: pasta própria em `data/`, lidos só pelo DuckDB. **Dados pessoais** (ex.: nomes
  e CPFs do SIAPE) nunca ficam em disco: agregar e apagar o bruto.

## Particularidades dos dados (para não "descobrir" de novo)

- Snapshot completo diário; o último dia do arquivo é parcial (`info()["ultimo_dia"]` = último dia completo).
- Horário ausente (00:00:00) até 2018; 4 dias sem registro em out/2026; códigos anonimizados de 10 hex colidem
  por acaso (~270 matrículas), não são duplicidades.
- **Turmas**: datas de turma/inscrição não são confiáveis e o usuário **não quer** problemas de turma como ponto de
  melhoria (as tabelas de turma continuam nas páginas, só informativas).
- Conteudistas já tratados na carga (padronização + regra da Enap); original em `conteudista_original`.
- Esplanada = `esfera = 'Federal' AND poder = 'Executivo'`. Militares e empregados de estatais vêm com poder vazio
  (ficam fora, e seus órgãos saem do denominador do SIAPE); PF, PRF e Banco Central não estão no SIAPE publicado;
  instituição é autodeclarada (há órgãos com adesão > 100%, tirados dos rankings com aviso).
- Campanhas só aparecem nos gráficos onde o alvo coincide (curso, temática, conteudista, UF, região); alvos
  múltiplos separados por `|`.
