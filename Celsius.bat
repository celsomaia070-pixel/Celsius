@echo off
setlocal
cd /d "%~dp0"
set "PYTHON_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON_EXE%" (
    echo Ambiente .venv nao encontrado nesta pasta. Consulte docs\INSTALAR_OUTRO_PC.md.
    pause
    exit /b 1
)
start "" "%PYTHON_EXE%" main.py
