BeforeAll {
    $here = $PSScriptRoot
    if ([string]::IsNullOrWhiteSpace($here)) {
        $here = Split-Path -Parent $PSCommandPath
    }
    $repoRoot = Split-Path -Parent (Split-Path -Parent $here)
    Import-Module (Join-Path $repoRoot "lib\Lib-WhatsAppBatch.psm1") -Force

    # Simula o erro HTTP do PS 5.1 (WebException.Response) sem rede. Tipos C# para as mocks,
    # que rodam no escopo do modulo e enxergam apenas tipos globais.
    if (-not ('FakeHttpResponse' -as [type])) {
        Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Net;
using System.Text;
using System.Threading.Tasks;

public class FakeHttpResponse
{
    private readonly int _status;
    private readonly string _corpo;

    public FakeHttpResponse(int status, string corpo)
    {
        _status = status;
        _corpo = corpo ?? "";
    }

    public HttpStatusCode StatusCode { get { return (HttpStatusCode)_status; } }

    public Stream GetResponseStream()
    {
        return new MemoryStream(Encoding.UTF8.GetBytes(_corpo));
    }
}

public class FakePs7HttpContent
{
    private readonly string _corpo;

    public FakePs7HttpContent(string corpo)
    {
        _corpo = corpo ?? "";
    }

    public Task<string> ReadAsStringAsync()
    {
        return Task.FromResult(_corpo);
    }
}

public class FakePs7HttpResponse
{
    private readonly int _status;
    private readonly FakePs7HttpContent _content;

    public FakePs7HttpResponse(int status, string corpo)
    {
        _status = status;
        _content = new FakePs7HttpContent(corpo);
    }

    public HttpStatusCode StatusCode { get { return (HttpStatusCode)_status; } }

    public FakePs7HttpContent Content { get { return _content; } }
}

public class FakeHttpErrorException : Exception
{
    private readonly object _response;

    public FakeHttpErrorException(string mensagem, object response) : base(mensagem)
    {
        _response = response;
    }

    public object Response { get { return _response; } }
}
'@
    }

    function New-FixturesDaemon {
        $dir = Join-Path $TestDrive ("wa_daemon_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $entrada = Join-Path $dir "batch_input.json"
        $json = '[{"phase_key":"page_01","image_path":"card_01.png","caption":"Pag 1"},{"phase_key":"page_02","image_path":"card_02.png","caption":"Pag 2"}]'
        [System.IO.File]::WriteAllText($entrada, $json, (New-Object System.Text.UTF8Encoding $false))
        return [pscustomobject]@{ Entrada = $entrada; Saida = (Join-Path $dir "batch_result.json") }
    }

    function Invoke-LoteDaemonTeste {
        param([string]$Entrada, [string]$Saida)
        return Invoke-WhatsAppDaemonBatch -Port "8765" -Token ("t" * 40) -ExecId "exec-teste" -ClientId "hub-global" -ChatTarget "5511999999999" -BatchInputFile $Entrada -BatchResultFile $Saida
    }
}

Describe "Get-WhatsAppDaemonRoute" {
    It "devolve 'spawn' quando nenhum processo do daemon esta vivo (WHATSAPP_DAEMON_ENABLED nao e' entrada da regra)" {
        Get-WhatsAppDaemonRoute -DaemonRunning $false -ClientId "hub-global" -HealthState "" -HealthClientId "" | Should -Be "spawn"
        Get-WhatsAppDaemonRoute -DaemonRunning $false -ClientId "hub-global" -HealthState "ready" -HealthClientId "hub-global" | Should -Be "spawn"
    }

    It "devolve 'spawn' quando o daemon vivo segura OUTRO perfil (perfis diferentes nao conflitam)" {
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "ready" -HealthClientId "outro-perfil" | Should -Be "spawn"
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "starting" -HealthClientId "outro-perfil" | Should -Be "spawn"
    }

    It "devolve 'defer' quando o daemon vivo e do MESMO perfil mas nao esta pronto" {
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "starting" -HealthClientId "hub-global" | Should -Be "defer"
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "warming" -HealthClientId "hub-global" | Should -Be "defer"
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "reconnecting" -HealthClientId "hub-global" | Should -Be "defer"
    }

    It "devolve 'defer' quando o health esta indisponivel ou recusou o token (401), sem client_id conhecido" {
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "" -HealthClientId "" | Should -Be "defer"
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "unauthorized" -HealthClientId "" | Should -Be "defer"
    }

    It "devolve 'daemon' quando o daemon vivo e do mesmo perfil e esta 'ready'" {
        Get-WhatsAppDaemonRoute -DaemonRunning $true -ClientId "hub-global" -HealthState "ready" -HealthClientId "hub-global" | Should -Be "daemon"
    }
}

Describe "Invoke-WhatsAppDaemonBatch" {
    It "HTTP 200 devolve 0 e grava o arquivo de resultado em UTF-8 sem BOM" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{
                StatusCode = 200
                Content    = '{"results":[{"phase_key":"page_01","success":true,"error":null},{"phase_key":"page_02","success":true,"error":null}]}'
            }
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 0
        Test-Path -LiteralPath $fx.Saida | Should -BeTrue

        $bytes = [System.IO.File]::ReadAllBytes($fx.Saida)
        (($bytes[0] -eq 239) -and ($bytes[1] -eq 187) -and ($bytes[2] -eq 191)) | Should -BeFalse
        $parsed = [System.IO.File]::ReadAllText($fx.Saida, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        @($parsed).Count | Should -Be 2
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter { "$Uri" -eq "http://127.0.0.1:8765/batch" }
    }

    It "HTTP 503 devolve 22 e nao grava arquivo de resultado" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 503", [FakeHttpResponse]::new(503, '{"error":"not_connected"}')))
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 22
        Test-Path -LiteralPath $fx.Saida | Should -BeFalse
    }

    It "HTTP 500 com results devolve 24 e grava os results parciais" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 500", [FakeHttpResponse]::new(500, '{"error":"boom","results":[{"phase_key":"page_01","success":true,"error":null},{"phase_key":"page_02","success":false,"error":"DAEMON_ERROR"}]}')))
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 24
        Test-Path -LiteralPath $fx.Saida | Should -BeTrue
        $parsed = [System.IO.File]::ReadAllText($fx.Saida, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        @($parsed).Count | Should -Be 2
        $parsed[0].success | Should -BeTrue
        $parsed[1].error | Should -Be "DAEMON_ERROR"
    }

    It "o corpo do lote leva client_id do perfil e items planos sem aninhamento no PS 5.1" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"results":[{"phase_key":"page_01","success":true,"error":null},{"phase_key":"page_02","success":true,"error":null}]}' }
        }

        Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida | Should -Be 0
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            $payload = ConvertFrom-Json ([System.Text.Encoding]::UTF8.GetString($Body))
            ($payload.client_id -eq "hub-global") -and ($payload.items[0].phase_key -eq "page_01")
        }
    }

    It "lote com 1 unico item serializa items como array JSON sem achatar para objeto" {
        $dir = Join-Path $TestDrive ("wa_daemon_single_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $entrada = Join-Path $dir "batch_input.json"
        $saida = Join-Path $dir "batch_result.json"
        [System.IO.File]::WriteAllText($entrada, '[{"phase_key":"page_01","image_path":"card_01.png","caption":"Unico"}]', (New-Object System.Text.UTF8Encoding $false))

        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"results":[{"phase_key":"page_01","success":true,"error":null}]}' }
        }

        Invoke-LoteDaemonTeste -Entrada $entrada -Saida $saida | Should -Be 0
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            $raw = [System.Text.Encoding]::UTF8.GetString($Body)
            $raw.Contains('"items":[{')
        }
    }

    It "HTTP 200 com item success=false devolve 4 (paridade com WhatsApp-Core.js)" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{
                StatusCode = 200
                Content    = '{"results":[{"phase_key":"page_01","success":true,"error":null},{"phase_key":"page_02","success":false,"error":"timeout"}]}'
            }
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 4
        Test-Path -LiteralPath $fx.Saida | Should -BeTrue
    }

    It "HTTP 200 com results vazio devolve 4" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"results":[]}' }
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 4
    }

    It "sem resposta HTTP devolve 24 e nao grava arquivo de resultado" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("conexao recusada", $null))
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida
        $codigo | Should -Be 24
        Test-Path -LiteralPath $fx.Saida | Should -BeFalse
    }
}

Describe "Get-WhatsAppDaemonHealth" {
    It "HTTP 401 no health devolve State 'unauthorized' e ClientId vazio" {
        Mock Invoke-RestMethod -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 401", [FakeHttpResponse]::new(401, '{"error":"unauthorized"}')))
        }
        $saude = Get-WhatsAppDaemonHealth -Port "8765" -Token ("t" * 40)
        $saude.State | Should -Be "unauthorized"
        $saude.ClientId | Should -Be ""
    }

    It "health ok devolve o state e o client_id do daemon" {
        Mock Invoke-RestMethod -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ state = "ready"; client_id = "hub-global" }
        }
        $saude = Get-WhatsAppDaemonHealth -Port "8765" -Token ("t" * 40)
        $saude.State | Should -Be "ready"
        $saude.ClientId | Should -Be "hub-global"
    }

    It "health sem campo client_id devolve ClientId vazio sem quebrar" {
        Mock Invoke-RestMethod -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ state = "starting" }
        }
        $saude = Get-WhatsAppDaemonHealth -Port "8765" -Token ("t" * 40)
        $saude.State | Should -Be "starting"
        $saude.ClientId | Should -Be ""
    }

    It "sem resposta HTTP devolve State e ClientId vazios" {
        Mock Invoke-RestMethod -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("conexao recusada", $null))
        }
        $saude = Get-WhatsAppDaemonHealth -Port "8765" -Token ("t" * 40)
        $saude.State | Should -Be ""
        $saude.ClientId | Should -Be ""
    }
}

Describe "Invoke-WhatsAppDaemonSend" {
    BeforeAll {
        function Invoke-EnvioDaemonTeste {
            param([string]$Anexo = "")
            return Invoke-WhatsAppDaemonSend -Port "8765" -Token ("t" * 40) -ExecId "exec-teste" -ClientId "hub-global" -ChatTarget "5511999999999" -Caption "Mensagem de teste" -AttachmentPath $Anexo
        }
    }

    It "HTTP 200 devolve 0 e envia POST /send com client_id, chat_id e attachment_path null (so texto)" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"ok":true}' }
        }
        Invoke-EnvioDaemonTeste | Should -Be 0
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            ("$Uri" -eq "http://127.0.0.1:8765/send") -and
            (([System.Text.Encoding]::UTF8.GetString($Body)) -match '"client_id":\s*"hub-global"') -and
            (([System.Text.Encoding]::UTF8.GetString($Body)) -match '"chat_id":\s*"5511999999999@c\.us"') -and
            (([System.Text.Encoding]::UTF8.GetString($Body)) -match '"attachment_path":\s*null')
        }
    }

    It "com anexo envia attachment_path com o caminho informado" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"ok":true}' }
        }
        Invoke-EnvioDaemonTeste -Anexo "card_01.png" | Should -Be 0
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            ([System.Text.Encoding]::UTF8.GetString($Body)) -match '"attachment_path":\s*"card_01\.png"'
        }
    }

    It "HTTP 503 devolve 22 (daemon nao pronto ou sem CONNECTED)" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 503", [FakeHttpResponse]::new(503, '{"error":"not_connected"}')))
        }
        Invoke-EnvioDaemonTeste | Should -Be 22
    }

    It "HTTP 409 (client_mismatch) devolve 24, nunca 22 nem spawn" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 409", [FakeHttpResponse]::new(409, '{"error":"client_mismatch"}')))
        }
        Invoke-EnvioDaemonTeste | Should -Be 24
    }

    It "HTTP 500 devolve 24" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 500", [FakeHttpResponse]::new(500, '{"error":"falha simulada"}')))
        }
        Invoke-EnvioDaemonTeste | Should -Be 24
    }

    It "sem resposta HTTP devolve 24" {
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("conexao recusada", $null))
        }
        Invoke-EnvioDaemonTeste | Should -Be 24
    }

    It "envia quoted_message_id no corpo quando QuotedMessageId e informado e grava SendResultFile em UTF-8 sem BOM no HTTP 200" {
        $dir = Join-Path $TestDrive ("wa_send_res_" + [guid]::NewGuid().ToString("N"))
        $resultFile = Join-Path $dir "sub\send_result.json"
        $payloadResp = '{"ok":true,"message_id":"true_5511999999999@c.us_M1","quoted_message_id":"true_5511999999999@c.us_Q1","fallback_without_quote":false}'
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = $payloadResp }
        }.GetNewClosure()

        $codigo = Invoke-WhatsAppDaemonSend `
            -Port "8765" -Token ("t" * 40) -ExecId "exec-quote" -ClientId "hub-global" `
            -ChatTarget "5511999999999" -Caption "Resposta" `
            -QuotedMessageId "  true_5511999999999@c.us_Q1  " -SendResultFile $resultFile

        $codigo | Should -Be 0
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            $bodyJson = ([System.Text.Encoding]::UTF8.GetString($Body)) | ConvertFrom-Json
            $bodyJson.quoted_message_id -eq "true_5511999999999@c.us_Q1"
        }
        Test-Path -LiteralPath $resultFile | Should -BeTrue
        $bytes = [System.IO.File]::ReadAllBytes($resultFile)
        (($bytes[0] -eq 239) -and ($bytes[1] -eq 187) -and ($bytes[2] -eq 191)) | Should -BeFalse
        $parsed = [System.IO.File]::ReadAllText($resultFile, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        $parsed.ok | Should -BeTrue
        $parsed.message_id | Should -Be "true_5511999999999@c.us_M1"
        $parsed.quoted_message_id | Should -Be "true_5511999999999@c.us_Q1"
        $parsed.fallback_without_quote | Should -BeFalse
    }

    It "nao inclui quoted_message_id quando vazio e nao grava SendResultFile em erro HTTP" {
        $dir = Join-Path $TestDrive ("wa_send_err_" + [guid]::NewGuid().ToString("N"))
        $resultFile = Join-Path $dir "send_result.json"
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 503", [FakeHttpResponse]::new(503, '{"error":"not_connected"}')))
        }

        $codigo = Invoke-WhatsAppDaemonSend `
            -Port "8765" -Token ("t" * 40) -ExecId "exec-err" -ClientId "hub-global" `
            -ChatTarget "5511999999999" -Caption "Sem quote" `
            -QuotedMessageId "   " -SendResultFile $resultFile

        $codigo | Should -Be 22
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            $bodyJson = ([System.Text.Encoding]::UTF8.GetString($Body)) | ConvertFrom-Json
            $null -eq $bodyJson.PSObject.Properties["quoted_message_id"]
        }
        Test-Path -LiteralPath $resultFile | Should -BeFalse
    }

    It "mantem return 0 quando HTTP 200 ja confirmou envio mas falha ao gravar SendResultFile" {
        $dirExistente = Join-Path $TestDrive ("wa_send_dir_err_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dirExistente -Force | Out-Null
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"ok":true,"message_id":"m1"}' }
        }

        # Passar um diretorio existente como arquivo causa falha de I/O no WriteAllText, mas HTTP 200 deve retornar 0
        $codigo = Invoke-WhatsAppDaemonSend `
            -Port "8765" -Token ("t" * 40) -ExecId "exec-io-err" -ClientId "hub-global" `
            -ChatTarget "5511999999999" -Caption "Texto" -SendResultFile $dirExistente
        $codigo | Should -Be 0
    }
}

Describe "Select-WhatsAppStaleProcessIds" {
    BeforeAll {
        function New-ProcessoFake {
            param([int]$Id, [int]$Pai, [string]$Nome, [string]$Cmd, [string]$Caminho, $Criacao)
            return [pscustomobject]@{
                ProcessId       = $Id
                ParentProcessId = $Pai
                Name            = $Nome
                CommandLine     = $Cmd
                ExecutablePath  = $Caminho
                CreationDate    = $Criacao
            }
        }

        # Arvore: daemon (100) -> chrome 101 -> chrome 102 (neto) e chrome 103; orfaos e casos de borda.
        function Get-ProcessosFixture {
            param([datetime]$Agora)
            $antigo = $Agora.AddMinutes(-5)
            return @(
                New-ProcessoFake -Id 100 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\lib\whatsapp-daemon.js' -Caminho 'Program Files\nodejs\node.exe' -Criacao $antigo
                New-ProcessoFake -Id 101 -Pai 100 -Nome "chrome.exe" -Cmd 'chrome --type=browser --user-data-dir=Automacoes\lib\auth' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
                New-ProcessoFake -Id 102 -Pai 101 -Nome "chrome.exe" -Cmd 'chrome --type=renderer' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
                New-ProcessoFake -Id 103 -Pai 100 -Nome "chrome.exe" -Cmd 'chrome --type=gpu' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
                New-ProcessoFake -Id 200 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=Automacoes\Logs' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
                New-ProcessoFake -Id 201 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=Automacoes\recente' -Caminho 'Chrome\chrome.exe' -Criacao $Agora.AddSeconds(-3)
                New-ProcessoFake -Id 202 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\x.js' -Caminho 'Program Files\nodejs\node.exe' -Criacao $antigo
                New-ProcessoFake -Id 203 -Pai 1 -Nome "chrome_crashpad_handler.exe" -Cmd 'handler Automacoes' -Caminho 'Chrome\handler.exe' -Criacao $antigo
                New-ProcessoFake -Id 204 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=Automacoes\sem-data' -Caminho 'Chrome\chrome.exe' -Criacao $null
                New-ProcessoFake -Id 300 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=Outro' -Caminho 'Outro\chrome.exe' -Criacao $antigo
            )
        }
    }

    It "protege o daemon e toda a arvore de descendentes e encerra so' os orfaos antigos do repositorio" {
        $agora = [datetime]"2026-11-18 12:00:00"
        $ids = @(Select-WhatsAppStaleProcessIds -Processes (Get-ProcessosFixture -Agora $agora) -DaemonPids @(100) -Now $agora)
        (($ids | Sort-Object) -join ",") | Should -Be "200,202,204"
    }

    It "sem PID do daemon informado, o filho direto vira candidato (a protecao vem da arvore, nao do nome)" {
        $agora = [datetime]"2026-11-18 12:00:00"
        $ids = @(Select-WhatsAppStaleProcessIds -Processes (Get-ProcessosFixture -Agora $agora) -DaemonPids @() -Now $agora)
        (($ids | Sort-Object) -join ",") | Should -Be "101,200,202,204"
    }

    It "devolve lista vazia quando nao ha processos" {
        $agora = [datetime]"2026-11-18 12:00:00"
        $ids = @(Select-WhatsAppStaleProcessIds -Processes @() -DaemonPids @() -Now $agora)
        $ids.Count | Should -Be 0
    }

    It "com -ClientId filtra chrome.exe por --user-data-dir/session-<ClientId> e node.exe por WhatsApp-Core.js protegendo outros perfis, open-whatsapp-session.js e Dashboard" {
        $agora = [datetime]"2026-11-18 12:00:00"
        $antigo = $agora.AddMinutes(-5)
        $procs = @(
            New-ProcessoFake -Id 10 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=auth\session-hub-global --type=browser' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
            New-ProcessoFake -Id 11 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --user-data-dir=auth\session-outro --type=browser' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
            New-ProcessoFake -Id 12 -Pai 1 -Nome "chrome.exe" -Cmd 'chrome --type=renderer' -Caminho 'Chrome\chrome.exe' -Criacao $antigo
            New-ProcessoFake -Id 13 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\lib\WhatsApp-Core.js exec AUTO hub-global' -Caminho 'node.exe' -Criacao $antigo
            New-ProcessoFake -Id 14 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\lib\open-whatsapp-session.js' -Caminho 'node.exe' -Criacao $antigo
            New-ProcessoFake -Id 15 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\Dashboard\node_modules\vite\bin\vite.js' -Caminho 'node.exe' -Criacao $antigo
        )
        $ids = @(Select-WhatsAppStaleProcessIds -Processes $procs -DaemonPids @() -Now $agora -ClientId "hub-global")
        (($ids | Sort-Object) -join ",") | Should -Be "10,13"
    }

    It "com -ClientId em node.exe exige argumento delimitado (mesmo ClientId vs outro vs prefixo similar hub vs hub-global)" {
        $agora = [datetime]"2026-11-18 12:00:00"
        $antigo = $agora.AddMinutes(-5)
        $procs = @(
            New-ProcessoFake -Id 20 -Pai 1 -Nome "node.exe" -Cmd 'node "Automacoes\lib\WhatsApp-Core.js" "exec-1" "AUTO" "hub" "5511999999999"' -Caminho 'node.exe' -Criacao $antigo
            New-ProcessoFake -Id 21 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\lib\WhatsApp-Core.js exec-2 AUTO hub' -Caminho 'node.exe' -Criacao $antigo
            New-ProcessoFake -Id 22 -Pai 1 -Nome "node.exe" -Cmd 'node "Automacoes\lib\WhatsApp-Core.js" "exec-3" "AUTO" "hub-global" "5511999999999"' -Caminho 'node.exe' -Criacao $antigo
            New-ProcessoFake -Id 23 -Pai 1 -Nome "node.exe" -Cmd 'node Automacoes\lib\WhatsApp-Core.js exec-4 AUTO outro-perfil 5511999999999' -Caminho 'node.exe' -Criacao $antigo
        )
        $idsHub = @(Select-WhatsAppStaleProcessIds -Processes $procs -DaemonPids @() -Now $agora -ClientId "hub")
        (($idsHub | Sort-Object) -join ",") | Should -Be "20,21"

        $idsHubGlobal = @(Select-WhatsAppStaleProcessIds -Processes $procs -DaemonPids @() -Now $agora -ClientId "hub-global")
        (($idsHubGlobal | Sort-Object) -join ",") | Should -Be "22"
    }
}

Describe "Get-WhatsAppDaemonEnvironment" {
    It "descarta segredos do Orchestrator/Oracle/SMTP e mantem apenas allowlist e variaveis do daemon" {
        # Valor em variavel separada para o fixture nao disparar o gate Test-ZeroTrust,
        # e caminhos sobre $TestDrive para nao violar Test-PortablePaths.
        $valorFalso = "ficticio-" + "nao-deve-vazar"
        $fakePath = Join-Path $TestDrive "bin"
        $fakeSysRoot = Join-Path $TestDrive "win"
        $fakeAuth = Join-Path $TestDrive "wa_auth"
        $origem = @{
            PATH                     = $fakePath
            SystemRoot               = $fakeSysRoot
            WHATSAPP_AUTH_PATH       = $fakeAuth
            WHATSAPP_DAEMON_LOG      = (Join-Path $TestDrive "daemon.log")
            ORCHESTRATOR_API_KEY     = $valorFalso
            ORACLE_READONLY_PASSWORD = $valorFalso
            MT_EMAIL_TO              = "lista@empresa.local"
            SMTP_PASSWORD            = $valorFalso
        }

        $filtrado = Get-WhatsAppDaemonEnvironment `
            -Token ("t" * 40) `
            -Port "8765" `
            -ClientId "hub-global" `
            -MaxNotReadyMs "60000" `
            -SourceEnvironment $origem

        $filtrado.ContainsKey("ORCHESTRATOR_API_KEY") | Should -BeFalse
        $filtrado.ContainsKey("ORACLE_READONLY_PASSWORD") | Should -BeFalse
        $filtrado.ContainsKey("MT_EMAIL_TO") | Should -BeFalse
        $filtrado.ContainsKey("SMTP_PASSWORD") | Should -BeFalse

        $filtrado["PATH"] | Should -Be $fakePath
        $filtrado["SystemRoot"] | Should -Be $fakeSysRoot
        $filtrado["WHATSAPP_AUTH_PATH"] | Should -Be $fakeAuth
        $filtrado["WHATSAPP_DAEMON_LOG"] | Should -Be (Join-Path $TestDrive "daemon.log")
        $filtrado["WHATSAPP_DAEMON_TOKEN"] | Should -Be ("t" * 40)
        $filtrado["WHATSAPP_DAEMON_PORT"] | Should -Be "8765"
        $filtrado["WHATSAPP_DAEMON_CLIENT_ID"] | Should -Be "hub-global"
        $filtrado["WHATSAPP_DAEMON_MAX_NOT_READY_MS"] | Should -Be "60000"
    }
}

Describe "Read-WhatsAppHttpErrorBody e compatibilidade PS 5.1 / PS 7" {
    It "le o corpo a partir de HttpWebResponse (PS 5.1 GetResponseStream)" {
        $resp = [FakeHttpResponse]::new(500, '{"error":"ps51"}')
        Read-WhatsAppHttpErrorBody -Resposta $resp | Should -Be '{"error":"ps51"}'
    }

    It "le o corpo a partir de ErrorDetails.Message (PS 7) e Content.ReadAsStringAsync" {
        $erroComDetalhes = [pscustomobject]@{
            ErrorDetails = [pscustomobject]@{ Message = '{"error":"ps7-details"}' }
        }
        Read-WhatsAppHttpErrorBody -ErrorRecord $erroComDetalhes -Resposta $null | Should -Be '{"error":"ps7-details"}'

        $respPs7 = [FakePs7HttpResponse]::new(500, '{"error":"ps7-content"}')
        Read-WhatsAppHttpErrorBody -ErrorRecord $null -Resposta $respPs7 | Should -Be '{"error":"ps7-content"}'
    }

    It "Invoke-WhatsAppDaemonBatch em resposta estilo PS 7 (sem GetResponseStream): 503 vira 22 e 500 grava results parciais" {
        $fx = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 503", [FakePs7HttpResponse]::new(503, '{"error":"not_connected"}')))
        }
        (Invoke-LoteDaemonTeste -Entrada $fx.Entrada -Saida $fx.Saida) | Should -Be 22

        $fx2 = New-FixturesDaemon
        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            throw ([FakeHttpErrorException]::new("HTTP 500", [FakePs7HttpResponse]::new(500, '{"error":"boom","results":[{"phase_key":"page_01","success":true,"error":null}]}')))
        }
        (Invoke-LoteDaemonTeste -Entrada $fx2.Entrada -Saida $fx2.Saida) | Should -Be 24
        Test-Path -LiteralPath $fx2.Saida | Should -BeTrue
        $parsed = [System.IO.File]::ReadAllText($fx2.Saida, [System.Text.Encoding]::UTF8) | ConvertFrom-Json
        @($parsed).Count | Should -Be 1
        $parsed[0].phase_key | Should -Be "page_01"
    }

    It "resolve image_path relativo contra a pasta de BatchInputFile e cria diretorio pai de BatchResultFile" {
        $dir = Join-Path $TestDrive ("wa_daemon_rel_" + [guid]::NewGuid().ToString("N"))
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        $entrada = Join-Path $dir "batch_input.json"
        $saida = Join-Path $dir "sub\nested\batch_result.json"
        [System.IO.File]::WriteAllText($entrada, '[{"phase_key":"page_01","image_path":"cards\\card_01.png","caption":"Rel"}]', (New-Object System.Text.UTF8Encoding $false))

        Mock Invoke-WebRequest -ModuleName Lib-WhatsAppBatch {
            [pscustomobject]@{ StatusCode = 200; Content = '{"results":[{"phase_key":"page_01","success":true,"error":null}]}' }
        }

        $codigo = Invoke-LoteDaemonTeste -Entrada $entrada -Saida $saida
        $codigo | Should -Be 0
        Test-Path -LiteralPath $saida | Should -BeTrue
        $esperadoImg = [System.IO.Path]::GetFullPath((Join-Path $dir "cards\card_01.png"))
        Should -Invoke Invoke-WebRequest -ModuleName Lib-WhatsAppBatch -Times 1 -Exactly -ParameterFilter {
            $payload = ConvertFrom-Json ([System.Text.Encoding]::UTF8.GetString($Body))
            $payload.items[0].image_path -eq $esperadoImg
        }
    }
}

Describe "Get-WhatsAppDaemonProcess (-ThrowOnError)" {
    It "sem -ThrowOnError devolve vazio se CIM falhar; com -ThrowOnError relanca a excecao" {
        Mock Get-CimInstance -ModuleName Lib-WhatsAppBatch { throw [System.InvalidOperationException]::new("cim indisponivel") }

        @(Get-WhatsAppDaemonProcess).Count | Should -Be 0
        { Get-WhatsAppDaemonProcess -ThrowOnError } | Should -Throw "*cim indisponivel*"
    }
}

Describe "Test-WhatsAppDaemonRelaunchDue" {
    BeforeAll {
        $agora = Get-Date -Year 2026 -Month 12 -Day 10 -Hour 8 -Minute 0 -Second 0
    }

    It "nao religa com o daemon desabilitado ou ja em execucao" {
        Test-WhatsAppDaemonRelaunchDue -Enabled $false -Running $false -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $true -Now $agora | Should -BeFalse
    }

    It "primeira tentativa so depois da carencia de ausencia (padrao 300 s)" {
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $null -Attempts 0 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $agora.AddSeconds(-299) -Attempts 0 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $agora.AddSeconds(-300) -Attempts 0 -Now $agora | Should -BeTrue
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $agora.AddSeconds(-10) -Attempts 0 -GraceSeconds 5 -Now $agora | Should -BeTrue
    }

    It "aplica backoff exponencial de 60 s a partir da ultima tentativa" {
        $ausente = $agora.AddHours(-1)
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-59) -Attempts 1 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-60) -Attempts 1 -Now $agora | Should -BeTrue
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-239) -Attempts 3 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-240) -Attempts 3 -Now $agora | Should -BeTrue
    }

    It "conta a espera a partir da saida do daemon quando ela e' posterior a ultima tentativa" {
        # Religado ha 700 s, viveu ~600 s sem ready e saiu ha 100 s: a espera de 120 s conta da saida.
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $agora.AddSeconds(-100) -LastAttempt $agora.AddSeconds(-700) -Attempts 2 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $agora.AddSeconds(-120) -LastAttempt $agora.AddSeconds(-700) -Attempts 2 -Now $agora | Should -BeTrue
    }

    It "limita a espera a 1800 s e desiste depois de MaxAttempts tentativas sem ready" {
        $ausente = $agora.AddHours(-5)
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-1799) -Attempts 9 -MaxAttempts 10 -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-1800) -Attempts 9 -MaxAttempts 10 -Now $agora | Should -BeTrue
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddHours(-3) -Attempts 4 -Now $agora | Should -BeFalse
    }

    It "adiamento (LastDeferral) segura nova checagem por 300 s sem contar tentativa" {
        $ausente = $agora.AddHours(-1)
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -Attempts 0 -LastDeferral $agora.AddSeconds(-299) -Now $agora | Should -BeFalse
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -Attempts 0 -LastDeferral $agora.AddSeconds(-300) -Now $agora | Should -BeTrue
    }

    It "LastDeferral nulo nao altera o resultado" {
        $ausente = $agora.AddHours(-1)
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -Attempts 0 -LastDeferral $null -Now $agora | Should -BeTrue
        Test-WhatsAppDaemonRelaunchDue -Enabled $true -Running $false -AbsentSince $ausente -LastAttempt $agora.AddSeconds(-59) -Attempts 1 -LastDeferral $null -Now $agora | Should -BeFalse
    }
}
