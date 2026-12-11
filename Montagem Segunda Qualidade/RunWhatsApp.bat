@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "..\lib\Send-WhatsApp.ps1" -ExecId "MANUAL_BAT" -Mode VISUAL -ConfigPath "%~dp0whatsapp-config.json"
exit /b %ERRORLEVEL%