#!/usr/bin/env bash
# Atualiza a base fora do contêiner (Linux/macOS, desenvolvimento). Em produção a carga diária é do contêiner.
# Se quiser agendar sem contêiner, com cron, por exemplo às 7h:
#   0 7 * * *  /caminho/para/o/projeto/scripts/linux/atualizar.sh >> /caminho/para/o/projeto/data/logs/cron.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/../.."
exec .venv/bin/python bi/atualizar.py "$@"
