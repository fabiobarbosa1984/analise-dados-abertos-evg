# Metodologia

Este documento reúne as definições de todos os indicadores do painel. As mesmas explicações, de forma
resumida, aparecem no botão **Como ler** de cada gráfico (texto em `bi/explicacoes.py`).

## Convenções gerais

- **Período**: filtra pela data da inscrição (`dia_matricula`). O arquivo de dados abertos é gerado de
  madrugada, então o dia corrente está incompleto: o último dia analisado é sempre o **último dia completo**.
- **Opções de período**: últimos 7, 30 ou 90 dias, mês atual (do dia 1º ao último dia completo), últimos 12 meses
  (padrão), ano atual, por ano, personalizado e todo o histórico.
- **Período anterior**: mesma duração, imediatamente antes. **Ano anterior**: mesmas datas, um ano antes.
  Para "últimos 12 meses", as duas comparações coincidem.
- **Grupos incompletos**: em séries mensais/semanais, o primeiro grupo é omitido se o período começa no meio
  dele (evita "quedas" falsas); o grupo corrente é sinalizado como incompleto.
- **Pessoas** = `codigo_pessoa` distintos. **Matrículas** = linhas (uma pessoa pode ter várias).
- Variações de quantidades são relativas (%); variações de percentuais são em **pontos percentuais (p.p.)**.

## Resultados

| Indicador | Definição |
|---|---|
| Matrículas | Inscrições feitas no período |
| Pessoas | Pessoas distintas com inscrição no período |
| Novos alunos | Matrículas que foram a **primeira** da pessoa na história da Escola (`ordem_pessoa = 1`) |
| Concluídas | Matrículas do período cuja situação atual é "Concluída" |
| Taxa de conclusão | Concluídas ÷ matrículas **encerradas** (concluídas + desistentes + reprovadas + trancadas). As em andamento ficam fora, porque ainda podem terminar de qualquer jeito |
| Cursos procurados | Cursos com ao menos uma matrícula no período |
| Concluintes | Pessoas distintas com ao menos uma matrícula do período já concluída (cresce nas cargas seguintes enquanto houver matrículas em andamento) |
| Municípios alcançados | Municípios (código IBGE da residência informada) com ao menos um aluno no período |

> A taxa de conclusão de inscrições recentes tende a mudar, pois parte das turmas ainda está aberta.

## Inclusão e alcance

| Indicador | Definição |
|---|---|
| % mulheres | Pessoas do sexo feminino ÷ pessoas que informaram feminino ou masculino |
| % pretos e pardos | Pessoas pretas ou pardas ÷ pessoas que declararam cor/raça (Branca, Preta, Parda, Amarela, Indígena) |
| Índice de representatividade | (% do grupo entre os alunos ÷ % do grupo na população do Censo 2022) × 100. 100 = proporcional |
| Alunos por 100 mil hab. (penetração) | Pessoas distintas com UF informada ÷ população estimada (IBGE) × 100.000 |
| Índice de alcance (região/UF) | Penetração do recorte ÷ penetração do Brasil (1,00 = média) |
| Municípios alcançados | Municípios com ao menos um aluno no período ÷ total de municípios (das UFs filtradas) |
| % alunos do interior | Alunos com município identificado fora das 27 capitais ÷ alunos com município identificado |
| Quintil de PIB per capita | Municípios ordenados pelo PIB per capita e divididos em 5 grupos com o mesmo nº de municípios (Q1 = mais pobres) |
| Porte do município | Faixas de população: até 20 mil, 20–100 mil, 100–500 mil, mais de 500 mil |

**Fontes do IBGE:** população estimada mais recente (SIDRA 6579), Censo 2022 (SIDRA 4714 e 9605),
PIB dos municípios mais recente (SIDRA 5938). O PIB per capita é aproximado: PIB do último ano ÷ população
do Censo 2022.

**Cuidados:** cerca de 1 em cada 4 alunos não declara cor/raça; a população geral é uma referência ampla
(o público-alvo principal, servidores públicos, pode ter composição diferente).

## Comparações YoY e MoM

Janelas fixas, ancoradas no **último dia completo** da base (independentes do período da barra lateral; os
demais filtros valem):

| Janela | Atual | MoM | YoY |
|---|---|---|---|
| Mês corrente até o dia D | dias 1..D do mês | dias 1..D do mês anterior | dias 1..D do mesmo mês, ano anterior |
| Último mês fechado | mês inteiro | mês anterior inteiro | mesmo mês, ano anterior |
| Acumulado no ano (YTD) | 01/01..D | — | 01/01..D do ano anterior |
| Últimos 12 meses | 365 dias até D | — | 365 dias anteriores |

- "Mesma data no mês anterior" é limitada ao fim do mês (31/03 → 28/02 ou 29/02); 29/02 no ano anterior vira 28/02.
- Se D é o último dia do mês, a janela "mês corrente" não aparece (seria igual ao mês fechado).
- Contagens variam em %; a taxa de conclusão varia em pontos percentuais. Base zero não gera variação
  (aparece vazia, e não como +∞).
- O gráfico mensal mostra os últimos 24 meses fechados (o mês corrente, incompleto, fica de fora).
- **YoY** neutraliza a sazonalidade do ano e é a comparação mais robusta; **MoM** reage mais rápido, mas
  mistura sazonalidade e número de dias úteis.
- Nos rankings (cursos e conteudistas): **YoY** = período filtrado vs mesmas datas do ano anterior;
  **MoM/YoY do mês** = último mês fechado vs mês anterior / mesmo mês do ano anterior.

## Parceiros Conteudistas

Na interface e no PDF, as instituições que produzem os cursos são chamadas de **Parceiro Conteudista**; no código e
na base, a coluna continua `conteudista`.

**Tratamentos na carga** (`bi/atualizar.py`, função `tratar_conteudistas`), aplicados a cada atualização e no
`--reprocessar`:

1. **Padronização de grafias** pelo arquivo `tabelas/conteudistas_padronizacao.csv` (colunas `de;para`, versionado). Hoje
   unifica FUNDACENTRO, Enap/Fundação Enap, Previdência Social, Receita Federal, SPU e Casa Civil/Presidência da
   República. Para unificar outra instituição, acrescente uma linha e rode `docker compose exec bi-evg python bi/atualizar.py --reprocessar`.
2. **Enap com parceiro**: em curso que tem a Enap e outro conteudista, as matrículas atribuídas à Enap passam ao
   parceiro (com mais de um parceiro, ao de mais matrículas no curso). A Enap só fica como conteudista nos cursos
   em que é a única.

O nome original de cada matrícula fica na coluna `conteudista_original`.

- O conteudista vem da coluna `conteudista` da base de matrículas, então cobre todos os cursos (inclusive os
  fora do catálogo). "Cursos de parceiros" = conteudista diferente de "Enap - Escola Nacional de Administração
  Pública".
- **Novos parceiros**: conteudistas cuja primeira matrícula na história da Escola caiu no período.
- **Perfil do público** (mulheres, pretos e pardos, interior, Norte/Nordeste, municípios dos dois quintis de
  menor PIB per capita, novos alunos, conclusão): calculado sobre as matrículas, entre quem informou o atributo.
  O mapa de calor mostra a diferença em p.p. frente à plataforma no mesmo recorte.
- **Servidores públicos** = matrículas com `vinculo = 'Servidor público'` (instituição, poder ou esfera informados)
  ÷ todas as matrículas; **Executivo Federal** = matrículas com esfera federal e poder executivo ÷ todas as
  matrículas (mesma definição da página Esplanada). O vínculo é autodeclarado e opcional, então as duas taxas são um
  piso. Aparecem no ranking, no mapa de calor ("Servidores"), no gráfico *Quem são os alunos* e no PDF.
- **Servidores por esfera** (detalhe): matrículas de servidores do parceiro por esfera ÷ matrículas de servidores do
  parceiro, frente à mesma divisão na Escola; **instituições**: as 10 instituições informadas com mais matrículas
  de servidores do parceiro, com a fatia sobre o total de servidores dele.
- **Índice de representatividade regional** = (fatia dos alunos do conteudista na região ÷ fatia da população
  brasileira na região) × 100, contando pessoas distintas. 100 = proporcional à população.
- **Alunos por 100 mil habitantes** = pessoas distintas com UF informada ÷ população do recorte × 100 mil.
- **Detalhe do conteudista**:
  - *Quem são os alunos*: os mesmos sete indicadores do PDF (abaixo, inclusive servidores públicos e Executivo Federal), frente à média da Escola no mesmo recorte;
    diferença em p.p.
  - *Principais eixos temáticos*: matrículas do período em cursos de cada eixo do catálogo ÷ matrículas do
    conteudista em cursos do catálogo (cursos fora do catálogo não têm eixo e ficam de fora; a fatia deles é
    informada). Um curso pode ter até quatro eixos, então as fatias somam mais de 100%. A referência é a mesma
    conta para a Escola inteira, com os mesmos filtros.
  - *Avaliação dos cursos*: média de todas as avaliações dos cursos do conteudista com matrícula no período
    (média de cada curso ponderada pelo número de avaliações; cada curso do catálogo conta uma vez), frente à
    mesma média sobre todo o catálogo, sem filtros. As notas são acumuladas desde o lançamento do curso e têm
    forte efeito teto (ver Catálogo de cursos): diferenças de poucos centésimos não são relevantes.
- Ordenações por taxa ou variação exigem ao menos 500 matrículas no período; o gráfico volume × crescimento
  exige ao menos 100 matrículas no mesmo período do ano anterior.

### Relatório em PDF do conteudista

Botão **Exportar PDF** no detalhe do conteudista. Uma página A4 de resumo e, no fim, a tabela de cursos, para
enviar ao parceiro; respeita todos os filtros
da barra lateral (listados no rodapé, com a data de geração e a fonte: Portal Em Números - Dados Abertos).

- **Frase de abertura**: matrículas, fatia do total da Escola no recorte, pessoas, municípios e conclusões. A
  **posição no ranking** só aparece entre os 10 primeiros, e o **crescimento** só quando o YoY é positivo (o
  documento é de reconhecimento; os números completos, inclusive quedas, estão nos indicadores).
- **Indicadores**: matrículas (com YoY do período), pessoas distintas (e % das matrículas que foram a primeira da
  pessoa na Escola), conclusões das matrículas do período (com a taxa de conclusão frente à da Escola) e municípios.
- **Matrículas por mês**: 24 últimos meses fechados; os 12 mais recentes em cor cheia, para comparar com o ano
  anterior.
- **Cursos mais procurados**: 8 maiores do período e o que sobra em uma linha.
- **Alcance por UF**: alunos distintos por 100 mil habitantes (IBGE); escala limitada ao 2º maior valor quando o
  maior é 1,6 vez maior (o DF costuma ser), indicado com "+" na legenda.
- **Quem são os alunos**: servidores públicos, Executivo Federal, mulheres, pretos e pardos, interior, Norte/Nordeste e municípios dos dois quintis de
  menor PIB per capita, frente à média da Escola no mesmo recorte.
- **Trajetória**: matrículas, pessoas e conclusões desde a primeira matrícula, sem o filtro de período (os demais
  filtros valem).
- **Cursos do parceiro conteudista** (páginas seguintes): todos os cursos do parceiro no catálogo atual ou com
  matrícula no período, em ordem de concluintes.
  - **Lançamento**: data do catálogo; sem ela, a da 1ª matrícula (marcada com *). O catálogo e a API pública não
    informam data de atualização.
  - **Concluintes**: pessoas distintas que concluíram o curso, entre as matrículas do período e dos filtros.
  - **Posição na Escola**: lugar do curso entre todos os cursos da Escola com matrícula no mesmo recorte, pelo
    número de concluintes; os filtros de conteúdo (parceiro, curso, temática, eixo) não valem aqui, para comparar
    com a Escola inteira. Empates dividem a posição; sem concluintes, sem posição.
  - **Nota**: média das avaliações dos alunos no catálogo (1 a 5); sem avaliações, "—".
  - Cursos antigos, fora do catálogo e sem matrícula no período, ficam de fora; a nota da tabela informa quantos.

## Esplanada (Executivo Federal)

- **Público**: matrículas com esfera "Federal" e poder "Executivo" informados no cadastro do aluno.
- **Servidores por órgão**: cadastro do SIAPE no Portal da Transparência (mês mais recente publicado), contando
  pessoas distintas por órgão de exercício, sem vínculos temporários, residentes e Mais Médicos e sem quem está em
  exercício fora do Executivo Federal (estados, municípios, Judiciário, Legislativo, MP, ex-territórios). Polícia
  Federal, PRF, Banco Central e estatais não estão no SIAPE publicado e ficam sem adesão.
- **Correspondência** instituição → órgão (`bi/siape.py`): nome normalizado idêntico; senão, semelhança de palavras
  comparadas pelo começo (≥ 0,75 e sem empate próximo); casos especiais em `tabelas/orgaos_correspondencia.csv` (unidades
  internas como Receita Federal e Tesouro somam no Ministério da Fazenda; órgãos da Presidência, na Presidência).
- **Adesão** = servidores distintos com matrícula no período ÷ servidores do órgão. Rankings de adesão só com órgãos
  de 100 servidores ou mais. **Pasta** = órgão superior no SIAPE (ministério de vinculação). **Natureza** pelo nome:
  ministérios e Presidência, agências reguladoras, universidades e institutos federais, demais autarquias e fundações.
- **Índice de preferência** de um curso ou temática = fatia nas matrículas do Executivo Federal ÷ fatia na Escola.
- Limitação: a instituição é autodeclarada no cadastro e pode estar desatualizada.

## Acesso digital dos municípios

Proxy da infraestrutura digital local a partir dos **Microdados do Censo Escolar (INEP)**, ano mais recente: entre as
escolas **municipais e estaduais em funcionamento** de cada município, a fração dos alunos (ponderação pelas
matrículas da educação básica) em escolas com internet para uso dos alunos, banda larga, computadores/notebooks/
tablets para alunos e laboratório de informática. **Índice** = média das quatro frações × 100; **faixas** = quintis
de municípios (1.114 em cada). Aparece como filtro global ("Acesso digital do município"), em Geografia (alcance
por faixa, UF × índice, mapa municipal), no Sumário, no Perfil do público (conclusão por faixa), na Análise de curso
e em Pontos de atenção (alerta se o alcance na faixa mais baixa for menos de 80% do da mais alta; prioridade alta
abaixo de 50%). Mede a escola pública, não o domicílio: é um indicador de contexto.

## Pontos de atenção

Verificações automáticas em `bi/atencao.py` (uma função por ponto). **Qualidade dos dados** olha a base inteira,
sem filtros; **oportunidades** usam o período e os filtros da barra lateral, salvo indicação.

| Verificação | Regra | Prioridade |
|---|---|---|
| Atualização da base | arquivo com mais de 2 dias, ou carga com menos linhas que a anterior | alta |
| Dias sem registro | dia com < 15% da média dos 4 mesmos dias da semana anteriores (média ≥ 200), últimos ~2 anos | média se houver nos últimos 90 dias |
| Campos não informados | % de matrículas dos últimos 12 meses sem cor/raça, UF, município IBGE, idade (14–100), sexo, deficiência, esfera | média se cor/raça ≥ 15% ou UF ≥ 10% |
| Datas futuras | matrícula com data posterior ao arquivo (datas de turma e de inscrição não são verificadas: turmas não são objeto de recomendação) | média |
| Cursos com mais de um conteudista | mesmo código de curso com conteudistas diferentes | média |
| Conteudistas com grafias diferentes | semelhança de Jaccard entre palavras (sem acentos e preposições) ≥ 0,6, ou palavras de um contidas nas do outro | média |
| Códigos repetidos | códigos de matrícula repetidos, comparados às colisões esperadas por acaso (n² ÷ 2·16^d); pessoas com sexo ou cor/raça divergentes | informativo |
| Inscrições repetidas | mesma pessoa, curso e dia | informativo |
| Horário ausente | anos com > 50% das matrículas às 00:00:00 | informativo |
| Cursos com mais de um nome; carga horária ausente; fora do catálogo | contagens diretas | informativo |
| Conclusão baixa | cursos com ≥ 100 matrículas encerradas, no quartil superior de volume (e ≥ 200) e no inferior de conclusão; ganho = conclusões a mais se chegassem à média | alta se ≥ 3 cursos |
| Equidade | conclusão de mulheres − homens e de pretos/pardos − brancos ≤ −3 p.p. | alta se ≤ −5 p.p. |
| Estados com baixa penetração | alunos por 100 mil hab. < 70% da média nacional | alta se ≥ 3 UFs |
| Municípios grandes | ≥ 50 mil hab. e penetração < 50% da média da UF; potencial = alunos a mais na média da UF (na página Geografia, coluna "Inclusão de alunos") | média |
| Quedas | cursos com ≥ 500 matrículas no ano anterior e YoY ≤ −30%; conteudistas com ≥ 2 mil e YoY ≤ −20% | média |
| Retenção | novos alunos de 12 a 24 meses atrás que fizeram um 2º curso em até 12 meses (toda a plataforma) | média se < 35%; ok se ≥ 50% |
| Avaliação | cursos com ≥ 50 avaliações e nota < min(4,5; mediana − 0,3) | média se > 5 mil matrículas |
| Catálogo com pouca procura | cursos do catálogo com menos de max(10, dias do período ÷ 10) matrículas (só sem filtros) | informativo |
| Concentração | 10 maiores cursos com ≥ 35% das matrículas | informativo |

Uma verificação que falhe não derruba a página: ela aparece em "Verificações que não puderam ser executadas".

## Tendências e destaques

Para cada item (curso, temática, conteudista ou UF):

1. **Janela recente**: os últimos *N* dias até o fim do período (7, 14, 30 ou 90).
2. **Base**: as 52 semanas anteriores à janela (ou desde a primeira matrícula do item, se for mais novo).
3. **Esperado** = média semanal na base × semanas da janela.
4. **z** = (observado − esperado) ÷ (√semanas × desvio-padrão semanal na base). A variância usada é no mínimo
   a de Poisson (= média), para itens muito estáveis não gerarem alarmes por diferenças mínimas.
5. **Classificação**: "acima da média" exige z ≥ limite **e** variação ≥ limite mínimo; "abaixo" o simétrico.
   Sensibilidade alta / normal / baixa = (z 2,0 e 20%) / (2,5 e 30%) / (3,5 e 50%).
6. **Novos**: itens com menos de 4 semanas de histórico. **Sem matrículas na janela**: itens com procura
   regular (média semanal acima do mínimo) e zero matrículas na janela (só para janelas de 14 dias ou mais).

### Os 10 cursos mais procurados ao longo do tempo

Os 10 cursos com mais matrículas no horizonte escolhido (12, 24 ou 36 meses, ou toda a história), que termina no
último mês fechado até a data de referência; o mês corrente, incompleto, fica de fora. Os filtros da barra lateral
valem, exceto o período. Na escala "por curso", o mapa de calor mostra cada mês como % do maior mês do curso.

## Análise de curso

Os filtros de curso, temática, conteudista e eixo só restringem a lista de cursos; os de perfil e território valem
para os números. Cálculos em `bi/analise_curso.py`.

| Indicador | Regra |
|---|---|
| Lançamento | data do catálogo oficial; sem ela, a 1ª matrícula na base |
| Posição no ranking | entre os cursos com matrícula no período (com os filtros de perfil e território) |
| Meses de maior e menor procura | meses completos desde o lançamento: sem o mês da 1ª matrícula e sem o mês corrente; meses sem matrícula contam como zero; empate fica com o mais recente |
| Dia recorde e picos | dias com mais matrículas; "vezes o normal" = dia ÷ média diária das 4 semanas anteriores (dias sem matrícula = 0) |
| Picos do gráfico diário | os 5 maiores, separados por pelo menos 1/15 do período (um evento de vários dias conta uma vez) |
| Maior intervalo sem matrículas | maior sequência de dias sem matrícula entre a 1ª matrícula e o último dia da base |
| Sazonalidade | só anos completos (jan–dez): mês ÷ média mensal do ano × 100; média entre os anos (100 = mês típico) |
| Dias e horários | matrículas com horário 00:00:00 ficam de fora (sem hora registrada, comum até 2018) |
| Perfil e distribuições | matrículas do período; curso × plataforma com os mesmos filtros; percentuais sobre quem informou |
| Conclusão por grupo | grupos com ao menos 30 matrículas encerradas no período |
| Trajetória | toda a história, sem filtros, a partir da 1ª matrícula da pessoa no curso; "outro curso em até 12 meses" só para quem começou há mais de 12 meses |

## Efeito de campanhas

1. **Esperado sem campanha**: para cada dia da campanha, a média do **mesmo dia da semana** nas *k*
   semanas anteriores ao início (padrão 4). Respeita o padrão semanal.
2. **Efeito** = real − esperado; **lift** = real ÷ esperado − 1.
3. **Teste placebo**: o mesmo cálculo é repetido em janelas comuns de mesmo tamanho nos 2 anos anteriores
   (passo semanal, preservando dias da semana), excluindo outras campanhas cadastradas. A **chance de ser
   acaso** é a fração dessas janelas com lift igual ou maior que o da campanha.
   - ≤ 5%: efeito provável; 5–15%: indício fraco; > 15%: não distinguível de variação normal.
4. **Participação no total**: para recortes (um curso, uma UF...), compara a fatia do alvo no total da
   plataforma antes × durante, descontando movimentos gerais (sazonalidade).
5. **Pós-campanha**: compara os dias seguintes com o esperado (mesma base pré-campanha, com os dias da
   semana do próprio pós-campanha), para ver se o efeito persiste ou se houve só antecipação.

**Alvos e gráficos:** uma campanha pode ter vários alvos do mesmo tipo (ex.: os cursos de uma trilha,
separados por `|` no arquivo). Nas séries do painel, cada campanha só é desenhada onde diz respeito ao que o
gráfico mostra: campanhas da plataforma inteira aparecem sempre; as de curso aparecem na análise daquele curso
ou quando os filtros incluem o curso, sua temática ou seu conteudista; as de temática, conteudista, UF e região,
quando o filtro ou o curso coincide. No teste placebo, só ficam de fora as janelas de outras campanhas que
atingem o mesmo alvo (ou a plataforma inteira).

**Limitações:** é uma análise observacional. Abertura de turmas, fim de prazos, outras ações simultâneas e
indisponibilidade da plataforma também movem a série. Cadastre todas as campanhas e consulte os
*dias anômalos* na página "Sobre os dados".

## Catálogo de cursos

- A base de matrículas usa códigos de curso anonimizados; a ligação com o catálogo é feita pelo **nome
  normalizado** (minúsculas, sem acentos nem pontuação). Casamento aproximado foi testado e descartado por
  gerar falsos pares (ex.: a versão em espanhol de outro curso).
- Cerca de 90% das matrículas históricas e 96% das recentes ligam-se ao catálogo; as demais são de
  programas exclusivos ou cursos retirados da vitrine ("fora do catálogo").
- **Avaliação média**: vem da API pública da Escola e reflete todas as avaliações do curso. Tem forte efeito
  teto (mediana 4,9 de 5); notas 0 com 0 avaliações são tratadas como vazias.

## Qualidade dos dados

- Linhas malformadas do CSV são descartadas e contadas (`historico_cargas.linhas_rejeitadas`); se mais de 5%
  das linhas forem perdidas a carga é abortada e a base anterior mantida.
- Municípios são ligados ao IBGE por nome + UF, com apelidos para grafias antigas (Açu → Assú, Arês → Arez,
  São Luiz → São Luiz do Anauá, Governador Edison Lobão → Ribeirãozinho do Maranhão).
- **Dias anômalos**: dias com menos de 15% das matrículas esperadas para aquele dia da semana (média das 4
  semanas anteriores).

## Exportações e Consulta SQL

- **CSV exportado** (botões "Baixar CSV"): separador `;`, vírgula decimal, UTF-8 com BOM (abre direto no Excel
  brasileiro). Textos que começam com `=`, `+`, `-` ou `@` ganham um apóstrofo na frente para o Excel não os
  executar como fórmula; números negativos não são alterados. Ver [SEGURANCA.md](SEGURANCA.md).
- **Consulta SQL**: uma instrução de leitura (`SELECT`, `WITH ... SELECT`, `DESCRIBE`, `EXPLAIN`) por vez. O
  resultado mostra no máximo **100 mil linhas** (com aviso quando há mais; para totais, agregue na própria
  consulta); a consulta é interrompida após **60 segundos** e usa até 2 GB de memória. Funções que revelam a
  configuração do servidor não estão disponíveis.
