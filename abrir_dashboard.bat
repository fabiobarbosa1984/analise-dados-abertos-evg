@echo off
REM Abre o dashboard no navegador (http://localhost:8501). Feche esta janela para encerrar.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m streamlit run bi\app.py --server.headless false --browser.gatherUsageStats false
