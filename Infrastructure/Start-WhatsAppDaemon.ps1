# ==============================================================================
# ARQUIVO: Start-WhatsAppDaemon.ps1
# DESCRICAO: Sobe o daemon persistente do WhatsApp (lib/whatsapp-daemon.js) em modo
#            oculto, somente quando WHATSAPP_DAEMON_ENABLED=1 no .env (opt-in).
#            Chamado pelo Start-Orchestrator.ps1 de forma NAO fatal: falha aqui vira
#            aviso e nunca impede o Orchestrator de subir.
#            Tambem chamado pelo Watchdog (MonitorAutomacoes.ps1) para religar o daemon que saiu.
# Saidas : 0 = desligado, ja em execucao ou iniciado; 1 = token ausente ou curto (< 32);
#          3 = adiado: envio por processo ou sessao visivel (WhatsApp-Core.js) em curso no perfil,
#              ou falha de CIM ao conferir processos sob o mutex.
# ==============================================================================

$ErrorActionPreference = "Stop"

$InfrastructureDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $InfrastructureDir

Import-Module (Join-Path $ProjectRoot "lib\Lib-OrchestratorRuntime.psm1") -Force
Import-Module (Join-Path $ProjectRoot "lib\Lib-WhatsAppBatch.psm1") -Force

$habilitado = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_DAEMON_ENABLED"
if ($habilitado -ne "1") {
    Write-Host "[WhatsApp Daemon] Desabilitado (WHATSAPP_DAEMON_ENABLED diferente de 1). Nada a fazer." -ForegroundColor Gray
    exit 0
}

# Mesma deteccao da rota em Send-WhatsApp.ps1: CIM (Get-Process nao expoe CommandLine no PS 5.1).
$jaRodando = @(Get-WhatsAppDaemonProcess)
if ($jaRodando.Count -gt 0) {
    Write-Host "[WhatsApp Daemon] Ja esta em execucao (PID $($jaRodando[0].ProcessId))." -ForegroundColor Gray
    exit 0
}

# O token nunca e' escrito na saida: apenas o tamanho e' validado.
$token = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_DAEMON_TOKEN"
if ([string]::IsNullOrEmpty($token) -or $token.Length -lt 32) {
    Write-Host "[WhatsApp Daemon] WHATSAPP_DAEMON_TOKEN ausente ou com menos de 32 caracteres. Daemon nao iniciado." -ForegroundColor Red
    exit 1
}

$porta = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_DAEMON_PORT" -Default "8765"
$clientId = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_DAEMON_CLIENT_ID" -Default "hub-global"
$maxNaoReady = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_DAEMON_MAX_NOT_READY_MS"
$authPath = Get-OrchestratorEnvValue -ProjectRoot $ProjectRoot -Key "WHATSAPP_AUTH_PATH"

$nodeCmd = Get-Command node -ErrorAction SilentlyContinue
$nodeExe = "node"
if ($nodeCmd) {
    $nodeExe = $nodeCmd.Source
}
else {
    $nodeExe = Join-Path ([Environment]::GetFolderPath("ProgramFiles")) "nodejs\node.exe"
}
$daemonScript = Join-Path $ProjectRoot "lib\whatsapp-daemon.js"
$libDir = Join-Path $ProjectRoot "lib"

# Ambiente isolado por allowlist (Zero Trust): nao repassa segredos do Orchestrator/Oracle ao Node/Chromium.
$envDaemon = Get-WhatsAppDaemonEnvironment -Token $token -Port $porta -ClientId $clientId -MaxNotReadyMs $maxNaoReady -AuthPath $authPath
$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $nodeExe
$psi.Arguments = "`"$daemonScript`""
$psi.WorkingDirectory = $libDir
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$psi.WindowStyle = [System.Diagnostics.ProcessWindowStyle]::Hidden
$psi.EnvironmentVariables.Clear()
foreach ($par in $envDaemon.GetEnumerator()) {
    $psi.EnvironmentVariables[[string]$par.Key] = [string]$par.Value
}

# Mesmo mutex de sessao do Send-WhatsApp.ps1: um envio por processo em curso no mesmo perfil teria o
# Chromium disputando o perfil com o daemon. Segurado so' durante a subida: o envio seguinte ja ve o
# processo do daemon e segue a rota dele (ou adia com 22 enquanto nao fica pronto).
$safeClientId = $clientId -replace '[^A-Za-z0-9_.-]', '_'
$sessionMutex = New-Object System.Threading.Mutex($false, "Global\AutomationHub_WA_$safeClientId")
$mutexObtido = $false
try {
    $mutexObtido = $sessionMutex.WaitOne(0)
}
catch [System.Threading.AbandonedMutexException] {
    $mutexObtido = $true
}
if (-not $mutexObtido) {
    $sessionMutex.Dispose()
    Write-Host "[WhatsApp Daemon] Envio por processo em curso no perfil '$clientId'. Subida adiada." -ForegroundColor Yellow
    exit 3
}

try {
    # Repete a checagem de "ja em execucao" sob o mutex: a de cima e' atalho barato, mas duas subidas
    # concorrentes (Watchdog e Start-Orchestrator) passariam por ela antes de qualquer uma iniciar o node.
    # Falha de CIM aqui sai com 3 (adiado), nao 1: o Watchdog nao conta tentativa por falha de consulta.
    try {
        $jaRodandoMutex = @(Get-WhatsAppDaemonProcess -ThrowOnError)
        # Authenticate-WhatsApp.bat e Keep-WhatsApp-Open.ps1 rodam WhatsApp-Core.js direto, sem o mutex:
        # node do core vivo = sessao visivel ou envio no perfil. Nao sobe por cima.
        $coreVivo = @(Get-CimInstance Win32_Process -Filter "Name = 'node.exe'" -ErrorAction Stop |
            Where-Object { $_.CommandLine -and $_.CommandLine -like "*WhatsApp-Core.js*" })
    }
    catch [System.Exception] {
        Write-Host "[WhatsApp Daemon] Falha ao consultar processos via CIM ($($_.Exception.Message)). Subida adiada." -ForegroundColor Yellow
        exit 3
    }
    if ($jaRodandoMutex.Count -gt 0) {
        Write-Host "[WhatsApp Daemon] Ja esta em execucao (PID $($jaRodandoMutex[0].ProcessId))." -ForegroundColor Gray
        exit 0
    }
    if ($coreVivo.Count -gt 0) {
        Write-Host "[WhatsApp Daemon] WhatsApp-Core.js em execucao (PID $($coreVivo[0].ProcessId)). Subida adiada." -ForegroundColor Yellow
        exit 3
    }
    $processo = [System.Diagnostics.Process]::Start($psi)
}
finally {
    $sessionMutex.ReleaseMutex()
    $sessionMutex.Dispose()
}
if ($null -eq $processo) {
    Write-Host "[WhatsApp Daemon] Nao foi possivel iniciar o processo node." -ForegroundColor Red
    exit 1
}
Write-Host "[WhatsApp Daemon] Iniciado (PID $($processo.Id)) em 127.0.0.1:$porta." -ForegroundColor Green

exit 0
