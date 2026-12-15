<#
.SYNOPSIS
    Shim de entrada da automacao CQ-11 (Controle de Quimicos). Delega ao runner Python da pasta.
.DESCRIPTION
    A orquestracao (pre-flight, lock global, telemetria, etapas, entrega e commit do
    estado) esta em run_controle_quimicos.py, que usa lib/python/obs_cards_runner.py.
    O agendamento vem do campo "schedule" do automation.manifest.json.
.PARAMETER ExecId
    Identificador da execucao, repassado pelo Orchestrator.
.PARAMETER DryRun
    Validacao manual: pre-flight e etapas rodam, mas nenhum envio e feito e o estado nao
    e confirmado. Nao use em producao.
.EXAMPLE
    powershell.exe -NoProfile -File "Controle de Quimicos\run.ps1" -DryRun
.NOTES
    Version: 4.0.0
    Runtime: Windows PowerShell 5.1 (powershell.exe).
    Contract: enterprise-orchestration-contract, structured-logging, granular-idempotency
#>

[CmdletBinding()]
param(
    [string]$ExecId = "",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

# Configuracao Global de Encoding
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptDir = $PSScriptRoot
if (-not $ScriptDir) { $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path }

$projectRoot = Split-Path -Parent $ScriptDir
$libProcess  = Join-Path $projectRoot "lib\Lib-Process.psm1"
$runnerPy    = Join-Path $ScriptDir "run_controle_quimicos.py"

Import-Module $libProcess -Force

$pythonExe = Resolve-HubPythonExe -ProjectRoot $projectRoot

if (-not (Test-Path -LiteralPath $pythonExe -PathType Leaf)) {
    Write-Host "[ERRO] Python do projeto nao encontrado em '$pythonExe'. Crie o .venv na raiz do repositorio principal."
    exit 9
}
if (-not (Test-Path -LiteralPath $runnerPy -PathType Leaf)) {
    Write-Host "[ERRO] Runner ausente: $runnerPy"
    exit 9
}

$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

$runnerArgs = @($runnerPy)
if (-not [string]::IsNullOrWhiteSpace($ExecId)) { $runnerArgs += $ExecId }
if ($DryRun) { $runnerArgs += "--dry-run" }

$exitCode = Invoke-HubPythonRunner -PythonExe $pythonExe -Arguments $runnerArgs -WorkingDirectory $ScriptDir
exit $exitCode
