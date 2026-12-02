@echo off
REM Atualiza a base local fora do conteiner (desenvolvimento). Ex.: atualizar.bat --referencias
REM Em producao a carga diaria e feita pelo conteiner (docs/CONTAINER.md).
cd /d "%~dp0..\.."
".venv\Scripts\python.exe" bi\atualizar.py %*
