<#
.SYNOPSIS
  Prepara uma instalação do código-fonte, sem alterar os dados existentes.
.DESCRIPTION
  Use -CheckOnly para verificar os pré-requisitos sem instalar nada.
  -WithBrowser instala o Chromium do Playwright. -WithWhatsApp prepara a ponte Node.
  Modelos, drivers e runtimes adicionais de voz são preparados separadamente.
#>
[CmdletBinding()]
param(
    [string]$Python = 'python',
    [switch]$WithBrowser,
    [switch]$WithWhatsApp,
    [switch]$WithDev,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$pythonCommand = Get-Command $Python -CommandType Application -ErrorAction Stop
$basePython = $pythonCommand.Source
$version = & $basePython -I -c 'import sys; print(sys.version_info.major, sys.version_info.minor, sep=chr(46)); sys.exit(sys.version_info < (3,11))'
if ($LASTEXITCODE -ne 0) { throw 'Use Python 3.11 ou superior de 64 bits.' }
$bits = & $basePython -I -c 'import struct; print(struct.calcsize(chr(80)) * 8)'
if ($LASTEXITCODE -ne 0 -or $bits -ne '64') { throw 'Use um Python de 64 bits.' }
Write-Host "Python $version (64 bits). Projeto: $projectRoot"
if ($WithWhatsApp) {
    $nodeCommand = Get-Command node.exe -ErrorAction SilentlyContinue
    if (-not $nodeCommand -or -not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
        throw 'Para -WithWhatsApp, instale Node.js 22 ou superior antes de continuar.'
    }
    $nodeMajor = & $nodeCommand.Source -p 'process.versions.node.split(String.fromCharCode(46))[0]'
    if ($LASTEXITCODE -ne 0 -or [int]$nodeMajor -lt 22) {
        throw 'A ponte WhatsApp requer Node.js 22 ou superior.'
    }
}
if ($CheckOnly) {
    Write-Host 'Verificação concluída. Nenhum ambiente, configuração ou dependência foi alterado.'
    return
}

$venvPython = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & $basePython -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o ambiente virtual.' }
}
Push-Location -LiteralPath $projectRoot
try {
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw 'Falha ao preparar pip.' }
    & $venvPython -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw 'Falha nas dependências. Consulte docs/INSTALAR_OUTRO_PC.md (compilação nativa/GPU).'
    }
    if ($WithDev) {
        & $venvPython -m pip install -r requirements-dev.in
        if ($LASTEXITCODE -ne 0) { throw 'Falha nas dependências de desenvolvimento.' }
    }
    if ($WithBrowser) {
        & $venvPython -m playwright install chromium
        if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar o Chromium.' }
    }
    if ($WithWhatsApp) {
        & (Join-Path $PSScriptRoot 'install-whatsapp.ps1')
    }
    $envFile = Join-Path $projectRoot '.env'
    if (-not (Test-Path -LiteralPath $envFile)) {
        Copy-Item -LiteralPath (Join-Path $projectRoot '.env.example') -Destination $envFile
    }
    Write-Host 'Preparação concluída. Configure os modelos e inicie com .\.venv\Scripts\python.exe main.py'
    Write-Host 'Para a interface web: .\.venv\Scripts\python.exe -m core.web_api'
} finally {
    Pop-Location
}
