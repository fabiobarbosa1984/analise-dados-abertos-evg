#!/usr/bin/env bash
# Abre o painel (Linux/macOS) em http://localhost:8501
set -euo pipefail
cd "$(dirname "$0")/../.."
exec .venv/bin/python -m streamlit run bi/app.py --browser.gatherUsageStats false
