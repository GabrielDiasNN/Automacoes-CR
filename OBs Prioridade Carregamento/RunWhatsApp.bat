@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
set "PY_EXE=%~dp0..\.venv\Scripts\python.exe"
if not exist "%PY_EXE%" set "PY_EXE=python"
if exist "%~dp0card.png" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; Import-Module '%~dp0..\lib\Lib-Config.psm1' -Force; Import-HubEnv; & '%~dp0..\lib\Send-WhatsApp.ps1' -ExecId 'MANUAL_BAT' -Mode AUTO -ConfigPath '%~dp0whatsapp-config.json'; exit $LASTEXITCODE"
  exit /b !ERRORLEVEL!
)
if exist "%~dp0cards_manifest.json" (
  "%PY_EXE%" -c "import sys; from pathlib import Path; d = Path.cwd(); sys.path.insert(0, str(d.parent / 'lib' / 'python')); import hub_whatsapp as hw; res = hw.read_cards_manifest(d / 'cards_manifest.json', d); sys.exit((res.error or 'cards_manifest.json invalido') if not res.valid else (hw.write_whatsapp_batch_input(res.cards, d, d / 'batch_input.json') or 0))"
  if errorlevel 1 exit /b !ERRORLEVEL!
  powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference = 'Stop'; Import-Module '%~dp0..\lib\Lib-Config.psm1' -Force; Import-HubEnv; & '%~dp0..\lib\Send-WhatsApp.ps1' -ExecId 'MANUAL_BAT' -Mode BATCH -ConfigPath '%~dp0whatsapp-config.json' -BatchInputFile '%~dp0batch_input.json' -BatchResultFile '%~dp0batch_result.json'; exit $LASTEXITCODE"
  exit /b !ERRORLEVEL!
)
echo [ERRO] Nenhum card.png ou cards_manifest.json encontrado em OBs Prioridade Carregamento. 1>&2
exit /b 1

