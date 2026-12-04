# Registro de decisões

Escolhas de dados e de produto, com o porquê, para que quem continuar o projeto (pessoa ou Claude) não as desfaça
sem querer. Mais recentes primeiro. Definições detalhadas dos indicadores ficam em [METODOLOGIA.md](METODOLOGIA.md).

## v1.11.0 · Parceiro Conteudista e servidores públicos (04/12/2026)

- **"Parceiro Conteudista" só no que o usuário lê**: a coluna e os nomes no código continuam `conteudista` (mudar a
  base quebraria campanhas cadastradas e consultas SQL salvas). Em títulos e rótulos, "Parceiro Conteudista"; no meio
  de frases, "parceiro conteudista".
- **Servidores sobre todas as matrículas**, não só sobre quem informou: o vínculo é opcional e "Sem vínculo
  informado" inclui quem não é servidor, então não há como separar "não informou" de "não é". A taxa é um piso.
- **Executivo Federal com a definição da Esplanada** (`esfera = 'Federal' AND poder = 'Executivo'`), para os números
  baterem entre as páginas.

## v1.10.0 · Carga recuperada e botão de atualização (03/12/2026)

- **"Atualizado no dia" = verificação bem-sucedida no dia**, com ou sem arquivo novo na fonte
  (`verificado_em` em `data/estado.json`). Se a fonte ainda não publicou o arquivo do dia, a verificação conta e o
  botão não fica liberado à toa.
- **Intervalo de 30 minutos entre tentativas pelo botão** e de 3 horas nas repetições automáticas: uma carga que
  falha no fim (ex.: "carga suspeita") consome ~20 minutos de máquina; repetir sem pausa sobrecarregaria o servidor.
- **`subprocess` em vez de `multiprocessing`** para a carga: o *spawn* do `multiprocessing` reexecuta o script
  principal, que no painel é o próprio app do Streamlit. Para reverter o botão, `BI_EVG_CARGA_PELO_PAINEL=0`.

## v1.8.1 · Raiz reorganizada e carga só no contêiner (02/12/2026)

- **Carga diária só no contêiner**: a tarefa agendada do Windows foi removida para não haver duas cargas sobre a
  mesma base. Fora do contêiner, a carga é manual (`scripts/windows/atualizar.bat`). Para voltar a agendar no
  Windows, o `agendar_atualizacao.ps1` está no histórico do Git (versão 1.7.0).
- **Raiz enxuta**: na raiz ficam só os arquivos que as ferramentas exigem ali (`README.md`, `LICENSE`,
  `pyproject.toml`, `requirements*.txt`, `compose.yaml`); o resto vai para pastas por assunto (`tabelas/`,
  `config/`, `docker/`, `scripts/`, `docs/`, `.github/`, `.claude/`). `tests/test_estrutura.py` cobra a regra e
  confere que caminhos no Dockerfile, atalhos e links da documentação existem.

## v1.8.0 · Um contêiner só (02/12/2026)

- **Simplicidade de implantação e operação**: uma imagem e um serviço são mais fáceis de implantar, monitorar e
  atualizar que três. Painel, proteção HTTP e agendador ficam num processo (`bi/servidor.py`). Perde-se o
  isolamento de rede do painel (antes ele não tinha internet); compensa-se no código: conexões ao banco sem acesso
  externo, nenhuma requisição a terceiros (inclusive a do IP público do Streamlit, desligada) e só `bi/rede.py`
  baixa arquivos, com lista de domínios. A TI pode restringir a saída do contêiner no firewall.
- **Middleware em vez de nginx**: o `st.App` do Streamlit 1.67 aceita middleware ASGI; cabeçalhos, limites e senha
  ficam em Python, testados. Única perda: o cabeçalho `server: uvicorn` (sem versão), que o Streamlit não deixa
  remover.
- **Senha básica com PBKDF2** em vez de `htpasswd` do nginx: o comando grava direto no arquivo (com o terminal do
  Docker, redirecionar a saída misturaria o aviso "Senha:" no arquivo).
- Para voltar a três contêineres, a versão 1.7.0 está no histórico do Git.

## v1.7.0 · Contêineres e endurecimento (02/12/2026)

- **Painel completo, sem "modo público"**: a Consulta SQL e o cadastro de campanhas continuam disponíveis para
  quem acessa (decisão do gestor). Em troca, a SQL livre ganhou conexão blindada e tetos (SEGURANCA.md §4.1), e o
  acesso deve ser controlado na borda (autenticação + HTTPS) quando o painel sair da máquina local.
- **Porta só em `127.0.0.1` por padrão**, no contêiner e no uso local: expor à rede é uma decisão explícita
  (`BI_EVG_ENDERECO`).
- **Três contêineres** em vez de um: só o atualizador tem internet; o painel não tem rota para fora e lê a base
  somente leitura. O agendador é um laço em Python (sem cron na imagem, que roda sem root).
- **Dependências por *hash* e imagens por *digest***: atualizar é um passo deliberado e mensal (CONTAINER.md).
- **B608 do bandit não foi silenciado** na configuração: os 106 alertas de confiança baixa foram auditados e a
  explicação está em SEGURANCA.md §7, para a revisão ver tudo.
- **CSP com `'unsafe-inline'` e `'unsafe-eval'`**: exigência do Streamlit e do Vega; compensada por
  `connect-src 'self'` e nenhum recurso de terceiros.
- **Fontes locais**: Georama (OFL) em `bi/static/fontes`; corpo na Source Sans embutida. Para voltar à aparência
  anterior bastaria o Google Fonts, mas isso reabriria requisição a terceiros e exigiria afrouxar a CSP.

## v1.6.0 · PDF do conteudista (01/12/2026)

- **reportlab desenhando em vetor** (não print do navegador nem PNG do Altair): o arquivo sai nítido, com ~50 KB, e
  igual em Windows e Linux (fontes padrão do PDF; caracteres fora do WinAnsi viram "?").
- **Tom de reconhecimento**: posição no ranking só entre os 10 primeiros e crescimento na frase só se positivo.
  Quedas e taxa de conclusão abaixo da Escola continuam visíveis nos indicadores, sem destaque. Para mudar o corte
  do ranking, é `pos <= 10` em `frase_principal`.
- O PDF é montado **só no clique** (`download_button` com função); as consultas extras (série de 24 meses,
  conclusões e trajetória) levam menos de 1 s mesmo para a Enap.

## v1.5.0 · Esplanada e acesso digital (29/11/2026)

- **Adesão por órgão usa o SIAPE (Portal da Transparência)**, cadastro do mês mais recente, contando pessoas
  distintas por órgão de exercício. Sem denominador não há "adesão", que era o pedido.
- **Fora do denominador:** temporários, residentes e Mais Médicos; quem está em exercício fora do Executivo
  Federal; **estatais e comandos militares** (na EVG seus empregados vêm com o poder vazio, então nunca entrariam no
  numerador e apareceriam com 0%).
- **Correspondência instituição → órgão**: automática por nome normalizado/semelhança, com exceções no arquivo
  versionado `tabelas/orgaos_correspondencia.csv` (unidades internas somam no órgão: Receita, PGFN e Tesouro → Fazenda;
  órgãos da Presidência → Presidência). Órgãos repetidos no SIAPE com códigos antigos e novos são **consolidados**.
- **Adesão acima de 100%** (ex.: MEC, MJSP, AEB) acontece porque a instituição é autodeclarada; esses órgãos ficam
  na tabela, mas **fora dos rankings**, com aviso. No total, cada órgão conta no máximo os seus servidores.
- **Acesso digital** usa os Microdados do Censo Escolar (INEP), escolas municipais e estaduais em funcionamento,
  ponderado por matrículas: média de internet para alunos, banda larga, computadores para alunos e laboratório.
  Faixas = quintis de municípios. É proxy de infraestrutura pública local, não de acesso domiciliar (o IBGE não
  publica internet por município).

## v1.4.0 · Tratamentos pedidos pelo usuário

- **Grafias de conteudista** unificadas pelo arquivo `tabelas/conteudistas_padronizacao.csv`. Nome padrão escolhido: o
  oficial/mais descritivo (FUNDACENTRO completo, "Enap - Escola Nacional...", "Ministério da Previdência Social",
  "Secretaria Especial da Receita Federal do Brasil", "Secretaria do Patrimônio da União - SPU", "Casa Civil da
  Presidência da República"). O usuário pode trocar editando o arquivo.
- **Curso com Enap e parceiro → parceiro.** Pedido era "dois conteudistas, um a Enap"; estendi aos 27 cursos com a
  Enap e dois ou mais parceiros (vai para o parceiro com mais matrículas), por coerência com "ignore a Enap". Para
  restringir, trocar `count(*) >= 2` por `= 2` em `tratar_conteudistas`.
- **Campanhas por alvo:** a campanha de um curso não pode aparecer em todos os gráficos. Só entra onde o alvo
  coincide com o curso ou com os filtros; alvos múltiplos (trilhas) separados por `|`. No placebo, só se excluem
  campanhas do mesmo alvo.
- **Turmas não são objeto de recomendação.** A verificação de datas de turma/inscrição saiu dos Pontos de atenção
  (ficou só "matrícula com data futura"); as tabelas de turma continuam, informativas.

## v1.3.0 · Análise de curso e top 10

- Página própria de curso (antes era um detalhe no Ranking). Lançamento = data do catálogo; sem ela, 1ª matrícula.
- Picos do gráfico diário espaçados (um evento de vários dias conta uma vez); sazonalidade só com anos completos.
- Top 10 em **pequenos múltiplos** (com os outros nove em cinza) ou mapa de calor, nunca 10 linhas coloridas num só
  gráfico (ilegível e sem cores distinguíveis).

## v1.2.0 · Pontos de atenção

- Verificações automáticas, cada uma uma função pura em `bi/atencao.py`, com prioridade, impacto e recomendação.
  Uma verificação que falhe não derruba a página.
- Colisões de código anonimizado são comparadas com o esperado por acaso (paradoxo do aniversário) antes de
  chamá-las de duplicidade.

## v1.1.0 e anteriores

- **Tema claro fixo** (sem tema escuro): os gráficos são recortados para e-mail e apresentações.
- **YoY/MoM** ancorados no último dia completo da base (não no período da barra lateral), em quatro janelas: mês
  até a data, mês fechado, acumulado no ano e 12 meses.
- Penetração sempre por população (IBGE), em alunos distintos por 100 mil habitantes.
- Conclusão = concluídas ÷ encerradas (matrículas em andamento fora).
