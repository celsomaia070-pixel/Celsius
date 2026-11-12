@echo off
setlocal
cd /d "%~dp0"
set "PY_EXE=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" (
  echo ERRO: ambiente Python do Celsius nao encontrado:
  echo %PY_EXE%
  pause
  exit /b 1
)
echo Abrindo o Celsius Piloto (dados ficticios separados da instalacao principal)...
"%PY_EXE%" "scripts\iniciar_piloto_incremental.py" --profile piloto-001
if errorlevel 1 (
  echo Falha ao iniciar o piloto. Consulte docs\PLANO_IMPLANTACAO_INCREMENTAL_20261112.md
  pause
)
endlocal
