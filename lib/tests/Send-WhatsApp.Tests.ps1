BeforeAll {
    $here = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($here)) {
        $here = Split-Path -Parent $PSCommandPath
    }
    $repoRoot = Split-Path -Parent (Split-Path -Parent $here)
    $sendScript = Join-Path $repoRoot "lib\Send-WhatsApp.ps1"
    $psExe = (Get-Process -Id $PID).Path
}

Describe "Send-WhatsApp.ps1" {
    It "encerra com ExitCode 23 (nao 22) quando app.enabled ou target.enabled esta desabilitado (bool ou string) e nao grava BatchResultFile" {
        $dir = Join-Path $TestDrive ("send_wa_disabled_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        try {
            $cfgPath = Join-Path $dir "whatsapp-config.json"
            $batchInput = Join-Path $dir "batch_input.json"
            $batchResult = Join-Path $dir "batch_result.json"
            [System.IO.File]::WriteAllText($batchInput, '[{"phase_key":"page_01","image_path":"card.png","caption":"ok"}]', (New-Object System.Text.UTF8Encoding $false))

            $cfgObj = @{
                app    = @{ enabled = "false" }
                target = @{ contactPhone = "5511999999999"; enabled = $true }
                auth   = @{ clientId = "test-disabled" }
            } | ConvertTo-Json -Depth 5
            [System.IO.File]::WriteAllText($cfgPath, $cfgObj, (New-Object System.Text.UTF8Encoding $false))

            $out = & $psExe -NoProfile -ExecutionPolicy Bypass -File $sendScript `
                -ConfigPath $cfgPath -Mode BATCH -BatchInputFile $batchInput -BatchResultFile $batchResult 2>&1
            $LASTEXITCODE | Should -Be 23
            ($out -join "`n") | Should -Match "desabilitado"
            Test-Path -LiteralPath $batchResult | Should -BeFalse
        }
        finally {
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    It "adia com ExitCode 22 sem remover Default\\Lock quando o mutex nomeado do clientId ja esta ocupado" {
        $dir = Join-Path $TestDrive ("send_wa_lock_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $clientId = "pester-lock-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
        $mutexName = "Global\AutomationHub_WA_$clientId"

        $prevAuth = $env:WHATSAPP_AUTH_PATH
        $sessionDefaultDir = Join-Path $dir "session-$clientId\Default"
        New-Item -ItemType Directory -Path $sessionDefaultDir -Force | Out-Null
        $lockFile = Join-Path $sessionDefaultDir "Lock"
        [System.IO.File]::WriteAllText($lockFile, "lock-ativo", (New-Object System.Text.UTF8Encoding $false))
        $env:WHATSAPP_AUTH_PATH = $dir

        $psThread = [PowerShell]::Create()
        $readyEvent = New-Object System.Threading.ManualResetEventSlim($false)
        $releaseEvent = New-Object System.Threading.ManualResetEventSlim($false)
        try {
            $null = $psThread.AddScript({
                param($mName, $ready, $release)
                $m = New-Object System.Threading.Mutex($false, $mName)
                $owned = $false
                try {
                    $owned = $m.WaitOne(5000)
                    $ready.Set()
                    $null = $release.Wait(15000)
                }
                finally {
                    if ($owned) {
                        try { $m.ReleaseMutex() } catch [System.ApplicationException] {}
                    }
                    $m.Dispose()
                }
            }).AddArgument($mutexName).AddArgument($readyEvent).AddArgument($releaseEvent)

            $asyncHandle = $psThread.BeginInvoke()
            $readyEvent.Wait(5000) | Should -BeTrue

            $out = & $psExe -NoProfile -ExecutionPolicy Bypass -File $sendScript `
                -Message "teste" -Phone "5511999999999" -ClientId $clientId -SessionLockTimeoutMs 100 2>&1
            $LASTEXITCODE | Should -Be 22
            ($out -join "`n") | Should -Match "Adiando envio com exit 22"
            Test-Path -LiteralPath $lockFile | Should -BeTrue
        }
        finally {
            $releaseEvent.Set()
            if ($asyncHandle) {
                try { $psThread.EndInvoke($asyncHandle) } catch [System.Exception] {}
            }
            $psThread.Dispose()
            $readyEvent.Dispose()
            $releaseEvent.Dispose()
            if ($null -eq $prevAuth) {
                Remove-Item Env:\WHATSAPP_AUTH_PATH -ErrorAction SilentlyContinue
            }
            else {
                $env:WHATSAPP_AUTH_PATH = $prevAuth
            }
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    It "expoe parametros opcionais QuotedMessageId e SendResultFile, repassa valores novos + NODE_PATH ao filho, escapa argv CRT e restaura env sem vazar nem falhar com daemon local" {
        $cmd = Get-Command $sendScript
        $cmd.Parameters.ContainsKey("QuotedMessageId") | Should -BeTrue
        $cmd.Parameters["QuotedMessageId"].ParameterType | Should -Be ([string])
        $cmd.Parameters.ContainsKey("SendResultFile") | Should -BeTrue
        $cmd.Parameters["SendResultFile"].ParameterType | Should -Be ([string])

        $dir = Join-Path $TestDrive ("send_wa_quote_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $clientId = "pester-quote-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
        $resultFile = Join-Path $dir "send_result.json"
        $probeJson = Join-Path $dir "child_probe.json"
        $probeJs = Join-Path $dir "child_probe.js"
        $probeJsonEsc = $probeJson -replace '\\', '/'
        $probeScript = @"
const fs = require('fs');
fs.writeFileSync('$probeJsonEsc', JSON.stringify({
    quoted: process.env.HUB_WA_QUOTED_MESSAGE_ID || null,
    sendResult: process.env.HUB_WA_SEND_RESULT_FILE || null,
    nodePath: process.env.NODE_PATH || null,
    argv: process.argv.slice(2)
}));
"@
        [System.IO.File]::WriteAllText($probeJs, $probeScript, (New-Object System.Text.UTF8Encoding $false))

        $prevAuth = $env:WHATSAPP_AUTH_PATH
        $prevQuoted = $env:HUB_WA_QUOTED_MESSAGE_ID
        $prevSendResult = $env:HUB_WA_SEND_RESULT_FILE
        $prevNodePath = $env:NODE_PATH
        $prevNodeOptions = $env:NODE_OPTIONS
        $prevHadCim = Test-Path Function:\global:Get-CimInstance
        $prevCimDef = if ($prevHadCim) { (Get-Item Function:\global:Get-CimInstance).ScriptBlock } else { $null }

        $env:WHATSAPP_AUTH_PATH = $dir
        $env:HUB_WA_QUOTED_MESSAGE_ID = "anterior-quoted"
        $env:HUB_WA_SEND_RESULT_FILE = "anterior-result"
        $env:NODE_PATH = "anterior-node-path"
        $probeJsForward = $probeJs -replace '\\', '/'
        $env:NODE_OPTIONS = "--require=`"$probeJsForward`""
        # Isola de qualquer daemon local rodando na maquina
        function global:Get-CimInstance { @() }

        $execComAspasEBarra = 'exec "com" aspas\'
        try {
            & $sendScript `
                -Message "teste quote" -Phone "5511999999999" -ClientId $clientId `
                -ExecId $execComAspasEBarra `
                -QuotedMessageId "  true_5511999999999@c.us_Q1  " -SendResultFile $resultFile 2>&1 | Out-Null
            $LASTEXITCODE | Should -Be 21

            Test-Path -LiteralPath $probeJson | Should -BeTrue
            $observado = [System.IO.File]::ReadAllText($probeJson, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
            $observado.quoted | Should -Be "true_5511999999999@c.us_Q1"
            $observado.sendResult | Should -Be $resultFile
            $observado.nodePath | Should -Not -Be "anterior-node-path"
            $observado.argv[0] | Should -Be $execComAspasEBarra

            # Restauracao das variaveis no processo pai
            $env:HUB_WA_QUOTED_MESSAGE_ID | Should -Be "anterior-quoted"
            $env:HUB_WA_SEND_RESULT_FILE | Should -Be "anterior-result"
            $env:NODE_PATH | Should -Be "anterior-node-path"

            # Segundo disparo com variaveis originalmente ausentes: nao pode vazar env no pai
            Remove-Item Env:\HUB_WA_QUOTED_MESSAGE_ID -ErrorAction SilentlyContinue
            Remove-Item Env:\HUB_WA_SEND_RESULT_FILE -ErrorAction SilentlyContinue
            Remove-Item Env:\NODE_PATH -ErrorAction SilentlyContinue
            & $sendScript `
                -Message "teste sem vazamento" -Phone "5511999999999" -ClientId $clientId `
                -QuotedMessageId "Q2" -SendResultFile $resultFile 2>&1 | Out-Null
            $LASTEXITCODE | Should -Be 21
            Test-Path Env:\HUB_WA_QUOTED_MESSAGE_ID | Should -BeFalse
            Test-Path Env:\HUB_WA_SEND_RESULT_FILE | Should -BeFalse
            Test-Path Env:\NODE_PATH | Should -BeFalse
        }
        finally {
            if ($prevHadCim) { Set-Item Function:\global:Get-CimInstance $prevCimDef }
            else { Remove-Item Function:\global:Get-CimInstance -ErrorAction SilentlyContinue }
            if ($null -eq $prevAuth) { Remove-Item Env:\WHATSAPP_AUTH_PATH -ErrorAction SilentlyContinue } else { $env:WHATSAPP_AUTH_PATH = $prevAuth }
            if ($null -eq $prevQuoted) { Remove-Item Env:\HUB_WA_QUOTED_MESSAGE_ID -ErrorAction SilentlyContinue } else { $env:HUB_WA_QUOTED_MESSAGE_ID = $prevQuoted }
            if ($null -eq $prevSendResult) { Remove-Item Env:\HUB_WA_SEND_RESULT_FILE -ErrorAction SilentlyContinue } else { $env:HUB_WA_SEND_RESULT_FILE = $prevSendResult }
            if ($null -eq $prevNodePath) { Remove-Item Env:\NODE_PATH -ErrorAction SilentlyContinue } else { $env:NODE_PATH = $prevNodePath }
            if ($null -eq $prevNodeOptions) { Remove-Item Env:\NODE_OPTIONS -ErrorAction SilentlyContinue } else { $env:NODE_OPTIONS = $prevNodeOptions }
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    It "remove apenas LOCK e SingletonLock sem crash op_Addition com 1 arquivo e preserva blocklist" {
        $dir = Join-Path $TestDrive ("send_wa_locks_clean_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $clientId = "pester-clean-" + [guid]::NewGuid().ToString("N").Substring(0, 8)
        $sessionDir = Join-Path $dir "session-$clientId"
        $defaultDir = Join-Path $sessionDir "Default"
        New-Item -ItemType Directory -Path $defaultDir -Force | Out-Null
        $lockUnico = Join-Path $defaultDir "LOCK"
        $singletonLock = Join-Path $sessionDir "SingletonLock"
        $naoLock = Join-Path $defaultDir "blocklist"
        [System.IO.File]::WriteAllText($lockUnico, "x", (New-Object System.Text.UTF8Encoding $false))
        [System.IO.File]::WriteAllText($singletonLock, "x", (New-Object System.Text.UTF8Encoding $false))
        [System.IO.File]::WriteAllText($naoLock, "preservar", (New-Object System.Text.UTF8Encoding $false))

        $prevAuth = $env:WHATSAPP_AUTH_PATH
        $prevHadCim = Test-Path Function:\global:Get-CimInstance
        $prevCimDef = if ($prevHadCim) { (Get-Item Function:\global:Get-CimInstance).ScriptBlock } else { $null }
        $env:WHATSAPP_AUTH_PATH = $dir
        function global:Get-CimInstance { @() }
        try {
            & $sendScript -Message "teste locks" -Phone "5511999999999" -ClientId $clientId 2>&1 | Out-Null
            $LASTEXITCODE | Should -Be 21
            Test-Path -LiteralPath $lockUnico | Should -BeFalse
            Test-Path -LiteralPath $singletonLock | Should -BeFalse
            Test-Path -LiteralPath $naoLock | Should -BeTrue
        }
        finally {
            if ($prevHadCim) { Set-Item Function:\global:Get-CimInstance $prevCimDef }
            else { Remove-Item Function:\global:Get-CimInstance -ErrorAction SilentlyContinue }
            if ($null -eq $prevAuth) { Remove-Item Env:\WHATSAPP_AUTH_PATH -ErrorAction SilentlyContinue } else { $env:WHATSAPP_AUTH_PATH = $prevAuth }
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    It "aborta fail-closed com exit 22 sem derrubar processos quando CIM falha ao consultar daemon" {
        $prevHadCim = Test-Path Function:\global:Get-CimInstance
        $prevCimDef = if ($prevHadCim) { (Get-Item Function:\global:Get-CimInstance).ScriptBlock } else { $null }
        function global:Get-CimInstance { throw [System.InvalidOperationException]::new("cim indisponivel") }
        try {
            $out = & $sendScript -Message "teste cim" -Phone "5511999999999" -ClientId "cim-fail" *>&1
            $LASTEXITCODE | Should -Be 22
            ($out -join "`n") | Should -Match "fail-closed"
        }
        finally {
            if ($prevHadCim) { Set-Item Function:\global:Get-CimInstance $prevCimDef }
            else { Remove-Item Function:\global:Get-CimInstance -ErrorAction SilentlyContinue }
        }
    }

    It "falha com exit 1 quando ConfigPath inexistente e preserva ClientId/caminhos absolutos no ConfigPath valido" {
        $inexistente = Join-Path $TestDrive ("nao_existe_" + [guid]::NewGuid().ToString("N") + ".json")
        $out1 = & $psExe -NoProfile -ExecutionPolicy Bypass -File $sendScript -ConfigPath $inexistente 2>&1
        $LASTEXITCODE | Should -Be 1
        ($out1 -join "`n") | Should -Match "nao encontrado"

        # ConfigPath valido com textFile absoluto e sem auth.clientId preserva -ClientId informado
        $dir = Join-Path $TestDrive ("send_wa_cfg_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $prevAuth = $env:WHATSAPP_AUTH_PATH
        $prevHadCim = Test-Path Function:\global:Get-CimInstance
        $prevCimDef = if ($prevHadCim) { (Get-Item Function:\global:Get-CimInstance).ScriptBlock } else { $null }
        $env:WHATSAPP_AUTH_PATH = $dir
        function global:Get-CimInstance { @() }
        try {
            $txtAbs = Join-Path $dir "msg_abs.txt"
            [System.IO.File]::WriteAllText($txtAbs, "conteudo absoluto", (New-Object System.Text.UTF8Encoding $false))
            $cfgPath = Join-Path $dir "whatsapp-config.json"
            $cfgObj = @{
                app     = @{ enabled = $true }
                target  = @{ contactPhone = "5511999999999"; enabled = $true }
                auth    = @{}
                message = @{ textFile = $txtAbs; sendAttachment = $false }
            } | ConvertTo-Json -Depth 5
            [System.IO.File]::WriteAllText($cfgPath, $cfgObj, (New-Object System.Text.UTF8Encoding $false))

            $out2 = & $sendScript -ConfigPath $cfgPath -ClientId "perfil-preservado" *>&1
            $LASTEXITCODE | Should -Be 21
            ($out2 -join "`n") | Should -Match "perfil-preservado"
        }
        finally {
            if ($prevHadCim) { Set-Item Function:\global:Get-CimInstance $prevCimDef }
            else { Remove-Item Function:\global:Get-CimInstance -ErrorAction SilentlyContinue }
            if ($null -eq $prevAuth) { Remove-Item Env:\WHATSAPP_AUTH_PATH -ErrorAction SilentlyContinue } else { $env:WHATSAPP_AUTH_PATH = $prevAuth }
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }

    It "dispensa Phone e Message em -Mode LIST_GROUPS e falha com exit 1 sem Phone em AUTO" {
        $outAuto = & $psExe -NoProfile -ExecutionPolicy Bypass -File $sendScript -Message "oi" -Mode "AUTO" 2>&1
        $LASTEXITCODE | Should -Be 1
        ($outAuto -join "`n") | Should -Match "Telefone/ChatId"

        $dir = Join-Path $TestDrive ("send_wa_lg_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $prevAuth = $env:WHATSAPP_AUTH_PATH
        $prevHadCim = Test-Path Function:\global:Get-CimInstance
        $prevCimDef = if ($prevHadCim) { (Get-Item Function:\global:Get-CimInstance).ScriptBlock } else { $null }
        $env:WHATSAPP_AUTH_PATH = $dir
        function global:Get-CimInstance { @() }
        try {
            & $sendScript -Mode "LIST_GROUPS" -ClientId "lg-pester" 2>&1 | Out-Null
            $LASTEXITCODE | Should -Be 21
        }
        finally {
            if ($prevHadCim) { Set-Item Function:\global:Get-CimInstance $prevCimDef }
            else { Remove-Item Function:\global:Get-CimInstance -ErrorAction SilentlyContinue }
            if ($null -eq $prevAuth) { Remove-Item Env:\WHATSAPP_AUTH_PATH -ErrorAction SilentlyContinue } else { $env:WHATSAPP_AUTH_PATH = $prevAuth }
            Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}
