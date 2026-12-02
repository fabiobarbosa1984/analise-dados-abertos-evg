# Segurança

Documento para a revisão de segurança (equipe de TI). Descreve o que o sistema protege, contra o quê, como, o que
foi verificado e o que fica como risco residual. Versão **1.7.0**, varreduras de **02/12/2026**.

- [1. Resumo](#1-resumo)
- [2. O sistema e seus fluxos](#2-o-sistema-e-seus-fluxos)
- [3. Modelo de ameaças](#3-modelo-de-ameaças)
- [4. Controles por camada](#4-controles-por-camada)
- [5. Dados pessoais (LGPD)](#5-dados-pessoais-lgpd)
- [6. Varreduras e verificações](#6-varreduras-e-verificações)
- [7. Triagem da análise estática](#7-triagem-da-análise-estática)
- [8. Riscos residuais e decisões](#8-riscos-residuais-e-decisões)
- [9. Endereços externos (liberação de firewall)](#9-endereços-externos-liberação-de-firewall)
- [10. Dependências e licenças](#10-dependências-e-licenças)
- [11. Lista de verificação de implantação](#11-lista-de-verificação-de-implantação)
- [12. Como repetir as verificações](#12-como-repetir-as-verificações)

## 1. Resumo

| Tema | Situação |
|---|---|
| Dados tratados | Dados **abertos e anonimizados** (matrículas da EVG) e agregados públicos (IBGE, INEP, SIAPE por órgão). Nenhum dado pessoal identificável fica em disco |
| Usuários e senhas | O painel não tem cadastro de usuários. Acesso controlado na borda: proxy com autenticação básica opcional, SSO corporativo recomendado ([§8](#8-riscos-residuais-e-decisões)) |
| Exposição de rede | Uma única porta publicada (proxy nginx), ligada a `127.0.0.1` por padrão. Painel em rede interna **sem saída para a internet** |
| Contêineres | Usuário sem privilégios (UID 10001), sistema de arquivos somente leitura, sem *capabilities*, `no-new-privileges`, limites de memória, CPU e processos |
| Banco de dados | DuckDB aberto **somente leitura** pelo painel, com acesso externo (arquivos, rede, extensões) desligado e configuração travada |
| SQL | Valores do usuário sempre como parâmetros `?`. A página de SQL livre aceita uma instrução `SELECT` por vez, com teto de tempo, linhas, memória e concorrência |
| Downloads | Só HTTPS, só domínios `.gov.br` (inclusive em redirecionamentos), tamanho máximo por arquivo, extração de ZIP protegida contra *zip slip* e *zip bomb* |
| Cadeia de suprimentos | Imagem-base e proxy fixados por *digest*; dependências Python com **hash obrigatório**; ações do CI fixadas por *commit* |
| Varreduras | `bandit`: 0 alta, 0 média de confiança média/alta (106 alertas de confiança baixa auditados, [§7](#7-triagem-da-análise-estática)). `pip-audit`: nenhuma vulnerabilidade conhecida. Navegador: nenhuma violação da CSP e nenhuma requisição a terceiros |
| Testes | 54 testes automatizados só de segurança (`tests/test_seguranca.py`), dentro de uma suíte de 380, rodando no CI a cada *push* |

## 2. O sistema e seus fluxos

```mermaid
flowchart LR
    U[Navegador do gestor] -- HTTP(S) porta 8080 --> P[proxy<br/>nginx sem privilégios]
    P -- rede interna, sem internet --> S[painel<br/>Streamlit, UID 10001]
    S -- somente leitura --> D[(evg.duckdb<br/>dados abertos)]
    S -- leitura e gravação --> C[config/campanhas.csv]
    A[atualizador<br/>agendador diário] -- HTTPS, só .gov.br --> G[dadosaberto.evg.gov.br<br/>api-evg.enap.gov.br<br/>servicodados.ibge.gov.br<br/>download.inep.gov.br<br/>portaldatransparencia.gov.br]
    A -- monta base nova e troca atômica --> D
```

| Fluxo | Direção | Conteúdo | Proteção |
|---|---|---|---|
| Usuário → proxy | entrada | páginas, WebSocket do Streamlit | limite de taxa e conexões, cabeçalhos, autenticação opcional, TLS na borda |
| Proxy → painel | interno | idem | rede Docker `internal: true` |
| Painel → base | leitura | consultas SQL | conexão somente leitura, sem acesso externo |
| Painel → campanhas | leitura/gravação | nome, período, alvo e descrição de campanhas de divulgação | validação, limites de tamanho, gravação atômica com trava |
| Atualizador → fontes | saída | arquivos públicos | HTTPS, lista de domínios, limites de tamanho |

Não há envio de dados a terceiros: sem telemetria (`gatherUsageStats=false`), fontes tipográficas servidas pelo
próprio painel, sem CDN.

## 3. Modelo de ameaças

**Ativos:** disponibilidade do painel; integridade da base e do arquivo de campanhas; o servidor que hospeda os
contêineres; a reputação da instituição (o painel não pode servir de vetor contra quem o usa).

**Atores considerados:** (a) usuário autenticado curioso ou mal-intencionado; (b) visitante não autenticado, se
a porta for exposta além da máquina local; (c) fonte de dados comprometida ou falsificada (DNS, redirecionamento,
arquivo adulterado); (d) dependência de software comprometida.

| # | Ameaça | Ator | Controles | Onde |
|---|---|---|---|---|
| T1 | Injeção de SQL pelos filtros | a, b | Valores sempre como parâmetros `?`; nomes de coluna só de listas fixas | `nucleo.Filtros`, `nucleo.opcoes` |
| T2 | Abuso da página de SQL livre (ler arquivos do servidor, acessar a rede, instalar extensões, alterar dados, travar o servidor) | a | Conexão somente leitura; `enable_external_access=false`; `lock_configuration=true`; uma instrução, só `SELECT`/`EXPLAIN`; funções de configuração bloqueadas; teto de 20 mil caracteres, 100 mil linhas, 60 s, 2 GB, 2 consultas simultâneas | `bi/seguranca.py` |
| T3 | Injeção de fórmula no CSV exportado (abre no Excel e executa) | a, c | Células de texto iniciadas por `= + - @` ou tabulação ganham apóstrofo; números preservados | `seguranca.csv_seguro`, `nc.csv_download` |
| T4 | Conteúdo malicioso nos dados (links, imagens externas, HTML) exibido no painel | c | Textos de dados e do usuário escapados antes do `markdown`; botão de link só para `https://www.escolavirtual.gov.br/` | `nc.md`, `curso.py` |
| T5 | Texto digitado com caracteres de controle ou de direção (bidi) para enganar a leitura | a | Normalização NFC, remoção de controles e bidi, limite de tamanho | `seguranca.texto_limpo` |
| T6 | Corrida ou corrupção no arquivo de campanhas | a | Gravação em arquivo temporário + `os.replace`, sob trava; limite de 1 MB e 2.000 linhas na leitura | `nucleo.salvar_campanha` |
| T7 | CSRF, *clickjacking*, *sniffing* de tipo, vazamento de *referrer* | b | XSRF do Streamlit com cookie `SameSite=Strict`; `frame-ancestors 'self'`, `X-Frame-Options`, `nosniff`, `Referrer-Policy: no-referrer`, CSP | `config.toml`, `docker/nginx/default.conf` |
| T8 | XSS que exfiltra dados | b, c | CSP: `default-src 'self'`, `connect-src 'self'`, `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`; nada de terceiros é carregado | proxy |
| T9 | Negação de serviço | a, b | Limite de requisições (30/s por IP, rajada 200) e conexões (40 por IP); corpo de no máximo 1 MB; métodos limitados; limites de memória, CPU e processos dos contêineres; teto da SQL livre | proxy, compose, `seguranca.py` |
| T10 | Download falsificado ou desviado (redirecionamento para fora, HTTP, porta estranha) | c | Só `https`, porta 443, domínios terminados em `.gov.br`, sem credenciais na URL; redirecionamentos revalidados; abridor só com tratador HTTPS e verificação de certificado | `bi/rede.py` |
| T11 | Arquivo compactado malicioso (*zip slip*, *zip bomb*, arquivo gigante) | c | Extração de um membro por nome para destino fixo; teto de tamanho declarado e real; razão de compressão máxima 200:1; checagem de espaço em disco; teto de tamanho nos downloads | `rede.extrair_membro`, `rede.baixar` |
| T12 | Base corrompida por carga com falha | c | Base nova montada à parte e trocada atomicamente só se tudo der certo; carga com perda acima de 5% é abortada | `atualizar.py` |
| T13 | Escalada a partir do processo do painel | a | Usuário sem privilégios, código e dependências sem permissão de escrita, sistema de arquivos somente leitura, sem *capabilities*, `no-new-privileges`, painel sem rota para a internet, base montada `:ro` | `Dockerfile`, `compose.yaml` |
| T14 | Dependência ou imagem adulterada | d | `pip install --require-hashes --only-binary`; imagens fixadas por *digest*; ações do CI fixadas por *commit*; `pip-audit` no CI | `docker/requirements.lock`, CI |
| T15 | Vazamento de detalhes internos em erros | b | `showErrorDetails=none` no contêiner; `server_tokens off`; cabeçalhos `Server`/`X-Powered-By` removidos | Dockerfile, proxy |
| T16 | Exposição de dados pessoais do SIAPE | — | O arquivo bruto (nomes, CPFs mascarados) é agregado por órgão e apagado na mesma execução, também se ela falhar | `bi/siape.py` |

## 4. Controles por camada

### 4.1 Aplicação

- **SQL parametrizado.** `nucleo.Filtros.where()` devolve o `WHERE` com marcadores `?` e a lista de valores. As
  páginas só interpolam no texto SQL **constantes do código** (expressões de indicadores, nomes de coluna fixos,
  fragmentos escolhidos por chave em dicionários fixos). Ver a auditoria em [§7](#7-triagem-da-análise-estática).
- **Conexões ao banco.** Todas passam por `seguranca.conectar_leitura`: `read_only=True`,
  `enable_external_access=false` (sem leitura de arquivos, sem rede, sem `ATTACH`, sem extensões),
  `autoinstall/autoload_known_extensions=false`, `lock_configuration=true` (nenhum `SET`/`PRAGMA` desfaz isso).
- **SQL livre** (página *Consulta SQL*): além do acima, `seguranca.validar_consulta` usa o analisador do próprio
  DuckDB (`extract_statements`) para exigir **uma** instrução do tipo `SELECT` ou `EXPLAIN`, e recusa funções que
  revelam a configuração (`duckdb_settings`, `current_setting`, `pragma_*`, `getenv`...). A execução tem
  2 GB de memória, 2 *threads*, 60 s (a consulta é interrompida por `con.interrupt()`), 100 mil linhas e no máximo
  2 consultas simultâneas no servidor.
- **Exportações.** Todo CSV sai de `nc.csv_download` (neutralização de fórmulas; teste que cobra o uso em todas as
  páginas). O PDF do conteudista é gerado no servidor pelo `reportlab` a partir de números já calculados, sem
  HTML nem conteúdo externo.
- **Entrada do usuário.** Os únicos campos livres são os da página *Campanhas* (nome, descrição, alvos) e o texto
  da SQL livre. Todos têm `max_chars`, limpeza (`texto_limpo`) e validação no servidor.
- **Saída.** `nc.md()` escapa markdown de qualquer texto que venha de dados ou do usuário.

### 4.2 Servidor Streamlit (`.streamlit/config.toml` e variáveis do contêiner)

| Opção | Valor | Por quê |
|---|---|---|
| `server.address` | `127.0.0.1` (uso local); `0.0.0.0` só dentro do contêiner | Sem exposição na rede local quando roda no Windows |
| `server.enableXsrfProtection` / `xsrfCookieSameSite` | `true` / `strict` | Anti-CSRF |
| `server.enableCORS` | `true` | Só a própria origem |
| `server.maxUploadSize` | 1 MB | O painel não recebe arquivos |
| `server.enableAgentApi` | `false` | API experimental desligada (e bloqueada no proxy) |
| `server.enableStaticServing` | `true` | Só para servir a fonte Georama (`bi/static/fontes`) sem Google Fonts |
| `browser.gatherUsageStats` | `false` | Sem telemetria |
| `client.showErrorDetails` | `none` (contêiner) | Erros sem *stack trace* para o visitante |
| `server.fileWatcherType` | `none` (contêiner) | Sem recarga de código em produção |

### 4.3 Proxy (`docker/nginx/default.conf`)

- **Única porta publicada**, por padrão em `127.0.0.1:8080`. Para servir a rede, defina `BI_EVG_ENDERECO`
  ([CONTAINER.md](CONTAINER.md)).
- **Cabeçalhos** em todas as respostas (inclusive erros):
  `Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; frame-src 'self'; frame-ancestors 'self'; object-src 'none'; base-uri 'self'; form-action 'self'`,
  `X-Frame-Options: SAMEORIGIN`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
  `Permissions-Policy` (câmera, microfone, geolocalização, pagamento, USB desligados),
  `Cross-Origin-Opener-Policy` e `Cross-Origin-Resource-Policy: same-origin`. HSTS pronto para ativar com HTTPS.
- **Limites:** 30 requisições/s por IP (rajada 200), 40 conexões por IP, corpo de 1 MB, *timeouts* de cabeçalho e
  corpo de 15 s; métodos `GET`, `HEAD`, `POST`, `OPTIONS` (outros: 405).
- **Autenticação básica opcional** por `config/nginx-auth/auth.conf` + `htpasswd` (bcrypt). Sem os arquivos, fica
  desligada.
- `server_tokens off`; `Server` e `X-Powered-By` do painel removidos; `/_stcore/agent` devolve 404.

**Por que a CSP tem `'unsafe-inline'` e `'unsafe-eval'`:** o Streamlit injeta estilos e *scripts* de
inicialização em linha, e o Vega (motor dos gráficos Altair) compila as expressões dos gráficos com
`new Function`. Sem essas duas diretivas o painel não desenha. O risco é mitigado pelo restante da política: nada
de terceiros é carregado, `connect-src 'self'` impede enviar dados para fora, e os textos de dados e do usuário
são escapados (T4).

### 4.4 Contêineres (`Dockerfile`, `compose.yaml`)

- Imagem-base `python:3.14-slim-trixie` e proxy `nginxinc/nginx-unprivileged:1.29-alpine`, **fixados por
  *digest***. Atualizações do Debian aplicadas no *build* (`apt-get upgrade`).
- Dependências de `docker/requirements.lock`, gerado por `pip-compile --generate-hashes`, instaladas com
  `--require-hashes --no-deps --only-binary=:all:` (só *wheels* conferidas, nada compilado no *build*). O `pip` é
  removido da imagem final.
- Processo como **UID/GID 10001** sem *shell* de *login*; código e bibliotecas pertencem ao root e sem permissão
  de escrita (`chmod -R a-w`); bytecode pré-compilado.
- Em execução: `read_only: true`, `tmpfs` só em `/tmp` (e caches do nginx), `cap_drop: [ALL]`,
  `no-new-privileges`, `pids_limit`, `mem_limit`, `cpus`, *healthcheck*, *logs* com rotação (10 MB × 5).
- **Redes separadas:** `interna` (`internal: true`, painel ↔ proxy, sem rota externa), `saida` (só o
  atualizador, que precisa baixar os dados), `borda` (só o proxy, que publica a porta).
- O painel monta a pasta de dados **somente leitura**; só o atualizador grava nela.

### 4.5 Downloads e carga (`bi/rede.py`, `bi/atualizar.py` e módulos de referência)

- `rede.validar_url`: esquema `https`, porta 443, sem usuário/senha na URL, domínio igual a ou terminado em
  `.gov.br`. Redirecionamentos passam pela mesma validação. O abridor HTTP tem **só** o tratador HTTPS (com o
  contexto SSL padrão: certificado e nome verificados).
- Teto de tamanho por fonte (matrículas: o tamanho anunciado pelo servidor; CSV extraído: 60 GB; INEP: 2 GB/4 GB;
  SIAPE: 2 GB/6 GB; IBGE: 200 MB; catálogo: 50 MB; páginas da API: 10 MB).
- Downloads gravados em `.part` e renomeados só no fim; pasta temporária limpa antes e depois.
- Nomes de tabela usados em SQL na carga passam por `atualizar.identificador` (só `[A-Za-z_][A-Za-z0-9_]*`); o
  CSV é lido com `read_csv(?)` e a base antiga anexada com `ATTACH ? (READ_ONLY)`; a URL do curso no catálogo só é
  montada para *slugs* `[A-Za-z0-9_-]{1,200}`.
- A memória do DuckDB na carga (`BI_EVG_MEMORIA`) é validada (formato `6GB`).

### 4.6 Desenvolvimento e integração contínua

- CI (`.github/workflows/testes.yml`): `permissions: contents: read`, ações fixadas por *commit*,
  `persist-credentials: false`; *lint* completo, testes em Linux e Windows, `bandit` (falha em severidade alta) e
  `pip-audit --strict` sobre o *lock* da imagem.
- Arquivos sensíveis fora do Git e da imagem: `.gitignore` (dados, `campanhas.csv`, `config/*`, `.env`) e
  `.dockerignore` em modo lista de permissão (só `bi/`, `config.toml`, *lock* e CSVs de referência entram no
  *build*).

## 5. Dados pessoais (LGPD)

| Dado | Origem | Pessoal? | Tratamento |
|---|---|---|---|
| Matrículas (sexo, idade, cor/raça, deficiência, município, instituição, curso, datas, situação) | Dados abertos da EVG | **Anonimizado na origem**: o código da pessoa é um *hash* de 10 caracteres; não há nome, CPF nem e-mail | Usado como publicado. O painel só mostra agregados; a SQL livre permite ver linhas, que são as mesmas do arquivo público |
| Servidores do SIAPE | Portal da Transparência | **Sim** no arquivo bruto (nome, CPF mascarado, cargo, órgão) | Baixado para pasta temporária, **agregado por órgão** (contagem) e **apagado** na mesma execução, inclusive em caso de erro e no início da execução seguinte. Em disco fica só `servidores_por_orgao.csv` |
| IBGE, INEP, catálogo de cursos | APIs públicas | Não (agregados por município e catálogo) | — |
| Campanhas | Digitadas pela equipe | Não deveriam conter; são nomes de ações de divulgação | Limite de tamanho; recomenda-se não digitar nomes de pessoas |
| *Logs* de acesso do proxy | nginx | **Sim** (endereço IP) | Rotação automática: no máximo 5 arquivos de 10 MB por contêiner. Ajuste a retenção à política da organização |

Recomendação: não publicar recortes tão pequenos que permitam reidentificar alguém (ex.: um curso com uma
matrícula num município pequeno). O painel é uma ferramenta de gestão; não expõe nada além do que já é público,
mas cruzamentos manuais na SQL livre ficam sob responsabilidade de quem tem acesso.

## 6. Varreduras e verificações

Executadas em 02/12/2026 sobre a versão 1.7.0.

| Verificação | Ferramenta | Resultado |
|---|---|---|
| Análise estática do código (`bi/`, `scripts/`) | `bandit 1.9.4` | **0** alta; **0** média com confiança média ou alta; 106 B608 (SQL por f-string) de **confiança baixa**, auditados um a um: nenhum interpola valor do usuário ([§7](#7-triagem-da-análise-estática)) |
| Vulnerabilidades conhecidas (dependências da imagem) | `pip-audit --strict -r docker/requirements.lock` | **Nenhuma** |
| Vulnerabilidades conhecidas (ambiente local) | `pip-audit` | **Nenhuma** |
| *Lint* | `ruff` | Sem erros |
| Testes de segurança | `pytest tests/test_seguranca.py` | 54 aprovados (URLs, redirecionamento, *zip slip*/*bomb*, acesso externo bloqueado, SQL livre, injeção nos filtros, CSV, markdown, campanhas concorrentes, configuração do Streamlit, Dockerfile, compose, proxy, CI) |
| Suíte completa | `pytest` | Todos aprovados |
| Navegador real (Edge, via proxy, 6 páginas) | Playwright | **0** violações da CSP; **0** requisições a outros domínios; gráficos desenhados; fonte local carregada |
| Cabeçalhos e limites do proxy | `curl` | CSP e demais cabeçalhos presentes; `DELETE` → 405; corpo de 2,2 MB → 413; `/_stcore/agent` → 404; `/_stcore/health` → 200 |
| Isolamento do painel | `docker exec` | Roda como UID 10001; não consegue gravar em `/app` nem em `/dados`; sem resolução de DNS nem acesso à internet |

Os erros 404 vistos no console do navegador em `/<página>/_stcore/health` e `/_stcore/host-config` são sondagens do
próprio Streamlit em caminhos relativos à página; ele repete na raiz em seguida. Não indicam falha.

**Não executado aqui:** varredura da imagem do sistema operacional (pacotes Debian). Recomenda-se rodar no
ambiente da TI: `trivy image bi-evg:1.7.0` ou `docker scout cves bi-evg:1.7.0` ([§12](#12-como-repetir-as-verificações)).

## 7. Triagem da análise estática

O `bandit` aponta **B608** (*possible SQL injection vector through string-based query construction*) sempre que
uma f-string contém `SELECT`/`FROM`/`WHERE`. O painel monta SQL dinamicamente por necessidade (filtros
combináveis, indicadores definidos uma vez e reusados), então o alerta aparece 106 vezes, todas com
**confiança baixa**. Distribuição: `sumario.py` 14, `publico.py` 13, `conteudistas.py` 12, `curso.py` 12,
`esplanada.py` 11, `visao_geral.py` 10, `atencao.py` 9, `nucleo.py` 9, `geografia.py` 7, `destaques.py` 4,
`cursos.py` 3, `campanhas.py` 1, `sobre.py` 1.

Auditoria (análise da árvore sintática de todas as f-strings de SQL em `bi/`): as expressões interpoladas são
de quatro tipos, e nenhum carrega valor digitado ou escolhido pelo usuário:

| Tipo | Exemplos | Por que é seguro |
|---|---|---|
| Cláusula `WHERE` gerada por `Filtros.where()` | `w`, `wa`, `w_atual`, `wh`, `where_pop` | Só contém nomes de coluna fixos e marcadores `?`; os valores vão na lista de parâmetros |
| Constantes do código | `nc.FINALIZADA`, `ESPL`, `JOIN_IBGE`, `METRICAS_COMPARACAO` | Literais definidos no próprio módulo |
| Fragmento escolhido por chave de dicionário fixo | `dims[escolha]` (Perfil do público), `campo` (Esplanada), `unidade` (Visão geral), `col` (Tendências) | O widget devolve uma das chaves; o SQL vem do valor fixo do dicionário. Chave desconhecida → `KeyError`, nunca texto livre |
| Listas montadas no código | `', '.join(sel)`, `','.join('?' * n)` | Geradas a partir de constantes ou só de marcadores |

Os casos de nome de tabela ou coluna variável têm validação explícita e comentário `# nosec B608` com o motivo:
`nucleo.opcoes` (lista de permissão de colunas), `nucleo.cursos` (dois nomes fixos), e na carga
(`atualizar.identificador`). Optamos por **não** desligar o B608 na configuração: a revisão continua vendo todos
os alertas, e esta seção explica cada grupo. O teste `test_sql_do_painel_nunca_contem_valores_do_usuario` envia valores
maliciosos pelos filtros e confere que eles não aparecem no texto SQL.

Exceção restante: `rede.py` usa `# nosec B310` (abertura de URL) porque o esquema e o domínio são validados
antes e o abridor só tem tratador HTTPS.

O `bandit` emite avisos "*nosec encountered (B608), but no failed test*" para essas linhas: é uma limitação dele
com f-strings de várias linhas no Python 3.12+ (sem os comentários, os alertas voltam).

## 8. Riscos residuais e decisões

| Risco | Decisão / mitigação recomendada |
|---|---|
| **Sem autenticação própria.** O Streamlit não tem controle de acesso por usuário | Padrão seguro: porta só em `127.0.0.1`. Para servir à rede, **obrigatório** pôr autenticação na borda: SSO corporativo (proxy de identidade, ex.: oauth2-proxy com Entra ID/gov.br) ou, no mínimo, a autenticação básica do proxy **sobre HTTPS** |
| **Sem perfis de acesso.** Quem entra vê tudo e pode cadastrar/excluir campanhas e usar a SQL livre | Aceito: os dados são públicos e as campanhas são anotações de gestão. A página de SQL livre foi **mantida por decisão do gestor** (ver `docs/DECISOES.md`); seus limites estão em §4.1 |
| **TLS** não é terminado pelo proxy por padrão | Terminar HTTPS na borda corporativa (balanceador/proxy) ou acrescentar um `server` com `listen 8443 ssl` no `default.conf`; então ativar o HSTS já previsto |
| **CSP com `'unsafe-inline'`/`'unsafe-eval'`** | Exigência do Streamlit e do Vega (§4.3); compensado por `connect-src 'self'`, ausência de terceiros e escape de textos |
| **Imagem do SO envelhece** | Reconstruir mensalmente atualizando o *digest* da imagem-base e o *lock* ([CONTAINER.md](CONTAINER.md#atualização-da-imagem-e-das-dependências)) |
| **Fontes de dados públicas comprometidas** | Mitigado por HTTPS, domínios `.gov.br`, limites e troca atômica; os dados continuam sendo tratados como não confiáveis (lidos só pelo DuckDB, escapados na exibição) |
| **Modo local (Windows) sem o proxy** | Uso pessoal: Streamlit ligado a `127.0.0.1`, XSRF ativo. Para uso compartilhado, usar o contêiner |
| `certifi` tem licença MPL-2.0 | Uso sem modificação; obrigação só se o próprio pacote for alterado |

## 9. Endereços externos (liberação de firewall)

Só o contêiner **atualizador** acessa a internet, só por HTTPS (443), só para:

| Domínio | Para quê | Frequência |
|---|---|---|
| `dadosaberto.evg.gov.br` | Arquivo diário de matrículas (~1,6 GB) | Diária |
| `api-evg.enap.gov.br` | Catálogo de cursos (CSV e API) | Diária |
| `servicodados.ibge.gov.br` | Municípios, população, PIB, Censo 2022, malhas | A cada 90 dias |
| `download.inep.gov.br` | Microdados do Censo Escolar (acesso digital) | A cada 180 dias |
| `portaldatransparencia.gov.br` | Cadastro do SIAPE (agregado por órgão) | A cada 30 dias |

O painel e o proxy **não** acessam a internet. O navegador do usuário só fala com o próprio painel.

## 10. Dependências e licenças

Dependências diretas: `streamlit`, `duckdb`, `altair`, `pandas`, `numpy`, `reportlab`. O *lock* da imagem
(`docker/requirements.lock`) fixa 36 pacotes com *hash*; todos de licença permissiva:

| Licença | Pacotes |
|---|---|
| MIT | anyio, attrs, charset-normalizer, duckdb, h11, jsonschema, jsonschema-specifications, narwhals, referencing, rpds-py, urllib3, pillow (MIT-CMU) |
| BSD | altair, click, idna, itsdangerous, jinja2, markupsafe, numpy, pandas, protobuf, python-dateutil, reportlab, starlette, uvicorn, websockets |
| Apache-2.0 | pyarrow, pydeck, python-multipart, requests, streamlit, tzdata, watchdog, packaging (Apache-2.0 ou BSD) |
| PSF-2.0 | typing-extensions |
| MPL-2.0 | certifi |

Fonte tipográfica Georama: SIL Open Font License (`bi/static/fontes/OFL-Georama.txt`). Imagens: Python (PSF),
nginx (BSD-2). Código do projeto: MIT.

## 11. Lista de verificação de implantação

- [ ] Construir a imagem a partir do repositório (`docker compose build`), não de uma imagem de terceiros.
- [ ] Definir `BI_EVG_ENDERECO` só se o painel for servido à rede; nesse caso, **autenticação** (SSO na borda ou
      `config/nginx-auth`) e **HTTPS** obrigatórios, e ativar o HSTS.
- [ ] Em Linux, pastas `data/` e `config/` com dono `10001:10001` e permissão `750`.
- [ ] Liberar no firewall só os destinos da [§9](#9-endereços-externos-liberação-de-firewall), e só para o
      atualizador.
- [ ] Não rodar ao mesmo tempo a tarefa agendada do Windows e o atualizador do contêiner sobre a mesma pasta.
- [ ] Incluir `data/evg.duckdb` e `config/campanhas.csv` no *backup* (a base pode ser refeita do zero em ~25 min;
      as campanhas, não).
- [ ] Rodar `trivy image` (ou equivalente) na imagem construída e reconstruir mensalmente.
- [ ] Ajustar a retenção de *logs* (IP é dado pessoal) à política da organização.

## 12. Como repetir as verificações

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check bi tests scripts
python -m pytest -q                                       # inclui tests/test_seguranca.py
python -m bandit -c pyproject.toml -r bi scripts          # triagem em §7
python -m pip_audit --strict --require-hashes -r docker/requirements.lock

docker compose build
trivy image --severity HIGH,CRITICAL bi-evg:1.7.0         # ou: docker scout cves bi-evg:1.7.0
docker compose up -d
curl -sI http://127.0.0.1:8080/ | grep -iE "content-security|x-frame|nosniff|referrer"
docker compose exec painel id                             # uid=10001
docker compose exec painel python -c "import socket; socket.gethostbyname('www.gov.br')"   # deve falhar
```
