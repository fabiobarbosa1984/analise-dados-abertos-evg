@echo off
REM Baixa o arquivo mais recente da EVG e recarrega a base local.
cd /d "%~dp0"
".venv\Scripts\python.exe" bi\atualizar.py %*
