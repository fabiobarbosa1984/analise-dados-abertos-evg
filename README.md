# BI local · Escola Virtual.Gov

Painel analítico **local e de código aberto** sobre os dados abertos de matrículas da
[Escola Virtual.Gov](https://www.escolavirtual.gov.br) (Enap), cruzados com o **catálogo oficial de cursos** e
com dados do **IBGE**. Atualiza-se sozinho todos os dias e responde a perguntas de gestão como:

- Quantas pessoas a Escola formou no período, e como isso se compara ao período anterior e ao ano anterior?
- Quais cursos e eixos temáticos estão acima ou abaixo da sua média histórica?
- **Chegamos aos municípios mais pobres, ao interior, ao Norte e ao Nordeste?** Quantos alunos por 100 mil habitantes?
- **Mulheres e pessoas negras estão representadas e concluem os cursos na mesma proporção?**
- Uma campanha de divulgação aumentou de fato as inscrições, ou foi variação normal?

> Projeto independente. Usa apenas dados públicos; não é um produto oficial da Enap.

## Funcionalidades

| Página | Destaques |
|---|---|
| **Sumário executivo** | Resultados com comparação dupla (período anterior e ano anterior), YoY e MoM, destaques escritos automaticamente, quadro comparativo exportável, top cursos e eixos, penetração territorial (UF, capitais × interior, renda do município), gênero e raça/cor |
| **Visão geral** | KPIs (concluintes, matrículas, pessoas, novos alunos, taxa de conclusão, municípios alcançados) com minigráficos, comparações YoY e MoM, evolução comparada ao ano anterior, novos × recorrentes, horários de inscrição |
| **Tendências e destaques** | Itens acima/abaixo da média histórica com teste estatístico, mapa de momento, os 10 cursos mais procurados ao longo do tempo (pequenos múltiplos ou mapa de calor), quem subiu/caiu no ranking, alertas |
| **Ranking de cursos** | Ranking completo com YoY e MoM, concentração (Pareto), catálogo (eixos, ano de lançamento, avaliação × conclusão, cursos sem procura) e atalho para a análise de cada curso |
| **Análise de curso** | Tudo sobre um curso: ficha (lançamento, catálogo, inscrições), posição no ranking, YoY e MoM, evolução de matrículas e conclusão desde o lançamento, meses e dias de maior e menor procura, sazonalidade, horários, público e conclusão por grupo comparados à plataforma, mapa por UF, cursos feitos antes e depois, turmas |
| **Parceiros Conteudistas** | Ranking dos parceiros (volume, YoY, MoM, alcance, perfil, servidores públicos), volume × crescimento, concentração ao longo dos anos, perfil do público e penetração regional por parceiro, detalhe de cada parceiro conteudista (perfil dos alunos e eixos temáticos frente à Escola, servidores por esfera e instituições, avaliação dos cursos) com **exportação em PDF** (página de resumo e tabela de cursos com concluintes, posição na Escola e nota, para enviar ao parceiro) |
| **Esplanada** | Servidores do Poder Executivo Federal: adesão por órgão (servidores com matrícula ÷ servidores no SIAPE), maior e menor adesão, adesão por natureza do órgão e por pasta, cursos e temáticas mais e menos procurados (índice de preferência vs a Escola), perfil, participação mensal e detalhe de cada órgão |
| **Perfil do público** | Pirâmide etária, cor/raça × Censo 2022, conclusão por grupo (equidade), servidores, deficiência, fidelização |
| **Geografia e alcance** | Mapas por UF e município, alunos por 100 mil habitantes, quintis de PIB, porte, **acesso digital dos municípios** (Censo Escolar/INEP), oportunidades por município |
| **Pontos de atenção** | Verificações automáticas: problemas de qualidade da base (dias sem registro, campos vazios, datas incoerentes, cadastros divergentes, colisões de códigos) e oportunidades (conclusão baixa, equidade, estados e municípios com baixa penetração, quedas, retenção), com prioridade, recomendação e relatório para e-mail |
| **Efeito de campanhas** | Linha de base por dia da semana, teste placebo e participação no total |
| **Consulta SQL** / **Sobre os dados** | SQL livre somente leitura (uma consulta `SELECT` por vez, até 100 mil linhas e 60 s); fontes, botão **Atualizar agora** (se os dados ainda não foram atualizados no dia), histórico de cargas, qualidade e dias anômalos |

Todos os gráficos têm o botão **Como ler**, com a metodologia e a interpretação. Os filtros globais (período,
ano, eixo, temática, conteudista, curso, região, UF, sexo, faixa etária, cor/raça, vínculo, esfera) valem
para todas as páginas.

## Começando

### Em contêiner (Docker): o modo de uso

```bash
git clone <url-do-repositório> bi-evg && cd bi-evg
cp tabelas/campanhas.exemplo.csv config/campanhas.csv
docker compose up -d --build                   # http://127.0.0.1:8501 (1ª carga automática, ~25 min)
```

Um contêiner só, endurecido (sem privilégios, somente leitura, sem *capabilities*): o painel já traz cabeçalhos de
segurança, limites por IP e senha opcional, e faz a **carga diária a partir das 07:00** sozinho (ou ao ser ligado, se estava desligado). Roteiro completo, HTTPS e
senha em **[docs/CONTAINER.md](docs/CONTAINER.md)**; controles e verificações em
**[docs/SEGURANCA.md](docs/SEGURANCA.md)**.

### Sem contêiner (desenvolvimento)

```bash
python -m venv .venv
source .venv/bin/activate                      # Windows: .venv\Scripts\activate
python -m pip install -r requirements-dev.txt
cp tabelas/campanhas.exemplo.csv config/campanhas.csv
python bi/atualizar.py                         # carga: baixa ~1,6 GB e processa ~25 milhões de matrículas
python -m streamlit run bi/app.py              # http://localhost:8501
```

Atalhos em `scripts/windows/` (`abrir_painel.bat`, `atualizar.bat`) e `scripts/linux/`. Sem contêiner não há
carga automática: rode `atualizar` quando quiser dados novos. Detalhes em **[docs/OPERACAO.md](docs/OPERACAO.md)**.

## Como funciona

```
dados abertos EVG (ZIP diário) ─┐
catálogo de cursos (API Enap) ──┼─► bi/atualizar.py ─► data/evg.duckdb ─► painel Streamlit (bi/app.py)
IBGE (população, PIB, Censo) ───┘     (troca atômica: a base só muda se tudo der certo)
```

- **DuckDB** guarda a base num arquivo único e responde agregações sobre dezenas de milhões de linhas em
  frações de segundo, então todos os filtros são combináveis sem tabelas pré-agregadas.
- **Streamlit + Altair** desenham o painel, com o tema e a identidade visual da Escola Virtual.Gov.
- Detalhes em **[docs/ARQUITETURA.md](docs/ARQUITETURA.md)**.

## Documentação

| Documento | Conteúdo |
|---|---|
| [docs/METODOLOGIA.md](docs/METODOLOGIA.md) | Definição de todos os indicadores, testes estatísticos e limitações |
| [docs/DICIONARIO_DE_DADOS.md](docs/DICIONARIO_DE_DADOS.md) | Tabelas e colunas da base |
| [docs/ARQUITETURA.md](docs/ARQUITETURA.md) | Fluxo de dados, módulos e decisões de projeto |
| [docs/CONTAINER.md](docs/CONTAINER.md) | Execução com Docker: variáveis, senha, HTTPS, operação, atualização da imagem |
| [docs/OPERACAO.md](docs/OPERACAO.md) | Uso sem contêiner (desenvolvimento), comandos da carga e solução de problemas |
| [docs/SEGURANCA.md](docs/SEGURANCA.md) | Modelo de ameaças, controles, LGPD, varreduras, riscos residuais, endereços externos e licenças |
| [docs/DECISOES.md](docs/DECISOES.md) | Registro de decisões de dados e de produto |
| [docs/CHANGELOG.md](docs/CHANGELOG.md) | Histórico de versões |
| [.github/SECURITY.md](.github/SECURITY.md) | Como relatar uma vulnerabilidade |
| [.github/CONTRIBUTING.md](.github/CONTRIBUTING.md) | Como contribuir e convenções do código |

## Testes

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Os testes **não precisam da base real nem de internet**: `tests/sintetico.py` gera um conjunto de dados no
formato oficial, com os casos difíceis encontrados na base real (linhas malformadas, grafias antigas de
municípios, curso fora do catálogo, dia parcial...). Sobre ele roda o pipeline real e todas as páginas, sob
vários filtros. Os testes verificam:

- contagens contra valores conhecidos e consistência entre o SQL dos filtros e o pandas;
- troca atômica: uma carga com falha não destrói a base;
- download com retomada, uso do ETag e coleta do IBGE e do catálogo (com a rede simulada);
- o método de campanhas com efeitos conhecidos;
- que todo gráfico tem texto explicativo e renderiza sem erro no Vega.

A integração contínua (`.github/workflows/testes.yml`) roda tudo em Linux e Windows.

## Estrutura

```
bi/
  app.py               entrada do painel (tema, navegação, filtros)
  app_pages/           uma página por arquivo
  nucleo.py            consultas, filtros, indicadores, formatação, gráficos e mapas
  explicacoes.py       textos do botão "Como ler"
  campanha.py          método de efeito de campanhas
  atualizar.py         pipeline diário
  ibge.py, catalogo.py coleta dos dados de referência
  inep.py, siape.py    acesso digital (Censo Escolar) e servidores federais por órgão (SIAPE)
  config.py            caminhos e modo offline (variáveis de ambiente)
  seguranca.py         conexões blindadas ao banco, SQL livre com limites, CSV e textos seguros
  rede.py              downloads só HTTPS/.gov.br, com tetos de tamanho e extração de ZIP protegida
  agendador.py         carga diária no contêiner (sem cron)
  servidor.py          entrada do contêiner: painel + proteção HTTP + agendador, num processo
  protecao_http.py     cabeçalhos de segurança, limites por IP e senha opcional (sem proxy à parte)
  assets/, static/     logotipos, ícone e fonte Georama servida localmente
tabelas/               tabelas de apoio editáveis (versionadas): padronização de conteudistas, órgãos do SIAPE,
                       modelo de campanhas
config/                configuração local, não versionada: campanhas.csv e usuarios.txt (senha opcional)
data/                  base DuckDB, downloads e logs (não versionada)
docker/                Dockerfile, .dockerignore e lock de dependências com hash
compose.yaml           o contêiner (docker compose up -d --build)
docs/                  documentação e histórico de versões
tests/                 testes automatizados e gerador de dados sintéticos
scripts/               windows/ e linux/ (atalhos sem contêiner) e verificar_paginas.py (páginas na base real)
.streamlit/config.toml tema visual e opções de segurança do servidor
.github/               integração contínua, modelos de issue, CONTRIBUTING e SECURITY
.claude/               orientação (CLAUDE.md) e roteiros para sessões do Claude Code
```

## Fontes de dados

- **Matrículas**: `https://dadosaberto.evg.gov.br/AAAAMMDD_escolavirtual_dadosabertos_matriculas_utf8.rar`
  (apesar da extensão, é um ZIP com um CSV separado por `|`; snapshot completo diário; códigos anonimizados).
- **Catálogo de cursos**: `https://api-evg.enap.gov.br/v1/cursos/exportar/csv` e a API `v1/cursos`.
- **IBGE**: API de Localidades, SIDRA (tabelas 6579, 4714, 9605 e 5938) e API de Malhas.
- **INEP**: Microdados do Censo Escolar (`download.inep.gov.br`), para o acesso digital dos municípios.
- **SIAPE**: cadastro de servidores do Portal da Transparência, agregado por órgão (o arquivo bruto é apagado).

## Licença

Código sob a [licença MIT](LICENSE). Os dados pertencem às suas fontes (Escola Virtual.Gov/Enap e IBGE), e a
marca da Escola Virtual.Gov pertence aos seus titulares.
