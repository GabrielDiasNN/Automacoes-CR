# Central de Automações — v1.0.0

Este repositório é o núcleo governado para orquestração de automações corporativas. Stack consolidada em Python, PowerShell e Node.js, governança Zero-Trust, observabilidade acionável e Dashboard React "Sala de Instrumentação".

> **Instalando em uma máquina nova ou recém-formatada?** Clonar o repositório não devolve o hub funcionando: `.env` e dois bancos de dados operacionais não são versionados, e um deles guarda série histórica que não se reconstrói. Passo a passo e o que salvar antes de formatar: [docs/runbooks/recuperacao-de-maquina.md](docs/runbooks/recuperacao-de-maquina.md).

## 🏗️ Arquitetura Técnica (Enterprise Control Tower v1.0.0)

```mermaid
graph TD
    subgraph "FRONTEND — Dashboard SPA"
        UI["Dashboard React v1.0.0<br/>Sala de Instrumentação"]
        WS_CLIENT["WebSocket Client<br/>Logs + Events Replay"]
        UI --> WS_CLIENT
    end

    subgraph "GATEWAY — FastAPI v5 (Hardened)"
        ROUTERS["Routers Modulares<br/>Auto, Exec, Sys, WS"]
        MIDDLEWARE["Middleware Stack<br/>RateLimit, CORS, Auth, Timing"]
        UTILS["Utilities Layer<br/>Validation & Audit"]
        ROUTERS <--> MIDDLEWARE
        ROUTERS --- UTILS
    end

    subgraph "CORE — Motor de Execução v5"
        WORKER["Worker v1.0.0<br/>Graceful Shutdown + JSON Logs"]
        PRIORITY["Priority Queue<br/>HIGH/NORMAL/LOW"]
        SCHEDULER["APScheduler<br/>WAL Checkpoint + Purge"]
        WORKER --- PRIORITY
        WORKER --- SCHEDULER
    end

    UI -->|REST + WS| ROUTERS
    ROUTERS --> DB[(SQLite WAL Engine)]
```

## 🎯 Estado Atual do Hub
- **UTF-8 Nativo Governado**: Código-fonte e logs operam em UTF-8, com PowerShell `.ps1`/`.psm1` em UTF-8 com BOM e demais arquivos textuais em UTF-8 sem BOM, conforme `GEMINI.md`.
- **Zero-Trust Auth**: O Dashboard solicita a API Key dinamicamente, eliminando segredos no código.
- **Beneficiamento Snapshot-First**: `/api/beneficiamento/*` consome snapshots locais em `Produção Beneficimento/snapshots/latest`, mantendo leitura de Dashboard sem consulta Oracle em tempo real.
- **Beneficiamento com Histórico Tipado v2**: consultas operacionais usam colunas e índices SQLite; o blob JSON completo fica reservado a auditoria e detalhe sob demanda.
- **Parque de Queries SQL Governado e Otimizado**: consultas do chão de fábrica organizadas em 13 pastas por processo industrial em `docs/oracle-schema/consultas/`, com atomicidade (1 query por arquivo), acesso a tabelas físicas indexadas (`BD_BNF_PRODUCAO_FASE`, `GERAPECASPRODUTO`, `OB`) e catálogo gerado (`CATALOGO_QUERIES.md`, via `Tools/oracle/gerar_catalogo_sql.py`) com o status de validação Oracle de cada arquivo.
- **Sessões e WAL Endurecidos**: worker e scheduler usam escopo centralizado de sessão, enquanto o checkpoint periódico opera em modo `PASSIVE` para evitar bloqueio de writers.
- **Observabilidade Acionável**: `/api/system/diagnostics` consolida saúde, fila, worker, scheduler, banco/WAL e achados com ação sugerida.
- **Histórico Operacional**: `/api/system/history` mantém snapshots leves de saúde para tendência de fila, heartbeat, WAL e violações recentes sem depender apenas de leitura manual de log.
- **Baseline Operacional Formalizado**: `GET /api/system/baseline` e `diagnostics.operational_baseline` resumem worker, fila, WAL e ownership em status `healthy`, `attention` ou `incident`, com ação recomendada e thresholds explícitos.
- **Portfólio Governado**: `automation.manifest.json` passa a ser o catálogo canônico das automações do hub, e a API expõe `/api/portfolio/health` e `/api/portfolio/drift` para cruzar manifesto, documentação e cadastro runtime.
- **Padrão Arquitetural Governado**: `docs/architecture-standard.md` define as camadas e severidades oficiais do Hub, e `Tools/Test-ArchitectureStandard.ps1` integra esse contrato ao quality gate.
- **Resumo Operacional do Portfólio**: `/api/portfolio/health.summary` e `/api/system/overview.portfolio` agora sintetizam status `healthy`, `attention` ou `incident`, top issue e ação recomendada para drift, documentação obrigatória, registro runtime e SLA.
- **Preflight Governado de Cadastro**: `POST /api/automations/preflight` agora confronta o payload com `automation.manifest.json` quando presente, retornando bloqueios de manifesto, docs obrigatórias e smoke tests antes do save administrativo.
- **Scaffold Governado de Automação**: `Tools/New-Automation.ps1` agora gera manifesto parametrizado, `queue_group` inicial, runbook preenchido com metadados básicos e smoke test mínimo em `Orchestrator/tests/`.
- **Contrato Operacional Versionado**: `overview`, `diagnostics` e `version` agora expõem `contract_version`, checks mínimos de runtime e recovery em camadas para evolução controlada do front-back.
- **Ownership de Execução**: Execuções `RUNNING` passam a registrar `claimed_at`, `worker_instance_id` e `worker_pid`, permitindo diferenciar backlog legítimo de execução órfã.
- **Console Operacional de Recovery**: Diagnósticos agora expõem impacto, prioridade, ação estruturada e atalhos para checkpoint, sincronização de agenda, wake-up/recovery e triagem de execuções.
- **Runbook de Incidente e Rollback**: Procedimento operacional oficial para triagem, contenção, recuperação forte e rollback com validação E2E final em `docs/operacao/orchestrator-incident-rollback-runbook.md`.
- **Runtime Compartilhado**: estado de scheduler, wake-up do worker, helpers de execução e criação base de jobs/executions foram centralizados para reduzir acoplamento entre `main.py`, routers e worker.
- **Fila Operacional Auditável**: Execuções agora carregam `retry_count`, `max_retries`, `failure_reason`, `recovery_action` e `queue_group`, habilitando requeue seguro e rastreável.
- **Recovery com Lock de Grupo**: Requeue manual respeita `queue_group` ativo para evitar concorrência entre automações que disputam o mesmo canal, banco ou recurso operacional.
- **Evidência E2E Governada**: `Tools/Test-PlaywrightEvidence.ps1` valida que entregas com Playwright registrem URL real, ordem final, console limpo e resultado aprovado.
- **Schema Evolutivo com Alembic**: Startup aplica migrações estruturadas de SQLite via Alembic e usa `alembic_version` como fonte auditável de schema.
- **Diagnóstico de Execuções Acima do Limite**: `/api/system/diagnostics` sinaliza execuções `RUNNING` que excederam `max_runtime_minutes`, diferenciando processamento longo legítimo de provável travamento operacional.
- **Validação Administrativa**: API expõe validação de `schedule` e `.env` antes de persistência.
- **Preflight de Cadastro**: `POST /api/automations/preflight` centraliza validação de `script_path`, agenda, canais e diretório resolvido antes de `create/update`.
- **Scaffold Completo de Automação**: `Tools/New-Automation.ps1` agora gera `README.md`, `CONTEXT.md`, `run.ps1`, `automation.manifest.json` e runbook inicial em `docs/runbooks/`.
- **Worker Resilience**: Encerramento limpo de processos PowerShell para evitar consumo de recursos zumbi.
- **Performance SQLite**: Pragmas otimizados para operação em RAM (`temp_store=MEMORY`).
- **Skills Compartilhadas**: `.github/skills/` é a fonte canônica das 9 skills ativas; `.gemini/skills/` é apenas o espelho de compatibilidade para Gemini CLI e Antigravity.
- **Dashboard React "Sala de Instrumentação"**: identidade visual industrial (grafite + ciano/âmbar), IBM Plex, react-router com deep-links, design system em `Dashboard/src/components/ui/`, uPlot para time series.
- **OBs Paradas Fase (OBP-04)**: automação de visibilidade de OBs paradas por fase, cards PNG via WhatsApp, cron diário às 05:30 e 14:00, com terceiro disparo às 22:30 (Seg-Sáb) ou 23:00 (Dom).
- **OBs Fluxo Sem Tingimento (OFST-06)**: automação de visibilidade de OBs de fluxo 204 prontas para montagem no depósito 95, card PNG + legenda enxuta via WhatsApp para a Expedição Tinturaria, a cada 2 h das 05:00 às 19:00 (Seg-Sex) e das 05:00 às 13:00 (Sáb).
- **OBs Restrição Branco (ORB-07)**: automação ativa no Orchestrator (`id=6`) que avisa a Expedição Tinturaria quando uma OB aberta e não montada, de qualquer fluxo, estiver classificada como `BRANCO` (6) ou `BRANCO 2 FIBRAS` (9) e houver peça cru disponível no depósito 95 com finalidade 3 (`CORES CLARAS`) ou 4 (`BRANCO`). O aviso vai em card PNG + legenda enxuta com artigo normalizado para 3 dígitos (enquanto `CODIGO_COR_TINGIMENTO` fica apenas em `orb_result.json` para auditoria); o primeiro envio foi confirmado no grupo em 25/08/2026.
- **OBs Prioridade Carregamento (OPC-08)**: automação ativa no Orchestrator (`id=8`, slug `obs-prioridade-carregamento`, cron `0 */2 * * *` em `America/Sao_Paulo`, `queue_group="oracle"`) que prioriza carregamentos noturnos (`22h–06h`) de **Filiais** (`CR-%`, exceto matriz/tex/confecção, `TIPOPEDIDO=2`/`CD_SUBTIPOPED=1`, dia operacional virando às `06:00`) e entregas de **Clientes externos** (`NOT LIKE 'CR-%'`, venda de malha `TIPOPEDIDO=0`/`CD_SUBTIPOPED IN (4,5)` e terceiros `TIPOPEDIDO=3`/`CD_SUBTIPOPED IN (2,3,6)`, dia operacional às `00:00`, alertas `24h` em `ATRASADO`/`D0` e silêncio na madrugada apenas quando há só `D-1`). Configurada em blocos (`geral`, `filiais`, `clientes`) em `config.json`, com ocultação e silenciamento independentes preservando `opc_state.json`: `ATRASADO` (`-7d..-1d`) e `D0` integrais (incluindo `150-EXP` com `FALTA EMBALAR`); em `D-1` isolado monitora `10-MTG` (`0h`), `160-CDQ` com `NC CQ` (`0h`), `20-RMC` (`> 4h` filiais / `> 2h` clientes), `40-TIN` (`> 24h` filiais / `> 12h` clientes) e pós-tingimento (`> 12h` filiais / `> 6h` clientes), excluindo `150-EXP`. Envia cards PNG 2× separados no mesmo disparo via `cards_manifest.json` (`OBs Vendas Programadas · Filiais` primeiro; `OBs Clientes · Venda e Terceiros` com tag `TERC` depois quando houver alerta de cliente) + legenda curta via WhatsApp (piloto em `AUTOMACAO_ALERT_WHATSAPP`, promoção futura para `PCP - TINTURARIA` via `OPC_WHATSAPP_TARGET`).
- **Mix Programacoes Tingimento (MPT-09)**: automação ativa no Orchestrator (`id=18`, slug `mix-programacoes-tingimento`, cron semanal às sextas-feiras às `16:00`, `0 16 * * 4` em `America/Sao_Paulo`, `queue_group="oracle"`) que consolida as programações de tingimento emitidas na semana ISO (segunda a sexta-feira) em tabelas físicas indexadas (`queries/mix_programacoes.sql`), agregando por **Fluxo** (`TUBULAR` / `RAMADO`), **Processo de Tingimento** (`QTDEPADRAO` em kg e `% Total`) e relação de programações únicas (**Matriz** vs **Clientes** em kg) em card PNG 2x (tema claro sem zebra) enviado ao WhatsApp (piloto em `AUTOMACAO_ALERT_WHATSAPP`, produção via `MPT_WHATSAPP_TARGET`) com resposta em quote (`quoted_message_id`) à mensagem da semana anterior persistida em `mpt_state.json`.

---
Mantido pela equipe de Automações
