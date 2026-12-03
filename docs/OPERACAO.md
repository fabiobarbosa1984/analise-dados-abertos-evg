# Operação

O modo de uso é o **contêiner** ([CONTAINER.md](CONTAINER.md)): ele serve o painel e faz a carga diária a partir das 07:00.
Esta página cobre o uso **sem contêiner** (desenvolvimento, em Windows, Linux ou macOS) e os comandos da carga,
que valem nos dois modos: no contêiner, prefixe com `docker compose exec bi-evg`, por exemplo
`docker compose exec bi-evg python bi/atualizar.py --referencias`.

## Requisitos (sem contêiner)

- Python 3.11 ou superior (testado em 3.12, 3.13 e 3.14).
- Cerca de **15 GB livres** durante a atualização (download de ~1,6 GB, CSV temporário de ~10 GB e a base
  nova); depois ficam a base (~2,5 GB) e os dois últimos downloads.
- 8 GB de RAM ou mais (o DuckDB usa até 8 GB e transborda para disco se precisar; ajuste com a variável
  `BI_EVG_MEMORIA`, ex.: `6GB`).
- Internet para a atualização, só para domínios `.gov.br` por HTTPS (lista em
  [SEGURANCA.md §9](SEGURANCA.md#9-endereços-externos-liberação-de-firewall)). O painel funciona offline.

Sem contêiner, o painel só aceita conexões da própria máquina (`127.0.0.1`) e **não há carga automática**.

## Instalação (sem contêiner)

```bash
git clone <url-do-repositório> bi-evg && cd bi-evg
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
cp tabelas/campanhas.exemplo.csv config/campanhas.csv
python bi/atualizar.py                          # carga: ~15-25 min (download + processamento)
python -m streamlit run bi/app.py               # abre http://localhost:8501
```

Atalhos: `scripts/windows/atualizar.bat` e `scripts/windows/abrir_painel.bat` (Windows) e os equivalentes em
`scripts/linux/`. Eles aceitam as mesmas opções (ex.: `atualizar.bat --referencias`). Se o contêiner estiver
ligado, ele já ocupa a porta 8501: abra o painel local em outra (`abrir_painel.bat --server.port 8502`) e não
rode uma carga local ao mesmo tempo que a do contêiner, porque as duas disputariam a base.

## Carga diária

No contêiner, a carga roda todo dia **a partir das 07:00** (`BI_EVG_HORA`). O agendador confere a cada 5 minutos
se a carga do dia já foi feita; se o computador ou o contêiner estava desligado (ou suspenso) no horário, ela roda
assim que ele voltar. Se falhar, é tentada de novo a cada 3 horas até o fim do dia. Sem base, a primeira carga
começa na partida.

Na página **Sobre os dados**, o botão **Atualizar agora** dispara a carga pelo próprio painel. Ele só fica
disponível se os dados ainda não foram atualizados no dia, se nenhuma carga está rodando e se a última tentativa
tem mais de 30 minutos. O pedido fica no log com o IP de quem clicou. Para tirar o botão, defina
`BI_EVG_CARGA_PELO_PAINEL=0`.

Só uma carga roda por vez, qualquer que seja a origem (agendador, botão ou comando manual): a trava
`data/carga.lock` faz uma segunda carga sair na hora com o aviso "Outra carga já está em andamento" (código 2).

O arquivo do dia costuma ser publicado por volta da meia-noite (horário de Brasília). Se ainda não saiu, a carga
usa o mais recente dos últimos 7 dias. Se o arquivo for o mesmo da última carga (mesmo ETag), só o catálogo de
cursos é renovado (segundos).

## Comandos

| Comando | O que faz |
|---|---|
| `python bi/atualizar.py` | Atualização normal (baixa se houver arquivo novo) |
| `python bi/atualizar.py --forcar` | Recarrega mesmo sem arquivo novo |
| `python bi/atualizar.py --arquivo caminho.rar` | Carrega um arquivo já baixado |
| `python bi/atualizar.py --reprocessar` | Refaz IBGE, colunas analíticas e catálogo a partir da base atual (~6 min) |
| `python bi/atualizar.py --referencias` | Atualiza só catálogo e tabelas do IBGE na base atual (segundos) |
| `python bi/ibge.py --forcar` | Renova o cache do IBGE (normalmente automático a cada 90 dias) |
| `python bi/catalogo.py` | Baixa o catálogo de cursos |
| `python bi/inep.py --forcar` | Renova o acesso digital por município (Censo Escolar mais recente; ~35 MB, automático a cada 180 dias) |
| `python bi/siape.py --forcar` | Renova os servidores por órgão (SIAPE do mês mais recente; ~85 MB, automático a cada 30 dias). Só as contagens por órgão ficam em disco |

## Tabelas editáveis

Ficam em `tabelas/` (versionadas) e valem na próxima carga ou com `--reprocessar`/`--referencias`:

| Arquivo | Para quê |
|---|---|
| `tabelas/conteudistas_padronizacao.csv` | Unificar grafias de um mesmo conteudista (`de;para`) |
| `tabelas/orgaos_correspondencia.csv` | Ligar uma instituição informada a um órgão do SIAPE |
| `tabelas/campanhas.exemplo.csv` | Modelo do arquivo de campanhas (`config/campanhas.csv`, cadastrado pelo painel) |

## Variáveis de ambiente

| Variável | Uso |
|---|---|
| `BI_EVG_DADOS` | Outra pasta de dados (ex.: disco maior) |
| `BI_EVG_CAMPANHAS` | Outro arquivo de campanhas (padrão `config/campanhas.csv`) |
| `BI_EVG_OFFLINE=1` | Não baixa IBGE/catálogo; usa só o que está em disco |
| `BI_EVG_MEMORIA` | Memória do DuckDB na carga (padrão `8GB`; `5GB` no contêiner) |
| `BI_EVG_TEMP_DUCKDB` | Pasta de transbordo das consultas do painel (usada no contêiner, onde o sistema é somente leitura) |
| `BI_EVG_HORA` | Horário da carga diária do contêiner (`bi/agendador.py`; padrão `07:00`) |
| `BI_EVG_AGENDAR=1` | Liga o agendador dentro do painel (`bi/servidor.py`; ligado na imagem do contêiner) |
| `BI_EVG_CARGA_PELO_PAINEL=0` | Tira o botão **Atualizar agora** da página Sobre os dados (padrão: botão presente) |
| `BI_EVG_USUARIOS` | Arquivo de usuários e senhas do painel no contêiner (opcional; [CONTAINER.md](CONTAINER.md)) |

## Solução de problemas

| Sintoma | Causa provável e solução |
|---|---|
| "Base não encontrada" no painel | Ainda não houve carga. No contêiner, aguarde a primeira (~25 min; `docker compose logs -f`); sem contêiner, rode `python bi/atualizar.py` |
| "Base em uso... tentando novamente" no log | Algum programa (DBeaver, Excel/ODBC, Python, outra carga) está com `data/evg.duckdb` aberto em modo escrita. Feche-o; o painel não bloqueia |
| "Nenhum arquivo encontrado nos últimos 7 dias" | Site de dados abertos fora do ar ou mudança no padrão do nome. Verifique `https://dadosaberto.evg.gov.br/` |
| "Carga suspeita: X de Y linhas lidas" | O layout do CSV mudou. A base anterior foi mantida; verifique as colunas em `bi/atualizar.py` (`COLUNAS`) |
| "Espaço em disco insuficiente" | Libere ~15 GB ou aponte `BI_EVG_DADOS` (no contêiner, `BI_EVG_PASTA_DADOS`) para outro disco |
| Catálogo/IBGE indisponível | A carga continua com a cópia local; o aviso fica no log |
| Painel lento na primeira abertura | Normal: as consultas vão para o cache e as próximas são instantâneas |
| Outro computador da rede não abre o painel local | Proposital: sem contêiner, só `127.0.0.1`. Para compartilhar, use o contêiner com senha ([CONTAINER.md](CONTAINER.md)) |
| "domínio fora da lista permitida" ou "esquema não permitido (só https)" no log | Uma fonte mudou de endereço ou redirecionou para fora do `.gov.br`. Confira o endereço; a lista fica em `bi/rede.py` |

Logs da carga: `data/logs/atualizar_AAAAMM.log` (e `docker compose logs` no contêiner).

## Testes

```bash
python -m pip install -r requirements-dev.txt
python -m pytest            # ~6 min; usa dados sintéticos, não precisa de internet nem da base real
```
