# syntax=docker/dockerfile:1
#
# Imagem do BI EVG: UM contêiner, UM processo. O painel (Streamlit, bi/servidor.py) já traz a proteção HTTP
# (cabeçalhos de segurança, limites por IP, senha opcional; bi/protecao_http.py) e o agendador da carga diária.
#
# Controles de segurança:
#   - imagem-base oficial fixada por digest (atualize de propósito, não por acaso);
#   - dependências instaladas de docker/requirements.lock com --require-hashes (sem pacote adulterado);
#   - sem compiladores nem ferramentas de rede na imagem final; patches de segurança do Debian aplicados no build;
#   - roda como usuário sem privilégios (UID 10001), código pertencente ao root (o processo não altera o código);
#   - preparada para sistema de arquivos somente leitura (bytecode pré-compilado, HOME em /tmp);
#   - verificação de saúde no endpoint do Streamlit.
#
# Build:  docker build -t bi-evg:1.8.0 .        (ou docker compose build)

ARG PYTHON_IMAGE=python:3.14-slim-trixie@sha256:f57c4c23b985d95deea5bc5249e2f9c8a512b4cc9d5d3fd31900cbd2f5f0a604

# ----------------------------------------------------------------------------- dependências
FROM ${PYTHON_IMAGE} AS dependencias
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore
COPY docker/requirements.lock /tmp/requirements.lock
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --require-hashes --no-deps --only-binary=:all: -r /tmp/requirements.lock \
 && /opt/venv/bin/pip uninstall -y pip \
 && find /opt/venv -name "__pycache__" -prune -exec rm -rf {} +

# ----------------------------------------------------------------------------- imagem final
FROM ${PYTHON_IMAGE}

ARG VERSAO=1.8.0
LABEL org.opencontainers.image.title="BI EVG" \
      org.opencontainers.image.description="Painel de matrículas da Escola Virtual.Gov (dados abertos)" \
      org.opencontainers.image.version="${VERSAO}" \
      org.opencontainers.image.source="https://github.com/fabiobarbosa1984/analise-dados-abertos-evg" \
      org.opencontainers.image.licenses="MIT"

# patches de segurança do sistema; remove o pip do Python global (a aplicação usa o /opt/venv)
RUN apt-get update \
 && apt-get upgrade -y --no-install-recommends \
 && rm -rf /var/lib/apt/lists/*
RUN python -m pip uninstall -y --root-user-action=ignore pip

RUN groupadd --gid 10001 bievg \
 && useradd --uid 10001 --gid bievg --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin bievg \
 && install -d -o bievg -g bievg -m 0750 /dados /config

COPY --from=dependencias /opt/venv /opt/venv
WORKDIR /app
COPY bi/ bi/
COPY .streamlit/config.toml .streamlit/config.toml
COPY conteudistas_padronizacao.csv orgaos_correspondencia.csv campanhas.exemplo.csv LICENSE ./
RUN /opt/venv/bin/python -m compileall -q /app/bi /opt/venv/lib \
 && chmod -R a-w /app /opt/venv

ENV PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    TZ=America/Sao_Paulo \
    BI_EVG_DADOS=/dados \
    BI_EVG_CAMPANHAS=/config/campanhas.csv \
    BI_EVG_TEMP_DUCKDB=/tmp/duckdb \
    BI_EVG_AGENDAR=1 \
    BI_EVG_HORA=07:00 \
    BI_EVG_MEMORIA=5GB \
    BI_EVG_USUARIOS=/config/usuarios.txt \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_BROWSER_SERVER_ADDRESS=localhost \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none \
    STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=none \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

USER 10001:10001
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD ["python", "bi/saude.py"]
CMD ["streamlit", "run", "bi/servidor.py"]
