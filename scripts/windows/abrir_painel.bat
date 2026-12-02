@echo off
REM Abre o painel local no navegador (http://localhost:8501). Feche esta janela para encerrar.
REM Se o conteiner estiver ligado na mesma porta, use: abrir_painel.bat --server.port 8502
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" -m streamlit run bi\app.py --server.headless false --browser.gatherUsageStats false %*
