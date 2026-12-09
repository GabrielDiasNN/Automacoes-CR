@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "WA_MODE=%~1"
if "!WA_MODE!"=="" set "WA_MODE=AUTO"
if /i "!WA_MODE!"=="AUTO" (
  set "WA_MODE=AUTO"
) else if /i "!WA_MODE!"=="VISUAL" (
  set "WA_MODE=VISUAL"
) else if /i "!WA_MODE!"=="LIST_GROUPS" (
  set "WA_MODE=LIST_GROUPS"
) else (
  echo [ERRO] Modo WhatsApp invalido. Use AUTO, VISUAL ou LIST_GROUPS. 1>&2
  exit /b 1
)
if not exist "%~dp0card.png" (
  echo [ERRO] card.png nao encontrado em Mix Programacoes Tingimento. 1>&2
  exit /b 1
)
if not exist "%~dp0message.txt" (
  echo [ERRO] message.txt nao encontrado em Mix Programacoes Tingimento. 1>&2
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; Import-Module '%~dp0..\lib\Lib-Config.psm1' -Force; Import-HubEnv; & '%~dp0..\lib\Send-WhatsApp.ps1' -ExecId 'MANUAL_BAT' -Mode '!WA_MODE!' -ConfigPath '%~dp0whatsapp-config.json'; exit $LASTEXITCODE"
exit /b %ERRORLEVEL%
