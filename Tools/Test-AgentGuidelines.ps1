# {
#   "version": "1.0.0",
#   "skill": "ai-native-development-standard",
#   "description": "Valida mecanicamente as diretrizes de agente: tamanho dos CLAUDE.md, frases proibidas, imports @, tools dos subagentes e .gitignore"
# }
[CmdletBinding()]
param(
    [string]$RootPath = "."
)

$ErrorActionPreference = "Stop"

$maxLines = 200
# Aplicado ao caminho RELATIVO a raiz (com "/" na frente), para nao excluir tudo quando a propria raiz
# estiver dentro de um desses diretorios (ex.: uma worktree em .claude/worktrees).
$excludedPathRegex = "[\\/](\.venv[^\\/]*|node_modules|\.git|\.claude[\\/]worktrees)[\\/]"

# Listas fechadas: pedidos permanentes de "pensar mais" e de "expor raciocinio" nao devem
# morar em arquivo de contexto; para ajustar profundidade usa-se effort (ajuste de sessao).
$forbiddenPhrases = @(
    "think carefully", "think step by step", "think hard",
    "pense com cuidado", "pense muito", "pense passo a passo", "raciocine passo a passo",
    "show your reasoning", "think out loud", "explain your thinking",
    "mostre seu raciocinio", "mostre seu raciocínio", "pense em voz alta",
    "explique seu raciocinio", "explique seu raciocínio"
)
# effort so em contexto de configuracao (nao pega "best-effort"); /fast so como comando de barra isolado
# (nao pega "api/fast"); ultrathink e sempre ajuste de sessao.
$sessionSettingRegex = "(?i)(?<![\w-])effort\s*:|(?<![\w-])effort\s+(alto|alta|medio|médio|baixo|baixa|low|medium|high|xhigh|max)\b|--effort\b|(?<![\w/.-])/effort\b|(?<![\w/.-])/fast(?![\w/-])|\bultrathink\b"

$root = (Resolve-Path -LiteralPath $RootPath).Path
$issues = New-Object System.Collections.Generic.List[object]

function Add-GuidelineIssue {
    param([string]$File, [string]$Rule, [string]$Detail)
    $issues.Add([pscustomobject]@{ File = $File; Rule = $Rule; Detail = $Detail })
}

function Test-ForbiddenGuidelineLines {
    param([string]$File, [string[]]$Lines)
    foreach ($prose in (Get-ProseLine -Lines $Lines)) {
        $lower = $prose.Text.ToLowerInvariant()
        foreach ($phrase in $forbiddenPhrases) {
            if ($lower.Contains($phrase)) {
                Add-GuidelineIssue -File $File -Rule "GUIDELINE_THINK_PHRASE" -Detail "linha $($prose.Number): '$phrase' nao deve ser pedido permanente em arquivo de contexto."
            }
        }
        if ($prose.Text -match $sessionSettingRegex) {
            Add-GuidelineIssue -File $File -Rule "GUIDELINE_SESSION_SETTING" -Detail "linha $($prose.Number): effort, /fast e ultrathink sao ajustes de sessao do usuario, nao de arquivo de contexto."
        }
    }
}

function Get-RelativeName {
    param([string]$FullName)
    return $FullName.Substring($root.Length).TrimStart('\', '/').Replace('\', '/')
}

function Get-ProseLine {
    # Linhas fora de cerca (``` ou ~~~), com code spans removidos: o que o Claude Code trata como texto.
    param([string[]]$Lines)
    $inFence = $false
    $number = 0
    foreach ($line in $Lines) {
        $number++
        if ($line -match '^\s*(```|~~~)') {
            $inFence = -not $inFence
            continue
        }
        if ($inFence) { continue }
        [pscustomobject]@{ Number = $number; Text = ($line -replace '`[^`]*`', '') }
    }
}

$contextFiles = @(Get-ChildItem -LiteralPath $root -Recurse -File -ErrorAction SilentlyContinue | Where-Object {
        ($_.Name -in @("CLAUDE.md", "CLAUDE.local.md")) -and (("/" + (Get-RelativeName -FullName $_.FullName)) -notmatch $excludedPathRegex)
    })
$agentsFile = Join-Path $root "AGENTS.md"
$scanFiles = @($contextFiles | ForEach-Object { $_.FullName })
if (Test-Path -LiteralPath $agentsFile -PathType Leaf) { $scanFiles += $agentsFile }

Write-Host "=== GOVERNANCA DE DIRETRIZES DE AGENTE ===" -ForegroundColor Cyan

foreach ($path in $scanFiles) {
    $name = Get-RelativeName -FullName $path
    $lines = @(Get-Content -LiteralPath $path -Encoding UTF8)

    if (($lines.Count -gt $maxLines) -and ($name -ne "AGENTS.md")) {
        Add-GuidelineIssue -File $name -Rule "GUIDELINE_TOO_LONG" -Detail "$($lines.Count) linhas; recomendado ate $maxLines por CLAUDE.md. Mova detalhe de modulo para CLAUDE.md de subpasta."
    }

    Test-ForbiddenGuidelineLines -File $name -Lines $lines

    if ($name -like "*CLAUDE*.md") {
        foreach ($prose in (Get-ProseLine -Lines $lines)) {
            foreach ($m in [regex]::Matches($prose.Text, '(?<![\w/@])@([\w.\-]+(?:/[\w.\-]+)+|[\w\-]+\.[A-Za-z]{2,4})(?![\w@])')) {
                # Pontuacao final de frase nao faz parte do caminho; "@escopo/pacote" sem extensao e pacote npm, nao import.
                $importPath = $m.Groups[1].Value.TrimEnd('.', ',', ';', ':', '!', '?')
                if ($importPath -notmatch '\.[A-Za-z0-9]+$') { continue }
                $target = Join-Path (Split-Path -Parent $path) $importPath
                if (-not (Test-Path -LiteralPath $target)) {
                    Add-GuidelineIssue -File $name -Rule "GUIDELINE_IMPORT_BROKEN" -Detail "linha $($prose.Number): @$importPath nao resolve em disco."
                }
            }
        }
    }
}

$agentsDir = Join-Path $root ".claude/agents"
$claudeToolsByName = @{}
if (Test-Path -LiteralPath $agentsDir -PathType Container) {
    foreach ($agent in (Get-ChildItem -LiteralPath $agentsDir -Filter "*.md" -File)) {
        # Le o tools: dentro do frontmatter (entre os dois '---') e exige valor (inline ou lista YAML).
        $agentLines = @(Get-Content -LiteralPath $agent.FullName -Encoding UTF8)
        $toolsValue = $null
        $parsedTools = New-Object System.Collections.Generic.List[string]
        if (($agentLines.Count -gt 0) -and ($agentLines[0].TrimStart([char]0xFEFF).Trim() -eq '---')) {
            for ($i = 1; $i -lt $agentLines.Count; $i++) {
                if ($agentLines[$i].Trim() -eq '---') { break }
                if ($agentLines[$i] -match '^tools\s*:\s*(.*)$') {
                    $toolsValue = $Matches[1].Trim()
                    if ($toolsValue) {
                        foreach ($t in ($toolsValue -split ',')) {
                            $trimmed = $t.Trim()
                            if ($trimmed) { $parsedTools.Add($trimmed) }
                        }
                    }
                    else {
                        for ($j = $i + 1; $j -lt $agentLines.Count; $j++) {
                            if ($agentLines[$j].Trim() -eq '---') { break }
                            if ($agentLines[$j] -match '^\s+-\s+(\S.*)$') {
                                $toolsValue = 'lista'
                                $trimmed = $Matches[1].Trim()
                                if ($trimmed) { $parsedTools.Add($trimmed) }
                            }
                            elseif (-not [string]::IsNullOrWhiteSpace($agentLines[$j])) {
                                break
                            }
                        }
                    }
                    break
                }
            }
        }
        $claudeToolsByName[$agent.BaseName] = @($parsedTools)
        $agentRel = Get-RelativeName -FullName $agent.FullName
        if ([string]::IsNullOrWhiteSpace($toolsValue)) {
            Add-GuidelineIssue -File $agentRel -Rule "SUBAGENT_TOOLS_MISSING" -Detail "frontmatter sem 'tools:' preenchido; sem ele o subagente herda todas as ferramentas, inclusive Edit e Write."
        }
        Test-ForbiddenGuidelineLines -File $agentRel -Lines $agentLines
    }
}

$codexAgentsDir = Join-Path $root ".codex/agents"
$antigravityAgentsDir = Join-Path $root ".agents/agents"
$hasCodexAgents = Test-Path -LiteralPath $codexAgentsDir -PathType Container
$hasAntigravityAgents = Test-Path -LiteralPath $antigravityAgentsDir -PathType Container

if ($hasCodexAgents -or $hasAntigravityAgents) {
    $claudeNames = if (Test-Path -LiteralPath $agentsDir -PathType Container) {
        @(Get-ChildItem -LiteralPath $agentsDir -Filter "*.md" -File | ForEach-Object { $_.BaseName } | Sort-Object -Unique)
    } else { @() }
    $codexNames = if ($hasCodexAgents) {
        @(Get-ChildItem -LiteralPath $codexAgentsDir -Filter "*.toml" -File | ForEach-Object { $_.BaseName } | Sort-Object -Unique)
    } else { @() }
    $antigravityNames = if ($hasAntigravityAgents) {
        @(Get-ChildItem -LiteralPath $antigravityAgentsDir -Directory |
            Where-Object { $_.Name -ne "code-review-agent" } |
            ForEach-Object { $_.Name } | Sort-Object -Unique)
    } else { @() }

    foreach ($name in $claudeNames) {
        if ($codexNames -notcontains $name) {
            Add-GuidelineIssue -File ".codex/agents/$name.toml" -Rule "AGENT_PARITY_MISSING" -Detail "Definicao Codex ausente para o subagente '$name' de .claude/agents/."
        }
        if ($antigravityNames -notcontains $name) {
            Add-GuidelineIssue -File ".agents/agents/$name/agent.json" -Rule "AGENT_PARITY_MISSING" -Detail "Definicao Antigravity ausente para o subagente '$name' de .claude/agents/."
            continue
        }
        $agentJsonPath = Join-Path (Join-Path $antigravityAgentsDir $name) "agent.json"
        if (-not (Test-Path -LiteralPath $agentJsonPath -PathType Leaf)) {
            Add-GuidelineIssue -File ".agents/agents/$name/agent.json" -Rule "AGENT_PARITY_MISSING" -Detail "Pasta .agents/agents/$name sem agent.json."
            continue
        }
        $agentJsonRel = ".agents/agents/$name/agent.json"
        $agentJsonLines = @(Get-Content -LiteralPath $agentJsonPath -Encoding UTF8)
        Test-ForbiddenGuidelineLines -File $agentJsonRel -Lines $agentJsonLines
        $agentConfig = $null
        try {
            $agentConfig = ($agentJsonLines -join "`n") | ConvertFrom-Json
        } catch [System.Exception] {
            Add-GuidelineIssue -File $agentJsonRel -Rule "AGENT_JSON_INVALID" -Detail "JSON invalido em agent.json: $($_.Exception.Message)"
            continue
        }
        $validTools = @($agentConfig.tools | Where-Object { -not [string]::IsNullOrWhiteSpace([string]$_) } | ForEach-Object { ([string]$_).Trim() })
        $accessMode = [string]$agentConfig.accessMode
        if ($validTools.Count -eq 0 -or ($accessMode -notin @("read-only", "read-write"))) {
            Add-GuidelineIssue -File $agentJsonRel -Rule "AGENT_JSON_SCHEMA_INVALID" -Detail "agent.json exige 'tools' nao vazio e 'accessMode' em ('read-only', 'read-write')."
        }
        if ($accessMode -eq "read-only") {
            $writeToolNames = @("Edit", "Write", "NotebookEdit")
            $jsonWriteTools = @($validTools | Where-Object { $_ -in $writeToolNames })
            if ($jsonWriteTools.Count -gt 0) {
                Add-GuidelineIssue -File $agentJsonRel -Rule "AGENT_READONLY_WRITE_TOOLS" -Detail "Agente read-only nao pode declarar ferramentas de escrita (Edit/Write/NotebookEdit) em agent.json."
            }
            if ($claudeToolsByName.ContainsKey($name)) {
                $mdWriteTools = @($claudeToolsByName[$name] | Where-Object { $_ -in $writeToolNames })
                if ($mdWriteTools.Count -gt 0) {
                    Add-GuidelineIssue -File ".claude/agents/$name.md" -Rule "AGENT_READONLY_WRITE_TOOLS" -Detail "Agente read-only nao pode declarar ferramentas de escrita (Edit/Write/NotebookEdit) no frontmatter tools:."
                }
            }
        }
        if (($accessMode -eq "read-only") -and ($codexNames -contains $name)) {
            $tomlPath = Join-Path $codexAgentsDir "$name.toml"
            $tomlLines = @(Get-Content -LiteralPath $tomlPath -Encoding UTF8)
            $inMultiline = $null
            $sandboxValues = New-Object System.Collections.Generic.List[string]
            foreach ($line in $tomlLines) {
                if ($null -ne $inMultiline) {
                    if ($line.Contains($inMultiline)) { $inMultiline = $null }
                    continue
                }
                if ($line -match '^\s*sandbox_mode\s*=\s*["'']([^"'']+)["'']\s*(?:#.*)?$') {
                    $sandboxValues.Add($Matches[1])
                }
                $firstDelim = $null
                $firstIdx = -1
                foreach ($delim in @("'''", '"""')) {
                    $idx = $line.IndexOf($delim)
                    if ($idx -ge 0 -and ($firstIdx -lt 0 -or $idx -lt $firstIdx)) {
                        $firstIdx = $idx
                        $firstDelim = $delim
                    }
                }
                if ($null -ne $firstDelim) {
                    $commentIdx = $line.IndexOf('#')
                    if ($commentIdx -lt 0 -or $firstIdx -lt $commentIdx) {
                        $delimCount = ([regex]::Matches($line, [regex]::Escape($firstDelim))).Count
                        if (($delimCount % 2) -eq 1) {
                            $inMultiline = $firstDelim
                        }
                    }
                }
            }
            $hasValidReadOnlySandbox = ($sandboxValues.Count -gt 0) -and (@($sandboxValues | Where-Object { $_ -ne "read-only" }).Count -eq 0)
            if (-not $hasValidReadOnlySandbox) {
                Add-GuidelineIssue -File ".codex/agents/$name.toml" -Rule "CODEX_SANDBOX_MODE_MISSING" -Detail "Agente read-only exige sandbox_mode = 'read-only' no .toml."
            }
        }
    }
    foreach ($name in $codexNames) {
        $tomlRel = ".codex/agents/$name.toml"
        $tomlLines = @(Get-Content -LiteralPath (Join-Path $codexAgentsDir "$name.toml") -Encoding UTF8)
        Test-ForbiddenGuidelineLines -File $tomlRel -Lines $tomlLines
        if ($claudeNames -notcontains $name) {
            Add-GuidelineIssue -File $tomlRel -Rule "AGENT_PARITY_ORPHAN" -Detail "Definicao Codex '$name' sem correspondente em .claude/agents/."
        }
    }
    foreach ($name in $antigravityNames) {
        if ($claudeNames -notcontains $name) {
            Add-GuidelineIssue -File ".agents/agents/$name" -Rule "AGENT_PARITY_ORPHAN" -Detail "Definicao Antigravity '$name' sem correspondente em .claude/agents/."
        }
    }
}

$gitignore = Join-Path $root ".gitignore"
if (Test-Path -LiteralPath $gitignore -PathType Leaf) {
    $ignored = @(Get-Content -LiteralPath $gitignore -Encoding UTF8)
    foreach ($entry in @("CLAUDE.local.md", "TASKS.md")) {
        if (-not ($ignored | Where-Object { $_.Trim() -eq $entry })) {
            Add-GuidelineIssue -File ".gitignore" -Rule "GUIDELINE_GITIGNORE_ENTRY" -Detail "falta a entrada '$entry' (arquivo pessoal ou checklist local do agente)."
        }
    }
}

Write-Host ("Arquivos de diretriz analisados: {0}" -f $scanFiles.Count)

if ($issues.Count -eq 0) {
    Write-Host "[OK] Diretrizes de agente em conformidade." -ForegroundColor Green
    exit 0
}

foreach ($issue in $issues) {
    Write-Host ("  {0} - {1}" -f $issue.File, $issue.Rule) -ForegroundColor Yellow
    Write-Host ("    > {0}" -f $issue.Detail) -ForegroundColor DarkGray
}
Write-Host ("[ERRO] {0} violacao(oes) de diretriz." -f $issues.Count) -ForegroundColor Red
exit 1
