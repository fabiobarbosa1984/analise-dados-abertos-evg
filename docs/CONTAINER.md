# Execução em contêineres

Roteiro para rodar o painel com Docker, numa estação (Docker Desktop) ou num servidor Linux. Os controles de
segurança estão explicados em [SEGURANCA.md](SEGURANCA.md).

## Visão geral

```
                        ┌──────────── rede "borda" ────────────┐
navegador ──► 127.0.0.1:8080 ──► proxy (nginx sem privilégios)  │
                                   │ rede "interna" (sem internet)
                                   ▼
                                painel (Streamlit, UID 10001) ──► /dados (somente leitura)   ──► data/
                                                              └─► /config (campanhas.csv)   ──► config/
atualizador (agendador diário, UID 10001) ── rede "saida" ──► fontes .gov.br (HTTPS)
          └─► /dados (leitura e gravação) ──► data/
```

| Serviço | Imagem | Faz | Rede | Porta |
|---|---|---|---|---|
| `proxy` | `nginxinc/nginx-unprivileged:1.29-alpine` (fixada por *digest*) | Cabeçalhos de segurança, limites, autenticação opcional, encaminha ao painel | `interna`, `borda` | **8080**, publicada só em `127.0.0.1` por padrão |
| `painel` | `bi-evg:1.7.0` (construída daqui) | Painel Streamlit | `interna` (sem internet) | 8501, não publicada |
| `atualizador` | `bi-evg:1.7.0` | Primeira carga (se não houver base) e carga diária às 07:00 | `saida` | nenhuma |

## Requisitos

- Docker Engine 24+ com Compose 2.17 ou mais recente (`docker compose version`), ou Docker Desktop no Windows/macOS.
- **Memória:** 6 GB para o painel e 10 GB para o atualizador durante a carga (limites do `compose.yaml`; ajuste
  com `BI_EVG_MEMORIA` e `mem_limit`). Com menos de 16 GB no total, a carga diária fica mais lenta (o DuckDB
  transborda para disco).
- **Disco:** ~15 GB livres na pasta de dados durante a carga; ~5 GB depois.
- **Saída para a internet** só para os domínios listados em [SEGURANCA.md §9](SEGURANCA.md#9-endereços-externos-liberação-de-firewall).

## Primeira execução

```bash
cp campanhas.exemplo.csv config/campanhas.csv   # ou copie o seu campanhas.csv atual
docker compose up -d --build
docker compose logs -f atualizador              # 1ª carga: ~15–25 min (baixa ~1,6 GB e processa ~25 mi linhas)
```

Abra **http://127.0.0.1:8080**. Enquanto a primeira carga não termina, o painel mostra "Base não encontrada".

Quem já usa o painel no Windows pode **reaproveitar a pasta `data/`** (é o padrão do compose): a base existente
é usada na hora, sem nova carga. Nesse caso, **desative a tarefa agendada do Windows**
(`Unregister-ScheduledTask -TaskName "BI EVG - Atualizar base" -Confirm:$false`) ou o atualizador do contêiner
(`docker compose stop atualizador`): os dois sobre a mesma pasta disputariam a base.

## Configuração (variáveis)

Defina num arquivo `.env` ao lado do `compose.yaml` (não versionado) ou no ambiente:

| Variável | Padrão | Uso |
|---|---|---|
| `BI_EVG_ENDERECO` | `127.0.0.1` | Interface onde a porta é publicada. `0.0.0.0` serve a rede: **só com autenticação e HTTPS** |
| `BI_EVG_PORTA` | `8080` | Porta publicada no hospedeiro |
| `BI_EVG_PASTA_DADOS` | `./data` | Pasta da base e das referências |
| `BI_EVG_PASTA_CONFIG` | `./config` | Pasta de `campanhas.csv` e `nginx-auth/` |
| `BI_EVG_HORA` | `07:00` | Horário da carga diária (fuso de Brasília) |
| `BI_EVG_MEMORIA` | `6GB` | Memória do DuckDB na carga (mantenha abaixo do `mem_limit` do atualizador) |

Variáveis da aplicação definidas na imagem (não precisam ser mudadas): `BI_EVG_DADOS=/dados`,
`BI_EVG_CAMPANHAS=/config/campanhas.csv`, `BI_EVG_TEMP_DUCKDB=/tmp/duckdb`, `TZ=America/Sao_Paulo` e as
`STREAMLIT_*` de servidor (descritas em SEGURANCA.md §4.2).

## Permissões das pastas (Linux)

Os processos rodam como **UID/GID 10001**. Em Linux, dê a posse das pastas montadas a esse usuário:

```bash
sudo chown -R 10001:10001 data config
sudo chmod -R u=rwX,g=rX,o= data config
```

No Docker Desktop (Windows/macOS) não é preciso: o compartilhamento de pastas já permite a gravação.

## Autenticação básica (opcional)

Para exigir usuário e senha no proxy:

```bash
cp config/nginx-auth/auth.conf.exemplo config/nginx-auth/auth.conf
docker run --rm -it httpd:2.4-alpine htpasswd -nBC 12 gestor > config/nginx-auth/htpasswd   # pede a senha
docker compose restart proxy
```

Para mais usuários, gere outras linhas e acrescente-as ao `htpasswd`. Para desligar, apague os dois arquivos e
reinicie o proxy. O endpoint `/healthz` continua aberto (só responde "ok").

A autenticação básica envia a senha a cada requisição: **use-a só com HTTPS**. Em ambiente corporativo,
prefira o SSO da organização num proxy de identidade à frente deste (ex.: oauth2-proxy com Entra ID ou gov.br).

## HTTPS

Escolha uma das opções:

1. **Na borda da organização** (recomendado): o balanceador ou proxy corporativo termina o TLS e encaminha para
   `http://<servidor>:8080`. Publique a porta só para ele (`BI_EVG_ENDERECO` = IP da interface interna) e
   bloqueie o acesso direto no firewall.
2. **No próprio proxy**: monte os certificados (ex.: `./config/certs:/etc/nginx/certs:ro`), acrescente ao
   `docker/nginx/default.conf` um `server { listen 8443 ssl; ssl_certificate ...; ssl_certificate_key ...;
   ssl_protocols TLSv1.2 TLSv1.3; ... }` com o mesmo conteúdo do `server` atual e publique a porta 8443.

Em ambos os casos, ative a linha `Strict-Transport-Security` do `default.conf`.

## Operação

| Tarefa | Comando |
|---|---|
| Estado e saúde | `docker compose ps` |
| *Logs* | `docker compose logs -f painel` (ou `atualizador`, `proxy`) |
| Carga agora, fora do horário | `docker compose run --rm atualizador python bi/atualizar.py` |
| Refazer colunas sem baixar | `docker compose run --rm atualizador python bi/atualizar.py --reprocessar` |
| Parar / iniciar | `docker compose stop` / `docker compose start` |
| Remover os contêineres (dados ficam em `data/` e `config/`) | `docker compose down` |

Os *logs* da carga também ficam em `data/logs/atualizar_AAAAMM.log`. Os dos contêineres têm rotação automática
(5 × 10 MB por serviço).

**Backup:** `config/campanhas.csv` (cadastrado à mão, não se recupera) e, por conveniência, `data/evg.duckdb`
(pode ser refeito do zero em ~25 min a partir dos dados abertos).

## Atualização do sistema

```bash
git pull
docker compose up -d --build
```

## Atualização da imagem e das dependências

A imagem-base e o proxy estão fixados por *digest* e as dependências Python por *hash*: nada muda sem uma
decisão explícita. Recomenda-se, **mensalmente**:

1. Atualizar o *digest* da imagem-base (`ARG PYTHON_IMAGE` no `Dockerfile`) e o do proxy (`compose.yaml`):

   ```bash
   docker pull python:3.14-slim-trixie && docker inspect --format '{{index .RepoDigests 0}}' python:3.14-slim-trixie
   docker pull nginxinc/nginx-unprivileged:1.29-alpine && docker inspect --format '{{index .RepoDigests 0}}' nginxinc/nginx-unprivileged:1.29-alpine
   ```

2. Regerar o *lock* (as versões mínimas e as fixadas estão em `docker/requirements.in`):

   ```bash
   docker run --rm -v "$PWD:/src" -w /src python:3.14-slim-trixie sh -c \
     "pip install -q pip-tools && pip-compile -q --generate-hashes --strip-extras --no-header \
      --annotation-style=line -o docker/requirements.lock docker/requirements.in"
   ```

   No Git Bash do Windows, prefixe com `MSYS_NO_PATHCONV=1` e use `$(pwd -W)` no lugar de `$PWD`.

3. Verificar e reconstruir:

   ```bash
   python -m pip_audit --strict --require-hashes -r docker/requirements.lock
   docker compose build --no-cache && trivy image --severity HIGH,CRITICAL bi-evg:1.7.0
   python -m pytest -q
   docker compose up -d
   ```

**Inventário de software (SBOM):** `docker scout sbom bi-evg:1.7.0` ou `syft bi-evg:1.7.0 -o spdx-json`.

## Solução de problemas

| Sintoma | Causa e solução |
|---|---|
| Proxy não sobe, "dependency failed to start" | O painel ainda não ficou saudável. `docker compose logs painel` |
| `Permission denied` em `/dados` ou `/config` (Linux) | Posse das pastas: ver [Permissões](#permissões-das-pastas-linux) |
| Atualizador encerrado por falta de memória (`OOMKilled`) | Aumente `mem_limit` do atualizador ou reduza `BI_EVG_MEMORIA` |
| "Base em uso" na carga | Outro processo abriu a base em modo escrita (ex.: a tarefa agendada do Windows). Use só um atualizador |
| Página em branco ou erro de WebSocket atrás de outro proxy | O proxy da frente precisa encaminhar WebSocket (`Upgrade`/`Connection`) e ter *timeout* de leitura longo |
| 429 (Too Many Requests) | Limite do proxy (30 req/s por IP). Usuários atrás do mesmo NAT podem precisar de `rate` maior no `default.conf` |
