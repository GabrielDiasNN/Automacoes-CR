# Diretório `.agents/`

Configuração nativa do Antigravity e do Gemini CLI. Os arquivos aqui são
versionados porque `AGENTS.md` coloca `.agents/rules/` na hierarquia de
precedência de contratos — regra de precedência não pode viver em arquivo
ignorado.

| Subdiretório | Conteúdo |
|---|---|
| `hooks/` | Hooks de ciclo de vida (PowerShell, UTF-8 with BOM) |
| `rules/` | Regras modulares por subsistema, descobertas automaticamente |
| `workflows/` | Playbooks declarativos de execução sequencial |
| `agents/` | Definições de subagentes declarativos (paridade com `.claude/agents/` e `.codex/agents/`) |

## Catálogo de Agentes Customizados

Todos os 14 agentes possuem paridade 1:1 entre `.claude/agents/*.md` (Claude Code), `.codex/agents/*.toml` (Codex) e `.agents/agents/<nome>/agent.json` (Antigravity). O `code-review-agent/` permanece aqui como definição declarativa consumida por `Tools/Review-Code.ps1`.

| Agente | Perfil | Acesso | Domínio |
| :--- | :--- | :--- | :--- |
| `security-reviewer` | Revisor | Somente leitura | Zero-Trust, SQLi, command injection, FastAPI, `.ps1` |
| `alembic-reviewer` | Revisor | Somente leitura | Migrations SQLite WAL (`batch_alter_table`, `down_revision`) |
| `changelog-reviewer` | Revisor | Somente leitura (`git diff`) | Coerência do `CHANGELOG.md` com o diff |
| `architecture-reviewer` | Revisor | Somente leitura | Camadas (`oracle.py`, `session_scope`, `services/`, `snapshot_store`) |
| `diretrizes-verifier` | Revisor | Somente leitura | Mudanças em `AGENTS.md`, `CLAUDE.md`, agentes e regras |
| `oracle-sql-reviewer` | Revisor | Somente leitura | Acervo SQL SGTPRD, schema físico, regras de negócio, promoção |
| `dashboard-reviewer` | Revisor | Somente leitura | `LiveStatusProvider`, hooks, `sessionStorage`, `jsx-a11y`, E2E |
| `automation-reviewer` | Revisor | Somente leitura | Manifesto, shim `run.ps1`, `hub_runner`, `card_resumo`, crons |
| `oracle-sql-specialist` | Especialista | Leitura e escrita | Catálogo SGTPRD, guard canônico, prova de equivalência, `git mv` |
| `automation-builder` | Especialista | Leitura e escrita | Scaffolding, runners Python, `oracle_extract`, cards e testes |
| `dashboard-engineer` | Especialista | Leitura e escrita | Componentes React/TS, Vitest, build e Playwright E2E |
| `orchestrator-engineer` | Especialista | Leitura e escrita | Backend FastAPI (`Orchestrator/`), Alembic WAL, `Produção Beneficimento/src/` |
| `infra-whatsapp-engineer` | Especialista | Leitura e escrita | `Infrastructure/*.ps1`, módulos PS/Node WhatsApp em `lib/`, Pester 5.7.1 |
| `ops-triager` | Operações | Diagnóstico (sem edição) | Health do Orchestrator, `log-triage`, fila SMB, Watchdog/WhatsApp |

### Política de Engenharia de Contexto e Economia de Tokens

- **Prompts enxutos e roteamento discriminante:** definições `.md` e `.toml` ficam em ≤ 50 linhas com ponteiros para fonte única e `description` explícita com escopo positivo/negativo (*Use para... Não use para...*) para evitar invocação errada.
- **Leitura sob demanda:** todos os agentes leem apenas o diff ou os arquivos do escopo (`Glob`/`Grep` antes de `Read` por faixa de linhas), sem carregar integralmente `CHANGELOG.md` (~52k tokens), `CATALOGO_QUERIES.md`, logs completos, `.venv/`, `node_modules/`, `Dashboard/dist/` ou `docs/historico/`.
- **Saída telegráfica e `contextPolicy`:** respostas diretas sem preâmbulo nem repetição de código inalterado (apenas `arquivo:linha` ou veredicto objetivo); cada `agent.json` declara `contextPolicy` correspondente.

## Hooks — verificação pendente do caminho

`hooks.json` invoca os scripts por **caminho relativo**
(`hooks/PreToolUse-Guard.ps1`), na expectativa de que o runtime resolva a
partir de `.agents/`.

> [!IMPORTANT]
> **Isto ainda não foi verificado nesta máquina.** Se o Antigravity resolver o
> caminho a partir da raiz do workspace em vez de `.agents/`, o arquivo não é
> encontrado e **o guard simplesmente não roda** — sem erro visível. O modo de
> falha é silencioso e o resultado é uma proteção que parece ativa e não está,
> o que é pior do que não ter hook nenhum.
>
> Como verificar, uma vez: com os hooks ativos, peça ao agente uma edição em
> `.env`. O esperado é a recusa com a mensagem
> `BLOQUEADO POR ZERO-TRUST`. Se a edição passar, o caminho não resolveu — troque
> para `.agents/hooks/PreToolUse-Guard.ps1` nas duas entradas de `hooks.json`.

Caminhos absolutos não são alternativa: são proibidos pelo contrato do
repositório (`CLAUDE.md` § Caminhos).

## Globs das regras — sem espaço literal

Cada arquivo de `rules/` declara `trigger: glob` mais um `globs` delimitado. O
glob precisa cobrir **todo** o escopo que o corpo da regra diz cobrir: um glob
mais estreito que o texto não gera erro, só deixa a regra de fora exatamente
onde ela importa.

`producao-beneficiamento.md` aponta para um diretório cujo nome tem espaço
(`Produção Beneficimento/`) e usa curinga no lugar dele
(`Produção*Beneficimento/**`). Isso é deliberado: `globs` é lista delimitada, e
um parser que separe por espaço além de vírgula fatiaria o padrão em dois
pedaços que não casam com nada — falha silenciosa, a regra só não dispara.
Aspas não resolvem: um parser YAML real as remove, um parser por regex as
preserva dentro do valor e quebra o casamento.

## Limites conhecidos do `PreToolUse-Guard`

O guard casa nomes de arquivo no texto do comando. Ele **não** resolve
indireção por variável: `$f = '.env'; Set-Content $f x` passa, porque o nome
sensível nunca aparece literalmente no segmento inspecionado. A mesma limitação
existe no guard equivalente do Claude Code
(`.claude/hooks/Assert-SensitiveWriteGuard.ps1`) e é aceita conscientemente —
cobrir indireção exigiria interpretar o comando, não inspecioná-lo.

O guard é uma barreira contra erro acidental e descuido de agente, não contra
um ator que queira contorná-la deliberadamente.
