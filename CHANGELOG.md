# Histórico de versões

O formato segue [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa
[versionamento semântico](https://semver.org/lang/pt-BR/).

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
