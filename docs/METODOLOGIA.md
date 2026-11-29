# Metodologia

Este documento reúne as definições de todos os indicadores do painel. As mesmas explicações, de forma
resumida, aparecem no botão **Como ler** de cada gráfico (texto em `bi/explicacoes.py`).

## Convenções gerais

- **Período**: filtra pela data da inscrição (`dia_matricula`). O arquivo de dados abertos é gerado de
  madrugada, então o dia corrente está incompleto: o último dia analisado é sempre o **último dia completo**.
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

## Conteudistas

- O conteudista vem da coluna `conteudista` da base de matrículas, então cobre todos os cursos (inclusive os
  fora do catálogo). "Cursos de parceiros" = conteudista diferente de "Enap - Escola Nacional de Administração
  Pública".
- **Novos parceiros**: conteudistas cuja primeira matrícula na história da Escola caiu no período.
- **Perfil do público** (mulheres, pretos e pardos, interior, Norte/Nordeste, municípios dos dois quintis de
  menor PIB per capita, novos alunos, conclusão): calculado sobre as matrículas, entre quem informou o atributo.
  O mapa de calor mostra a diferença em p.p. frente à plataforma no mesmo recorte.
- **Índice de representatividade regional** = (fatia dos alunos do conteudista na região ÷ fatia da população
  brasileira na região) × 100, contando pessoas distintas. 100 = proporcional à população.
- **Alunos por 100 mil habitantes** = pessoas distintas com UF informada ÷ população do recorte × 100 mil.
- Ordenações por taxa ou variação exigem ao menos 500 matrículas no período; o gráfico volume × crescimento
  exige ao menos 100 matrículas no mesmo período do ano anterior.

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
