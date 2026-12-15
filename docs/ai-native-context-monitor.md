# Monitor de Contexto AI-Native

Snapshot curado para bootstrap de agentes: o estado vigente e as armadilhas que ainda derrubam quem trabalha aqui. Histórico fica no `CHANGELOG.md` e, até 07/10/2026, em `docs/historico/ai-native-context-monitor-ate-07-10-2026.md` (busque com `Grep`, não carregue inteiro). Cada armadilha cita a data da entrada completa.

## Estado Atual

- **Versão operacional de referência**: Hub em linha `v1.0.0` (versão de runtime do Orchestrator, `ORCHESTRATOR_VERSION` em `Orchestrator/app/constants.py`; reset em 05/07/2026 no novo repositório). A numeração `1.3.x` do `CHANGELOG.md` é a série de releases do repositório, independente desta. `Tools/Test-SemanticGovernance.ps1` extrai a versão desta linha — não mude o formato.
- **Stack**: Python/FastAPI + APScheduler + SQLite WAL/Alembic (Orchestrator); automações orquestradas em Python (`lib/python/hub_runner.py` + `run_*.py`; o `run.ps1` é shim chamado por `powershell.exe` 5.1, deliberado — `pwsh` 7 falhou em silêncio no cron); Outlook COM e `Send-WhatsApp.ps1` seguem em PowerShell atrás de CLIs; Node.js só para WhatsApp (`lib/WhatsApp-Core.js` por processo ou daemon opcional `lib/whatsapp-daemon.js`, `WHATSAPP_DAEMON_ENABLED=1`); Dashboard React + TypeScript + Vite servido pelo FastAPI.
- **Automações em produção**: RB-01, MT-02, RE-03, OBP-04, OFST-06, ORB-07, OPC-08, MPT-09 (manifesto + `run.ps1` shim → runner Python, `queue_group="oracle"`), MSQ-10 (`Montagem Segunda Qualidade/`, Orchestrator `id=19` desde 11/12/2026, grupo Expedição Tinturaria `OFST_WHATSAPP_TARGET`; reaviso a cada ciclo até a OB ser corrigida), CQ-11 (`Controle de Quimicos/`, Orchestrator `id=12`, oficializada a partir da ex-`CP-04`; apenas WhatsApp via `CQ_WHATSAPP_TARGET`, fora de `_AUTOMACOES_SPECS` no `/pcp`), Beneficiamento (snapshot, sem manifesto nem `run.ps1` — exceção deliberada) e 9 **Consultas Promovidas** (`CP-01`..`CP-03`, `CP-05`..`CP-10`, IDs `7`, `9..11` e `13..17` no Orchestrator) em `Consultas Promovidas/<slug>/` (motor `lib/python/promovidas/`, modo `sombra` via `AUTOMACAO_ALERT_WHATSAPP`, crons APScheduler escalonados `0-4`/`0-5`, snapshots em `Consultas Promovidas/snapshots/`). Criticidade/SLA/cadência: `docs/governanca/automation-criticality-map.md`.
- **Oracle**: servidor 19c, mas a conta usa verificador legado (DPY-3015); `ORACLE_DRIVER_MODE`: `auto` (Thin, Thick só se exigido), `thick` ou `queue` (produção). `bridge` (node-oracledb) foi removido em 18/11/2026 e `get_driver_mode` o recusa com `ValueError`. `queue` envia o SQL por fila SMB (`lib/python/oracle_queue.py`) ao worker `v2.6.2` no TSplus (heartbeat, claim de 90 s, `--#max_rows:N`, cleanup por `exec_id`); usam a fila `fetch_all`, Beneficiamento, preflight do RE-03 e `Tools/oracle/oracle_queue_tools.py`. Config: `ORACLE_QUEUE_DIR`, `ORACLE_QUEUE_TIMEOUT_SECONDS` (padrão 180 s); o `.mcp.json` delega o modo ao `.env`. Sem `V$SQL`/`DISPLAY_CURSOR`. MCP somente leitura: `Tools/oracle/mcp_server.py` (ferramenta `oracle`). **A rede derruba qualquer sessão em ~4-6 s** (`ORA-00028`/`DPY-1001`/`DPY-4011`): conexão nova por consulta, retry só em queda de sessão (`SESSION_DROP_MARKERS` em `lib/python/oracle_session.py`); consulta mais longa não roda daqui — reescreva-a.
- **Skills**: padrão em `.github/skills/` (única árvore editável), operacionais em `.claude/skills/`; o Claude Code vê as de padrão por junction. Taxonomia e regras: `.github/skills/README.md`.
- **Acervo SQL**: `docs/oracle-schema/consultas/` (catálogo `CATALOGO_QUERIES.md`, 214 consultas validadas de 228 arquivos; busca por `Tools/oracle/oracle_catalog.py queries`). Runtime do Beneficiamento: `Produção Beneficimento/sql/templates/`. Promover consulta a runtime é `git mv`, nunca cópia.

## Armadilhas Vigentes

Cada item custa caro quando ignorado. Detalhe na entrada da data indicada no arquivo de histórico.

### Ambiente e gates

- **`.venv` fica na raiz do repositório**; de dentro de `Orchestrator/` é `..\.venv\Scripts\`. O Python do sistema dá falso verde (08/09/2026).
- **Suíte verde não é gate verde**: rode `/preflight` (ruff/bandit no escopo exato do CI, black/isort no diff, mypy/pylint) antes de dar trabalho por pronto (08/09/2026).
- **`Test-PythonGovernance.ps1` só enxerga arquivos rastreados** (`git ls-files`): para `.py` novo, passe `-Paths` explícito antes do `git add` (06/10/2026).
- **Teste de mutação é o critério de "este teste protege o comportamento"**: quebre a linha de produção e confirme que o teste falha (08/09/2026).
- **Hook `Stop`**: automatizar governança exige `-Paths` **e** `-NoCriticalPromotion`; sem o segundo, um caminho crítico promove a full scan (~340 s) e estoura o timeout (01/09/2026).
- **Pre-commit com caminho crítico roda `pylint` (com dependentes) e `PSScriptAnalyzer` só no diff**; o resto segue completo, e o `governanca-agregada` do CI roda tudo. Liste caminhos do git com `-c core.quotepath=false` e console UTF-8, senão `Produção Beneficimento/` some do gate (18/11/2026).
- **`ruff` é pinado no workflow**, não em `requirements-dev.in` (08/09/2026). `ruff --fix` em lote já removeu imports usados por teste via `importlib` e quebrou `mypy --strict` (B009/B010) — revise o diff (26/08 e 07/10/2026).

### Orchestrator

- **Regra de negócio vive em `services/`, não em routers**: o service levanta `DomainRuleError(status, detail)` e o router traduz em `HTTPException`. `db.query(...)` em router é barrado pelo gate `ORM_QUERY_IN_API_ROUTER`; exceções em `docs/architecture-standard.md` (07/10/2026).
- **`GET /api/system/health` é liveness público reduzido**; o payload completo é `GET /api/system/health/full`, autenticada (28/08/2026).
- **`EXIT_CODE_MAP`**: `3` é ERROR (`DATA_EXTRACTION_FAILED`, requeue seguro), `22` é SUCCESS (adiamento), `26` é `ORACLE_WORKER_OFFLINE` e `27` é `ORACLE_QUEUE_TIMEOUT` (ambos ERROR mapeados no contrato de falha de fila Oracle).
- **Agendador não descarta tick com `queue_group` ocupado**: cria execução que expira (`EXPIRED`) — as 6 automações compartilham `queue_group="oracle"` (26/08/2026).
- **Editar `.py` não muda o processo em produção** até reiniciar o Orchestrator; cheque `driver.py health` antes de reiniciar (esta máquina roda produção) (02/09/2026).
- **Cron 5-campos no APScheduler usa `0=Seg..6=Dom`**, não `1-5` Vixie (`1-5` pula segunda e roda sábado); use `0-4` (Seg–Sex) ou `0-5` (Seg–Sáb) e valide com `CronTrigger.from_crontab` (03/12/2026).

### Automações e WhatsApp

- **Os `run.ps1` resolvem o Python por `Resolve-HubPythonExe`** (funciona em worktree); não hardcode o venv (08/09/2026).
- **Mudança de fluxo de automação vai no `run_*.py`, não no `run.ps1`** (shim desde 18/11/2026). Valide com `run.ps1 -DryRun` (extract real, sem envio nem state). O modo teste de RB-01/MT-02 lê `AUTOMACAO_TEST_EMAIL` só do escopo User (`hr.user_environment_variable`): o processo carrega o `.env` e desviaria e-mail de produção.
- **OFST-06 e ORB-07 são irmãs, não simétricas**: a guarda que aborta sem tocar no state quando todas as linhas falham evita re-anunciar todas as OBs no WhatsApp; `test_ofst_orb_parity_unit.py` prende as invariantes (08/09/2026).
- **Scaffold e PS legado (18/11/2026):** `Tools/New-Automation.ps1` usa `-Runtime "python"`, lê templates em UTF-8 e gera `run.ps1` (shim) + `run_<id>.py` + `RunWhatsApp.bat` (`-ConfigPath`); `.ps1`/`.psm1` gravam com BOM e `Lib-Logging`/`Lib-Retry` concentram log/alerta. Contratos: `test_run_ps1_bootstrap_unit.py`, `test_scaffold_governance.py`.
- **Códigos de saída:** `1` (erro fatal genérico, RE/MT) e `4` (orquestração/canal, ORB/OFST/OBP/RB) são ERROR distintos; `22` (`Send-WhatsApp.ps1`/daemon) é SUCCESS; `WhatsApp-Core.js` só sai com `0`, `21` e `24`.
- **MT-02 fecha a telemetria sempre via `hr.finish`** (`_encerrar` no `run_montagem.py`), evitando execução `RUNNING` órfã em saída precoce (08/09 e 18/11/2026).
- **Daemon WhatsApp segura o perfil** (18/11/2026): com `lib/whatsapp-daemon.js` vivo, BATCH e AUTO passam por ele (não pronto → `22`); pare-o antes de usar VISUAL/LIST_GROUPS/`Authenticate-WhatsApp.bat`/`Keep-WhatsApp-Open.ps1`. `WHATSAPP_DAEMON_ENABLED` governa a subida pelo `Start-Orchestrator.ps1` e, desde [1.3.140] (10/12/2026), a religação pelo Watchdog (`MonitorAutomacoes.ps1`): após 5 min contínuos de ausência, o Watchdog religa até 4 tentativas, com espera de 60/120/240 s entre elas (contadas do mais recente entre a última tentativa e a saída do daemon); depois disso desiste até o daemon ser visto `ready` de novo. Adiamento (exit 3) não conta tentativa e espera 5 min para nova checagem. A subida é adiada (exit 3) enquanto um envio segura o mutex ou um `WhatsApp-Core.js` está vivo; para mantê-lo parado de propósito, use `WHATSAPP_DAEMON_ENABLED=0` (lido a cada ciclo).
- **Sessão WhatsApp vive em `%LOCALAPPDATA%\Automacoes\wwebjs_auth\`** (credencial; nunca no repo). Perda de sessão sai com `ExitCode 21` (27-28/07/2026).
- **Sucesso de envio é decidido pelo dispatch, não pelo ACK** do `whatsapp-web.js` (15/07/2026).
- **Cards do WhatsApp têm design comum** (Expedição em [1.3.144], grupo de alertas em [1.3.145], 12/12/2026): título e pílula do card e manchete da legenda saem do mesmo resumo (`card_resumo.ResumoAlerta`), largura de 980 px e formatadores únicos de `card_resumo`. Não monte legenda à parte do card nem formate kg/% localmente; consulta promovida declara o card em `promocao.json` (`sigla`, `natureza`, `verbo`, colunas tipadas), enquanto o MPT-09 (card e legenda `*MIX SEMANA NN*`), a CQ-11 (`Controle de Quimicos/`, `#4472C4` via `card_legado.py`) e a OPC-08 (`OBs Prioridade Carregamento/`, card 1.140 px e legenda enxuta com datas, filiais e percentuais) ficaram de fora por decisão do usuário. `test_cards_grupo_alerta.py` reprova legenda com mais de 6 linhas ou 600 caracteres.

### Oracle e SQL

- **Use o catálogo local antes de escrever SQL** (`Tools/oracle/oracle_catalog.py`, skill `oracle-schema-navigator`); documentação curada já teve valor de domínio errado — confirme valores no catálogo (14/09/2026).
- **A unidade de tempo depende da tabela**: `OB.TEMPO_*`/`OB_FASES.TEMPO_*` contam a partir de 01/01/1996; `UNIDADE_PROGRAMACAO.TEMPO*` a partir de 30/12/1899. Dicionário verificado: `docs/oracle-schema/consultas/REGRAS_NEGOCIO.md` (29/09/2026).
- **"0 linhas" não é aprovação**: prove com uma variante relaxada (29/09/2026).
- **Reescrita só vale com prova**: `medir_sql_oracle.py --dump` antes/depois + `comparar_equivalencia.py`, ou comparação das CTEs isoladas quando a original não roda; padrões e anti-patterns de performance na skill `oracle-sql-patterns` (29/09 e 07/10/2026).
- **Filiação de peça ao lote de NF é `GERAPECANOTAENTRADA.IDLOTEITENSNFE`, nunca `PADRAO_QUALIDADE_SIN`** (mutável por reclassificação, mov. 695) (02/10/2026).
- **Guard SQL**: saída 3 do guard canônico é "só parse", não erro (06/10/2026). O canônico é a cópia em `lib/vendor/oracle-sql-guard/` (o da skill só por `ORACLE_SQL_GUARD_CANONICAL`); "só função" é a classe `chamada_funcao`, nunca o texto do motivo; todo executor roda a `consulta_verificacao` (`guard_sql.verificar_objetos`) antes da primeira execução, porque função sem parênteses passa no texto (19/10/2026).

### Dashboard

- **`LiveStatusProvider` é o dono único do polling de health e do WebSocket**; componente novo consome `useLiveStatus`/`useLiveEvents` (28/08/2026).
- **Use `useAction` e `useAsyncResource`** em vez de reimplementar busy/toast/fetch; trate `ApiError` (tem `status`/`retryAfter`) (02/09/2026).
- **`eslint-plugin-jsx-a11y` é gate**; não use `role="img"` em contêiner com conteúdo real (02/09/2026).

## Ponteiros de Contexto

- `README.md`: visão geral, arquitetura e estado geral do hub.
- `CONTEXT.md`: regras de negócio, contratos operacionais, integrações e ADRs principais.
- `SECURITY.md`: guardrails Zero Trust e tratamento de dados sensíveis.
- `CHANGELOG.md`: versões desde `[1.3.70]`; anteriores em `docs/historico/CHANGELOG.md` (busque a versão com `Grep`, não carregue inteiro).
- `AGENTS.md`: contrato unificado entre agentes e ordem de precedência.
- `GEMINI.md`: contrato local estável para Gemini CLI e Antigravity.
- `.github/skills/README.md`: taxonomia canônica de skills do workspace.
- `docs/qualidade/quality-dashboard.md`: snapshot de qualidade e métricas de referência.
- `docs/operacao/release-checklist.md`: checklist de promoção, governança e evidência E2E.
- `docs/qualidade/ci.md`: estrutura, regras e operação da esteira de CI do monorepo.
- `docs/governanca/padroes-nomenclatura-powershell.md`: convenções de nomenclatura para scripts e módulos PowerShell do hub.
- `Produção Beneficimento/CONTEXT.md`: exceção arquitetural deliberada — única automação sem `automation.manifest.json` e sem `run.ps1`.

## Critério de Atualização

Atualize este monitor quando uma mudança alterar arquitetura, governança, contrato operacional, validação obrigatória, stack, taxonomia de skills ou comportamento que afete decisões futuras de agentes.

- **Estado Atual** reflete só o vigente: edite no lugar, não acrescente.
- **Armadilha nova**: um item de no máximo duas linhas, com a data; o relato completo vai para o `CHANGELOG.md`. Remova o item quando a armadilha deixar de existir (código corrigido de forma que não dá mais para errar).
- **Teto**: mantenha o arquivo abaixo de ~12 KB. Passou disso, mova itens antigos para `docs/historico/`.

Não atualize este monitor para correções pequenas sem impacto contextual. Nesses casos, mantenha apenas o registro em `CHANGELOG.md` quando aplicável.
