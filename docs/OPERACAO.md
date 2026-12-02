# Operação

## Requisitos

- Python 3.11 ou superior (testado em 3.12, 3.13 e 3.14).
- Cerca de **15 GB livres** durante a atualização (download de ~1,6 GB, CSV temporário de ~10 GB e a base
  nova); depois ficam a base (~2,5 GB) e os dois últimos downloads.
- 8 GB de RAM ou mais (o DuckDB usa até 8 GB e transborda para disco se precisar; ajuste com a variável
  `BI_EVG_MEMORIA`, ex.: `6GB`).
- Internet para a atualização diária, só para domínios `.gov.br` por HTTPS (lista em
  [SEGURANCA.md §9](SEGURANCA.md#9-endereços-externos-liberação-de-firewall)). O painel funciona offline.

Esta página descreve o uso **local** (Windows, Linux ou macOS, com Python). Para servidor ou uso compartilhado,
use os contêineres: **[CONTAINER.md](CONTAINER.md)**. No uso local, o painel só aceita conexões da própria
máquina (`127.0.0.1`).

## Instalação

```bash
git clone <url-do-repositório> bi-evg && cd bi-evg
python -m venv .venv
# Windows: .venv\Scripts\activate    |    Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
cp campanhas.exemplo.csv campanhas.csv          # Windows: copy campanhas.exemplo.csv campanhas.csv
python bi/atualizar.py                          # 1ª carga: ~15-25 min (download + processamento)
python -m streamlit run bi/app.py               # abre http://localhost:8501
```

No Windows também há atalhos: `atualizar.bat` e `abrir_dashboard.bat`.

## Atualização automática

**Windows** (Agendador de Tarefas): `powershell -ExecutionPolicy Bypass -File agendar_atualizacao.ps1 -Hora 07:00`
cria a tarefa *BI EVG - Atualizar base*, que roda diariamente e assim que o PC ligar, se estava desligado no
horário. Remover: `Unregister-ScheduledTask -TaskName "BI EVG - Atualizar base" -Confirm:$false`.

**Linux/macOS** (cron): `0 7 * * * /caminho/bi-evg/scripts/atualizar.sh >> /caminho/bi-evg/data/logs/cron.log 2>&1`

O arquivo do dia costuma ser publicado por volta da meia-noite (horário de Brasília). Se ainda não saiu, o
script usa o mais recente dos últimos 7 dias. Se o arquivo for o mesmo da última carga (mesmo ETag), só o
catálogo de cursos é renovado (segundos).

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

## Variáveis de ambiente

| Variável | Uso |
|---|---|
| `BI_EVG_DADOS` | Outra pasta de dados (ex.: disco maior) |
| `BI_EVG_CAMPANHAS` | Outro arquivo de campanhas (ex.: compartilhado na rede) |
| `BI_EVG_OFFLINE=1` | Não baixa IBGE/catálogo; usa só o que está em disco |
| `BI_EVG_MEMORIA` | Memória do DuckDB na carga (padrão `8GB`) |
| `BI_EVG_TEMP_DUCKDB` | Pasta de transbordo das consultas do painel (usada no contêiner, onde a base é somente leitura) |
| `BI_EVG_HORA` | Horário da carga diária do agendador do contêiner (`bi/agendador.py`; padrão `07:00`) |
| `BI_EVG_AGENDAR=1` | Liga o agendador dentro do painel (`bi/servidor.py`; ligado na imagem do contêiner) |
| `BI_EVG_USUARIOS` | Arquivo de usuários e senhas do painel no contêiner (opcional; [CONTAINER.md](CONTAINER.md)) |

## Solução de problemas

| Sintoma | Causa provável e solução |
|---|---|
| "Base não encontrada" no painel | Ainda não houve carga: rode `python bi/atualizar.py` |
| "Base em uso... tentando novamente" no log | Algum programa (DBeaver, Excel/ODBC, Python) está com `data/evg.duckdb` aberto em modo escrita. Feche-o; o painel não bloqueia |
| "Nenhum arquivo encontrado nos últimos 7 dias" | Site de dados abertos fora do ar ou mudança no padrão do nome. Verifique `https://dadosaberto.evg.gov.br/` |
| "Carga suspeita: X de Y linhas lidas" | O layout do CSV mudou. A base anterior foi mantida; verifique as colunas em `bi/atualizar.py` (`COLUNAS`) |
| "Espaço em disco insuficiente" | Libere ~15 GB ou aponte `BI_EVG_DADOS` para outro disco |
| Catálogo/IBGE indisponível | A carga continua com a cópia local; o aviso fica no log |
| Painel lento na primeira abertura | Normal: as consultas vão para o cache e as próximas são instantâneas |
| Outro computador da rede não abre o painel | Proposital: o uso local só aceita `127.0.0.1`. Para compartilhar, use os contêineres com autenticação ([CONTAINER.md](CONTAINER.md)) |
| "domínio fora da lista permitida" ou "esquema não permitido (só https)" no log | Uma fonte mudou de endereço ou redirecionou para fora do `.gov.br`. Confira o endereço; a lista fica em `bi/rede.py` |

Logs: `data/logs/atualizar_AAAAMM.log`.

## Testes

```bash
python -m pip install -r requirements-dev.txt
python -m pytest            # ~4 min; usa dados sintéticos, não precisa de internet nem da base real
```
