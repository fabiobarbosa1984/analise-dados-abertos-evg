#!/usr/bin/env bash
# Atualiza a base (Linux/macOS). Agendamento diário com cron, por exemplo às 7h:
#   0 7 * * *  /caminho/para/o/projeto/scripts/atualizar.sh >> /caminho/para/o/projeto/data/logs/cron.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
exec .venv/bin/python bi/atualizar.py "$@"
