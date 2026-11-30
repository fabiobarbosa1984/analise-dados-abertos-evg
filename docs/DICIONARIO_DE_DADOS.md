# Dicionário de dados

Base analítica: `data/evg.duckdb` (DuckDB). Todas as tabelas são recriadas pela atualização diária, exceto
`historico_cargas` e `historico_situacao`, que acumulam uma linha (ou grupo de linhas) por carga.

> Os códigos `cod_matricula`, `cod_curso`, `cod_turma` e `codigo_pessoa` são **hashes anonimizados** pela
> própria Escola Virtual.Gov. Eles permitem contar e ligar registros, mas não identificam pessoas.

## `matriculas`: uma linha por matrícula

### Colunas da fonte (dados abertos EVG, tipadas)

| Coluna | Tipo | Descrição |
|---|---|---|
| `cod_matricula` | VARCHAR | Identificador anonimizado da matrícula |
| `dt_matricula` | TIMESTAMP | Data e hora da inscrição |
| `dia_matricula` | DATE | Data da inscrição (derivada de `dt_matricula`; base de todos os filtros de período) |
| `cod_curso` / `nome_curso` | VARCHAR | Curso (código anonimizado e nome) |
| `cod_turma` / `nome_turma` | VARCHAR | Turma (oferta) do curso |
| `modalidade_turma` | VARCHAR | Modalidade (hoje sempre "A distância") |
| `carga_horaria` | DOUBLE | Carga horária do curso, em horas |
| `dt_inicio_insc` / `dt_fim_insc` | DATE | Período de inscrições da turma |
| `dt_inicio` / `dt_fim` | TIMESTAMP | Início do acesso e prazo final do aluno na turma |
| `conteudista` | VARCHAR | Instituição responsável pelo conteúdo, **tratada**: grafias padronizadas e, em curso com a Enap e um parceiro, o parceiro (ver METODOLOGIA) |
| `conteudista_original` | VARCHAR | Conteudista como veio no arquivo de dados abertos |
| `tematica` | VARCHAR | Temática (classificação da base de matrículas) |
| `sit_matricula` | VARCHAR | Situação como vem na origem (`Concluida`, `Desistente`, `Reprovado`, `Trancada`, `Não Concluído`) |
| `codigo_pessoa` | VARCHAR | Identificador anonimizado da pessoa |
| `sexo` | VARCHAR | `feminino`, `masculino` ou `outro` |
| `idade` | SMALLINT | Idade informada (valores fora de 14–100 são tratados como não informados nas análises) |
| `deficiencia` | VARCHAR | `Nenhuma` ou tipos separados por vírgula (`Física, Sensorial`...) |
| `raca` | VARCHAR | `Branca`, `Parda`, `Preta`, `Amarela`, `Indigena`, `Não quero informar` ou vazio |
| `nacionalidade` | VARCHAR | Código do país (`BR`, `AO`, `VE`...) |
| `uf_pessoa` / `municipio_pessoa` | VARCHAR | UF e município de residência informados |
| `instituicao` / `poder` / `esfera` | VARCHAR | Vínculo de servidor público (vazios para quem não informou) |
| `uf_servidor` / `municipio_servidor` | VARCHAR | Local de lotação do servidor |

### Colunas analíticas (criadas pelo pipeline)

| Coluna | Tipo | Regra |
|---|---|---|
| `ano`, `mes` | SMALLINT, DATE | Ano e 1º dia do mês da matrícula |
| `hora`, `dia_semana` | TINYINT | Hora (0–23) e dia da semana ISO (1 = segunda … 7 = domingo) |
| `faixa_etaria` | VARCHAR | `14 a 17`, `18 a 24`, `25 a 34`, `35 a 44`, `45 a 54`, `55 a 64`, `65 ou mais`, `Não informada` |
| `situacao` | VARCHAR | Situação normalizada: `Concluída`, `Desistente`, `Reprovado`, `Trancada`, `Em andamento` (= "Não Concluído") |
| `concluiu` | BOOLEAN | `situacao = 'Concluída'` |
| `vinculo` | VARCHAR | `Servidor público` (instituição, poder ou esfera informados) ou `Sem vínculo informado` |
| `regiao` | VARCHAR | Região da UF de residência (`Não informada` sem UF) |
| `cod_ibge` | BIGINT | Código IBGE do município de residência (ligado pelo nome + UF; grafias antigas tratadas) |
| `porte_municipio` | VARCHAR | Porte populacional do município (`1. Até 20 mil` … `4. Mais de 500 mil`) |
| `quintil_pib_pc` | BIGINT | Quintil de PIB per capita do município (1 = 20% mais pobres … 5 = 20% mais ricos) |
| `faixa_digital` | VARCHAR | Faixa de acesso digital do município (`1. Muito baixo` … `5. Muito alto`; ver `acesso_digital_municipio`) |
| `ordem_pessoa` | BIGINT | Nº de ordem da matrícula na história da pessoa (1 = primeira matrícula = **novo aluno**) |

## `acesso_digital_municipio`: acesso digital das escolas públicas (Censo Escolar/INEP)

Escolas municipais e estaduais em funcionamento, por município (`cod_ibge`): `escolas`, `alunos` (matrículas da
educação básica), frações dos alunos em escolas com internet para alunos (`pct_internet_alunos`), banda larga
(`pct_banda_larga`), computador/notebook/tablet para alunos (`pct_computador_alunos`) e laboratório de informática
(`pct_laboratorio`); `indice_digital` (média das quatro × 100), `faixa_digital` (quintil) e `ano_censo`.

## `siape_orgao` e `orgao_correspondencia`: Executivo Federal (página Esplanada)

`siape_orgao`: um registro por órgão de exercício no SIAPE (`cod_org`, `orgao`, `orgao_superior`, `servidores`,
`referencia` = mês do cadastro, `tipo_orgao` = natureza). `orgao_correspondencia`: instituição informada na EVG →
`cod_org`, com o `metodo` (`nome`, `semelhanca`, `manual` ou `sem correspondência`).

## `dim_curso`: um registro por curso da base de matrículas

`cod_curso`, `nome_curso`, `tematica`, `conteudista` (valores da matrícula mais recente), `carga_horaria`,
`primeira_matricula`, `ultima_matricula`, `total_matriculas`, `turmas`.

## `catalogo`: catálogo oficial de cursos (API EVG/Enap)

| Coluna | Descrição |
|---|---|
| `id_catalogo` | ID público do curso |
| `nome` | Nome no catálogo |
| `eixos` / `eixos_lista` / `eixo_principal` | Eixos temáticos (texto original, lista e o primeiro da lista) |
| `competencia` | Competência associada (quando informada) |
| `certificador`, `conteudista_catalogo` | Instituições certificadora e conteudista |
| `carga_horaria_catalogo`, `disponibilidade_dias` | Carga horária e prazo para concluir |
| `tipo_oferta` | `Curso Aberto` ou `Curso Exclusivo` |
| `apresentacao`, `publico_alvo`, `conteudo` | Textos descritivos |
| `data_lancamento` | Data de lançamento |
| `idioma`, `avaliacao_media`, `avaliacoes` | Da API de cursos: idioma, nota média (1–5; vazia sem avaliações) e nº de avaliações |
| `url` | Página pública do curso (`https://www.escolavirtual.gov.br/cursos/<slug>`) |
| `chave_nome` | Nome normalizado (minúsculas, sem acentos/pontuação), usado na ligação |

## `curso_catalogo` e `cursos_completo`

- `curso_catalogo (cod_curso, id_catalogo)`: ligação entre o curso anonimizado da base de matrículas e o
  catálogo, pelo `chave_nome`. Nomes repetidos no catálogo ficam com o lançamento mais recente.
- `cursos_completo` (visão): `dim_curso` + campos do catálogo + `no_catalogo` (BOOLEAN). Cursos fora do
  catálogo têm `eixo_principal = '(fora do catálogo)'`.

## Tabelas do IBGE

| Tabela | Conteúdo |
|---|---|
| `ibge_municipio` | `cod_ibge`, `municipio`, `uf`, `uf_nome`, `regiao`, regiões intermediária/imediata, `populacao` (estimativa mais recente), `populacao_censo2022`, `pib_mil_reais`, `pib_per_capita` (PIB ÷ população do Censo 2022), `ano_populacao`, `ano_pib`, `quintil_pib_pc`, `porte`, `capital` |
| `ibge_uf` | Agregado por UF: `uf`, `uf_nome`, `regiao`, `cod_uf`, `populacao`, `populacao_censo2022`, `pib_per_capita`, `municipios` |
| `ibge_raca_uf` | População por cor ou raça e UF (Censo 2022): `uf`, `raca`, `populacao` |

## Histórico

| Tabela | Conteúdo |
|---|---|
| `historico_cargas` | Uma linha por arquivo carregado: `data_arquivo`, `etag`, `linhas`, `linhas_rejeitadas`, `max_dt_matricula`, `carregado_em` |
| `historico_situacao` | Contagem de matrículas por situação em cada carga (acompanha, por exemplo, as conclusões dia a dia) |
