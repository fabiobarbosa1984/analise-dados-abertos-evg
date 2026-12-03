# Arquitetura

```mermaid
flowchart LR
    subgraph Fontes
        A[dadosaberto.evg.gov.br<br/>snapshot diário ZIP ~1,6 GB]
        B[api-evg.enap.gov.br<br/>catálogo CSV + API de cursos]
        C[servicodados.ibge.gov.br<br/>municípios, população, PIB,<br/>Censo 2022, malhas]
    end
    subgraph "bi/atualizar.py (carga diária)"
        D[download com retomada<br/>+ verificação de ETag]
        E[extração e carga<br/>CSV → matriculas_bruta]
        F[enriquecimento<br/>IBGE + colunas analíticas]
        G[catálogo<br/>ligação por nome]
        H[(evg_build.duckdb)]
    end
    I[(data/evg.duckdb)]
    J[Painel Streamlit<br/>bi/app.py + app_pages/]
    A --> D --> E --> F --> G --> H
    C -->|bi/ibge.py, cache 90 dias| F
    B -->|bi/catalogo.py| G
    H -->|troca atômica<br/>só se tudo deu certo| I
    I -->|conexões curtas<br/>somente leitura| J
```

## Princípios

1. **Snapshot completo, recarga completa.** Cada arquivo diário traz todas as matrículas desde 2006; a base é
   reconstruída do zero, o que também capta mudanças de situação (conclusões). Leva cerca de 10 a 15 min
   para ~25 milhões de linhas.
2. **Nunca deixar a base quebrada.** A nova base é montada em `evg_build.duckdb` e só substitui a atual
   (`os.replace`) se tudo der certo. Uma carga com mais de 5% de linhas perdidas é abortada.
3. **O painel não segura a base.** Cada consulta abre uma conexão somente-leitura curta, então a atualização
   consegue trocar o arquivo mesmo com o painel aberto. O cache do Streamlit usa a data do arquivo na chave:
   base nova = cache novo.
4. **Consultas direto na tabela detalhada.** O DuckDB responde agregações sobre 25 milhões de linhas em
   frações de segundo, o que permite combinar livremente todos os filtros sem tabelas pré-agregadas.
5. **SQL parametrizado e conexões blindadas.** Valores escolhidos pelo usuário entram sempre como parâmetros
   `?`, nunca concatenados (`nucleo.Filtros`). Toda conexão do painel é somente leitura e sem acesso externo
   (`seguranca.conectar_leitura`); a SQL livre tem ainda tetos de tempo, linhas, memória e concorrência.
   Detalhes em [SEGURANCA.md](SEGURANCA.md).
6. **Configuração por ambiente.** `bi/config.py` centraliza caminhos (`BI_EVG_DADOS`) e o modo offline
   (`BI_EVG_OFFLINE`), o que permite rodar tudo sobre dados sintéticos nos testes e no contêiner.
7. **Dados baixados são não confiáveis.** Só HTTPS e `.gov.br` (`bi/rede.py`), tetos de tamanho, leitura só
   pelo DuckDB e textos escapados antes de exibir.

## Implantação

Desenvolvimento: `streamlit run bi/app.py` em `127.0.0.1:8501` e cargas manuais. Uso: **um contêiner** ([CONTAINER.md](CONTAINER.md)) rodando `bi/servidor.py`, que serve o mesmo painel
como aplicação ASGI (`st.App`) com a proteção HTTP (`bi/protecao_http.py`) e o agendador da carga diária:

```mermaid
flowchart LR
    N[Navegador] -->|8501| M
    subgraph C[contêiner bi-evg]
        M[proteção HTTP] --> S[painel]
        S -->|somente leitura| D[(data/)]
        A[agendador + carga em processo filho] -->|troca atômica| D
    end
    A -->|HTTPS .gov.br| F[fontes públicas]
```

## Módulos

| Arquivo | Responsabilidade |
|---|---|
| `bi/config.py` | Caminhos e modo de operação (variáveis de ambiente) |
| `bi/seguranca.py` | Conexões somente leitura e sem acesso externo, validação e execução da SQL livre, CSV sem fórmulas, limpeza e escape de textos (puro, testado) |
| `bi/rede.py` | Downloads: validação de URL (HTTPS, `.gov.br`), redirecionamentos, tetos de tamanho, extração segura de ZIP |
| `bi/agendador.py` | Carga diária no contêiner (a partir do horário configurado, recupera dias perdidos e repete falhas; numa linha de execução do painel) e disparo pelo botão da página Sobre os dados; a carga roda em processo à parte (`python bi/atualizar.py`) |
| `bi/trava_carga.py` | Trava do sistema operacional em `data/carga.lock`: uma carga por vez, qualquer que seja a origem |
| `bi/servidor.py` | Entrada do contêiner: o painel como `st.App`, com a proteção HTTP e o agendador |
| `bi/protecao_http.py` | *Middleware* ASGI: cabeçalhos de segurança, métodos, corpo máximo, limites por IP, senha opcional (puro, testado) |
| `bi/saude.py` | Verificação de saúde do contêiner (HTTP ou HTTPS) |
| `bi/atualizar.py` | Pipeline: localizar, baixar, extrair, carregar, enriquecer, catálogo, histórico, troca atômica |
| `bi/ibge.py` | Coleta e cache dos dados do IBGE |
| `bi/catalogo.py` | Coleta do catálogo de cursos (CSV + API paginada) |
| `bi/inep.py` | Acesso digital das escolas públicas por município (Microdados do Censo Escolar; cache 180 dias) |
| `bi/siape.py` | Servidores do Executivo Federal por órgão (SIAPE/Portal da Transparência; cache 30 dias) e correspondência instituição → órgão |
| `bi/campanha.py` | Método estatístico de efeito de campanhas (puro, sem Streamlit) |
| `bi/nucleo.py` | Acesso à base, filtros, indicadores, formatação pt-BR, gráficos e mapas |
| `bi/explicacoes.py` | Textos do botão "Como ler" de cada gráfico |
| `bi/app.py` | Entrada do painel: tema, logo, navegação e filtros globais |
| `bi/app_pages/*.py` | Uma página por arquivo |
| `bi/atencao.py` | Verificações da página Pontos de atenção (uma função por ponto, resultado padronizado) |
| `bi/conteudista.py` | Cálculos puros do detalhe do conteudista: fatias por eixo temático e avaliação média ponderada |
| `bi/relatorio_conteudista.py` | PDF de uma página do conteudista (reportlab, tudo em vetor; puro, recebe os números prontos) |
| `bi/analise_curso.py` | Cálculos puros da Análise de curso e do gráfico dos 10 maiores (sazonalidade, picos, extremos, séries) |
| `.streamlit/config.toml` | Tema (cores e fontes da Escola Virtual.Gov, paleta de gráficos validada) e opções de segurança do servidor |
| `docker/` (Dockerfile, .dockerignore, lock), `compose.yaml` | Imagem, serviço único e *lock* de dependências com *hash* |
| `tests/` | Testes automatizados com dados sintéticos |

## Gráficos e mapas

- Todos os gráficos usam **Altair (Vega-Lite)**, que segue o tema do Streamlit (fixado no modo claro), com locale
  pt-BR configurado em `nucleo.LOCALE`.
- Os mapas usam a malha do IBGE. Ela segue o padrão GeoJSON (anel externo anti-horário), oposto ao que o D3
  espera; `nucleo.rebobinar_malha` corrige a orientação (sem isso cada estado "pinta o mundo").
- A paleta categórica (`.streamlit/config.toml`) foi validada para daltonismo (protanopia e deuteranopia) e
  contraste no fundo branco.

## Decisões registradas

| Decisão | Motivo |
|---|---|
| DuckDB em vez de SQLite/PostgreSQL | Colunar, arquivo único, sem servidor; agregações sobre dezenas de milhões de linhas em milissegundos |
| Streamlit em vez de Power BI/Metabase | Código aberto, versionável, testável, sem licença; lógica estatística em Python |
| Ligação ao catálogo só por nome exato normalizado | O casamento aproximado gerou falsos pares em testes; preferimos "fora do catálogo" a um vínculo errado |
| Capitais por lista de códigos IBGE | A API de Localidades não marca capitais; os 27 códigos são conferidos contra os nomes do IBGE |
