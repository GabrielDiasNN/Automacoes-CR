<#
.SYNOPSIS
    Shim de entrada da automacao Mix Programacoes Tingimento (MPT-09): delega ao runner Python.
.DESCRIPTION
    A orquestracao (pre-flight, lock MPT-09, idempotencia semanal, extracao Oracle,
    renderizacao do card PNG 2x e envio via WhatsApp com quote) esta em
    run_mix_programacoes_tingimento.py, que usa lib/python/hub_runner.py e
    lib/python/hub_whatsapp.py.
    Este script resolve o interpretador Python do projeto (Resolve-HubPythonExe),
    chama o runner repassando ExecId/flags e sai com o mesmo exit code.
    Sem Python do projeto, sai com 9 (codigo de pre-flight).
.PARAMETER ExecId
    Identificador da execucao, repassado pelo Orchestrator.
.PARAMETER DryRun
    Validacao manual: pre-flight, extracao Oracle e renderizacao rodam de verdade,
    mas nenhum WhatsApp e enviado e o estado semanal nao e confirmado.
.PARAMETER Force
    Ignora a idempotencia semanal e reenvia mesmo se a semana ja foi registrada.
.PARAMETER Week
    Semana ISO alvo no formato YYYY-WNN (ex.: 2026-W48).
.EXAMPLE
    powershell.exe -NoProfile -File "Mix Programacoes Tingimento\run.ps1" -DryRun -Week "2026-W48"
.NOTES
    Version: 1.0.0
    Runtime: Windows PowerShell 5.1 (powershell.exe).
    Contract: enterprise-orchestration-contract, structured-logging, retry-on-failure, granular-idempotency
#>

[CmdletBinding()]
param(
    [string]$ExecId = "",
    [switch]$DryRun,
    [switch]$Force,
    [string]$Week = ""
)

$ErrorActionPreference = "Stop"

# Configuracao Global de Encoding
$OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptDir = $PSScriptRoot
if (-not $ScriptDir) { $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path }

$projectRoot = Split-Path -Parent $ScriptDir
$libProcess  = Join-Path $projectRoot "lib\Lib-Process.psm1"
$runnerPy    = Join-Path $ScriptDir "run_mix_programacoes_tingimento.py"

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
if ($Force) { $runnerArgs += "--force" }
if (-not [string]::IsNullOrWhiteSpace($Week)) {
    $runnerArgs += "--week"
    $runnerArgs += $Week
}

$exitCode = Invoke-HubPythonRunner -PythonExe $pythonExe -Arguments $runnerArgs -WorkingDirectory $ScriptDir
exit $exitCode
