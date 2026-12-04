# Execução em contêiner

Roteiro para rodar o painel com Docker, numa estação (Docker Desktop) ou num servidor Linux. Os controles de
segurança estão explicados em [SEGURANCA.md](SEGURANCA.md).

## Visão geral

**Um contêiner, um processo, uma porta.** Não há banco de dados à parte, proxy nem serviço auxiliar.

```
navegador ──► porta 8501 ──► contêiner bi-evg (UID 10001, sistema de arquivos somente leitura)
                              ├─ proteção HTTP: cabeçalhos de segurança, limites por IP, senha opcional
                              ├─ painel Streamlit ──► /dados/evg.duckdb (só leitura)  ──► pasta data/
                              │                   └─► /config/campanhas.csv           ──► pasta config/
                              └─ agendador: carga diária a partir das 07:00 (processo à parte) ──► HTTPS, só .gov.br
```

| Item | Valor |
|---|---|
| Imagem | `bi-evg:1.11.0`, construída deste repositório (base `python:3.14-slim-trixie` fixada por *digest*) |
| Comando | `streamlit run bi/servidor.py` (painel + proteção HTTP + agendador) |
| Porta | 8501, publicada só em `127.0.0.1` por padrão |
| Volumes | `data/` → `/dados` (base e referências), `config/` → `/config` (campanhas e usuários) |
| Usuário | UID/GID 10001, sem privilégios |
| Saída para a internet | Só a carga diária, HTTPS para 5 domínios `.gov.br` ([SEGURANCA.md §9](SEGURANCA.md#9-endereços-externos-liberação-de-firewall)) |

## Requisitos

- Docker Engine 24+ com Compose v2 (`docker compose version`), ou Docker Desktop no Windows/macOS. O Compose é
  opcional: há o comando `docker run` equivalente no topo do `compose.yaml`.
- **Memória:** até 10 GB durante a carga diária (painel ~3 GB + carga com `BI_EVG_MEMORIA`, padrão 5 GB). Fora
  da carga, ~2–3 GB.
- **Disco:** ~15 GB livres na pasta de dados durante a carga; ~5 GB depois.

## Primeira execução

```bash
cp tabelas/campanhas.exemplo.csv config/campanhas.csv   # se ainda não houver config/campanhas.csv
docker compose up -d --build
docker compose logs -f                           # sem base, a 1ª carga começa na hora (~15–25 min)
```

Abra **http://127.0.0.1:8501**. Enquanto a primeira carga não termina, o painel mostra "Base não encontrada".

Se a pasta `data/` já tem uma base (de uso anterior sem contêiner), ela é usada na hora, sem nova carga. A
carga automática é só a do contêiner: não rode outra carga sobre a mesma pasta ao mesmo tempo (as duas
disputariam a base).

## Configuração (variáveis)

Defina num arquivo `.env` ao lado do `compose.yaml` (não versionado) ou no ambiente:

| Variável | Padrão | Uso |
|---|---|---|
| `BI_EVG_ENDERECO` | `127.0.0.1` | Interface onde a porta é publicada. `0.0.0.0` serve a rede: **só com senha e HTTPS** |
| `BI_EVG_PORTA` | `8501` | Porta publicada no hospedeiro |
| `BI_EVG_NOME` | `localhost` | Nome pelo qual os usuários acessam (ex.: `bi.orgao.gov.br`); vira `browser.serverAddress` |
| `BI_EVG_PASTA_DADOS` | `./data` | Pasta da base e das referências |
| `BI_EVG_PASTA_CONFIG` | `./config` | Pasta de `campanhas.csv` e `usuarios.txt` |
| `BI_EVG_HORA` | `07:00` | Horário a partir do qual a carga diária roda (fuso de Brasília) |
| `BI_EVG_CARGA_PELO_PAINEL` | `1` | `0` tira o botão **Atualizar agora** da página Sobre os dados |
| `BI_EVG_MEMORIA` | `5GB` | Memória do DuckDB na carga |
| `FORWARDED_ALLOW_IPS` | — | IP do proxy corporativo, se houver, para os limites por IP valerem por usuário |

Definidas na imagem (não precisam mudar): `BI_EVG_DADOS=/dados`, `BI_EVG_CAMPANHAS=/config/campanhas.csv`,
`BI_EVG_USUARIOS=/config/usuarios.txt`, `BI_EVG_AGENDAR=1`, `BI_EVG_TEMP_DUCKDB=/tmp/duckdb`,
`TZ=America/Sao_Paulo` e as `STREAMLIT_*` de servidor (SEGURANCA.md §4.2).

## Permissões das pastas (Linux)

O processo roda como **UID/GID 10001**. Em Linux, dê a posse das pastas montadas a esse usuário:

```bash
sudo chown -R 10001:10001 data config
sudo chmod -R u=rwX,g=rX,o= data config
```

No Docker Desktop (Windows/macOS) não é preciso.

## Senha de acesso (opcional)

```bash
docker compose exec bi-evg python bi/protecao_http.py gestor     # pede a senha duas vezes
docker compose restart
```

A senha (mínimo de 12 caracteres) é pedida sem aparecer na tela e gravada só como *hash* PBKDF2-SHA256 em
`config/usuarios.txt` (permissão só do dono). O mesmo comando troca a senha de um usuário existente. Para tirar
um usuário, apague a linha dele; sem o arquivo, não há senha. Reinicie o contêiner após mudar o arquivo. São
aceitas no máximo 10 senhas erradas por minuto por IP.

A senha viaja em cada requisição: **use-a sempre com HTTPS**. Para muitos usuários, prefira o SSO da organização
num proxy de identidade à frente do contêiner.

## HTTPS

Escolha uma das opções:

1. **No próprio contêiner**: ponha o certificado e a chave em `config/` (ex.: `config/certificado.pem` e
   `config/chave.pem`, legíveis pelo UID 10001) e acrescente ao `environment` do `compose.yaml`:

   ```yaml
   STREAMLIT_SERVER_SSL_CERT_FILE: /config/certificado.pem
   STREAMLIT_SERVER_SSL_KEY_FILE: /config/chave.pem
   ```

   O painel passa a responder só em `https://`, e o cabeçalho HSTS é enviado automaticamente.
2. **Na borda da organização**: o balanceador ou proxy corporativo termina o TLS e encaminha para
   `http://<servidor>:8501` (precisa encaminhar WebSocket). Publique a porta só para ele, informe o IP dele em
   `FORWARDED_ALLOW_IPS` e defina `BI_EVG_HTTPS=1` para o painel enviar o HSTS.

## Operação

| Tarefa | Comando |
|---|---|
| Estado e saúde | `docker compose ps` |
| *Logs* (painel, carga, recusas da proteção HTTP) | `docker compose logs -f` |
| Carga agora, fora do horário | botão **Atualizar agora** (Sobre os dados) ou `docker compose exec bi-evg python bi/atualizar.py` |
| Refazer colunas sem baixar | `docker compose exec bi-evg python bi/atualizar.py --reprocessar` |
| Parar / iniciar | `docker compose stop` / `docker compose start` |
| Remover o contêiner (dados ficam em `data/` e `config/`) | `docker compose down` |

Os *logs* da carga também ficam em `data/logs/atualizar_AAAAMM.log`. Os do contêiner têm rotação automática
(5 × 10 MB).

**Backup:** a pasta `config/` (campanhas e usuários, cadastrados à mão) e, por conveniência, `data/evg.duckdb`
(pode ser refeita do zero em ~25 min a partir dos dados abertos).

## Atualização do sistema

```bash
git pull
docker compose up -d --build
```

## Atualização da imagem e das dependências

A imagem-base está fixada por *digest* e as dependências Python por *hash*: nada muda sem uma decisão explícita.
Recomenda-se, **mensalmente**:

1. Atualizar o *digest* da imagem-base (`ARG PYTHON_IMAGE` em `docker/Dockerfile`):

   ```bash
   docker pull python:3.14-slim-trixie && docker inspect --format '{{index .RepoDigests 0}}' python:3.14-slim-trixie
   ```

2. Regerar o *lock* (as versões fixadas estão em `docker/requirements.in`):

   ```bash
   docker run --rm -v "$PWD:/src" -w /src python:3.14-slim-trixie sh -c \
     "pip install -q pip-tools && pip-compile -q --generate-hashes --strip-extras --no-header \
      --annotation-style=line -o docker/requirements.lock docker/requirements.in"
   ```

   No Git Bash do Windows, prefixe com `MSYS_NO_PATHCONV=1` e use `$(pwd -W)` no lugar de `$PWD`.

3. Verificar e reconstruir:

   ```bash
   python -m pip_audit --strict --require-hashes -r docker/requirements.lock
   docker compose build --no-cache && trivy image --severity HIGH,CRITICAL bi-evg:1.11.0
   python -m pytest -q
   docker compose up -d
   ```

**Inventário de software (SBOM):** `docker scout sbom bi-evg:1.11.0` ou `syft bi-evg:1.11.0 -o spdx-json`.

## Solução de problemas

| Sintoma | Causa e solução |
|---|---|
| `Permission denied` em `/dados` ou `/config` (Linux) | Posse das pastas: ver [Permissões](#permissões-das-pastas-linux) |
| Contêiner reiniciado durante a carga (`OOMKilled`) | Aumente `mem_limit` ou reduza `BI_EVG_MEMORIA` |
| Carga falha com "Cannot allocate memory" no Docker Desktop | A máquina virtual do Docker Desktop fica, por padrão, com metade da RAM (ex.: ~7,6 GB num computador de 16 GB), menos que os 10 GB do `mem_limit`. Ponha `BI_EVG_MEMORIA=3GB` no `.env` (a carga usa mais o disco e fica um pouco mais lenta) ou aumente a memória do WSL (`memory=` em `%USERPROFILE%\.wslconfig`) |
| "Base em uso" na carga | Outro processo abriu a base em modo escrita (ex.: uma carga rodando fora do contêiner). Rode uma carga por vez |
| Página carrega mas fica "conectando" pelo nome do servidor | Defina `BI_EVG_NOME` com o nome usado no navegador; atrás de proxy, ele precisa encaminhar WebSocket |
| 429 (Too Many Requests) | Limite por IP. Atrás de proxy corporativo, todos parecem o mesmo IP: defina `FORWARDED_ALLOW_IPS` |
| Senha não é pedida depois de criar `usuarios.txt` | Reinicie o contêiner (`docker compose restart`) |
| "Outra carga já está em andamento" (código 2) | Uma carga já está rodando (agendador, botão ou comando). Aguarde o fim (`docker compose logs -f`) |
| A carga do dia não rodou | Veja `docker compose logs`: o agendador registra o início, o fim e o código de cada carga. Se o contêiner estava desligado, ela roda ao ligar |
