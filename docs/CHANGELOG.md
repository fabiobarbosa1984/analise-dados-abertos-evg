# Histórico de versões

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[versionamento semântico](https://semver.org/lang/pt-BR/).

## [1.13.0] - 2026-12-10

### Adicionado
- **PDF do parceiro conteudista**: depois da página de resumo, uma **tabela com os cursos do parceiro**: data de
  lançamento (do catálogo; sem ela, a data da 1ª matrícula, marcada com *), **concluintes** no período, **posição na
  Escola** pelo número de concluintes (entre todos os cursos com matrícula no mesmo recorte, ignorando os filtros de
  conteúdo) e **nota** média dos alunos. Ocupa quantas páginas forem precisas, com o cabeçalho repetido. Cursos
  antigos, fora do catálogo atual e sem matrícula no período, ficam de fora (a nota da tabela diz quantos).
  Cálculo em `conteudista.lista_de_cursos`, com testes.

### Corrigido
- PDF: textos com espaçamento entre letras ignoravam o alinhamento à direita ou ao centro.

## [1.12.0] - 2026-12-09

### Adicionado
- **Visão geral**: indicadores **Concluintes** (pessoas distintas que concluíram ao menos um curso, entre as
  matrículas do período) e **Municípios alcançados** (municípios com ao menos um aluno, com a variação em número de
  municípios e o percentual do país na ajuda). Concluintes passa a ser o primeiro indicador da linha.

### Alterado
- **Visão geral**: sai o indicador "Cursos procurados" (continua no Sumário).
- **Geografia e alcance**: na tabela de oportunidades por município, a coluna "Potencial" passa a "Inclusão de
  alunos", e o "Como ler" explica que é um número de pessoas (não taxa), com a fórmula e um exemplo.

## [1.11.1] - 2026-12-08

### Corrigido
- **Sobre os dados**: o gráfico da evolução das matrículas por situação a cada carga usava uma escala única, e as
  situações menores (reprovado, trancada, em andamento, centenas de milhares) ficavam achatadas sob concluídas e
  desistentes (milhões). Agora é um quadro por situação, cada um com a própria escala, e o título traz o total e a
  variação desde a primeira carga.

## [1.11.0] - 2026-12-04

### Alterado
- O termo **"conteudista" passa a "Parceiro Conteudista"** em todo o painel (menu, títulos, rótulos, filtros, textos
  "Como ler", Pontos de atenção) e no PDF (cabeçalho e arquivo `EVG_parceiro_conteudista_...pdf`). A coluna da base
  continua `conteudista`.

### Adicionado
- **Servidores públicos** na página Parceiros Conteudistas e no PDF:
  - % de servidores públicos e % do Executivo Federal no ranking (colunas e ordenação), no mapa de calor do perfil e
    no gráfico **Quem são os alunos** (página e PDF), frente à média da Escola;
  - no detalhe do parceiro: **servidores por esfera** (federal, estadual, municipal) frente à Escola e as **10
    instituições** dos servidores que mais fazem os cursos.
- O perfil do PDF ajusta o espaçamento das linhas para caber acima do rodapé (teste cobre 7 indicadores).

## [1.10.0] - 2026-12-03

### Corrigido
- **A carga diária automática falhava dentro do contêiner**: o processo filho criado pelo `multiprocessing`
  reexecutava o script do painel e saía com erro antes de começar a carga. A carga agora roda como
  `python bi/atualizar.py` (argumentos fixos, sem *shell*).

### Adicionado
- Botão **Atualizar agora** na página **Sobre os dados**: dispara a carga pelo painel, só se os dados ainda não
  foram atualizados no dia, nenhuma carga está rodando e a última tentativa tem mais de 30 minutos. O trecho mostra
  o estado e se renova a cada minuto. Pode ser desligado com `BI_EVG_CARGA_PELO_PAINEL=0`.
- **Trava de carga** (`bi/trava_carga.py`, `data/carga.lock`): uma carga por vez, venha do agendador, do botão ou
  de um comando manual; a segunda sai com código 2.
- Opção `--origem` em `bi/atualizar.py` (registro de quem pediu a carga) e `verificado_em` em `data/estado.json`
  (última verificação bem-sucedida da fonte, com ou sem arquivo novo).

### Alterado
- O agendador verifica a cada 5 minutos se a carga do dia é devida: se o computador estava desligado ou suspenso
  às 07:00, a carga roda quando ele voltar; se falhar, é tentada de novo a cada 3 horas até o fim do dia.

## [1.9.0] - 2026-12-02

### Adicionado
- **Detalhe do conteudista** (página Conteudistas):
  - gráfico **Quem são os alunos**, o mesmo do PDF: mulheres, pretos e pardos, interior, Norte/Nordeste e
    municípios de menor PIB per capita do conteudista frente à média da Escola, com a diferença em p.p.;
  - **principais eixos temáticos** dos cursos do conteudista (8 maiores, em % das matrículas em cursos do
    catálogo) frente à fatia de cada eixo na Escola;
  - indicador **Avaliação dos cursos**: nota média dos alunos (todas as avaliações dos cursos do conteudista com
    matrícula no período) comparada à média de todas as avaliações do catálogo;
  - coluna **Avaliação** na tabela de cursos do conteudista.
- Módulo puro `bi/conteudista.py` (eixos e avaliação média ponderada), com testes em `tests/test_conteudista.py`.
- `nucleo.barras_comparadas` pode escrever o valor ao lado das barras (`valores=True`).

## [1.8.1] - 2026-12-02

### Alterado
- **Raiz do projeto reorganizada** (só `README.md`, `LICENSE`, `pyproject.toml`, `requirements*.txt`,
  `compose.yaml` e pastas; `tests/test_estrutura.py` cobra):
  - tabelas editáveis em `tabelas/` (`conteudistas_padronizacao.csv`, `orgaos_correspondencia.csv`,
    `campanhas.exemplo.csv`);
  - campanhas cadastradas em `config/campanhas.csv` também fora do contêiner (antes, `campanhas.csv` na raiz);
  - atalhos em `scripts/windows/` (`abrir_painel.bat`, antes `abrir_dashboard.bat`; `atualizar.bat`) e
    `scripts/linux/`;
  - `Dockerfile` e `.dockerignore` em `docker/` (`docker/Dockerfile.dockerignore`);
  - `CHANGELOG.md` em `docs/`; `CONTRIBUTING.md` e `SECURITY.md` em `.github/`; `CLAUDE.md` em `.claude/`.
- Mensagens do painel e documentação passam a indicar os comandos do contêiner
  (`docker compose exec bi-evg python bi/atualizar.py ...`).

### Removido
- **Agendamento no Windows** (`agendar_atualizacao.ps1` e a tarefa "BI EVG - Atualizar base"): a carga diária
  é feita pelo contêiner.

## [1.8.0] - 2026-12-02

### Alterado
- **Um contêiner só** (antes eram três: proxy, painel e atualizador). O novo `bi/servidor.py` serve o painel como
  aplicação ASGI (`st.App`) e reúne no mesmo processo a proteção HTTP e o agendador da carga diária (a carga roda
  em processo filho). Porta 8501. `compose.yaml` com um serviço e, no topo, o `docker run` equivalente.
- A proteção que o nginx fazia passou para `bi/protecao_http.py` (middleware): CSP e cabeçalhos de segurança,
  HSTS com HTTPS, métodos limitados, corpo de até 1 MB, 30 requisições/s e 40 WebSockets por IP, API de agentes
  bloqueada e registro das recusas no log.
- Senha opcional agora no próprio painel: `config/usuarios.txt` com *hash* PBKDF2-SHA256 (600 mil iterações),
  usuários incluídos por `python bi/protecao_http.py <usuário>`, limite de 10 senhas erradas por minuto por IP.
- HTTPS direto no contêiner (certificado montado; opções `server.sslCertFile`/`sslKeyFile` do Streamlit) ou na
  borda. Verificação de saúde em `bi/saude.py` (funciona com HTTP e HTTPS).

### Segurança
- Desligada a consulta que o Streamlit faz ao `checkip.amazonaws.com` para descobrir o IP público do servidor;
  `browser.serverAddress` definido (`BI_EVG_NOME`).

### Removido
- Serviço `proxy` (nginx), `docker/nginx/` e `config/nginx-auth/`; serviço `atualizador`.

## [1.7.0] - 2026-12-02

### Adicionado
- **Execução em contêineres** (`Dockerfile`, `compose.yaml`, `docs/CONTAINER.md`): serviços `proxy` (nginx sem
  privilégios, única porta publicada, em `127.0.0.1:8080` por padrão), `painel` (Streamlit em rede interna sem
  internet, base somente leitura) e `atualizador` (carga diária pelo novo `bi/agendador.py`). Imagem com base
  fixada por *digest*, dependências com *hash* obrigatório (`docker/requirements.lock`), usuário sem privilégios,
  sistema de arquivos somente leitura, sem *capabilities*, limites de memória/CPU/processos e *healthcheck*.
- Proxy com CSP e cabeçalhos de segurança, limite de requisições e conexões por IP, corpo máximo de 1 MB, lista de
  métodos e autenticação básica opcional (`config/nginx-auth/`).
- **Documentação para a revisão de segurança**: `SECURITY.md` (como relatar) e `docs/SEGURANCA.md` (modelo de
  ameaças, controles, LGPD, varreduras, triagem da análise estática, riscos residuais, endereços externos,
  licenças e lista de verificação de implantação).
- `tests/test_seguranca.py` (54 testes) e, no CI, *job* de segurança com `bandit` e `pip-audit`.

### Segurança
- Todas as conexões do painel ao DuckDB passam por `bi/seguranca.py`: somente leitura, **sem acesso externo**
  (arquivos fora da base, rede e extensões bloqueados) e configuração travada.
- **Consulta SQL** reescrita: uma instrução `SELECT`/`EXPLAIN` por vez (validada pelo analisador do DuckDB),
  funções de configuração bloqueadas, tetos de 20 mil caracteres, 100 mil linhas, 60 s, 2 GB e 2 consultas
  simultâneas.
- **Downloads** por `bi/rede.py`: só HTTPS e domínios `.gov.br` (também nos redirecionamentos), tetos de tamanho,
  extração de ZIP protegida contra *zip slip* e *zip bomb*. SIAPE: pasta temporária com dados pessoais limpa antes
  e depois de cada execução.
- **CSV exportado** sem injeção de fórmula (`nc.csv_download` em todas as páginas).
- Textos de dados e do usuário escapados antes do markdown (`nc.md`); campanhas com limpeza de texto, limites de
  tamanho e gravação atômica sob trava; link do curso só para o domínio da Escola.
- SQL da carga sem concatenação de valores (`read_csv(?)`, `ATTACH ?`, padronização de conteudistas por tabela
  temporária, nomes validados por `identificador`, configuração da conexão por parâmetro).
- Streamlit: XSRF com cookie `SameSite=Strict`, upload de 1 MB, API de agentes desligada, sem telemetria e, no
  uso local, **ligado só a `127.0.0.1`** (antes aceitava conexões da rede local).
- Fonte Georama e ícone do navegador servidos pelo próprio painel (nada carregado do Google Fonts).
- CI com permissões mínimas e ações fixadas por *commit*.

### Alterado
- Texto do corpo na fonte Source Sans embutida no Streamlit (antes vinha do Google Fonts); títulos continuam em
  Georama, agora servida localmente.
- `BI_EVG_MEMORIA` define a memória do DuckDB na carga (padrão 8GB; 6GB no contêiner).

## [1.6.0] - 2026-12-01

### Adicionado
- Botão **Exportar PDF** no detalhe do conteudista (página Conteudistas): relatório de uma página A4 para enviar ao
  parceiro, com frase de abertura, quatro indicadores (matrículas e YoY, pessoas alcançadas, conclusões e taxa vs
  Escola, municípios), matrículas por mês em 24 meses, cursos mais procurados, mapa de alcance por UF, perfil dos
  alunos frente à média da Escola e trajetória desde a estreia. Rodapé discreto com data de geração, filtros e
  fonte (Portal Em Números). Novo módulo `bi/relatorio_conteudista.py`; nova dependência `reportlab`.

## [1.5.1] - 2026-11-30

### Adicionado
- Períodos **Últimos 7 dias** e **Mês atual** no filtro da barra lateral.

### Corrigido
- Rótulos de categoria no eixo vertical nunca são omitidos (antes, com pouco espaço, o Vega mostrava um sim, outro
  não). Valores escritos nas barras de "Onde as mulheres estão mais e menos presentes", cor/raça × Censo, conclusão
  e desistência por grupo, servidores por esfera (total) e sazonalidade do curso.

## [1.5.0] - 2026-11-29

### Adicionado
- Orientação para sessões do Claude Code: `CLAUDE.md`, `docs/DECISOES.md` (registro de decisões), skills
  `/verificar-painel` e `/nova-pagina` em `.claude/skills/` e `scripts/verificar_paginas.py` (abre as páginas na
  base real, mede tempo, lista erros e renderiza os gráficos em PNG).
- Página **Esplanada**: uso da Escola pelos servidores do Poder Executivo Federal, com adesão por órgão calculada
  sobre o cadastro do SIAPE (Portal da Transparência), maior e menor adesão, tamanho × adesão, natureza do órgão,
  pasta, cursos e temáticas mais e menos procurados (índice de preferência), perfil, participação mensal, detalhe do
  órgão e lista de instituições sem correspondência. Novos `bi/siape.py` e `orgaos_correspondencia.csv`.
- **Acesso digital dos municípios** (Microdados do Censo Escolar/INEP, `bi/inep.py`): índice e faixas por município,
  coluna `faixa_digital` nas matrículas, filtro global, seção em Geografia (com mapa municipal), gráfico no Sumário,
  grupo de conclusão no Perfil do público, distribuição na Análise de curso e verificação em Pontos de atenção.

## [1.4.0] - 2026-11-29

### Adicionado
- Tratamento dos conteudistas na carga: padronização de grafias por `conteudistas_padronizacao.csv` (FUNDACENTRO,
  Enap, Previdência Social, Receita Federal, SPU, Casa Civil) e, em curso que tem a Enap e um parceiro, as
  matrículas passam ao parceiro. Coluna `conteudista_original` preserva o valor de origem.
- Campanhas com vários alvos (ex.: um conjunto de cursos, separados por `|`), com seleção múltipla no cadastro.

### Alterado
- As faixas de campanha nos gráficos só mostram campanhas gerais ou dirigidas ao que o gráfico mostra (curso,
  temática, conteudista, UF ou região filtrados); a campanha de um curso não aparece mais na Visão geral. O teste
  placebo só exclui campanhas que atingem o mesmo alvo.
- Pontos de atenção: datas de turma e de inscrição deixaram de ser verificadas; o ponto passou a ser só
  "Matrículas com data futura".

## [1.3.0] - 2026-11-29

### Adicionado
- Página **Análise de curso** (`bi/app_pages/curso.py`, cálculos em `bi/analise_curso.py`): ficha do curso
  (lançamento, temática, conteudista, carga horária, catálogo, situação das inscrições, avaliação), posição no
  ranking e YoY/MoM; evolução de matrículas e da taxa de conclusão (vs plataforma) desde o lançamento, por mês,
  trimestre ou ano; meses de maior e menor procura, dia recorde, maior intervalo sem matrículas, série diária com
  picos e campanhas, índice de sazonalidade, dias e horários; perfil do público, situação das matrículas e
  distribuições comparadas à plataforma; conclusão por grupo; mapa por UF e municípios; trajetória dos alunos
  (porta de entrada, continuidade em 12 meses, cursos feitos antes e depois); turmas.
- **Tendências e destaques**: gráfico dos 10 cursos mais procurados ao longo do tempo (12, 24, 36 meses ou toda a
  história), em pequenos múltiplos ou mapa de calor, com escala comum ou por curso.

### Alterado
- **Ranking de cursos**: o detalhe do curso deu lugar a um atalho para a nova página.

## [1.2.0] - 2026-11-29

### Adicionado
- Página **Pontos de atenção** (`bi/atencao.py`): 22 verificações automáticas, sendo 12 de qualidade dos dados
  (atualização, dias sem registro, campos vazios, datas incoerentes, cursos com mais de um conteudista ou nome,
  grafias de conteudista, colisões de códigos anonimizados, inscrições repetidas, horário ausente, carga horária,
  catálogo) e 10 de oportunidades (conclusão baixa em cursos procurados, equidade, estados e municípios com baixa
  penetração, quedas de cursos e conteudistas, retenção, avaliação, catálogo ocioso, concentração), com
  prioridade, impacto, recomendação, dados para download e relatório em texto.

## [1.1.0] - 2026-11-29

### Adicionado
- Página **Conteudistas**: ranking dos parceiros com participação, variação vs período anterior, YoY e MoM do
  último mês fechado, tendência de 12 meses, cursos ativos, alunos por 100 mil habitantes, municípios e perfil do
  público; volume × crescimento; participação dos maiores ao longo dos anos; mapa de calor do perfil do público
  vs a plataforma; índice de representatividade regional; detalhe de cada conteudista (YoY/MoM, mapa por UF e
  cursos).
- Comparações **YoY e MoM** (Visão geral, Sumário executivo e detalhe do conteudista): mês corrente até a data,
  último mês fechado, acumulado no ano e últimos 12 meses, para matrículas, pessoas, novos alunos, concluídas e
  taxa de conclusão; gráfico da variação mensal dos últimos 24 meses.
- Colunas YoY e MoM no ranking de cursos, com ordenação por crescimento ou queda YoY.
- Testes de calendário das comparações (fim de mês, ano bissexto, virada de ano), conferência das variações
  contra pandas e descoberta automática das páginas nos testes do painel.

### Alterado
- Tema fixo no modo claro (fundo branco), independente do tema do sistema operacional, para facilitar recortar
  gráficos para e-mails e apresentações. Os gráficos exportados pelo menu também saem com fundo branco.

## [1.0.0] - 2026-11-28

### Adicionado
- Pipeline diário (`bi/atualizar.py`): localização do arquivo do dia, download com retomada, verificação de
  ETag, extração do ZIP, carga no DuckDB, troca atômica da base e histórico de cargas.
- Enriquecimento com IBGE: município → código, região, população, PIB per capita, quintil, porte e capitais.
- Catálogo oficial de cursos (CSV + API): eixos temáticos, competências, lançamento, avaliação e link.
- Painel Streamlit com 9 páginas: Sumário executivo, Visão geral, Tendências e destaques, Ranking de cursos,
  Perfil do público, Geografia e alcance, Efeito de campanhas, Consulta SQL e Sobre os dados.
- Filtros globais (período, ano, eixo, temática, conteudista, curso, região, UF, sexo, faixa etária,
  cor/raça, vínculo, esfera).
- Botão "Como ler" com metodologia e interpretação em todos os gráficos.
- Análise de campanhas com linha de base por dia da semana, teste placebo e participação no total.
- Detecção de dias anômalos (possível indisponibilidade da plataforma).
- Tema com a identidade visual da Escola Virtual.Gov e paleta de gráficos validada para daltonismo.
- Testes automatizados com dados sintéticos (pipeline, lógica, páginas, textos explicativos e renderização).

### Corrigido durante o desenvolvimento
- Mapas que pintavam o globo inteiro (orientação dos polígonos do IBGE).
- Erro `StreamlitDuplicateElementId` ao escolher alvo "Curso" em campanha nova.
- Gráfico de campanha que completava dias sem dados com zero; pós-campanha com dias da semana desalinhados.
- Detecção de mudança do catálogo sempre positiva no Windows (quebras de linha alteravam o hash).
- Filtro por eixo temático quebrava com cursos fora do catálogo.
