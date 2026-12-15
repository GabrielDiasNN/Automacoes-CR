# Changelog

> **Versões até `[1.3.69]` (03/09/2026) e anteriores estão em [`docs/historico/CHANGELOG.md`](docs/historico/CHANGELOG.md)** — arquivo grande: busque a versão ou o termo (`Grep`) em vez de carregá-lo. Referências como "`CHANGELOG.md` [1.3.57]" em docs e testes apontam para lá.

## [1.3.147] - 15/12/2026

Expansão, fechamento de lacunas e otimização de engenharia de contexto no catálogo de agentes customizados com paridade 1:1 entre Claude Code (`.claude/agents/`), Codex (`.codex/agents/`) e Antigravity (`.agents/agents/`).

### Adicionado

- **Revisores de domínio (somente leitura):** `oracle-sql-reviewer` (SGTPRD, atomicidade, schema físico e promoção), `dashboard-reviewer` (`LiveStatusProvider`, hooks padrão, `sessionStorage` e `jsx-a11y`) e `automation-reviewer` (manifesto, shim `run.ps1`, `hub_runner`, `card_resumo` e crons APScheduler).
- **Especialistas executores e triagem operacional:** `oracle-sql-specialist`, `automation-builder`, `dashboard-engineer`, `orchestrator-engineer` (backend FastAPI `Orchestrator/`, Alembic WAL e `Produção Beneficimento/src/`), `infra-whatsapp-engineer` (`Infrastructure/*.ps1`, módulos PS/Node WhatsApp em `lib/`, Pester 5.7.1) com `tools:` explícitos de edição, e `ops-triager` (diagnóstico somente leitura sem `Edit`/`Write`).
- **Paridade nos 3 harnesses:** adicionados `.codex/agents/*.toml` e `.agents/agents/<nome>/agent.json` para todos os 14 agentes (preservando `code-review-agent/`).

### Alterado

- **Engenharia de contexto e economia de tokens (todos os 14 agentes):** prompts `.md` e `.toml` enxugados para `≤ 50` linhas com ponteiros para fonte única, `description` discriminante (*Use para / Não use para*), `sandbox_mode = "read-only"` nos 9 agentes somente leitura do Codex, protocolo explícito de leitura por diff/escopo (`Glob`/`Grep` antes de `Read` por faixas), bloqueio de leitura integral (`CHANGELOG.md`, `CATALOGO_QUERIES.md`, logs, `.venv/`, `node_modules/`, `Dashboard/dist/`, `docs/historico/`), saída telegráfica, `contextPolicy` em cada `agent.json`, escopos e exit codes alinhados às fontes reais (`Orchestrator/app/constants.py`, `lib/WhatsApp-Core.js`, `lib/whatsapp-daemon.js`, `lib/Send-WhatsApp.ps1`), preservando integralmente as regras dos 5 revisores originais.
- **Gates de governança (`Tools/Test-SourceEncoding.ps1`, `Tools/Test-AgentGuidelines.ps1`, `lib/tests/Test-AgentGuidelines.Tests.ps1`, `.github/workflows/governanca.yml`):** incluída verificação de `.toml` em `UTF-8 sem BOM` no `Test-SourceEncoding.ps1`, checagem estendida no `Test-AgentGuidelines.ps1` (paridade 1:1 nos 3 harnesses ignorando `code-review-agent/`, `tools`/`accessMode` em `agent.json`, `sandbox_mode = "read-only"` no `.toml` quando `read-only` e frases/ajustes proibidos nos agentes) com cobertura Pester, e disparo do job `markdown` no CI quando houver alteração ou remoção em `.codex/agents/` ou `.agents/agents/`.
- **`AGENTS.md` e `.agents/README.md`:** documentados os 14 agentes (distinção entre revisores/triagem somente leitura e os 5 especialistas executores) e a política de economia de tokens.

## [1.3.146] - 15/12/2026

Padronização dos títulos, cards e legendas enxutas da Expedição Tinturaria (`ORB-07`, `OFST-06` e `MSQ-10`).

### Alterado

- **`lib/python/card_render.py`:** adicionada `montar_legenda_enxuta` para gerar legendas sem repetir sigla, totais nem dados técnicos já presentes no card PNG (preservando paginação e sanitização de aspas).
- **ORB-07 (`OBs Restricao Branco/format_message.py`):** título atualizado para `Montar • OBs C/Restrição BRANCO`, subtítulo enxuto `Depósito 95 · ...` (sem repetir sigla), linha 2 padronizada com ` · ` e sem prefixo repetido `Restr.`, e legenda enxuta `• OB N · completa` / `• OB N · parcial`.
- **OFST-06 (`OBs Fluxo Sem Tingimento/format_message.py`):** título atualizado para `Montar • OBs Fluxo Sem Tingimento`, subtítulo enxuto `Depósito 95 · Fluxo 204` (removido `prontas para montagem` e sigla repetida), separador ` · ` uniforme na linha 2, e legenda enxuta `• OB N · Entr. dd/mm`.
- **MSQ-10 (`Montagem Segunda Qualidade/format_message.py`):** título atualizado para `Corrigir • Montagem 2ª Qualidade` e subtítulo simplificado para `O aviso repete até a OB ficar certa` (sem repetir sigla nem contagem de OBs da pílula).
- **Testes e documentação:** atualizados `test_orb.py`, `test_ofst.py`, `test_msq.py`, `test_card_render_expedicao.py`, `OBs Restricao Branco/README.md`, `Montagem Segunda Qualidade/README.md` e os runbooks de `ORB-07` e `OFST-06`.

## [1.3.145] - 12/12/2026

Design comum também nos cards e nas legendas do grupo de alertas das automações (`AUTOMACAO_ALERT_WHATSAPP`): as 9 Consultas Promovidas (`CP-01`..`CP-03`, `CP-05`..`CP-10`) e o alerta de falha do Orchestrator. O MPT-09 (`*MIX SEMANA NN*`), a CQ-11 (`Controle de Quimicos/`, oficializada a partir da ex-`CP-04` apenas via WhatsApp e fora de `_AUTOMACOES_SPECS` no `/pcp`, com cabeçalho azul `#4472C4` e legenda `*Controle de Químicos* — N item(ns)`) e a OPC-08 (card de 1.140 px e legenda enxuta com datas, filiais e percentuais) mantêm o layout anterior, a pedido do usuário. Definido por consenso estocástico; card e legenda saem do mesmo resumo, então título e números nunca divergem.

### Alterado

- **`lib/python/card_resumo.py` (novo):** `ResumoAlerta` monta a manchete da legenda (`emoji *VERBO* · assunto · totais [· novidades] _(pág. x/y)_`), até 3 destaques, `_+N no card_` e o selo `_sombra → Setor_`, e o título do card (`VERBO · assunto`). Formatadores pt-BR únicos: `fmt_kg`, `fmt_quantidade` (inteiro a partir de 1.000), `fmt_horas`, `fmt_prazo_dias`, `fmt_moeda`, `fmt_pct` (`<1%` em vez de `0%` para parcela positiva) e `fmt_data`. `card_render.py` ganha a terceira natureza, `NATUREZA_PRAZO` (🟧).
- **Motor das Consultas Promovidas (`lib/python/promovidas/`):** `card.py` reescrito para card claro único de 980 px, ficha para até 3 itens e tabela com faixa de severidade a partir de 4, paginação equilibrada (diferença máxima de 1 item) e teto de 2.200 px por página; o layout legado é preservado em `card_legado.py` (usado pela `CQ-11` via `Controle de Quimicos/config.json`, com `tema: "light"`). `esquema_card.py` (novo) valida colunas tipadas, `severidade`, `ordenar_por`, `kpis_card` e o molde `legenda_destaque`; `apresentacao.py` (novo) formata por tipo, ordena por severidade, leva colunas de valor único para o subtítulo e conta as novidades do ciclo.
- **`promocao.json` das 9 Consultas Promovidas (`CP-01`..`CP-03`, `CP-05`..`CP-10`):** todas adotam o design comum, ganhando `sigla` (igual ao `id` do manifesto) e, em `excecao`, `natureza`, `verbo`, `assunto`, `setor_destino`, colunas tipadas, severidade e KPIs; saem `tema`, `cor_header`, `legenda_curta` e `colunas_unidade`. Verbos: CP-01 EXPEDIR, CP-02 ABASTECER, CP-03 LIBERAR RECEITA, CP-05 CORRIGIR, CP-06 CONFERIR, CP-07 REPROGRAMAR, CP-08 SINCRONIZAR, CP-09 CORRIGIR PREÇO, CP-10 REGULARIZAR. A antiga `CP-04` (`Consultas Promovidas/quimicos-ruptura-compra/`) foi removida de `Consultas Promovidas/` e oficializada como `CQ-11` (`Controle de Quimicos/config.json`), mantendo `tema: "light"`, `cor_header: "#4472C4"` e `legenda_curta: true` (apenas WhatsApp, fora de `_AUTOMACOES_SPECS`).
- **OPC-08:** mantido o card anterior de 1.140 px (`*VENDAS PROGRAMADAS · FILIAIS*` / `*CLIENTES · VENDA / TERCEIROS*`), com coluna `Descrição` ampliada para `216 px` (mantendo `Status` em `270 px` para 5 tags), subtotal em pílula ao lado da fase (`Subtotal: N OB(s) · X pçs · Y kg`), sublinha de CQ destacada com conector `└` e badge `CQ · ATENÇÃO` / `CQ · NC`, e legenda enxuta listando apenas cabeçalho e linhas por janela com datas, filiais e percentuais de conclusão.
- **Alerta de falha (`Orchestrator/app/notifications.py`):** `⬛ *FALHA* · <robô> · exec <id>` + `_ver logs no Dashboard_`; incidente de infraestrutura em `⬛ *INCIDENTE* · <componente>`.

### Verificado

- **SQL contra o Oracle (somente leitura, 3 execuções):** nenhum `consulta.sql` das 9 Consultas Promovidas mudou (paridade com o HEAD por construção). As 9 Consultas Promovidas (`CP-01`..`CP-03`, `CP-05`..`CP-10`) e a `CQ-11` (`Controle de Quimicos/queries/controle_quimicos.sql`, ex-`CP-04`) executam (mediana de 0,4 s a 3,7 s) e todas as colunas que os cards referenciam existem no resultado real. Na ruptura de químicos (`CQ-11`), os 12 itens em `ALERTA` têm `HORARIO_FALTA`; `CRITICO` sem horário é caso documentado no SQL (falta em kg sem UP programada) e aparece como `—`.
- **Testes:** `Orchestrator/tests/test_cards_grupo_alerta.py` (novo) roda card e legenda de cada consulta real com 1, 5 e 17 linhas sintéticas (≤ 6 linhas e ≤ 600 caracteres na legenda, sem `COLUNA:` cru, PNG de 980 px, cabeçalho na cor da natureza); o OPC ganha o teste de resumo compartilhado.

## [1.3.144] - 12/12/2026

Sistema de design comum nos cards do grupo Expedição Tinturaria (OFST-06, ORB-07 e MSQ-10), definido por consenso estocástico: 4 agentes independentes geraram 54 soluções, e 11 das 16 ideias agrupadas apareceram nos quatro.

### Alterado

- **`lib/python/card_render.py`:** a cor do cabeçalho diz a natureza da mensagem (`NATUREZA_ACAO` azul para montar, `NATUREZA_ERRO` vermelho para corrigir). Os formatadores passam a ser únicos nos três cards: `fmt_artigo` (3 dígitos só quando numérico), `fmt_entrega_curta` (`dd/mm`), `fmt_pcs`, `fmt_obs`, `totais_cabecalho` (`N OBs · complemento`, ou `N de M OBs` paginado), `rodape_tecnico` (`SIGLA` à esquerda, `pág. x/y · dd/mm/aaaa hh:mm` à direita) e `titulo_legenda` (emoji de natureza 🟦/🟥 + verbo + sigla + totais).
- **Cabeçalho com verbo:** `MONTAR · Fluxo sem tingimento`, `MONTAR C/ RESTRITAS · Branco` e `CORRIGIR · Montagem 2ª qualidade`, com a sigla no subtítulo. A pílula do MSQ volta a mostrar as peças erradas (`2 OBs · 2 pçs erradas`).
- **Sem informação repetida na linha:** o OFST perde a pílula `PRONTA` e o texto `→ pronta p/ montagem` (vira `N pçs`). O ORB perde a frase `usar…` e o rótulo `30/50 pçs (60%)` da barra, e o número de ação fica `30 restr. + 20 s/ restr.`. O rodapé deixa de repetir os totais do cabeçalho.
- **MSQ-10:** colunas `Pedido na observação | Montado | Ajuste`. O "faltando" sai de Montado e vira `pôr N DEFEITO`; o que veio não pedido ou a mais vira `tirar N DEFEITO`. O selo `Nº AVISO` fica na linha da OB e escurece com a repetição (neutro, vermelho claro, sólido a partir do 3º). A OB ganha a pílula `Art. · Red.` como nas outras. A legenda continua com uma linha por OB (decisão de 11/12/2026); só o título passou para o molde comum.
- **Legendas OFST/ORB:** `• *OB N* — montar 10 pçs (Art. · Red.)` e `• *OB N* — usar 30 restr. + 20 s/ restr. (parcial · Art. · Red.)`. O artigo do OFST passa a ter 3 dígitos como os demais (`47` → `047`).
- **Testes:** `Orchestrator/tests/test_card_render_expedicao.py` (novo), mais ajustes em `test_ofst.py`, `test_orb.py` e `test_msq.py` (coluna Ajuste e selo de aviso).

## [1.3.143] - 11/12/2026

Nova automação MSQ-10 (Montagem Segunda Qualidade), alertando no grupo Expedição Tinturaria do WhatsApp.

### Adicionado

- **`Montagem Segunda Qualidade/` (MSQ-10):** confere as OBs montadas (`PEDPRODUCAOOB.OBMONTADA = '1'`, `OB.DT_PROGRAMACAO` nos últimos 30 dias, OB não encerrada) com peça crua de 2ª qualidade (`GERAPECASPRODUTO.PADRAO_QUALIDADE_SIN = 2`). Acusa: peça de 2ª em programação sem sufixo `-S` (`PEDIDOCOMERCIAL.PEDIDOCLIENTE`), peça de 1ª em OB `-S`, peça de 2ª sem defeito em `GERAPECAREVISAO`, observação da OB sem itens `N-DEFEITO` legíveis e defeito/quantidade montados diferentes do pedido na observação. Nomes comparados sem acento, maiúsculas e stopwords; `config.json` mapeia `FALHA DE PLATINA` = `RISCO PLATINA`.
- **Aviso até resolver:** a OB errada volta no card a cada ciclo enquanto o erro persistir; `msq_state.json` guarda primeiro aviso e contador (`Pendente desde dd/mm HH:MM · Nº aviso`) e a OB corrigida sai do state.
- **Card (layout B, bloco por OB):** artigo cru, programação, selo do erro, colunas pedido × montado (verde confere, vermelho diverge ou falta), números das peças erradas; até 20 OBs por card, paginado. Motor comum `lib/python/obs_cards_runner.py`.
- **Agenda e destino:** a cada 30 min, 05:00–23:00, todos os dias (`*/30 5-22 * * *` e `0 23 * * *`), grupo Expedição Tinturaria (`OFST_WHATSAPP_TARGET`, o mesmo da OFST-06 e ORB-07). O piloto no grupo de alertas foi dispensado pelo usuário depois de validar o card e o dry-run. Cadastrada no Orchestrator como `id=19`; a primeira execução (11/12/2026 17:43) avisou a OB 196939 (pede 2 FALHA ELASTANO, montada com 1 FALHA DE ELASTANO + 1 FALHA DE AGULHA).
- **Legenda enxuta e horário da montagem:** a pedido do usuário, a legenda do WhatsApp traz só `OB N · montada dd/mm HH:MM`, uma OB por linha; o detalhe fica no card, que também ganhou o horário na linha da OB. Fonte: fim da UP de montagem (`UNIDADE_PROGRAMACAO.SETOR = 5`, `EXCLUIDA = 0`, fase 10 em `OB_FASES`, `UNIDADE_PROGR_PROD.DATA_HORA_FINAL`), conferido no Oracle em 11/12/2026 (OB 196939 montada às 17:28).
- **Separadores da observação:** além de ` - `, o parser aceita `+`, `;`, `,` e ` E ` antes da quantidade. Ao corrigir a OB 196935, a observação foi regravada como `2-FALHA ELASTANO + 1-FALHA AGULHA`, que antes virava um item só e mantinha o falso erro.
- **Governança:** pasta incluída em ruff/bandit do CI, `Test-PythonGovernance.ps1`, `AplicarPoliticaRetencao.ps1`, `Test-SourceEncoding.ps1`, testes de contrato (`test_run_ps1_bootstrap_unit.py`, `test_automation_manifests_consistency.py`, `test_sql_producao_so_tabelas_unit.py`) e `Orchestrator/tests/test_msq.py`. Validado no Oracle em 11/12/2026: OB 196923 confere; OB 196935 (pede 3 FALHA ELASTANO, montada com 2 + 1 FALHA DE AGULHA) é acusada.

## [1.3.142] - 11/12/2026

Controle de Químicos (CP-04) passa a contar solicitações de compra ainda sem pedido como entrada futura.

### Corrigido

- **Solicitação de compra ignorada (`Consultas Promovidas/quimicos-ruptura-compra/consulta.sql`):** a entrada futura só lia pedidos (`ENTREGAS_PEDIDO_COMP`). A solicitação 81793 (reduzido 22730, 200 kg, gerada em 10/12/2026 e ainda em cotação) ficava de fora e o item saía `CRITICO` com `Entr. fut. 0 kg`. A nova CTE `SOLICITACAO_PENDENTE` soma `SOLICITACAO_ENTREGA.QUANTIDADE` das solicitações `STATUS IN (3, 4)` sem pedido vinculado (`IDITENSPEDIDOCOMPRAS IS NULL`, `NUMEROPEDIDO = 0`), na unidade do item e dentro da tolerância de 7 dias. Status 5/9 (cancelada) e 7/8 (já pedido) ficam de fora, o que impede dupla contagem. Significado dos status confirmado no Oracle em 11/12/2026: 5 e 9 têm motivo de cancelamento em `SUPRSOLICANCOBSE`, 7 e 8 têm item de pedido em todas as entregas de 2026, 3 e 4 nunca têm.
- **Parcelas visíveis:** `ENTRADA_FUTURA_KG` = `ENTRADA_PEDIDO_KG` + `ENTRADA_SOLICITACAO_KG`; as duas parcelas entram no painel e `OBSERVACAO_DADOS` avisa quando a entrada depende de solicitação. O card WhatsApp continua mostrando o total em `Entr. fut.`.

## [1.3.141] - 10/12/2026

Correções da revisão dos PRs #111 a #113 (supervisor do daemon WhatsApp e ferramentas do catálogo Oracle).

### Corrigido

- **Adiamento da religação sem backoff (`Infrastructure/MonitorAutomacoes.ps1`, `lib/Lib-WhatsAppBatch.psm1`):** com `Keep-WhatsApp-Open.ps1` ou `Authenticate-WhatsApp.bat` abertos, o exit 3 de `Start-WhatsAppDaemon.ps1` fazia o Watchdog abrir um `powershell.exe` e gravar um INFO a cada ciclo (~45 s). Agora `Test-WhatsAppDaemonRelaunchDue` recebe `-LastDeferral` e espera 300 s depois de um adiamento, sem contar tentativa; o INFO sai uma vez por sequência.
- **Falha de CIM não vira "daemon ausente":** o Watchdog consulta com `Get-WhatsAppDaemonProcess -ThrowOnError` e, em falha, pula o ciclo sem mexer no estado. Sob o mutex, `Start-WhatsAppDaemon.ps1` sai com 3 (adiado) quando o CIM falha, para não gastar tentativa.
- **Duas subidas simultâneas (`Infrastructure/Start-WhatsAppDaemon.ps1`):** a checagem de daemon já em execução é repetida dentro do mutex, antes de iniciar o node.
- **Watchdog bloqueado:** a espera pelo `Start-WhatsAppDaemon.ps1` caiu de 120 s para 30 s.
- **Backoff documentado errado:** a entrada [1.3.140] e o `docs/ai-native-context-monitor.md` citavam teto de 1800 s; com 4 tentativas, as esperas reais são 60/120/240 s depois da carência de 5 min, e o Watchdog desiste até o daemon voltar a `ready`. O log de ausência passou a dizer isso em vez de prometer sempre "religação em 5 min".
- **Comentários SQL no core-graph (`Tools/oracle/gerar_core_graph.py`):** `_strip_sql_comments` substitui os dois regex e respeita literais (`''` incluso). Um `--` dentro de string ou um `/*` dentro de comentário de linha apagavam referências `SGTPRD.X` reais. A saída para o acervo atual não mudou (`--check` em dia).
- **`logical_edges` com listas de colunas desiguais:** o gerador descarta a aresta com aviso, e `oracle_catalog.py path` mostra `?` explicativo em vez de truncar o `ON` (`zip(strict=True)`).

## [1.3.140] - 10/12/2026

Supervisão do daemon WhatsApp. Em 07/12/2026 o daemon saiu pelo teto de 600 s sem `ready` e nada o religou: todos os envios caíram no modo por processo, ~1:30 por lote em vez de < 30 s (OBP-04, 08 e 09/12/2026), sem nenhum alerta.

### Corrigido

- **Watchdog religa o daemon (`Infrastructure/MonitorAutomacoes.ps1`, `lib/Lib-WhatsAppBatch.psm1`):** com `WHATSAPP_DAEMON_ENABLED=1` e o daemon ausente por 5 min contínuos (tempo para quem o parou abrir o `Authenticate-WhatsApp.bat`), o Watchdog chama `Start-WhatsAppDaemon.ps1`. Backoff de 60 s × 2^n, teto de 1800 s, contado do mais recente entre a última tentativa e a saída do daemon (`Test-WhatsAppDaemonRelaunchDue`). Depois de 4 tentativas sem `ready` ele desiste com ERRO no `Logs/<AAAA-MM>_Monitor.log`: daemon vivo e não pronto adia todo envio (22), enquanto o modo por processo entrega. O contador zera quando o health volta `ready`.
- **Daemon religado sobrevive a restart do Orchestrator:** a subida passa por um `powershell.exe` intermediário de vida curta (sem `-Wait`, que no PS 5.1 espera os descendentes), porque `Stop-OrchestratorProcesses` mata os filhos diretos do Watchdog.
- **Subida do daemon não disputa o perfil (`Infrastructure/Start-WhatsAppDaemon.ps1`):** segura o mesmo mutex de sessão do `Send-WhatsApp.ps1` (`Global\AutomationHub_WA_<perfil>`) e recusa subir com `WhatsApp-Core.js` vivo (sessão visível ou envio). Nos dois casos sai com o novo código 3 (adiado), que o Watchdog não conta como tentativa.
- **Prazo de bootstrap até o `ready` (`lib/whatsapp-daemon.js`):** o prazo cobria só a promise de `initialize()`; se ela resolvesse sem o `ready`, o daemon ficava mudo em `starting` até o teto (~6,5 min sem log em 07/12/2026). Agora o `ready` tem o restante do prazo, sem bloquear `start()`, e o timer é liberado quando o cliente é descartado.

### Alterado

- **Aviso de queda para o modo por processo (`lib/Send-WhatsApp.ps1`):** com o daemon habilitado mas ausente, os modos de envio emitem `[WARN]` (evento WARN no `hub_runner`) antes de subir o node próprio.

## [1.3.139] - 10/12/2026

Arquitetura de **Contexto Progressivo Oracle SGTPRD (3 níveis + 7 cartões de domínio)**, evolução de `core-graph.json` para **v2.2.0** (enriquecimento de nós + `logical_edges`), novos recursos no CLI `oracle_catalog.py`, higiene do catálogo de consultas e correção de queries/referências SQL.

### Adicionado

- **Contexto Progressivo Oracle em 3 níveis (`.github/skills/oracle-schema-navigator/references/`, `.agents/rules/oracle-local-first.md`, `docs/oracle-contexto.md`):**
  - Criados 7 cartões modulares de domínio (`beneficiamento-ob.md`, `pecas-genealogia-entrada.md`, `comercial-expedicao-faturamento.md`, `qualidade-laboratorio-receitas.md`, `estoque-cadastros-engenharia.md`, `malharia-fiacao-manutencao-quimicos.md` e `datas-enums-views-armadilhas.md`) cobrindo os 12 domínios reais do SGTPRD com volumes atualizados (10/12/2026) e redução de ~66–76% no consumo de tokens no bootstrap.
  - Criada regra `.agents/rules/oracle-local-first.md` e roteador enxuto `docs/oracle-contexto.md` impondo o fluxo *Cartão → `oracle_catalog.py` offline → MCP/guard só se faltar dado* e a regra *tabelas base primeiro; views apenas para descoberta*.
- **`core-graph.json` v2.2.0 e `oracle_catalog.py` (`Tools/oracle/gerar_core_graph.py`, `Tools/oracle/oracle_catalog.py`, `Orchestrator/tests/test_oracle_core_graph_unit.py`):**
  - Nós enriquecidos com `domain`, `domain_card`, `usage_count` e `volume_tier` (redução de `domain: "outros"` de 99 → 23 nós), adição de 17 `logical_edges` não-FK validadas contra `schema.db` e filtro de comentários SQL e DDL de índices (`unknown_references`: 8 → 2).
  - Adicionados subcomando offline `domains`, cabeçalho contextual de 2 linhas em `table <NOME>` e suporte a `[logical]` + `[fk]` em `path` e `neighbors`, com suíte unitária dedicada (`test_oracle_core_graph_unit.py`).
- **Limpeza de órfãos no catálogo SQL (`Tools/oracle/gerar_catalogo_sql.py`, `Orchestrator/tests/test_gerar_catalogo_sql_unit.py`):**
  - Adicionada flag `--prune-orphans` para remover de `docs/oracle-schema/consultas/validacao_status.json` entradas de arquivos movidos para `Consultas Promovidas/` (223 → 214 entradas, 0 `sha_drift`).

### Alterado

- **Skills, documentação e catálogo (`oracle-schema-navigator`, `oracle-sql-patterns`, `docs/oracle-schema/`, `Tools/oracle/`):**
  - Reescrito `.github/skills/oracle-schema-navigator/SKILL.md` como roteador Nível 0 (317 → 116 linhas), atualizados `.github/skills/oracle-sql-patterns/SKILL.md`, `.agents/rules/consultas-oracle.md`, `docs/oracle-schema/domain-map.md`, `docs/oracle-schema/schema-graph.md`, `docs/oracle-schema/README.md`, `Tools/oracle/README.md` e `Tools/oracle/funcoes_auditadas.json` (auditoria real em `ALL_SOURCE`).

### Corrigido

- **Queries de manutenção no acervo (`docs/oracle-schema/consultas/09_pcp_kpis_gestao/kpi_manutencao_backlog_om_aberta.sql`, `kpi_manutencao_mttr_mensal.sql`):**
  - Corrigido `ORA-00904: "OM"."TIPO_MANUTENCAO"` substituindo pelo join com `SGTPRD.MANUTENCAO` (`M.CODIGOMANUTENCAO = OM.MANUTENCAO`, usando `M.DESCRICAOMANUTENCAO`); ambas revalidadas ao vivo no Oracle (`validar_sql_oracle.py`, exit 0) e sincronizadas em `validacao_status.json` / `CATALOGO_QUERIES.md`.
- **Higiene de referências SQL (`.github/skills/oracle-sql-patterns/references/`, `domain-map.md`, `schema-graph.md`):**
  - Eliminadas referências a colunas inexistentes (`OB.CODPRO_REDUZIDO`, `OB.SITUACAO`, `OB_FASES.TIPO_DESTINO`, `FASES_FLUXO.DESCRICAO`, `OPERADOR.IDOPERADOR`, `UNIDADE_PROGRAMACAO.DESCRICAO`, `PAR.MOTIVO_PARADA`), substituída recomendação legada de `OPTSTRAGGR*` por `LISTAGG(... ON OVERFLOW TRUNCATE)` e removida a view obsoleta `VW_EXC_OB_PROD_CLASS_COR`.

## [1.3.138] - 09/12/2026

Destaque visual de severidade em dois níveis nos cards PNG e mensagens da automação **OBs Paradas Fase (`OBP-04`)**.

### Adicionado

- **OBP-04 — Destaque em dois níveis (`OBs Paradas Fase/generate_phase_cards.py`, `OBs Paradas Fase/format_message.py`):**
  - Faixa intermediária **âmbar** (`#FFFBEB` / `#D97706` / `#B45309`, contador `X atenção` na subbar e `⏳` no texto) quando `dias >= 1,5 × threshold_dias` e `< 2,0 × threshold_dias`, mantendo o destaque **vermelho** (`#FEF2F2` / `#DC2626` / `#B91C1C`, contador `X urgente(s)` e `⚠️` no texto) a partir de `2,0 × threshold_dias`.
  - Cobertura unitária adicionada em `Orchestrator/tests/test_obs_paradas_fase.py` (`test_build_phase_image_dois_niveis_ambar_e_vermelho`) e contexto atualizado em `OBs Paradas Fase/CONTEXT.md`.

## [1.3.137] - 09/12/2026

Migração visual dos cards PNG para tema claro nas automações de PCP e na `CP-04`, evolução do SQL da `CP-04` (contratipos, depósito reserva 29, fila cronológica e `HORARIO_FALTA`), e correções integradas da revisão stateless em `MPT-09`, camada WhatsApp, `OBP-04`, banners PT-BR e testes contratuais do hub.

### Alterado

- **Cards PNG em tema claro (`lib/python/card_render.py`, `lib/python/promovidas/card.py`, `lib/python/obp_config.py`, `OBs Paradas Fase/`, `OBs Prioridade Carregamento/`, `OBs Fluxo Sem Tingimento/`, `OBs Restricao Branco/`, `Consultas Promovidas/quimicos-ruptura-compra/`):**
  - Padronização visual dos cards PNG 2x de `OBP-04`, `OPC-08`, `OFST-06`, `ORB-07` e `CP-04` no tema claro (`tema = "light"`), com constantes e helpers compartilhados em `card_render.py` (`WHATSAPP_MAX_ASPECT = 2.94`, `whatsapp_safe_layout`, cabeçalhos e rodapés claros), `promovidas/card.py` e `obp_config.py`.
- **Evolução do SQL e painel da `CP-04` (`Consultas Promovidas/quimicos-ruptura-compra/`):**
  - `consulta.sql`: consolidação por grupo de contratipo (`CHAVE_GRUPO` via `ITENS_ESTOQUE.NOME_DETALHADO2`), soma do depósito reserva (`DEPOSITO_RESERVA = 29`) ao depósito principal (`DEPOSITO = 20`), incorporação da fila cronológica da fase 40 (`PROXIMO_TINGIMENTO`, `QTD_OBS_FILA`, `KG_OB_SEM_REC`) e carteira sem OB (`KG_CARTEIRA_SEM_OB`), cálculo de `DEMANDA_OBS_KG`, `FALTA_KG`, `HORARIO_FALTA` e `DETALHE_CONTRATIPOS`, e chave de idempotência `CHAVE_GRUPO` com `renotificar_apos_horas: 20`.

### Corrigido

- **OBP-04 (`OBs Paradas Fase/generate_phase_cards.py`, `run_obs_paradas.py`):**
  - Aplicado piso de altura segura para WhatsApp (`min_h = math.ceil(CARD_W / WHATSAPP_MAX_ASPECT)`) em `build_phase_image` mantendo `row_h = OB_ROW_H` e rodapé ancorado em `y0 = img_h - FOOTER_H`.
  - No ramo `not filtradas` (exit 2), `generate_phase_cards.py` passa a gravar schema canônico vazio em `obs_seen_state.json.tmp` via `_save_seen_obs(SEEN_STATE_TMP_FILE, set())` sem sobrescrever `obs_seen_state.json` diretamente, e `run_obs_paradas.py` chama `_promover_estado_tmp(sessao)` antes de `_sair(2, ...)` preservando `--dry-run`.
- **MPT-09 e camada WhatsApp (`Mix Programacoes Tingimento/`, `lib/`):**
  - Bloqueio de commit/gravação de `mpt_state.json` em falhas `No LID` ou `ok: false`, coerções seguras em `mpt/rules.py` e `mpt/state.py`, filtro por `ClientId` ao encerrar processos `node.exe` do motor WhatsApp, ajuste em `Mix Programacoes Tingimento/RunWhatsApp.bat` e adequação de `RETENCAO_LOG_DIAS`/`hr.finish` em `run_mix_programacoes_tingimento.py`.
- **Banners PT-BR, testes contratuais e documentação (`OBs Fluxo Sem Tingimento/`, `OBs Restricao Branco/`, `Orchestrator/tests/`, `README.md`, `docs/`):**
  - Corrigida acentuação (`"não exibidas"`) nos banners de `OBs Fluxo Sem Tingimento/format_message.py` e `OBs Restricao Branco/format_message.py`.
  - Incluída `Mix Programacoes Tingimento` em `test_sql_producao_so_tabelas_unit.py` e `test_run_ps1_bootstrap_unit.py` (8 automações), ampliada cobertura da `OBP-04` em `test_obs_paradas_fase.py` e `test_run_obs_paradas_unit.py`, e atualizados `README.md` e `docs/ai-native-context-monitor.md`.

## [1.3.136] - 07/12/2026

Entrega da nova automação semanal **Mix Programações Tingimento (`MPT-09`)** (`Mix Programacoes Tingimento/`, Orchestrator `id=18`), suporte transversal a citação encadeada (`quotedMessageId`) e retorno de `message_id` na camada compartilhada de WhatsApp (`lib/`), integração de CI/governança e validação piloto no grupo de alertas.

### Adicionado

- **Nova automação `Mix Programacoes Tingimento/` (`MPT-09`):**
  - Consulta Oracle somente leitura (`queries/mix_programacoes.sql`, CTEs materializadas `REC_BASE`/`REC`/`PD`, binds `:dt_inicio` e `:dt_fim`, sem views), extrator `extract_mpt.py` com retry resiliente, regras puras em `mpt/rules.py` (semana ISO `seg–sex`, agregação por `Fluxo`, `Processo de Tingimento` e programações `Matriz` vs `Clientes` em kg, deduplicação por `(NRPEDIDO, ITEMPEDIDO)` e ordenação natural crescente por programação), card PNG 2x em tema claro sem listras (`mpt/card.py`, `config.json` `"theme": "light"`), estado atômico por `chat_id` (`mpt/state.py` → `mpt_state.json`, com anti-duplicação por `sent_items` de até 12 semanas e `last_content_hash` SHA-256) e runner `run_mix_programacoes_tingimento.py` / `run.ps1`.
  - Suíte unitária em `Orchestrator/tests/test_mix_programacoes_tingimento.py`, runbook em `docs/runbooks/mix-programacoes-tingimento-runbook.md` e registro em `docs/governanca/automation-criticality-map.md`.
- **Suporte a `quotedMessageId` e retorno de `message_id` no WhatsApp (`lib/`):**
  - `lib/WhatsApp-Core.js`, `lib/whatsapp-daemon.js`, `lib/Send-WhatsApp.ps1`, `lib/Lib-WhatsAppBatch.psm1` e `lib/python/hub_whatsapp.py`: suporte opcional a `quotedMessageId` (`-QuotedMessageId` / `HUB_WA_QUOTED_MESSAGE_ID`) com gravação estruturada de resultado (`ok`, `message_id`, `quoted_message_id`, `fallback_without_quote`) em arquivo JSON (`-SendResultFile` / `HUB_WA_SEND_RESULT_FILE` / `read_whatsapp_send_result`), coberto por testes em `lib/tests/` e `Orchestrator/tests/test_hub_whatsapp.py`.

### Alterado

- **Governança, CI e registro (`MPT-09`):**
  - Atualizados `.env.example` (`MPT_WHATSAPP_TARGET`), `.github/workflows/governanca.yml` (`"Mix Programacoes Tingimento"` incluído em `ruff` e `bandit`), `.gitignore` (artefatos runtime da `MPT-09`), `CONTEXT.md` e cadastro no Orchestrator (`id=18`, cron `0 16 * * 4`, `America/Sao_Paulo`, `queue_group="oracle"`, `sla_minutes=180`).

## [1.3.135] - 03/12/2026

Revisão sistemática end-to-end das 10 **Consultas Promovidas (`CP-01`..`CP-10`)** em `Consultas Promovidas/`, evolução do motor de renderização/execução (`lib/python/promovidas/`), remoção da última view `VW_ESTO_SALDO` no SQL executável, calibração de configs/crons APScheduler, validação em `-DryRun` contra o Oracle de produção e cadastro/ativação completa no **Orchestrator** em modo `sombra`.

### Alterado

- **SQL Oracle (`CP-04`, `CP-05`, `CP-06`, `CP-08`):**
  - `Consultas Promovidas/quimicos-ruptura-compra/consulta.sql` (`CP-04`): substituída `SGTPRD.VW_ESTO_SALDO` pelas tabelas físicas `FECHAMENTO` (`SGTPRD.GERAPARAMSISTFILIAL`) e `SALDO` (`SGTPRD.GERAMOVIMENTOESTOQUE` com hint `/*+ LEADING(F M) INDEX(M IDX_GME_01) */`), validada com 0 divergências (`160` registros equivalentes) e queda de mediana de `3428,1 ms` para `2736,1 ms`.
  - `Consultas Promovidas/qualidade-pecas-restricao-montagem/consulta.sql` (`CP-06`): adicionados `SELECT /*+ MATERIALIZE */ DISTINCT` e `OB.STATUS <> 0` em `OBS_ALVO`, `FASE_ATUAL` canônica com `WHERE OBF.STATUS <> 4` e `KEEP (DENSE_RANK FIRST ORDER BY OBF.SEQUENCIA)`, `OBS_OB` via `LISTAGG(... ON OVERFLOW TRUNCATE '...')` e filtro `> 0` para peças com/sem restrição (`148` → `31` OBs únicas, 0 duplicatas, mediana `391,2 ms`).
  - `Consultas Promovidas/qualidade-separacao-montagem/consulta.sql` (`CP-05`): adicionada coluna derivada `REGRAS_VIOLADAS` no `SELECT` final mantendo filtros e joins originais (`15` linhas).
  - `Consultas Promovidas/sincronismo-malha-ribana/consulta.sql` (`CP-08`): incluído `JOIN SGTPRD.ROMANEIO` em `EXPEDICAO_OB` restringindo expedição efetiva a `ROMANEIO.STATUS IN (4, 6)` (faturado ou expedido), diferenciando em `FASE_ATUAL_OB` OBs encerradas entre `FATURADO / EXPEDIDO`, `ROMANEIO NÃO FATURADO` e `OB ENCERRADA (SEM ROMANEIO)`, mantendo conjuntos aguardando faturamento na régua de prazo (`ATRASADO`/`VENCE_HOJE`/`URGENTE`/`NO_PRAZO`) e encurtando `STATUS_CONTROLE_ACAO` para caber sem reticências no card PNG (`860px`).
- **Motor compartilhado (`lib/python/promovidas/card.py`, `run_promocao.py`):**
  - `card.py`: adicionados rótulos, formatos numéricos, colunas de texto longo e colunas compactas com peso `0.72` em `_peso_e_alinhamento`; expandido `_classificar_severidade_celula` via `_REGRAS_SEVERIDADE_NUMERICA` (`AUTONOMIA_HORAS`, `DIAS_COBERTURA`, `QT_ATRASADAS`, `PECAS_COM_RESTRICAO`, `DIAS_DESDE_EMISSAO`, `VLDIGITACAO`, `RESERVA_RECEITAS`); implementado `_formatar_resumo_kpis` e repasse opcional de `kpis` na subbar do PNG (`_montar_chrome_pagina`, `_render_pagina_png`, `gerar_artefatos_whatsapp`, `_despachar_excecoes`).
- **Configuração, crons APScheduler e cadastro em produção (`CP-01`..`CP-10`):**
  - Calibrados `promocao.json` (`CP-01`..`CP-09`) mantendo `"modo": "sombra"` e `"destinos": ["whatsapp", "dashboard"]`, com `cor_header` por área, `painel.colunas` explícitas, `painel.kpis` (`CP-04`), `colunas_card` e filtros de exceção ajustados (`CP-01` só atrasadas, `CP-03` só `SEM RECEITA ATIVA`).
  - Corrigidos os 10 `automation.manifest.json` para sintaxe de dia da semana do APScheduler (`0=Seg..4=Sex` / `0-5` Seg-Sáb, sem `1-5` Vixie) e minutos escalonados distintos (`:06`, `:12`, `:36`, `:18`, `:16`, `:22`, `:24`, `:42`, `:48`, `:52`), com cadastro de `CP-01`..`CP-09` (`id=9..17`) e atualização de `CP-10` (`id=7`) no Orchestrator.
- **Testes e governança (`Orchestrator/tests/`, `docs/`):**
  - Ampliados `test_promovidas_motor_unit.py` e `test_consultas_promovidas_smoke.py` (incluindo proibição estrita de `VW_*`, validação `CronTrigger.from_crontab` sem dow Vixie, unicidade de minutos e `painel.colunas`/`cor_header`), além de sincronização de `CONTEXT.md` das consultas alteradas, `docs/governanca/automation-criticality-map.md`, `docs/runbooks/` afetados e `docs/ai-native-context-monitor.md`.

## [1.3.134] - 03/12/2026

Evolução e migração da automação **OBs Vendas Programadas (`OVP-08`)** para **OBs Prioridade Carregamento (`OPC-08`)** (`OBs Prioridade Carregamento/`, slug `obs-prioridade-carregamento`), unificando o monitoramento de carregamentos noturnos de **Filiais (`CR-%`)** e entregas de **Clientes externos** (venda de malha e beneficiamento de terceiros) com regras, silenciamento e cards separados por bloco no mesmo disparo WhatsApp.

### Alterado

- **Migração estrutural e renomeação (`OVP-08` → `OPC-08`):**
  - Diretório e artefatos renomeados para `OBs Prioridade Carregamento/` (`run_obs_prioridade_carregamento.py`, `extract_opc.py`, `queries/obs_prioridade_carregamento.sql`, `opc_result.json`, `opc_state.json`, `Logs/Opc.jsonl`, `docs/runbooks/obs-prioridade-carregamento-runbook.md`), com atualização de manifesto (`OPC-08`), `.env.example` (`OPC_WHATSAPP_TARGET`), `.gitignore`, `Tools/`, `.github/workflows/governanca.yml` e skills operacionais.
- **Escopo Oracle unificado (`queries/obs_prioridade_carregamento.sql`):**
  - CTE `OB_DESTINO` somente leitura em tabelas físicas indexadas com exclusão de pedidos cancelados (`NVL(PED.SITUACAO, 0) <> 6`), mantendo **Filiais** (`CR-%` exceto `CR-MATRIZ%`/`CR-TEX%`/`CR-CONFECCAO%`, `TIPOPEDIDO = 2`, `CD_SUBTIPOPED = 1`) e incorporando **Clientes externos** (`NOT LIKE 'CR-%'`: Venda de Malha `TIPOPEDIDO = 0`, `CD_SUBTIPOPED IN (4, 5)` e Beneficiamento de Terceiros `TIPOPEDIDO = 3`, `CD_SUBTIPOPED IN (2, 3, 6)`), expondo `TIPO_DESTINO`, `TIPO_PEDIDO` e `SUBTIPO_PEDIDO`.
- **Regras em blocos e silenciamento independente (`config.json`, `opc/config.py`, `opc/rules.py`, `extract_opc.py`):**
  - `config.json` estruturado em `geral`, `filiais` (virada às `06:00`, `D-1`: `10-MTG` `0h`, `20-RMC` `> 4h`, `40-TIN` `> 24h`, pós-tingimento `> 12h`, `160-CDQ` com `NC CQ` `0h`) e `clientes` (virada às `00:00`, alertas `24h` em `ATRASADO`/`D0`, silêncio na madrugada `00:00–05:59` só quando há apenas `D-1`, ocultação independente de Filiais, `D-1`: `10-MTG` `0h`, `20-RMC` `> 2h`, `40-TIN` `> 12h`, pós-tingimento `> 6h`, `160-CDQ` com `NC CQ` `0h`; ambos com `150-EXP` integral em `ATRASADO`/`D0` e excluída em `D-1`).
  - Avaliação independente de madrugada e mudança em `D-1` por bloco, preservando o estado do bloco silenciado em `opc_state.json`.
- **Apresentação em cards separados (`opc/card.py`, `opc/caption.py`, `format_message.py`):**
  - Disparo único via `cards_manifest.json` gerando primeiro o card de Filiais (`OBs Vendas Programadas · Filiais`, coluna `Filial`, legenda `*VENDAS PROGRAMADAS · FILIAIS*`) e, quando houver alerta de cliente, o card de Clientes (`OBs Clientes · Venda e Terceiros`, coluna `Cliente` abreviada, tag `TERC` para `TIPOPEDIDO = 3`, legenda `*CLIENTES · VENDA / TERCEIROS*`).
- **Documentação e governança sincronizadas:**
  - Atualizados `README.md`, `OBs Prioridade Carregamento/README.md`, `OBs Prioridade Carregamento/CONTEXT.md`, `docs/runbooks/obs-prioridade-carregamento-runbook.md` e `docs/governanca/automation-criticality-map.md`.

## [1.3.133] - 01/12/2026

Refinamento das regras de priorização, fase `150-EXP`, critérios internos de `D-1` e supressão de reenvio repetitivo na automação **OBs Vendas Programadas (`OVP-08`)**, alinhado por entrevista operacional (`/grill-me`) e validado por suíte unitária (`34 passed`), governança estrita e `-DryRun` em produção somente leitura.

### Alterado

- **Regras de negócio, extração e apresentação (`OBs Vendas Programadas/`):**
  - `rules.py` e `config.json`: ocultação automática de `D-1` da lista de alertas e de `next_state` sempre que houver qualquer OB em `ATRASADO` ou `D0` (`ocultar_d1_com_dia_atual`), preservando o `placar_filiais` completo no `ovp_result.json` para o Dashboard (`/pcp`).
  - Inclusão integral da fase `150-EXP` aberta (`0h`, tag `FALTA EMBALAR`) em `ATRASADO` e `D0` (e contagem como pendente em `ob_esta_pronta`), excluindo `150-EXP` dos alertas de `D-1` (`excluir_expedicao_d1 = true`, contando como pronta no placar de `D-1`).
  - Ajuste fino dos critérios de `D-1`: `10-MTG` (`0h`), `20-RMC` (`> 4h`, tag `>4h RMC`), `40-TIN` (`> 24h`, tag `>24h TIN`), `160-CDQ` com `NC CQ` (`0h`, independente de horas paradas) e demais fases pós-tingimento (`> 12h`, tag `>12h PÓS-TIN`).
  - `extract_ovp.py` e `rules.py`: quando houver apenas `D-1` (`ATRASADO=0` e `D0=0`), mantém silêncio na madrugada (`00:00–05:59`) e, nos demais horários, dispara WhatsApp apenas se houver mudança relevante (`OB` nova, troca de fase ou `NC CQ` nova/alterada), persistindo `nc_cq` em `next_state` e encerrando com `exit 2` sem criar `.tmp` quando inalterado.
  - `format_message.py`: filtro em `_filtrar_placar_relevante` para ocultar mini-cards de `D-1` no PNG quando `D-1` estiver oculta dos alertas, e estilo `TINT_AMBER` para `FALTA EMBALAR`.
  - Documentação sincronizada (`README.md`, `OBs Vendas Programadas/README.md`, `OBs Vendas Programadas/CONTEXT.md`) e cobertura ampliada em `Orchestrator/tests/test_ovp_rules.py` e `Orchestrator/tests/test_obs-vendas-programadas.py`.

## [1.3.132] - 29/11/2026

Entrega da automação **OBs Vendas Programadas (`OVP-08`)** sobre o motor compartilhado `lib/python/obs_cards_runner.py` e endurecimento transversal dos geradores/renderizadores de cards (`lib/python/card_render.py`, `lib/python/obp_config.py`, `lib/python/promovidas/card.py`, `OBs Paradas Fase/`, `OBs Fluxo Sem Tingimento/`, `OBs Restricao Branco/`), validado por ciclo `loop-agentico` com revisão stateless (`0 CRÍTICO`, `0 ALTO`) e gates determinísticos completos.

### Adicionado

- **Nova automação `OBs Vendas Programadas/` (`OVP-08`):**
  - Consulta somente leitura em tabelas físicas (`queries/obs_vendas_programadas.sql`) com binds numéricos (`:dt_ini`, `:dt_fim`) e filtro `OB_STATUS <> 0` (`OB_ABERTAS`), mantendo encerradas (`OB_STATUS = 0`) para o placar por filial.
  - Regras puras em `rules.py` (dia operacional com virada às 06:00, janelas `ATRASADO`/`D0`/`D-1`, corte `150-EXP > 15h`, `40-TIN > 48h` e pós-tingimento `> 4h` em `D-1`, guarda de madrugada, placar agregado por filial e tags sem falsos positivos em negações CQ), extrator `extract_ovp.py`, formatador paginado por blocos `format_message.py`, runner `run_obs_vendas_programadas.py`, launcher `RunWhatsApp.bat` com `enabledelayedexpansion` e contratos (`automation.manifest.json`, `config.json`, `whatsapp-config.json`, `run.ps1`, `README.md`, `CONTEXT.md`, `docs/runbooks/obs-vendas-programadas-runbook.md`, `docs/governanca/automation-criticality-map.md`).
  - Suítes unitárias consolidadas em `Orchestrator/tests/test_ovp_rules.py`, `test_obs-vendas-programadas.py` e `test_run_ovp_unit.py`.

### Corrigido

- **Motores compartilhados e fluxos irmãos (`lib/python/`, `OBs Paradas Fase/`, `OBs Fluxo Sem Tingimento/`, `OBs Restricao Branco/`):**
  - `card_render.py` e `promovidas/card.py`: proteção contra `NaN`/`inf`/`-inf`/`Decimal` não finito/`OverflowError`, medição precisa via `draw.textlength`, preservação do teto `max_chars` em `truncate_message`, validação `#RRGGBB` e remoção de `card.png`/`message.txt` obsoletos em lotes multipágina.
  - `obp_config.py`, `generate_phase_cards.py` e `run_obs_paradas.py`: tratamento de não finitos/`OverflowError` em `fmt_dias`/`fmt_kg`/`_apply_phase_filter`/`_load_config` (com `utf-8-sig` e validação estrita de tipos), ajuste anti-colisão (`vol_txt` e triângulo de urgência), promoção/limpeza atômica de `obs_seen_state.json.tmp` e `phase_cards.json`, e telemetria/ordem de logs consistente no dispatch.
  - `OBs Fluxo Sem Tingimento/format_message.py` e `OBs Restricao Branco/format_message.py`: truncamento de legenda única acima de `MAX_MESSAGE_CHARS`.
- **Governança e CI (`.github/workflows/governanca.yml`, `Tools/`, `.claude/skills/`):** inclusão de `"OBs Vendas Programadas"` em `ruff`, `bandit` e `Test-PythonGovernance.ps1`, retenção e encoding de artefatos OVP em `Test-SourceEncoding.ps1` e `AplicarPoliticaRetencao.ps1`, e registro no `.gitignore` / `.env.example` / `README.md`.

## [1.3.131] - 27/11/2026

Correções integradas da revisão da infraestrutura Oracle (`lib/vendor/oracle-sql-guard`, `lib/python`, `Tools/oracle`, `Tools/Test-SqlPerformance.ps1`, `Orchestrator`, `Produção Beneficimento`) e atualizações de documentação/skills Oracle e da consulta promovida `CP-10`.

### Corrigido

- **Guard SQL e ferramentas Oracle (`lib/vendor/oracle-sql-guard/guard_sql.py`, `Tools/oracle/`, `Tools/Test-SqlPerformance.ps1`):**
  - Removido `QID` de `PALAVRAS_ANTES_DE_PARENTESE` (tratamento de CTEs `QID (...)` via `normalizar_cte_qid` após comentários), preservada a caixa original de identificadores entre aspas em `consulta_verificacao`, bloqueado `=>`/`FILTER_PREDS` em `DBMS_XPLAN.DISPLAY*` e restrito o prefixo `q'...'`/`nq'...'` a `inicio_token`; no wrapper `Tools/oracle/guard_sql.py`, `normalize_cte_column_lists` passou a rodar após `remover_literais_e_comentarios`.
  - Centralizado `LIMITE_NOMES_VERIFICADOS = 500` em `Tools/oracle/guard_sql.py` com falha fechada nos CLIs (`mcp_server.py`, `validar_sql_oracle.py`, `oracle_catalog.py`); adicionado suporte ao payload `oracle-sql-validation/v2` em `decidir_revisao_sql.py`; corrigidos `mcp_server.py` (operações de pool/ping fora de `self._lock`, chamada a `lob.size()` quando `callable`, fechamento seguro de cursores), `medir_sql_oracle.py` (`OracleQueueTransientError` como `"transient"`, `EXPLAIN PLAN` nativo sem binds com `rollback()`, retry em `verificar_funcoes_no_oracle`), `validar_sql_oracle.py` (`OracleQueueBlockedError`), `oracle_catalog.py` (retry em fila e fechamento de cursores/SQLite), `build_oracle_catalog.py`, `auditar_acervo_sql.py` e `Install-InstantClient19c.ps1` (`-LiteralPath` e ACL antes da cópia do `.env`).
  - Endurecido `Tools/Test-SqlPerformance.ps1` para remover comentários/literais antes de detectar `SELECT *` (incluindo `DISTINCT`/`ALL`/`UNIQUE` e `alias.*`), validar `$LASTEXITCODE` de `git ls-files`, aceitar caminhos absolutos em `-Paths` e falhar em caminho explícito inexistente.
  - Integrados `black --check`, `isort --check-only`, `ruff check` e `bandit -ll` sobre os `.py` do diff em `Tools/Test-PythonGovernance.ps1` (com escopo alinhado ao job `Lint Python` do CI) para bloquear localmente falhas que antes só apareciam após o push.
- **Cliente, sessão, fila Oracle e motor de Consultas Promovidas (`lib/python/`):**
  - Protegida a transição Thin→Thick e `_ESTADO["thin_consolidado"]` com `threading.RLock` e truncamento UTF-8 seguro em `oracle_client.py`; verificados `not timer.is_alive()` antes de `ping()` em `cancel_after` e execução de `target_connection.cancel()` fora de `lock` com prazo limitado em `oracle_session.py`; movido `instrument_oracle_session` para dentro de `with connection:` e mapeado `TypeError` para exit `5` em `oracle_extract.py`; respeitadas aspas ao remover `#` em `parse_env_line` e incluído `ORACLE_CLIENT_LIB_DIR` em `find_tnsnames` (`hub_runner.py`).
  - Endurecido `oracle_queue.py`: rejeição de `body_sql` vazio e de linhas `--#` além de clamping `[1, 900]` de `ttl_seconds` em `build_queue_payload`; propagação de `OracleQueueTransientError("smb", ...)` após falha SMB no `_poll`; proteção por item em `_sweep_orphans`, validação `Decimal.is_finite()` / `(ValueError, OverflowError)` e padronização das 13 chaves em `collect_worker_health_snapshot`.
  - Corrigidos `lib/python/promovidas/run_promocao.py` (persistência atômica de `proximo_estado` mesmo sem exceções/pendentes e `hr.finish` em `LockTimeoutError`), `snapshot.py` (`contextlib.closing`) e `regras.py` (`math.isfinite` e comparação numérica em `eq`/`ne`/`in`/`not_in`).
- **Orquestrador e Saúde da Fila (`Orchestrator/worker.py`, `Orchestrator/app/`):**
  - Corrigida corrida no shutdown gracioso em `worker.py` (sinalização de `shutdown_event` e espera de `futures_wait(..., SHUTDOWN_GRACE_SECONDS)` antes de `_terminate_active_processes()`), removida `ORACLE_QUEUE_DEADLINE_EPOCH` de `ALLOWED_ENV_KEYS` em `subprocess_env.py`, movida a sonda de `oracle_queue_health.py` para fora de `_lock` com TTL curto degradado e alinhado o contrato das 13 chaves com `collect_worker_health_snapshot`.
  - Alinhados `/health/full`, `/diagnostics` e `/baseline` para fila Oracle degradada/offline (`system_diagnostics.py`, `diagnostic_checks.py`, `system_runtime.py`), removendo IPs hardcoded de `action_hint` e o fallback indevido `ACTION_CODE_WORKER_WAKEUP`, com novos testes unitários em `Orchestrator/tests/`.
- **Produção Beneficimento (`Produção Beneficimento/`):**
  - Projetados explicitamente `OBF.SEQ AS SEQ` e `OBF.OPERADOR_FINAL AS OPERADOR_FINAL` no `SELECT` final de `sql/templates/bnf_producao_beneficiamento_detalhado.sql`, eliminando colisão de PK em `fato_producao_historica`.
  - Corrigidos `_readonly_credentials()` (`load_dotenv(..., override=False)`), propagação de timeout e classificação de saúde em modo `queue` (`oracle.py`, `runner.py`, `snapshot_period_health.py`, `snapshot_aggregator.py`), agrupamento de `_QUALITY_BLOCKED_CODES`, estado `no_data` alcançável (`quality.py`), agregação de `summary` no recorte completo em `contracts/detail.py`, guards/transação `BEGIN IMMEDIATE` em `data/schema.py` com fechamento seguro nas leituras, preservação de `None` em `analytics.py`, `_make_unique_names`, `generated_at` em UTC e remoção de `numeric_values` morto em `profile.py`.

### Alterado

- **Documentação técnica e skills Oracle (`.github/skills/oracle-schema-navigator/SKILL.md`, `.github/skills/oracle-sql-patterns/references/ctes-canonicas.md`, `docs/oracle-schema/consultas/REGRAS_NEGOCIO.md`):** adicionados mapeamento de testes laboratoriais/qualidade por fase (`LAB_SOLIC`, `LAB_SOLIC_LAUDOS`, enums `150`, `151`, `351`, `480`, `635`) como seção `-- 15.` no `SKILL.md`, travessia descendente de reprocesso (`GERAPECADESTINOOB -> GERAPECAORIGEMOB`) e regras de divisões pré-acabamento e qualidade na fase `160`.
- **Renotificação da `CP-10` (`Consultas Promovidas/quimicos-atributo-4/promocao.json`, `README.md`, `CONTEXT.md`):** reduzido `renotificar_apos_horas` de `4h` para `1h` enquanto houver saldo líquido positivo (`QUANTIDADE > 0`).

## [1.3.130] - 24/11/2026

Correção da consulta da automação **Químicos Atributo 4** (`CP-10`) após falha `ORA-00904` no Oracle.

### Corrigido

- **Filtro de data em `RESERVA_RECEITAS` (`Consultas Promovidas/quimicos-atributo-4/consulta.sql`):** removida a referência à coluna inexistente `R.DATAEMISSAO` na tabela `SGTPRD.MOVTO_RECEITA` (`ORA-00904: "R"."DATAEMISSAO": identificador inválido`), mantendo apenas o filtro sargável válido `R.DT_EMISSAO >= TRUNC(SYSDATE) - 30`.

## [1.3.129] - 23/11/2026

Correções dos 20 achados de revisão de código (`stateless-code-reviewer`) e adaptação do layout do Dashboard para todas as resoluções (mobile até ultrawide/4K).

### Corrigido

- **Preservação e edição de agendas `cron` (`Dashboard/src/components/ScheduleEditorDrawer.tsx`):** adicionado suporte completo a `schedule_type: "cron"` (padrão APScheduler `mon-fri` / `0=Seg..6=Dom`), preservação segura (`preserved`) de tipos avançados (`monthly`/`once`), preservação de janelas 24×7 e `anchor_time` em `interval`, validação estrita de horários/crons, guarda contra race conditions e exibição somente-leitura de SLA/timeout/retries governados por `automation.manifest.json`.
- **CORS `PATCH` (`Orchestrator/app/main.py`):** liberado o método `PATCH` em `CORSMiddleware` para `PATCH /api/automations/{id}`.
- **Timeline 24h com agendas reais (`Dashboard/src/components/ScheduleTimeline24h.tsx`, `ScheduleTimeline24h.module.css`):** expandida a extração de slots para `cron` e `interval`, detecção de congestão por automações distintas, scroll horizontal focável por teclado e contraste WCAG AA corrigido no tema claro.
- **Cálculo de idade BRT, cards e SQLite (`Orchestrator/app/services/promovidas.py`, `routers/promovidas.py`):** timestamps naive de automações standalone assumem `America/Sao_Paulo`, conexões SQLite em `obter_historico` usam modo somente-leitura (`?mode=ro`) com `contextlib.closing` e tratamento de `sqlite3.Error`, manifesto exclusivo em `_coletar_cards_automacao`, correção dos paths de `OFST-06`/`ORB-07`, exposição de cards PNG de consultas promovidas e `Cache-Control: no-cache` nas respostas PNG.
- **Segurança, acessibilidade e UX (`ApiKeyGate`, `AlertsBellPopover`, `CardGallery`, `CommandPalette`, `PcpExportUtils`, `PcpPage`, `ExecucoesPage`, `AutomacoesPage`, `MonitorPage`, `SystemPage`, `Tabs`, `usePolling`, `TableDensityContext`, `Start-Orchestrator.ps1`, `Lib-OrchestratorRuntime.psm1`):** limpeza da API Key no input após login/logout, proteção reforçada contra Formula Injection (whitespace/`\n`/`\t`/`\r`/XSS HTML), reset determinístico de filtros e estado de loading em `PcpPage`/`ExecDetailBody`, navegação WAI-ARIA por setas em `Tabs`, neutralização de splash obsoleto em `CommandPalette`, reaproveitamento de blob no `CardLightbox`, encerramento em árvore de `uvicorn`/`python.exe` em timeout/restart e otimização sargável de `RESERVA_RECEITAS` na `CP-10` (`DATAEMISSAO`).
- **Validação declarativa (`lib/python/promovidas/config.py`, `card.py`):** validação estrita de `slug`, listas `painel.kpis`/`painel.colunas` e guarda para `pendentes` vazio.

### Alterado

- **Layout responsivo multi-resolução (`Dashboard/src/styles/tokens.css`, `page.module.css`, `PcpPage.module.css`, `AutomacoesPage.module.css`, `CardGallery.module.css`, `ScheduleTimeline24h.module.css`):** `--container-max` alterado para `100%` com `minmax(0, ...)` nas grades para aproveitar monitores Full HD, Ultrawide (`2560×1080`) e 4K sem faixas vazias nem overflow horizontal em mobile (`375×812`).

## [1.3.128] - 23/11/2026

Promoção do monitoramento de produtos químicos no depósito `20` com atributo `4` (`CP-10`) no motor declarativo de Consultas Promovidas e exibição de até 6 colunas na legenda de cards WhatsApp.

### Adicionado

- **Consulta Promovida `CP-10` (`Consultas Promovidas/quimicos-atributo-4/`, runbook `docs/runbooks/quimicos-atributo-4-runbook.md`):** promovida via `git mv` a partir de `docs/oracle-schema/consultas/01_beneficiamento_tingimento/bnf_monitoramento_atributos_produtos_quimicos.sql`, evoluída para retornar `NF` (`SGTPRD.LOTE_ITENS_NOTA_ENTR` / `SGTPRD.GERAMOVIESTOCOMP`), `DEPOSITO`, `REDUZIDO`, `DESCRICAO`, `QUANTIDADE`, `RESERVA_RECEITAS` e `UM` apenas para itens com saldo líquido `> 0` no depósito `20` e `IDGERAATRIESTO = 4`. Agendamento em modo `sombra` (`AUTOMACAO_ALERT_WHATSAPP`) de segunda a sexta, a cada 1h das 07:00 às 17:00, com chave `(NF, REDUZIDO)`, `cor_header` (`#14B8AD`), `colunas_unidade` e renotificação a cada 4h até regularização.
- **Testes e governança (`Orchestrator/tests/test_consultas_promovidas_smoke.py`, `Orchestrator/tests/test_promovidas_motor_unit.py`, `docs/governanca/automation-criticality-map.md`, `docs/oracle-schema/consultas/CATALOGO_QUERIES.md`):** cobertura do novo contrato `CP-10`, verificação de até 6 colunas na legenda WhatsApp e regeneração do catálogo SQL.

### Alterado

- **Legenda de cards WhatsApp (`lib/python/promovidas/card.py`):** `_formatar_linha_legenda` ampliada de `colunas[:4]` para `colunas[:6]` (e `cols[1:6]` no card PNG), suportando `colunas_unidade` e `cor_header`, e removidos os prefixos `[MODO SOMBRA]` e `[SOMBRA]` da legenda e do título do card PNG.
- **Serialização de lote único no daemon WhatsApp (`lib/Lib-WhatsAppBatch.psm1`):** corrigido `Invoke-WhatsAppDaemonBatch` para usar `ConvertTo-Json -InputObject @($itens)` e `@($itens).Count` / `@($resultados).Count`, evitando achatamento de array de 1 card em PowerShell 5.1 (HTTP 400 no daemon) e erro de `Count` sob `Set-StrictMode`.
- **Otimização de contexto e consumo de tokens (`AGENTS.md`, `GEMINI.md`, `CONTEXT.md`, `docs/historico/CONTEXT-history.md`):** eliminadas duplicações entre contratos, substituído o bootstrap amplo por carregamento progressivo sob demanda e arquivados os 42 marcos históricos de maio/2026 de `CONTEXT.md` em `docs/historico/CONTEXT-history.md`.

## [1.3.127] - 22/11/2026

Reconstrução visual, arquitetural e funcional do Dashboard do Orquestrador no padrão **BI / ERP Moderno**, unificando a navegação em 4 áreas principais, trazendo os resultados das 6 automações operacionais para a Central de Consultas & PCP com galeria de cards PNG e expondo controles práticos de agendamento e sandbox.

### Adicionado

- **Snapshots unificados das 6 automações + entrega segura de cards PNG (`Orchestrator/app/services/promovidas.py`, `Orchestrator/app/routers/promovidas.py`):** `GET /api/promovidas/` e `GET /api/promovidas/{slug}/latest` passam a unificar as 9 Consultas Promovidas (`CP-01`..`CP-09`) e os snapshots locais das 6 automações operacionais (`OBP-04`, `OFST-06`, `ORB-07`, `RB-01`, `RE-03`, `MT-02`) sem abrir conexão Oracle em leitura; adicionado `GET /api/promovidas/{slug}/cards/{filename}` (`FileResponse` autenticado com trava anti-path-traversal) para exibir cards PNG gerados no Dashboard.
- **Componentes BI / ERP e controles operacionais (`Dashboard/src/components/`):** adicionados `ui/Tabs.tsx` (abas internas acessíveis), `OrquestradorSubNav.tsx` (sub-navegação unificada da área de Orquestração), `CardGallery.tsx` (galeria de cards PNG via Blob autenticado) e `ScheduleEditorDrawer.tsx` (editor visual de recorrência/SLA/timeout/retries com simulação `POST /api/system/schedule/preview` e salvamento via `PATCH /api/automations/{id}`).
- **Controles práticos em Automações e Execuções (`AutomacoesPage.tsx`, `ExecucoesPage.ExecDetailBody.tsx`):** chave rápida de Modo Teste (`Sandbox`) por automação e global, atalho direto para resultados/cards e aba `"Resultado de Negócio & Cards PNG"` ao lado do log técnico no drawer de detalhe de execução.

### Alterado

- **Navegação enxugada para 4 áreas principais (`Shell.tsx`, `tokens.css`):** `Visão Geral` (`/painel`, Command Center com KPIs de Beneficiamento + Radar de PCP/Alertas + Fila/Execuções), `Produção & Beneficiamento` (`/beneficiamento`, reorganizado em 3 abas internas para eliminar rolagem longa), `Central de Consultas & PCP` (`/pcp`, catálogo unificado com filtro por origem, ordenação clicável, exportação CSV, galeria PNG, histórico e disparo 1-clique) e `Orquestrador & Sistema` (`/automacoes`, `/execucoes`, `/monitor`, `/sistema` sincronizados por sub-navegação).
- **Testes e driver (`Orchestrator/tests/test_promovidas_api.py`, `test_e2e_dashboard.py`, `Dashboard/src/__tests__/PcpPage.test.tsx`, `.claude/skills/run-orchestrator/driver.py`):** cobertura dos adaptadores de snapshot/cards PNG, proteção anti-path-traversal e atualização da suíte Playwright E2E + auditoria `axe-core` para o novo layout.

### Removido

- **Elementos visuais legados ("Sala de Instrumentação"):** removido o componente abstrato `Dashboard/src/components/ui/Mimico.tsx` (`Mimico.module.css`), a faixa industrial `.hazard` do topo do `Shell` e rótulos de terminal (`// sala de instrumentação`, `$ logout`).

## [1.3.126] - 22/11/2026

Limpeza pós-conclusão do ciclo de entregas das consultas promovidas e remoção do roadmap temporário.

### Removido

- **Roadmap estratégico (`docs/roadmap/roadmap-2026-2027.md`):** arquivo removido do repositório após a entrega das fases previstas (`#98` a `#102`), mantendo a documentação permanente no [CONTEXT.md](CONTEXT.md) (ADR-021), [automation-criticality-map.md](docs/governanca/automation-criticality-map.md) e [CHANGELOG.md](CHANGELOG.md).

## [1.3.125] - 22/11/2026

Fase 3 do roadmap (`docs/roadmap/roadmap-2026-2027.md`, primeira leva de expansão pelo backlog): promoção de 3 novas consultas sem adição de código Python no motor `lib/python/promovidas/`.

### Adicionado

- **3 novas consultas promovidas em `Consultas Promovidas/` (via `git mv` do acervo, modo `sombra`):**
  - `CP-07` (`fila-maquina-tingimento`, ex-`bnf_fila_programada_por_maquina_tingimento.sql`): fila programada e UPs atrasadas por máquina de tingimento (`QT_ATRASADAS > 0`).
  - `CP-08` (`sincronismo-malha-ribana`, ex-`pcp_sincronismo_malha_ribana.sql`): sincronismo entre malha principal e ribana para lojas Costa Rica (`STATUS_CONTROLE_ACAO` crítico).
  - `CP-09` (`sentinela-preco-zero-pedidos`, ex-`com_precos_carteira_pedidos_abertos.sql`): sentinela de pedidos em aberto com preço simbólico `R$ 0,01` (`VLDIGITACAO <= 0.01`).
- **Governança e smoke tests:** registrados `CP-07`, `CP-08` e `CP-09` em `docs/governanca/automation-criticality-map.md`, `Orchestrator/tests/test_consultas_promovidas_smoke.py` e `docs/oracle-schema/consultas/CATALOGO_QUERIES.md`.

## [1.3.124] - 22/11/2026

Fase 2b do roadmap (`docs/roadmap/roadmap-2026-2027.md`): avaliação arquitetural de generalidade do motor `lib/python/promovidas/` frente à automação `OBs Paradas Fase` (`OBP-04`).

### Alterado

- **ADR-021 (`CONTEXT.md`) e `docs/roadmap/roadmap-2026-2027.md`:** registrada a decisão fundamentada de manter `OBP-04` como automação standalone (sem migração para `lib/python/promovidas/`), pois exige roteamento multi-destino por fase com resolução de menções, estado duplo de novidade/entrega parcial (`obs_seen_state.json` + `delivery_state.json`) e layout PNG customizado por fase (`FaseConfig` em `generate_phase_cards.py`).

## [1.3.123] - 22/11/2026

Fase 1b do roadmap (`docs/roadmap/roadmap-2026-2027.md`): exposição da aba **PCP & Consultas** (`/pcp`) no Dashboard React consumindo a API snapshot-first `/api/promovidas/*`.

### Adicionado

- **Tela `PCP & Consultas` (`Dashboard/src/pages/PcpPage.tsx`, `PcpPage.module.css`):** lista o catálogo ativo de consultas promovidas, indica frescor e modo (`sombra`/`producao`), exibe KPIs dinâmicos via `StatTile`, tabela paginada (`DataTable` + `Pager`) com filtro local e estado vazio explícito quando ainda não há snapshot.
- **Cliente API e navegação (`Dashboard/src/api/orchestrator.ts`, `App.tsx`, `Shell.tsx`):** adicionados `getPromovidas`, `getPromovidaLatest` e `getPromovidaHistory`, rota lazy `/pcp` e entrada `"PCP & Consultas"` na seção `"Análise"` da barra lateral.
- **Cobertura de testes (`Dashboard/src/__tests__/PcpPage.test.tsx`, `Orchestrator/tests/test_e2e_dashboard.py`):** testes unitários/render em Vitest e teste Playwright E2E (`test_e2e_pcp_consultas_promovidas_sem_violacoes_serias`) validando carregamento, zero erros de console e conformidade de acessibilidade (axe-core).

## [1.3.122] - 21/11/2026

Fase 1a do roadmap (`docs/roadmap/roadmap-2026-2027.md`): implementação do **motor declarativo de consultas promovidas** (ADR-021, Modelo 2), API `/api/promovidas/*` e promoção inicial das 6 consultas aprovadas (`CP-01` a `CP-06`) em modo sombra.

### Adicionado

- **Motor `lib/python/promovidas/`:** `config.py`, `regras.py`, `estado.py` (idempotência por chave com TTL `renotificar_apos_horas`), `snapshot.py` (`latest/<slug>.json` atômico + `promovidas.db` SQLite WAL), `extracao.py` (`guard_sql` + `oracle_extract`), `card.py` (cards PNG paginados sobre `card_render`/`card_pagination`) e `run_promocao.py` (orquestração sobre `hub_runner` e `hub_whatsapp`, com roteamento de `"modo": "sombra"` para `AUTOMACAO_ALERT_WHATSAPP`).
- **Modelo 2 no portfólio e scaffold:** `portfolio_manifest.py`, `schemas/automations.py`, `Tools/Test-AutomationCatalog.ps1` e `Tools/Test-SemanticGovernance.ps1` passam a descobrir manifestos em `Consultas Promovidas/*/` e aceitar o canal `"dashboard"`; `Tools/New-Automation.ps1` ganha `-Runtime "promovida"`.
- **API `/api/promovidas/*`:** `Orchestrator/app/services/promovidas.py` e `Orchestrator/app/routers/promovidas.py` expõem `GET /api/promovidas/`, `GET /api/promovidas/{slug}/latest` e `GET /api/promovidas/{slug}/history` exclusivamente sobre snapshots locais.
- **6 consultas promovidas em `Consultas Promovidas/` (via `git mv` do acervo):** `CP-01` (`rama-risco-atraso`), `CP-02` (`rama-pulmao-autonomia`), `CP-03` (`gargalo-receitas-tingimento`), `CP-04` (`quimicos-ruptura-compra`), `CP-05` (`qualidade-separacao-montagem`) e `CP-06` (`qualidade-pecas-restricao-montagem`), todas com manifesto, runbook, `promocao.json` em modo `sombra` e smoke tests.

## [1.3.121] - 21/11/2026

Fase 0 do planejamento estratégico (`docs/roadmap/roadmap-2026-2027.md`): correção de vulnerabilidades de dependências runtime (`pillow` e `certifi`), deduplicação da issue semanal de `pip-audit` e correção de `get_client_ip` atrás de proxy reverso (`issue #8`).

### Adicionado

- **Roadmap estratégico 2026–2027 (`docs/roadmap/roadmap-2026-2027.md`):** plano aprovado em 4 fases para transformar consultas validadas do catálogo Oracle (`docs/oracle-schema/consultas/`) em entregas híbridas (exceção no WhatsApp + painel snapshot-first no Dashboard), definindo o Modelo 2 (motor declarativo em `Consultas Promovidas/<slug>/`), piloto (`C1`, `C2`, `C3` + sentinelas `B1`, `B2`) em modo sombra via `AUTOMACAO_ALERT_WHATSAPP`, indicadores e riscos abertos.

### Corrigido

- **Spoofing à esquerda em `X-Forwarded-For` (`Orchestrator/app/utils.py`, `issue #8`):** `get_client_ip` agora percorre a lista de hops da direita para a esquerda e devolve o primeiro IP que não pertence a `ORCHESTRATOR_TRUSTED_PROXIES` (com fallback para `socket_ip` se todos os hops forem proxies confiáveis ou o header estiver vazio), em vez de retornar `forwarded.split(",")[0]`. Cobertura adicionada em `Orchestrator/tests/test_revisao_consenso_onda2.py`.
- **Dependências vulneráveis no runtime (`requirements.in` / `requirements*.txt`):** atualizado `Pillow` (`12.3.0` → `13.0.0`, piso `Pillow>=13.0` em `requirements.in`) e `certifi` (`2026.7.22` → `2026.11.20`), zerando as 44 vulnerabilidades reportadas pelo `pip-audit` (`issues #73`, `#79`, `#81`, `#83` e `#90`). Cards PNG de `OBP-04`, `OFST-06` e `ORB-07` validados sem diferença de pixels entre `12.3.0` e `13.0.0`.
- **Acúmulo semanal de issues de `pip-audit` (`.github/workflows/seguranca-agendada.yml`):** quando já existe uma issue aberta com label `seguranca` e título iniciado por `Seguranca: pip-audit`, o workflow passa a comentar na issue existente em vez de abrir uma nova toda semana.

## [1.3.120] - 19/11/2026

Eliminação das janelas de console `python.exe` e `powershell.exe` que abriam durante a execução das automações em background após a migração dos `run.ps1` para shims Python (`[1.3.117]`–`[1.3.118]`).

### Corrigido

- **Shims `run.ps1` sem `CreateNoWindow` abriam console `python.exe` visível.** Como `Orchestrator/worker.py` inicia `powershell.exe` com `CREATE_NO_WINDOW`, a chamada direta `& $pythonExe @runnerArgs` fazia o Windows alocar um novo console visível para o runner Python de cada automação. Adicionada `Invoke-HubPythonRunner` em `lib/Lib-Process.psm1` (sobre `Invoke-NativeProcess`, com `CreateNoWindow = true`, quoting seguro de argumentos com espaços/aspas e repasse de saída em tempo real via `[Console]::WriteLine`) e aplicada aos 6 shims ativos (`Montagem de Terceirizados`, `OBs Fluxo Sem Tingimento`, `OBs Paradas Fase`, `OBs Restricao Branco`, `Receitas Bloqueadas`, `Receitas Emitidas`) e a `_Template/run.ps1`.
- **Subprocessos filhos em Python sem `CREATE_NO_WINDOW`.** Adicionado `creationflags=int(getattr(subprocess, "CREATE_NO_WINDOW", 0))` (compatível com Windows e CI Linux) nas chamadas de runtime em `lib/python/hub_runner.py`, `lib/python/hub_whatsapp.py`, `OBs Paradas Fase/run_obs_paradas.py`, `Orchestrator/app/notifications.py`, `Orchestrator/app/services/beneficiamento_refresh.py`, `Orchestrator/app/services/env_admin.py`, `Orchestrator/app/services/scheduler_runtime.py` e `Orchestrator/worker.py` (`taskkill`).
- **Cobertura de regressão:** testes Pester em `lib/tests/Lib-Process.Tests.ps1` (`Invoke-HubPythonRunner` com argumentos com espaços e propagação exata de exit code) e contratos em `Orchestrator/tests/test_run_ps1_bootstrap_unit.py`, `test_run_montagem_unit.py`, `test_run_obs_paradas_unit.py`, `test_run_orb_unit.py`, `test_scaffold_governance.py` e `test_worker_core_unit.py` travando o uso de `Invoke-HubPythonRunner` (proibindo `& $pythonExe` nos shims) e `CREATE_NO_WINDOW` no `taskkill`.

## [1.3.119] - 18/11/2026

Pre-commit com caminho crítico (`lib\`, `Tools\`, workflows, skills) caiu de ~315 s para ~36 s sem tirar nenhum gate do pipeline, e 33 arquivos Python que nunca eram verificados entraram no mypy/pylint. Medição e plano: `docs/qualidade/precommit-tempo-18-11-2026.md`.

### Corrigido

- **33 `.py` de `Produção Beneficimento/` fora do mypy e do pylint no CI.** O runner usa o padrão do git, `core.quotepath=true`, e o `git ls-files` devolvia `"Produ\303\247\303\243o ..."` com escapes octais. O `Trim('"')` tirava as aspas e deixava os escapes, o `Test-Path` falhava e um `continue` mudo descartava o arquivo: o `governanca-agregada` verificava 240 de 273 `.py` (run 44168117220). A máquina local tem `core.quotepath=false`, então o hook enxergava os arquivos. Há uma segunda via, independente: com o console em `ibm850`, a saída UTF-8 do git chega corrompida (reproduzido chamando `pwsh -File` direto). Correção: as 10 chamadas a `git ls-files`/`git diff --cached` de `Tools\` passam `-c core.quotepath=false`; `ValidarAutomacoes.ps1`, `Get-GovernanceTargetSummary.ps1`, `Test-PythonGovernance.ps1`, `Test-PowerShellGovernance.ps1` e `Test-LogConformidade.ps1` forçam `[Console]::OutputEncoding` UTF-8; e arquivo listado e não encontrado gera `[AVISO]` em vez de sumir (foi esse aviso, no primeiro CI deste PR, que mostrou a causa real). Os 33 passam limpos hoje.

### Alterado

- **Pylint e PSScriptAnalyzer só no diff quando o hook promove a varredura completa.** Pylint sobre os `.py` staged mais os dependentes diretos (arquivos que importam um módulo alterado); PSScriptAnalyzer (que só emite aviso) sobre os `.ps1/.psm1` staged. Mypy `--strict`, o veto a `pylint: disable=all`, a regex bloqueante de `catch` genérico e as outras 13 checagens continuam completos. O CI (`governanca-agregada`) não recebe o diff e segue com pylint e PSScriptAnalyzer completos.
- **Mypy e Node em paralelo.** `ValidarAutomacoes.ps1` roda `Test-PythonGovernance.ps1` e `Test-NodeCommunications.ps1` em jobs enquanto as demais checagens rodam in-process; dentro do gate Python, o mypy roda em job paralelo ao pylint. Job que termina sem registro de saída conta como falha.
- **`AplicarPoliticaRetencao.ps1` não apaga mais `.mypy_cache`.** A rotina roda também pelo agendador do Orchestrator e esfriava todo dia o cache do mypy (23 s quente contra 66 s frio no repositório inteiro).
- **Skills `ci-gates` e `python-enterprise-standard` e `CLAUDE.md`:** o mypy `--strict` também é bloqueante no CI (`governanca-agregada`); a frase "o mypy bloqueante não é do CI" estava errada.
- **Branch protection no `main` (configuração do GitHub, fora do código):** os checks `Governanca agregada` e `Resumo final` passam a ser obrigatórios, inclusive para administradores, e force push e exclusão do branch ficam bloqueados. É o que torna seguro, por regra e não só pelo fluxo, restringir o pylint do hook ao diff.
- **Robustez e limpeza dos gates de `Tools/` (pós-review):**
  - `Tools/ValidarAutomacoes.ps1`: resolve `$resolvedWorkDir` antes de montar os argumentos dos gates e jobs paralelos (evitando falha com `-BasePath` relativo) e limpa os jobs em `try/finally`.
  - `Tools/Test-ZeroTrust.ps1`, `Test-PortablePaths.ps1`, `Test-SqlPerformance.ps1` e `Test-PowerShellGovernance.ps1`: quando `-RootPath` é omitido, resolvem automaticamente a raiz do repositório (`Split-Path -Parent $PSScriptRoot`) em vez de `$PSScriptRoot`, usando `-LiteralPath` na leitura dos arquivos.
  - `Tools/Get-GovernanceTargetSummary.ps1`: adiciona `--no-renames` aos comandos `git diff --cached` para que `git mv` exponha também o caminho antigo no `LintScopePaths`.
  - `Tools/Test-PythonGovernance.ps1`: `Get-PylintScope` passa a cobrir multi-imports na mesma linha (`import a, b`), o job do mypy ajusta `[Console]::OutputEncoding` UTF-8 protegido em `try/catch` usando raiz absoluta, e os jobs são encerrados em `try/finally`.
  - `Tools/Get-QualitySnapshot.ps1`: passa `-c core.quotepath=false` às chamadas `git ls-files` e protege o ajuste de `[Console]::OutputEncoding`.
  - Cobertura adicionada em `lib/tests/Tools-GovernanceGates.Tests.ps1`.

### Medido (mediana de 3, cache do mypy quente)

| Cenário | Antes | Depois |
| --- | --- | --- |
| Commit com caminho crítico | 314,9 s | 35,8 s |
| Commit direcionado (1 `.py` + 1 `.ps1`) | 12,4 s | 8,8 s |
| Primeiro commit em worktree novo (cache frio) | 368,5 s | 75,5 s |

## [1.3.118] - 18/11/2026

Limpeza da duplicação PowerShell que ficou sem chamador depois que as seis automações passaram ao runner Python (1.3.117). Só saiu código sem chamador de runtime. O `_Template/run.ps1` também passou ao runner Python, então automação nova nasce no mesmo padrão das seis.

### Removido

- **`lib/Lib-WhatsAppBatch.psm1`:** `Read-CardsManifest`, `Write-WhatsAppBatchInput`, `Resolve-WhatsAppBatchDelivery`, `Update-WhatsAppResultRecordCounts` e o helper `Write-Utf8NoBomFile`. O manifesto e a reconciliação do lote estão em `lib/python/hub_whatsapp.py`; o módulo fica só com o cliente do daemon e utilitários HTTP/ambiente (`Get-WhatsAppDaemon*`, `Invoke-WhatsAppDaemon*`, `Select-WhatsAppStaleProcessIds`, `Read-WhatsAppHttpErrorBody`, `Get-WhatsAppDaemonEnvironment`), usados por `Send-WhatsApp.ps1`, `Keep-WhatsApp-Open.ps1`, `Start-WhatsAppDaemon.ps1` e `Authenticate-WhatsApp.bat`.
- **Módulos PowerShell legados sem chamador:** removidos integralmente `lib/Lib-Oracle.psm1`, `lib/Lib-OracleEndpoint.psm1`, `lib/Lib-Idempotency.psm1`, `lib/Lib-LogEvent.psm1` e suas suítes (`Lib-OracleEndpoint.Tests.ps1`, `Lib-Idempotency.Tests.ps1`, `Lib-LogEvent.Tests.ps1`, `Lib-Oracle.PreFlight.Tests.ps1`), além do `Describe "Lib-WhatsAppBatch"` de `Lib-WhatsAppBatch.Tests.ps1`.
- **`lib/Lib-Retry.psm1`:** removida `Invoke-WithRetry` e sua antiga integração com `Lib-LogEvent`; o módulo mantém exclusivamente `Send-AlertaFalhaDefinitiva` (chamado por `lib/Invoke-OutlookEmail.ps1`).
- **`lib/Lib-Logging.psm1`:** removidas as 16 funções sem chamador (`Get-AutomacaoProjectRoot`, `New-ExecId`, `Get-AutomacaoApiKey`, `Register-ExecutionTelemetry`, `Close-ExecutionTelemetry`, `Get-OracleQueueServerNowUtc`, `Test-OracleQueueWorkerAlive`, `Test-AutomationPreFlight`, `Send-AutomacaoLogBroadcast`, `Get-ForwardedLogLevel`, `Get-AutomationExitStatus`, `Exit-AutomationWithCode`, `Get-AutomacaoLogPath`, `Invoke-LogRotation`, `Enter-AutomationLock`, `Exit-AutomationLock`) e os ramos de broadcast/contexto; o módulo mantém apenas `Protect-SensitiveData` e `Write-AutomacaoLog` (gravando JSONL sem BOM) para `MonitorAutomacoes.ps1` e `Lib-Email.psm1`.
- **Testes órfãos e substituições:** comportamentos migrados seguem cobertos em `test_hub_runner_unit.py`, `test_hub_oracle_preflight_unit.py`, `test_hub_whatsapp_unit.py` e `test_log_masking_unit.py`. `test_static_mount_security.py` passa a usar `Lib-Process.psm1` no lugar do removido `Lib-Oracle.psm1`. A trava textual `test_lib_whatsapp_batch_serializa_o_lote_sempre_como_array` (`test_run_ps1_bootstrap_unit.py`) virou `test_write_batch_input_um_card_continua_lista`, que exercita o `hub_whatsapp` de verdade.

### Alterado

- **`_Template` no runner Python:** `_Template/run.ps1` virou shim (4.0.0), igual ao das seis, e a orquestração foi para `_Template/run_template.py`, reutilizando diretamente os helpers de `lib/python/hub_runner.py` (`default_telemetry`, `run_preflight`, `rotate_log`, `warn_logger`), sem cópias locais de rotação de log ou pre-flight. Testes: `test_scaffold_governance.py` confere o runner gerado e o shim; `test_run_ps1_bootstrap_unit.py` trava o contrato do shim e do runner do template e confirma geração de `.jsonl` sem BOM no `--dry-run`.
- **Paridade do lote WhatsApp (`Orchestrator/tests/test_hub_whatsapp_unit.py`):** os testes que executavam o `Lib-WhatsAppBatch.psm1` em `powershell.exe` passaram a comparar com `Orchestrator/tests/fixtures/lib_whatsappbatch_ps51_paridade.json`, gravado a partir da saída real do PS 5.1 antes da remoção (pasta base normalizada para `<BASE>`). Agora rodam também fora do Windows.
- **Documentação e skills (`.github/skills/`, `lib/README.md`, `docs/architecture-standard.md`, `docs/ai-native-context-monitor.md`):** atualizados para refletir os módulos PS ativos, o commit parcial de OFST-06/ORB-07 e a idempotência/logging/orquestração em `lib/python/hub_runner.py` e `lib/python/hub_whatsapp.py`.

### Corrigido

- **`Tools/New-Automation.ps1`:** alterado parâmetro padrão `-Runtime` de `"powershell"` para `"python"`, adicionada leitura explícita `-Encoding UTF8` nos `Get-Content` de templates e runbooks (corrigindo perda de placeholders acentuados no PowerShell 5.1), e atualizado `RunWhatsApp.bat` gerado com `-WithWhatsApp` para passar `-ConfigPath "%~dp0whatsapp-config.json"` em vez do parâmetro obsoleto `-BaseDir`. Coberto por novos testes em `test_scaffold_governance.py` (inclusive execução direta via `powershell.exe` 5.1).

## [1.3.117] - 18/11/2026

Revisão de linguagens do monorepo: o JavaScript fica onde só ele serve (WhatsApp), sai onde duplicava o Python (Oracle), e a orquestração das seis automações sai do PowerShell para um runner Python (RE-03 como piloto, depois RB-01, MT-02, OBP-04, OFST-06 e ORB-07).

### Adicionado

- **Daemon WhatsApp opcional (`lib/whatsapp-daemon.js`):** mantém a sessão `whatsapp-web.js` aberta e recebe os envios por HTTP em `127.0.0.1`, com o token `WHATSAPP_DAEMON_TOKEN` (mínimo de 32 caracteres) comparado em tempo constante. Elimina o bootstrap do Chromium a cada envio: 10 a 25 s quando dá certo, e cerca de 1 em 5 bootstraps estourava o prazo de 3 min.
  - Liga com `WHATSAPP_DAEMON_ENABLED=1`; o `Infrastructure/Start-WhatsAppDaemon.ps1` sobe o daemon no fim do `Start-Orchestrator.ps1` (falha não impede o Orchestrator). Desligado, nada muda.
  - `POST /batch` (OBP-04, OFST-06, ORB-07) e `POST /send` (modo AUTO do RB-01 e dos envios de um card só), em fila serial, com `verificarEstadoConectado` antes de cada envio, acomodação de `BATCH_SETTLE_MS_NORMAL` após o `ready`, vigia periódico por `getState` e `client_id` conferido (`409` quando difere).
  - Sem `ready` por `WHATSAPP_DAEMON_MAX_NOT_READY_MS` (padrão 10 min), o daemon destrói o cliente e encerra, e os envios voltam ao modo por processo.
  - `lib/WhatsApp-Core.js`: o corpo do envio único virou `executarEnvioUnico(client, { contato, anexo, legenda })`; o modo AUTO por processo delega a ela sem mudança de comportamento.
- **Runner Python das automações (`lib/python/hub_runner.py`):** reproduz em Python os contratos de `Lib-Logging`, `Lib-LogEvent`, `Lib-Oracle`, `Lib-Retry` e `Lib-Idempotency` — mutex `Global\AutomationHub_<chave>` com o mesmo saneamento (PowerShell e Python se excluem), eventos estruturados `ps_script` no mesmo arquivo de log, passos Python com retry e exit 2 idempotente, `delivery_state.json` no mesmo formato, pré-flight Oracle com a decisão de `Test-AutomationPreFlight -CheckOracle` e `Get-OraclePreFlightExitCode` (limiares 45/240 s do worker da fila) e telemetria só para `ExecId` `TEL_`. `lib/Invoke-OutlookEmail.ps1` é a CLI fina sobre `Lib-Email`/`Lib-Retry` (com `-Cc`, `-Bcc`, `-Attachments` separados por `;` e `-PreviewOnly`): o Outlook COM continua no PowerShell. `user_environment_variable` lê o escopo User do Windows (registro), como o `GetEnvironmentVariable(..., "User")` que decidia o modo teste.
- **Base WhatsApp do runner (`lib/python/hub_whatsapp.py`):** ports de `Read-CardsManifest`, `Write-WhatsAppBatchInput` (bytes iguais aos do `ConvertTo-Json` do PS 5.1), `Resolve-WhatsAppBatchDelivery`, `Update-WhatsAppResultRecordCounts`, `Test-WhatsAppConfigEnabled` e `Get-WhatsAppAuthPath`, além de `read_whatsapp_config`, `resolve_whatsapp_target` e `send_whatsapp`, que chama o `lib/Send-WhatsApp.ps1` (o daemon e o motor Node continuam atrás dele). Testes de paridade rodam as funções PowerShell reais e comparam resultado e arquivos.
- **Motor compartilhado de cards (`lib/python/obs_cards_runner.py`):** unifica a orquestração de OFST-06 (`run_ofst.py`) e ORB-07 (`run_orb.py`), reutilizando os helpers comuns de pré-flight, disco, rotação de log sem BOM, escrita atômica e telemetria em `lib/python/hub_runner.py` (também compartilhados por RE-03, RB-01, MT-02 e OBP-04).

### Alterado

- **Orquestração das seis automações no runner Python:** `run.ps1` virou shim (resolve o Python, chama o runner da pasta, repassa o exit code; worker e manifestos inalterados) e ganhou `-DryRun`, que roda preflight, extract e transform de verdade sem enviar e-mail, alerta ou WhatsApp, sem limpar processos e sem gravar o state. Steps, códigos de saída (inclusive 2, 21, 22, 25), chaves de lock, tentativas, backoffs e arquivos de estado são os mesmos de antes, com um teste por desfecho em `Orchestrator/tests/test_run_<automação>_unit.py`.
  - RE-03 `run_receitas.py` (piloto), RB-01 `run_receitas_bloqueadas.py`, MT-02 `run_montagem.py`, OBP-04 `run_obs_paradas.py`, OFST-06 `run_ofst.py` e ORB-07 `run_orb.py`.
  - Modo teste de RB-01 e MT-02: `AUTOMACAO_TEST_EMAIL` continua vindo só do escopo User do Windows, nunca do `.env` carregado no processo.
  - OBP-04: a limpeza de Chrome zumbi do perfil WhatsApp poupa a árvore de processos do daemon, como o `Send-WhatsApp.ps1`.
  - Os contratos textuais de `test_run_ps1_bootstrap_unit.py`, `test_ofst_orb_parity_unit.py` e `Lib-Idempotency.Tests.ps1` passaram a travar o shim e o runner, onde cada contrato mora agora.
- **`lib/Send-WhatsApp.ps1`:** com um daemon vivo no mesmo perfil, todo envio passa por ele (BATCH e AUTO) e daemon não pronto devolve `22` (state preservado). VISUAL, LIST_GROUPS, `Authenticate-WhatsApp.bat` e `Keep-WhatsApp-Open.ps1` recusam enquanto o daemon segura o perfil (em `Keep-WhatsApp-Open.ps1`, confirma o `client_id` no `/health` antes de bloquear). A limpeza de Chrome zumbi poupa a árvore de processos do daemon.

### Corrigido

- **Isolamento de ambiente e tratamento HTTP no daemon WhatsApp:** `Infrastructure/Start-WhatsAppDaemon.ps1` passa a filtrar variáveis com allowlist (`Get-WhatsAppDaemonEnvironment`) via `ProcessStartInfo` para não propagar segredos do Orchestrator/Oracle/SMTP ao processo Node; `Lib-WhatsAppBatch.psm1` unifica a leitura de corpo de erro HTTP para PowerShell 5.1 e 7+ (`Read-WhatsAppHttpErrorBody`) e expõe `-ThrowOnError` em `Get-WhatsAppDaemonProcess` para falha fechada em `Keep-WhatsApp-Open.ps1` e `Authenticate-WhatsApp.bat`.
- **Ciclo de vida e configuração do daemon (`lib/whatsapp-daemon.js`, `lib/Lib-Config.psm1`, `lib/Send-WhatsApp.ps1`):** `stop()` aguarda `encerrarPor()` em andamento para evitar corrida na destruição do cliente; `perfilDivergente` normaliza `client_id` com `.trim()`; `Import-HubEnv`/`Get-EnvFileValue` leem `.env` em UTF-8 removendo BOM da primeira linha; `Send-WhatsApp.ps1` prioriza `WHATSAPP_DAEMON_PORT` e `WHATSAPP_DAEMON_TOKEN` do ambiente antes do `.env`.
- **Reconciliação de `exit 21`, mutex e encoding em `run_obs_paradas.py` e `hub_runner.py`:** `run_obs_paradas.py` reconcilia `batch_result.json` parcial no `exit 21` antes de gravar `delivery_state.json` via `write_json_atomic`, aplica corte de `CreationDate` (10 s) e mutex não-bloqueante na limpeza de Chrome zumbi e corrige `sessao.encerrado`; `hub_runner.rotate_log` remove BOM residual ao rotacionar logs JSONL.

### Removido

- **Motor Oracle em Node (`ORACLE_DRIVER_MODE=bridge`):** nunca validado contra o Oracle e sem uso (produção usa `queue`). Saíram `lib/node/oracle_common.js`, `lib/node/oracle_query.js`, os extratores `extract_*.js` de MT-02, OBP-04 e RE-03, `run_node_bridge`/`OracleBridgeError` de `oracle_extract.py`, o ramo bridge do Beneficiamento e a dependência `oracledb` do `package.json` da raiz. `bridge` agora é recusado por `oracle_client.get_driver_mode` com mensagem clara. O pacote continua instalado em `node_modules` da produção até um `npm install` na raiz.

## [1.3.116] - 17/11/2026

Receitas Bloqueadas (RB-01) parou com `ORA-01840` (PythonExit=5) na execução das 17:00 de 17/11/2026.

### Corrigido

- **`Receitas Bloqueadas/SQL-ReceitasBloqueadas.sql`:** desde 16/11/2026 o ERP grava alguns bloqueios só nas colunas novas de `LABRECEITA_BLOQUEADA` (`DTBLOQUEIO` DATE e `IDUSUBLOQUEIO`), com `DATA_BLOQUEIO = 0` e `USUARIO_BLOQUEIO` vazio (bloqueios 7658 e 7659). `TO_DATE(0, 'YYYY/MM/DD')` derrubava a consulta inteira assim que uma OB dessas receitas entrava em tingimento no dia (OB 193373).
  - `DATA_BLOQUEIO` cai para `TRUNC(DTBLOQUEIO)` quando o campo legado é 0.
  - `USUARIO_BLOQUEIO` cai para o nome em `CRISTAL` via `IDUSUBLOQUEIO` quando o campo legado está vazio.
  - `DATA_ALTERACAO` zerada vira `NULL` em vez de erro (nenhuma linha hoje, mesma classe de falha).
- **Validado contra o Oracle:** o SQL antigo reproduz o `ORA-01840`; o novo retorna 83 linhas, incluindo a OB 193373. Nos 4.990 bloqueios ativos com campos legados preenchidos, data e usuário saem idênticos aos do SQL antigo.

## [1.3.115] - 16/11/2026

Correções da revisão de código dos PRs #88 e #89 (fila Oracle e estreitamento de `except`).

### Corrigido

- **Classificação `26` x `27` na fila (`lib/python/oracle_queue.py`):**
  - Worker com heartbeat expirado depois de reivindicar o pedido (`.proc`) sai como `OracleQueueWorkerOfflineError` (`26`), não como `OracleQueueTimeoutError` (`27`).
  - Pasta inalcançável na checagem de vivacidade não conta mais como worker parado: soluço de SMB no prazo de reivindicação segue esperando.
  - `check_worker_liveness` sem sondagem (`probe_signal_seconds=0`) dá vivo quando há arquivo de sinal legado, como o `Test-OracleQueueWorkerAlive`. Sem heartbeat e sem sinal, Orchestrator e pre-flight continuam dando offline.
  - `cleanup_requests_for_exec_id` lê só os primeiros 1024 bytes de cada `req_*.sql`.
- **`lib/Lib-Logging.psm1`:** `Test-OracleQueueWorkerAlive` usa a idade do arquivo quando o conteúdo do heartbeat está ilegível (regravação em curso), como o cliente Python. Antes caía em worker offline (`26`) com o worker saudável.
- **Capturas amplas restauradas onde o isolamento depende delas** (3 `pylint: disable=broad-exception-caught` residuais a mais que o registrado em `[1.3.114]`):
  - `lib/python/oracle_session.py`: falha de qualquer tipo no `cancel()` não mascara o timeout de `run_with_cancel`.
  - `reload_scheduled_tasks`: falha de qualquer tipo ao agendar uma automação não aborta o registro das demais.
  - Broadcast do WebSocket: erro de envio a um cliente não interrompe a entrega aos demais.
- **`Orchestrator/worker.py`:** nos caminhos de stop e timeout, a limpeza da fila Oracle roda depois de a sessão do banco fechar e o status final estar gravado.
- **`lib/python/oracle_extract.py`:** `enforce_queue_deadline` delega a `oracle_queue.apply_queue_deadline` (fonte única do prazo global); removida a chamada redundante em `_fetch_all_queue`.

### Testes

- `test_oracle_queue_robustez_unit.py`: worker morto após reivindicar, pasta inalcançável no prazo de reivindicação e sinal legado sem sondagem.
- `lib/tests/Lib-Logging.Tests.ps1`: o caso de heartbeat corrompido passa a exigir decisão pela idade do arquivo (recente = vivo, velho = expirado).

## [1.3.114] - 15/11/2026

Endurecimento ponta a ponta da arquitetura **Oracle Queue (Worker SMB `v2.6.2` no TSplus + camada Python + Orchestrator + 6 automações + `Tools/oracle/` + Catálogo SQL)**, eliminando falhas silenciosas em quedas do worker, reduzindo timeouts para detecção rápida e automatizando recuperação pós-indisponibilidade e suporte completo ao modo `queue` nas ferramentas SQL.

### Adicionado

- **Worker Oracle SMB `v2.6.2` (deploy no TSplus, fora do controle de versão):** escrita periódica de heartbeat em `_worker_heartbeat.json`, suporte a diretivas `--#ttl:`, `--#timeout:`, `--#max_rows:N` (eliminando wrapping `SELECT * FROM (...)` / `ORA-00918` no MCP e em `validar_sql_oracle.py`), `--#action:explain` (preservando binds `:P` via `EXECUTE IMMEDIATE`), `--#meta:`, inicialização de `tIni = Timer` em `ProcessarRequisicao`, limpeza de `req_*.sql` órfãos e validação reforçada em `ValidarSqlSeguro` (bloqueio de `;` interno, DBLinks `@` e packages bloqueados).
- **Liveness, classificação de falhas e cleanup na fila Python (`lib/python/oracle_queue.py`, `lib/python/oracle_extract.py`, `lib/python/oracle_retry.py`):** pré-checagem de `_worker_heartbeat.json` (`check_worker_liveness`, `OracleQueueWorkerOfflineError`, sem mascaramento de heartbeat expirado por `.proc` órfão), timeout de reivindicação (`90 s`), `DEFAULT_EXTRACTION_TIMEOUT_SECONDS = 180.0`, falha imediata em `get_queue_timeout()` quando `ORACLE_QUEUE_DEADLINE_EPOCH` estiver expirado, gravação de `--#meta:` no topo do payload com match exato de `exec_id`, limpeza por `exec_id` (`cleanup_requests_for_exec_id`), preservação de hints `/*+ ... */` e literais (incluindo `q'[...]'`/`nq'[...]'`) em `strip_sql_comments`, omissão de cabeçalhos `--#param:` em `explain` e quando `body_sql` é vazio, fast-fail TCP 445, limite de campo CSV de 10 MB, classificação de saída em `classify_oracle_exit_code` e controle de deadline (`enforce_queue_deadline`).
- **Contratos de falha e observabilidade compartilhada:** códigos `26` (`ORACLE_WORKER_OFFLINE`) e `27` (`ORACLE_QUEUE_TIMEOUT`) em `Orchestrator/app/constants.py` (`EXIT_CODE_MAP`), helpers compartilhados em `lib/Lib-Logging.psm1` (`Invoke-LogRotation` aceitando chaves `"ts"` e `"timestamp"`), `lib/Lib-Retry.psm1` e `lib/Lib-Oracle.psm1`, propagados aos 6 `run.ps1` e extratores (`OBs Paradas Fase`, `OBs Fluxo Sem Tingimento`, `OBs Restricao Branco`, `Receitas Bloqueadas`, `Receitas Emitidas`, `Montagem de Terceirizados`), com `-LockKey` adotado nas 6 automações (`MT-02`, `OBP-04`, `RB-01`, `RE-03`, `OFST-06`, `ORB-07`), `$ResultFile` e `Invoke-LogRotation` protegidos dentro do lock, tratamento explícito de `ExitCode 22` (`Send-WhatsApp.ps1` mutex/cooldown) em `OFST-06`, `ORB-07`, `OBP-04` e `RB-01`, e `Get-OraclePreFlightExitCode` aplicado também em `MT-02`.
- **Diagnóstico e auto-recuperação no Orchestrator:** check `oracle_queue_worker` em `diagnostic_checks.py` integrado a `diagnostic_collectors.py`, `system_diagnostics.py`, `system_runtime.py` (`build_health_payload` marcando `"degraded"` quando o worker Oracle estiver offline com `enabled=True`) e `schemas/system.py`; cleanup de fila e propagação de deadline em `worker.py` e `subprocess_env.py`; mapeamento em `portfolio_catalog.py`; tarefa agendada `enterprise_oracle_worker_recovery` em `scheduler_runtime.py` (`recover_oracle_worker_outage` em FIFO via `finished_at.asc()` com 1 requeue ativo por ciclo no `queue_group="oracle"` evitando `409`/starvation, exclusão de `MAX_RUNTIME_EXCEEDED` do outage recovery, `bypass_retry_limit` restrito somente a `ORACLE_WORKER_OFFLINE` em `execution_runtime.py`, comparação cron aware/Brasília via `to_br_timezone`, janela de 2h e guarda de 20 min antes do próximo cron) e suspensão de `auto_retry_transient_failures` para `queue_group == "oracle"` enquanto o worker estiver offline.
- **Modo `queue` unificado em `Tools/oracle/` e Catálogo SQL offline:** módulo `Tools/oracle/oracle_queue_tools.py` compartilhado entre `Tools/oracle/mcp_server.py` (`execute_sql` com `params` e `--#max_rows:N`, `get_query_plan`, `list_tables`, `describe_table`, `check_connection`), `validar_sql_oracle.py` (`--#max_rows:N`), `medir_sql_oracle.py` e `oracle_catalog.py`, além do novo subcomando offline `oracle_catalog.py queries [termo] [--pasta] [--bind] [--limit]`.
- **Testes e E2E:** cobertura ampliada em `Orchestrator/tests/test_oracle_queue_unit.py`, `test_oracle_mcp_dual_mode_unit.py`, `test_scheduler_runtime_unit.py`, `test_worker_oracle_queue_unit.py`, `lib/tests/Lib-Logging.Tests.ps1`, `lib/tests/Lib-Retry.Tests.ps1` e `Tools/oracle/teste_e2e_fila_oracle.py` (18 cenários validados contra o worker `v2.6.1` antes dos ajustes da `v2.6.2`).

### Alterado

- **`.mcp.json` e `.env.example`:** removida a fixação hardcoded de `"ORACLE_DRIVER_MODE": "thick"` no `.mcp.json` para delegar ao `.env`, e documentadas as variáveis de timeout e reivindicação da fila Oracle no `.env.example`.
- **Correções da revisão de código deste pacote (15/11/2026):**
  - `CircuitBreakerError` volta a sair com `1` nas 6 automações. Com breaker aberto (falha transitória), o `Invoke-OraclePythonScript` repete com espera em vez de desistir na primeira tentativa.
  - `classify_oracle_exit_code` devolve `1` para queda de sessão reportada pelo worker (`ORA-03113`, `DPY-4011`…, via `is_session_drop`).
  - `lib/Send-WhatsApp.ps1` sai com `23` (antes `22`) quando o envio está desabilitado na configuração. O `22` fica só para adiamento por lock/cooldown: config desabilitada vira falha do canal (`4` em OFST/ORB/OBP, `24` em RB-01) e não sucesso silencioso.
  - `Get-OraclePreFlightExitCode` devolve `9` quando nenhuma pasta da fila foi resolvida (nem `ORACLE_QUEUE_DIR` nem `DEFAULT_QUEUE_DIR`), em vez de `26`, que é reenfileirado sem limite. `Test-OracleQueueWorkerAlive` preserva a causa de heartbeat corrompido no `Reason`.
  - `Receitas Emitidas/run.ps1` valida o Oracle Client em todo modo exceto `queue`, inclusive `auto`.
  - Orchestrator:
    - O auto-retry exclui o grupo `oracle` na query quando o worker está offline, evitando starvation da janela de 20.
    - Auto-retry, recovery do worker e requeue manual da API compartilham `REQUEUE_LOCK` até o commit, o que impede PENDING duplicada.
    - A sonda de saúde da fila foi para `app/services/oracle_queue_health.py`, sem ciclo de import, com cache de 15 s e payload degradado em falha de import/I/O, sem 500 no `/health/full` nem no `/diagnostics`.
    - O `worker.py` deixa de injetar o `ORACLE_QUEUE_TIMEOUT_SECONDS` sem efeito, e `ORACLE_QUEUE_DEADLINE_EPOCH` passa a ser a única fonte do limite.
    - `DATA_EXTRACTION_FAILED` sai das palavras-chave Oracle do portfólio.
  - `Tools/oracle`:
    - `oracle_queue_tools` respeita o timeout pedido e o prazo global (`apply_queue_deadline`), sem o teto silencioso de 120 s. `limitar_linhas_sql`, que não tinha uso, foi removida.
    - `validar_sql_oracle` repete `OracleQueueTransientError` como queda de sessão.
    - O E2E só conta como sobra os `res_` das próprias requisições (`QueueResult.req_id`).
    - `QueueResult.row_count` passa a ser derivado de `rows`.
- **Supressões de lint do pacote substituídas por correção de código (16/11/2026):** o diff não acrescenta mais nenhum `pylint: disable`, `noqa` ou `type: ignore`.
  - `lib/python/oracle_queue.py`:
    - As opções do pedido (`action`, TTL, `--#timeout`, `meta`, `strip_comments`, `max_rows`) vão em `QueueRequestOptions`, com a ação validada na construção.
    - `execute_query` mantém os 4 parâmetros de antes mais `options`.
    - `claim_timeout_seconds` e `check_heartbeat` saem por não terem chamador.
    - `build_queue_payload` vira pública.
    - A sonda de saúde captura só `OSError`/`ValueError`.
  - `oracle_extract` importa `oracle_queue` no topo, sem ciclo.
  - `Tools/oracle`:
    - `executar_consulta_fila` recebe o `exec_id` dentro de `meta`, e o `--#meta` gerado é idêntico ao anterior.
    - As ferramentas capturam a tupla `ERROS_FILA` em vez de `Exception`.
    - `mcp_server`, `medir_sql_oracle` e `validar_sql_oracle` deixam só `sys.path.insert` antes dos imports, o que dispensa o `noqa: E402`.
  - Orchestrator:
    - O `worker.py` limpa a fila via `load_oracle_queue_module()` (`oracle_queue_health`), capturando apenas falhas de import/I/O.
    - O job de recovery captura `SQLAlchemyError`.
    - `_is_near_next_scheduled_run` deixa de proteger `scheduler.get_jobs()`, que não levanta.
  - `Receitas Emitidas/extract_oracle.py` importa `python-dotenv` direto, já que é dependência declarada.
  - Testes: dublês viram `dataclass`, membros privados são acessados via `acessar_privado` e o estado é ajustado por `query(...).update(...)`.
- **Supressões de lint do repositório inteiro corrigidas no código (16/11/2026):** `pylint: disable` caiu de 481 para 86, `noqa` de 84 para 3, `type: ignore` de 94 para 0, `nosec` de 32 para 20 e `eslint-disable` de 9 para 1.
  - Orchestrator:
    - `app/models.py` migrou para `Mapped`/`mapped_column`, com schema conferido idêntico (tabelas, colunas, tipos, nulidade, índices e FKs).
    - `app/base.py` passou a ter o `DeclarativeBase`, o que desfaz o ciclo `models`↔`database`.
    - `app/metrics.py` define as métricas no `else` do import do `prometheus_client`.
    - Os ids de job do scheduler foram para `app/services/scheduler_job_ids.py`.
    - `execution_repository.apply_filters` recebe `ExecutionFilters`.
    - O `migrations/env.py` lê o metadata de `models.Automation`.
  - `lib/python/obp_config.py`: o `except` estreitado de `_load_config` inclui `OverflowError`, de `1e999` no JSON. Assim a mensagem `[ERROR] config.json ...` é mantida.
  - Dashboard: o fechamento por clique fora dos overlays foi para `src/hooks/useOverlayDismiss.ts`.
  - `Tools/Test-PythonGovernance.ps1`: `Tools\oracle` entra no `PYTHONPATH`, como em tempo de execução.
  - `broad-exception-caught` caiu de 65 para 28:
    - Os demais `except Exception` foram estreitados para o que o código chamado levanta de fato: `SQLAlchemyError`, `oracledb.Error`, `OSError`, `subprocess.SubprocessError` e o erro do SQLite do histórico.
    - O erro do SQLite do histórico é exposto por `beneficiamento.data.writer` como `ErroBancoHistorico`, já que `sqlite3` só pode ser importado dentro da camada de dados.
    - Os dublês de teste passaram a injetar esses mesmos tipos, sem mudar nenhuma expectativa.
  - Ficam como residuais justificados no próprio código:
    - catch-all de fronteira de processo ou job, que registra a falha e a traduz em código de saída ou status;
    - assinaturas públicas com muitos parâmetros;
    - `nosec B608` em SQL dinâmico com identificadores validados, já que o SQL Oracle não pode mudar;
    - `noqa: E402` em dois scripts que ajustam o `sys.path`;
    - `noqa: SIM118` sobre `sqlite3.Row`, onde `in row` percorre os valores.
- **`docs/ai-native-context-monitor.md`:** atualizados o estado vigente do Oracle (`ORACLE_QUEUE_TIMEOUT_SECONDS = 180 s`, worker `v2.6.2` com heartbeat/`--#max_rows:N`/`explain`, integração em `Tools/oracle/`), a contagem do catálogo SQL (`222` validadas em `238` arquivos `.sql`), os novos códigos `26`/`27` em `EXIT_CODE_MAP`, o uso de `-LockKey`/proteção de `$ResultFile` e `Invoke-LogRotation` nos `run.ps1` e a nota de `ExitCode 22` (`Send-WhatsApp.ps1:281`).
- **Segunda revisão de código da fila Oracle (16/11/2026):**
  - Worker vivo e ocupado não é mais declarado offline: ao fim do prazo de reivindicação, a espera consulta o heartbeat e só falha como `worker_offline` se ele estiver parado; esgotado o prazo com o worker vivo, sai `OracleQueueTimeoutError`.
  - `OracleQueueTimeoutError(TimeoutError)` passa a ser o único timeout que vira `7`/`27` (inclusive `apply_queue_deadline` e `enforce_queue_deadline`). Timeout do Oracle Bridge e do connect thick/auto volta a `1`, repetível.
  - Idade do heartbeat e varredura de órfãos usam o relógio do servidor SMB, medido por arquivo de sonda (Python com cache de 600 s, sem cachear falha; PowerShell em `Get-OracleQueueServerNowUtc`). Varredura volta a 3600 s.
  - Removida a injeção automática de `--#timeout` (teto rígido de 120 s nas extrações); heartbeat ilegível durante regravação usa a idade do arquivo; cache de 15 s para worker vivo antes de cada consulta; removido o desvio `PYTEST_CURRENT_TEST` da biblioteca.
  - `Get-OraclePreFlightExitCode -OutrosChecks` devolve `26` só quando o worker é a única reprovação; nas 6 automações, e em OBP/OFST/ORB também com o destino do WhatsApp.
  - `worker.py`: thread de wakeup volta a sobreviver a erro inesperado. `mcp_server.py`: `params` com lista/dict na fila vira erro de ferramenta, não erro JSON-RPC.

## [1.3.113] - 13/11/2026

Endurecimento compartilhado e evolução dos envios de **ORB-07 (`OBs Restricao Branco`)** e **OFST-06 (`OBs Fluxo Sem Tingimento`)** para paginação determinística em lote (`BATCH`), isolamento de concorrência, transporte seguro de legendas via arquivo temporário, política de retenção e limpeza de artefatos/código morto (**Lote 2**).

### Adicionado

- **`lib/python/card_pagination.py` e `lib/Lib-WhatsAppBatch.psm1`:** helpers compartilhados de paginação (`MAX_OBS_PER_PAGE = 15`, com quebra dinâmica abaixo do limite de `3500` caracteres sem truncar OBs, gerando `cards_manifest.json` e limpando `card_*.png` residuais) e reconciliação em PowerShell de manifesto e entrega parcial em lote (commit preservando OBs das páginas confirmadas, remoção apenas das páginas com falha antes do commit de `*_state.json`, validação de unicidade de `phase_key` e de `ob_ids` não vazio em `Read-CardsManifest`, contagem `DeliveredObCount` em `Resolve-WhatsAppBatchDelivery` e atualização de telemetria em `Update-WhatsAppResultRecordCounts`).
- **`lib/python/card_render.py`:** módulo compartilhado de renderização e I/O de cards Pillow (`load_font`, `sanitize_text`, `coerce_nonneg_int`, `fmt_entrega`, `truncate_message`, `text_width`, `center_text_y`, `truncate_text`, `fit_prefixed_detail`, `draw_summary_banner`, `load_card_fonts`, `load_validated_payload`, `resolve_manifest_path`, `save_card_image_atomic`, `run_format_main`), eliminando duplicação entre os `format_message.py` de `ORB-07` e `OFST-06`.
- **`Test-WhatsAppConfigEnabled` em `lib/Lib-Config.psm1`:** verificação centralizada de `app.enabled` e `target.enabled` (ausência = habilitado; `$false` ou strings `"false"`/`"0"`/`"no"` case-insensitive = desabilitado).
- **Isolamento de lock nomeado em `lib/Lib-Logging.psm1` (`Enter-AutomationLock`/`Exit-AutomationLock`) e `lib/Send-WhatsApp.ps1`:** suporte aos parâmetros opcionais `-LockKey` e `-TimeoutMs` (preservando compatibilidade com os demais callers), adotado por `ORB-07` (`-LockKey "ORB-07"`) e `OFST-06` (`-LockKey "OFST-06"`), além de mutex nomeado por `clientId` (`Global\AutomationHub_WA_<safeClientId>`, `-SessionLockTimeoutMs = 180000`) em `lib/Send-WhatsApp.ps1` antes da limpeza de locks e execução do processo Node.
- **Testes:** novos cenários Pester em `lib/tests/Lib-WhatsAppBatch.Tests.ps1`, `lib/tests/Lib-Logging.Tests.ps1`, `lib/tests/Lib-Config.Tests.ps1` e `lib/tests/Send-WhatsApp.Tests.ps1`; testes Node em `lib/tests/WhatsApp-Core.test.js` (`resolveCaptionArg`, `completarResultadosAbortados` e aborto/desconexão em `executarModoBatch`); e testes de paginação, `extract_ob_id` (`ValueError`), `card_render.sanitize_text`, monkeypatch de `MAX_MESSAGE_CHARS`, limpeza de `card_*.png` e contratos de bootstrap (`$HasFreshResult`, `Test-WhatsAppConfigEnabled`, `PartialSent`) em `Orchestrator/tests/test_orb.py`, `test_ofst.py` e `test_run_ps1_bootstrap_unit.py`.

### Alterado

- **`OBs Restricao Branco/format_message.py` e `OBs Fluxo Sem Tingimento/format_message.py` (2.3.0):** geração de `card.png` + `message.txt` + `cards_manifest.json` para 1 página (`<= 15` OBs e dentro do teto de caracteres) e `card_01.png`..`card_NN.png` + `cards_manifest.json` acima disso (removendo `card.png`/`message.txt` obsoletos), reaproveitando `lib/python/card_render.py` e `MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS` com retrocompatibilidade total dos chamadores e testes de `build_message`/`build_card_image`.
- **`lib/python/card_pagination.py` (`extract_ob_id`):** lança `ValueError` em vez de retornar string vazia quando nenhum identificador válido (`NUMERO_OB`, `ob`, `id_ob`) está presente na linha.
- **`OBs Restricao Branco/run.ps1` e `OBs Fluxo Sem Tingimento/run.ps1`:** rotação de logs ativada (`Invoke-LogRotation -KeepDays 15`), limpeza de artefatos residuais movida integralmente para dentro do lock nomeado, envio automático via `AUTO` (1 página) ou `-Mode BATCH` (`> 1` página) com commit parcial idempotente, checagem prévia de `Test-WhatsAppConfigEnabled` (encerrando com `Exit-WithCode 2` sem commitar state para 1 ou N páginas), guarda `$script:HasFreshResult` evitando leitura de `$ResultFile` obsoleto em `Exit-WithCode` e ajuste coerente de `record_counts` via `Update-WhatsAppResultRecordCounts` em `PartialSent`.
- **`lib/Send-WhatsApp.ps1` e `lib/WhatsApp-Core.js`:** respeito antecipado a `app.enabled` e `target.enabled` em `whatsapp-config.json` via `Test-WhatsAppConfigEnabled` com saída `exit 22` (inclusive para strings `"false"`/`"0"`/`"no"` e contexto `-Mode BATCH` sem gravar `success: true`) e saída `exit 22` em timeout do mutex por `clientId` sem matar `chrome.exe`/`node.exe` nem apagar `Default\Lock`; no `WhatsApp-Core.js`, rastreamento de `batchState` (`dispatchIniciado` e `resultados` incrementais) para persistir páginas já entregues em `LOGOUT`/`disconnected`/`auth_failure` e anexar `error.dispatchTentado = true` bloqueando retry do lote após início do despacho; legenda do modo `AUTO` gravada em arquivo UTF-8 temporário via `HUB_WA_CAPTION_FILE` (`resolveCaptionArg`) e log genérico `Enviando anexo (<arquivo>)...`.
- **`Tools/AplicarPoliticaRetencao.ps1`, `Tools/Test-SourceEncoding.ps1` e `.gitignore`:** inclusão de logs e artefatos runtime transitórios de `ORB-07`/`OFST-06` (nunca `orb_state.json`/`ofst_state.json`) na retenção e exclusões.
- **Documentação viva (`README.md`, `CONTEXT.md`, runbooks de `ORB-07`/`OFST-06` e `docs/ai-native-context-monitor.md`):** sincronizada para paginação `BATCH`, commit parcial, remoção dos códigos mortos `40`/`23`/`22` em ORB-07/OFST-06, correção de linha duplicada no `OBs Restricao Branco/CONTEXT.md` e registro de que o histórico Git anterior ao saneamento em `[1.3.112]` é mantido sem reescrita destrutiva da branch `main` (JID de grupo não é credencial autônoma e o `HEAD` atual usa apenas `OFST_WHATSAPP_TARGET`/placeholders).

### Removido

- Diretórios acidentais `3.12/` e `Orchestrator/3.12/` (artefatos locais residuais do mypy).
- Cleanup prematuro de `chrome.exe` pré-Oracle e ramos mortos `40`/`23`/`22` de `OBs Restricao Branco/run.ps1` e `OBs Fluxo Sem Tingimento/run.ps1`, além do bloco morto `idempotency` dos dois `whatsapp-config.json`.

## [1.3.112] - 13/11/2026

Simplificação da visualização no WhatsApp das automações da **Expedição Tinturaria** (**OBs Restrição Branco `ORB-07`** e **OBs Fluxo Sem Tingimento `OFST-06`**), substituindo os blocos longos de texto por um card PNG consolidado e legenda enxuta pesquisável pelo número da OB, com endurecimento de layout, fontes, escrita atômica, pré-flight e higiene documental.

### Alterado

- **`OBs Restricao Branco/format_message.py` e `OBs Fluxo Sem Tingimento/format_message.py` (2.1.0):** geração de `card.png` via Pillow (`build_card_image`, cabeçalhos azul-ciano na ORB-07 e verde-esmeralda na OFST-06) e legenda enxuta em `message.txt`. Endurecido com `_load_font` usando `ImageFont.load_default(size=size)` e sem fonte regular em `bold=True`; anti-colisão horizontal (`part_id` ajustado antes de `acao_x` e sem prefixo órfão em restrições/detalhes); centralização vertical via `textbbox`; teto visual de 85 linhas (`< 4800 px`) com faixa-resumo e teto seguro de legenda com sanitização de aspas/quebras; unificação defensiva de `_is_parcial` e leitura segura de `CODIGO_REDUZIDO_CRU`/`NUMERO_OB`; dígitos ASCII explícitos em `_fmt_codigo`/`_fmt_artigo` e `_fmt_entrega` com `.strip()`/`"—"`; fechamento garantido de `Image`, gravação atômica via `.tmp` + `os.replace` e captura de erros de schema/I/O em `main()`.
- **`OBs Restricao Branco/` e `OBs Fluxo Sem Tingimento/` (`whatsapp-config.json` e `run.ps1` v1.2.0):** habilitado `sendAttachment: true` com `paths.attachmentPath: "card.png"`; `OBs Fluxo Sem Tingimento/run.ps1` regravado em UTF-8 com BOM; `Import-HubEnv` e validação de `OFST_WHATSAPP_TARGET` movidos para o pré-flight (`ExitCode 9`); limpeza de `$StateTmp`, `$MessageFile` e `$CardFile` residuais antes de `extract`; passo `transform` com `-WorkingDirectory $ScriptDir` e checagem de tamanho `> 0`; `finally` preservando `$StateTmp` se o envio já foi confirmado (`$waConfirmed`) e sem `Write-Log` após `Exit-WithCode`.
- **`.gitignore`:** adicionados `OBs Restricao Branco/card.png`, `OBs Fluxo Sem Tingimento/card.png` e `OBs Fluxo Sem Tingimento/ofst_state.json.backup-*` aos artefatos runtime não versionados.
- **`Orchestrator/tests/test_orb.py` e `test_ofst.py`:** atualizados os testes de configuração WhatsApp e formatação para o novo contrato enxuto, isolamento completo de `sys.path`/`format_message`/`extract_ofst` na `test_ofst.py`, alinhamento de `_row_mensagem` e asserts de SQL físico na `test_orb.py`, além de cobertura de `format_message.main()`, fallback de `_load_font`, anti-colisão horizontal, `_is_parcial` defensivo e tetos de card/legenda.
- **Documentação viva, schema e skill SQL (`README.md`, `CONTEXT.md`, runbook da `OFST-06`, `docs/oracle-schema/domain-map.md` e `.github/skills/oracle-sql-patterns/references/ctes-canonicas.md`):** removida exposição literal de JID do grupo em documentação de `OFST-06`, corrigidas referências à antiga view `VW_EXC_OB_PROD_CLASS_COR` e regras de `FINALIDADES_PECA_ALVO`/`FINALIDADES_COMPLEMENTO`, alinhadas cadências (`OFST-06` 120 min, `ORB-07` 60 min), `Pillow`/TrueType, `LIST_GROUPS`, saída da simulação e nota de legado de `ExitCode 22`.

## [1.3.111] - 13/11/2026

Endurecimento do scheduler live de `Produção Beneficimento`, timeout de escrita no SQLite, alinhamento dinâmico de `max_age_minutes` e ajuste da conferência final do E2E da fila Oracle.

### Corrigido

- **`Orchestrator/app/services/scheduler_runtime.py`**: escalonamento da inicialização dos jobs live (`beneficiamento_live_diario` em `+60s`, `beneficiamento_live_mensal` em `+180s`), propagação de `timezone=scheduler.timezone` nos `IntervalTrigger`, `misfire_grace_time=120` no job diário e aviso em log quando variáveis de intervalo tiverem valor inválido ou não positivo.
- **`Produção Beneficimento/src/beneficiamento/data/schema.py` e `writer.py`**: definição explícita de `SQLITE_TIMEOUT_SECONDS = 15.0` e `PRAGMA busy_timeout=15000` (`SQLITE_BUSY_TIMEOUT_MS`) para reduzir contenção de escrita concorrente no SQLite.
- **`Produção Beneficimento/src/beneficiamento/settings.py`**: cálculo dinâmico de `max_age_minutes` em `get_period_config` a partir de `BENEFICIAMENTO_LIVE_INTERVAL_SECONDS` e `BENEFICIAMENTO_MENSAL_INTERVAL_SECONDS` com margem `max(15, ceil(intervalo / 12))`, e aviso em `_int_env` para valores inválidos.
- **`Tools/oracle/teste_e2e_fila_oracle.py`**: restrição da asserção `"fila limpa ao final"` para falhar apenas com novos arquivos `req_*`/`res_*` criados durante a execução do teste, ignorando resíduos pré-existentes.

### Documentação e Testes

- **`.env.example`, `Produção Beneficimento/CONTEXT.md` e `Produção Beneficimento/docs/runbook-refresh.md`**: documentação das variáveis de intervalo live, inicialização escalonada e `max_age_minutes` dinâmico.
- **`Orchestrator/tests/test_scheduler_runtime_unit.py` e `Orchestrator/tests/test_beneficiamento_unit.py`**: inclusão de 4 testes unitários cobrindo intervalos inválidos, escalonamento/timezone do scheduler, `PRAGMA busy_timeout` e derivação dinâmica de `max_age_minutes`.

## [1.3.110] - 09/11/2026

Padronização dos seis `run.ps1` e do `_Template/run.ps1`, validada com as automações rodando pelo Orchestrator contra o worker real (v2.5.4). Mudanças só de formato foram conferidas por comparação de tokens do PowerShell (idênticos aos originais).

### Corrigido

- **`OBs Paradas Fase/run.ps1` (3.1.3):** com uma única fase pendente, `$batchInput | ConvertTo-Json` gerava um objeto em vez de array; o motor Node (`WhatsApp-Core.js`) respondia "Lote vazio — nada a enviar" com `ExitCode=0`, a fase virava FALHA e a execução saía com `4` (ocorreu em 09/11/2026 com só "Controle De Qualidade" pendente). Agora usa `ConvertTo-Json -InputObject @($batchInput)`; a fase pendente foi entregue em seguida (1/1).
- **`Receitas Bloqueadas/run.ps1` (2.4.1):** o Python não entrava em `-CheckPaths`; um venv ausente caía em `Exit-WithCode 2`, que é código de não-falha, e a execução parecia sucesso. Agora o pré-flight o valida e falha com `9`, como nas demais.
- **`Montagem de Terceirizados/run.ps1`:** `Enter-AutomationLock` ficava fora do `try/finally` que fecha a telemetria; em concorrência a exceção encerrava o script e a execução ficava RUNNING. O lock agora tem `catch` próprio que emite `execution.end`, fecha a telemetria e sai com `1` (revisão do PR 85).
- **`Receitas Bloqueadas/run.ps1`:** código de saída desconhecido do `Send-WhatsApp.ps1` era repassado tal qual; se fosse `2`, a falha do canal virava sucesso. Agora todo código em `$NonFailureCodes` vira `24`.
- **`lib/Lib-Logging.psm1`:** o caminho padrão da fila no pré-flight passa a ser lido de `DEFAULT_QUEUE_DIR` em `lib/python/oracle_queue.py`, em vez de um literal duplicado.
- **`lib/tests/Lib-Logging.Tests.ps1`:** os testes de pré-flight Oracle liam `ORACLE_DRIVER_MODE=queue` do `.env` real e falhavam (3 casos); passam a fixar o driver no teste e a restaurá-lo (Pester: 325/325).

### Alterado

- **Esqueleto único:** `$NonFailureCodes` declarado em todos (RB, OBP e RE passaram a usar a variável em vez de lista literal); `Enter-AutomationLock ... | Out-Null` (o `$true` vazava como linha `True` no log da etapa `lock`); `Import-Module`/`$lib*` alinhados e na mesma ordem; RB e MT sem linhas em branco de preenchimento e RB com o bloco principal na indentação correta; "Emite eventos de log estruturados" na `.DESCRIPTION` de todos.
- **Código morto removido:** guarda `-match "Processo finalizado"` em RB e RE (`exit` não é capturável por `catch`, testado nos PowerShell 5.1 e 7), teste de booleano em `Enter-AutomationLock` no RE (a função lança exceção, nunca devolve `$false`) e comentários desatualizados (JSON de metadados do RB, bloco de contexto de maio no MT, "PILOTO" no ORB).
- **Comentários de agendamento incorretos:** ORB dizia "a cada 120 min" e OFST "a cada 60 min", mas o cadastro é de hora em hora (ORB) e de 2 em 2 horas (OFST); o número saiu, o `schedule` do manifesto é a fonte.
- **`_Template/run.ps1` (3.0.0):** reescrito no esqueleto das seis (log estruturado, `Exit-WithCode`, etapas nomeadas, lock, `Import-HubEnv`), com o exemplo de e-mail trocado pelos helpers de `Lib-Idempotency`. Os parâmetros `EmailPreviewOnly/EmailToTest/EmailCcTest` saíram da assinatura base (o modo teste é aplicado por `Send-OutlookEmail`). Validado com uma instância descartável e com `New-Automation.ps1 -DryRun`.
- **MT-02 (2.3.2):** módulos importados na ordem padrão (Retry antes de Process e Config).

### Adicionado

- **`Orchestrator/tests/test_run_ps1_bootstrap_unit.py`:** contratos para lock sem vazamento, `$NonFailureCodes`, ausência da guarda morta, Python no pré-flight e o lote do OBP sempre como array (37 testes no arquivo).

### Pendente

- Código morto herdado: ORB, OFST e RB ainda tratam os códigos `40`/`23` (lock/cooldown) do WhatsApp, mas o motor (`lib/WhatsApp-Core.js`) só encerra com `0`, `21` e `24`, e `40`/`23` não constam em `EXIT_CODE_MAP`. Os ramos nunca executam; remover exige tirar também o `22` do ORB/OFST e atualizar `test_exit_code_contract.py`, então ficou fora desta rodada.
- Não é divergência a corrigir: erro fatal `4` (ORB, OFST, OBP, RB) e `1` (RE, MT) são códigos distintos e ambos mapeados como ERROR em `EXIT_CODE_MAP` (`1` = erro fatal genérico do script, `4` = falha de orquestração/canal principal).
- Extrair o esqueleto comum (ORB e OFST diferem em menos de 20 linhas) para uma função compartilhada em `lib/` reduziria a repetição, mas é refatoração maior.

## [1.3.109] - 09/11/2026

Retomada da fila Oracle depois da renomeação da pasta de rede e primeira validação de ponta a ponta contra o worker real (v2.5.4, TSplus). O worker (`oracle_worker.vbs`) vive na pasta de rede, fora deste repositório; cópias das versões em `_tmp/fila_oracle_20261108`.

### Corrigido

- **Pasta da fila:** `Automacoes_Fila` virou `5-Automacoes_Fila` na rede. Atualizados `DEFAULT_QUEUE_DIR` (`lib/python/oracle_queue.py`) e o health check de `lib/Lib-Logging.psm1`; no worker, `basePath`, `GERENCIAR_TAREFA.bat` e `LEIA-ME.txt`. O worker passou a avisar "Pasta base nao encontrada" (código 5) em vez de "Outro worker ja esta ativo".
- **Worker v2.5.3/v2.5.4 — fim de linha:** o cliente grava o pedido só com LF e o OraOLEDB não encerra comentário `--` no LF. Todo pedido com `params` (linhas `--#param`) e todo SQL com comentário de linha falhava com ORA-00900/ORA-01036; o SQL do MT-02 derrubava o `cscript` sem resposta. O worker tira comentários do início e converte LF em CRLF fora de textos antes de executar. Na partida, responde com erro os `req_*.proc` órfãos, para o cliente não esperar até o prazo.
- **ORB-07 (`validators.py`, `extract_orb.py`):** a extração parou porque `SGTPRD.COR_FINALIDADE` passou a listar a finalidade 7 só na classe 6 e `validate_finalidades_query` exigia conjuntos idênticos entre 6 e 9. A comparação agora se limita às finalidades do saldo (`FINALIDADES_PECA_ALVO`); divergência em 3 ou 4 continua reprovando.

### Alterado

- **`Tools/oracle/teste_e2e_fila_oracle.py`:** versão esperada 2.5.4 e casos novos para comentário no início, binds `n/s/d/None` e comentário `--` no meio com LF (15 casos, 17 com `--bench`).

### Pendente

- Limite do OraOLEDB: apóstrofo ímpar dentro de comentário, seguido de texto com quebra de linha, troca a quebra por espaço. Nenhum SQL atual cai nisso (resultados iguais com e sem comentários).

## [1.3.108] - 09/11/2026

Correções da revisão do PR 82 (motor Oracle por fila SMB). Validado só por testes unitários, sem execução contra o worker real no TSplus.

### Corrigido

- **`lib/python/oracle_queue.py`:** share SMB que caía durante a espera da resposta era tratado como "resposta ainda não publicada", girava até o prazo (1.800 s nas extrações) e terminava em `TimeoutError`, que não é repetido. Agora, depois de 30 s seguidos sem conseguir listar a pasta (`SMB_OUTAGE_GRACE_SECONDS`), a espera termina em `OracleQueueTransientError('smb')`. Falha mais curta não derruba a consulta.
- **`lib/python/oracle_client.py`:** `connect_adaptive` ignorava `ORACLE_DRIVER_MODE=queue` e tentava a conexão direta, com as credenciais vazias que `resolve_oracle_credentials` aceita nesse modo. Agora recusa com `NotSupportedError` e mensagem clara antes do login. Afeta `Tools/oracle` (CLIs e MCP), que seguem sem suporte à fila.
- **`Receitas Emitidas/extract_oracle.py`:** `OracleQueueError` escapava do `except` final e o processo morria com traceback cru, sem o log estruturado de erro fatal.

### Pendente

- Tipo numérico da fila: o worker informa só `number`, sem a escala, então coluna decimal com valor inteiro chega como `int` (o driver nativo devolve `float`). Pode mudar o hash ao trocar de modo. A correção depende do worker no TSplus.

## [1.3.107] - 08/11/2026

Motor Oracle por fila SMB (`ORACLE_DRIVER_MODE=queue`) para a estação sem rota ao Oracle, com as correções de duas revisões do diff. O E2E contra o worker real é `Tools/oracle/teste_e2e_fila_oracle.py`.

### Adicionado

- **`lib/python/oracle_queue.py`:** grava `req_<id>.sql`, o worker no TSplus executa em transação somente leitura e devolve `res_<id>.csv` tipado. Parâmetros viajam como bind variables (`--#param:`), nunca no texto do SQL.
- **Consumidores:** `fetch_all` e `init_thick_mode` (`oracle_extract.py`), `execute_query` do Beneficiamento, preflight do RE-03 (`run.ps1`) e health check do `Lib-Logging.psm1`. `Tools/oracle` (CLIs e MCP) segue com conexão direta.
- **Configuração:** `ORACLE_QUEUE_DIR` (vazio = pasta padrão) e `ORACLE_QUEUE_TIMEOUT_SECONDS` (padrão 1.800 s nas extrações; o driver nativo não tinha teto).

### Corrigido (em relação ao diff revisado)

- Erros da fila escapavam do retry. Agora `OracleQueueTransientError` (share inalcançável, resposta truncada) entra no `make_oracle_retry` e no laço do Beneficiamento. Erro reportado pelo worker, resposta malformada, pasta inexistente num share alcançável (`config`) e prazo esgotado não são repetidos, porque cada tentativa reexecutaria a consulta no Oracle.
- `res_` publicada depois do prazo ficava órfã na pasta compartilhada. Agora uma varredura remove as respostas com mais de 1 h, no máximo uma vez a cada 5 min por processo. O Beneficiamento registra `oracle_watchdog_applied=False`, porque o prazo da fila não cancela a consulta.
- O SQL era gravado em cp1252 com `errors="replace"` e mudava em silêncio. Agora um caractere fora do cp1252 é erro `request`.
- `ORACLE_QUEUE_DIR=` vazio virava pasta vazia no Python e pasta padrão no PowerShell.
- Binds que só diferem na caixa e `datetime` com fuso agora são recusados com mensagem clara.
- `ORACLE_QUEUE_DIR` e `ORACLE_QUEUE_TIMEOUT_SECONDS` ficavam fora da allowlist de `Orchestrator/app/subprocess_env.py`, então o refresh do Beneficiamento gravava na pasta padrão da fila.
- O serial OLE negativo (antes de 30/12/1899) era lido e codificado como deslocamento linear, e trocava dia e hora. Agora a hora do dia segue sempre positiva, como na especificação OLE que o VBScript usa.

## [1.3.106] - 27/10/2026

Motor Oracle opcional em Node.js (`ORACLE_DRIVER_MODE=bridge`) e correção dos 15 achados da revisão xhigh do diff que o introduziu. Sem validação contra o Oracle: o banco estava inacessível (migração de data center) em 27/10/2026.

### Adicionado

- **`ORACLE_DRIVER_MODE=bridge`:** node-oracledb em Thick Mode (`oracledb` no `package.json` da raiz). Só por configuração explícita: falha da conexão Python **não** cai no bridge (dobraria logins inválidos e trocaria o formato do dado entre ciclos).
  - **Bridge Python → Node (`oracle_extract.run_node_bridge`):** fonte única para `fetch_all` e para o Beneficiamento. Recebe as `creds` do chamador pelo ambiente do filho, o SQL por arquivo temporário (limite de 32.767 caracteres da linha de comando do Windows), datas em `{"$date": ISO local}` nos dois sentidos e prazo (o processo Node encerra a si e à sessão; o Python mata o filho logo depois).
  - **Beneficiamento:** o bridge passa pelo mesmo laço de nova tentativa e orçamento de `execute_query`, com `_make_unique_names`, `max_rows` no próprio fetch e o mesmo metadata do caminho nativo.
  - **Extratores JS de MT-02, OBP-04 e RE-03:** só rodam com o modo `bridge` (o `run.ps1` volta ao Python em qualquer outro modo); núcleo único em `lib/node/oracle_common.js`, com datas em ISO local, hash igual ao `compute_hash` do Python, regras de credencial/DSN de `resolve_oracle_credentials` (sem IP fixo, DSN vazio é erro, MT-02 mantém o alias `dbprd` com `TNS_ADMIN`) e prazo total (`ORACLE_JS_DEADLINE_SECONDS`, padrão 300 s).

### Corrigido (em relação ao diff revisado)

- Hash do RE-03 calculado só sobre a contagem de linhas (replacer com as chaves do array): notificações reais saíam como idempotentes.
- Datas em UTC (`toISOString`) nos extratores e no bridge: horários +3h nos relatórios e produção das 21:00-23:59 contada no dia seguinte no histórico do Beneficiamento. Parâmetro `"YYYY-MM-DD"` virava meia-noite UTC (dia anterior).
- `maxRows: 5000` truncava o RE-03 em silêncio; backoff do `run.ps1` voltou a 30/60/120 s.
- `load_dotenv(override=True)` no import de `beneficiamento.oracle` sobrescrevia o ambiente do processo inteiro.

### Pendente

- Validar o modo `bridge` contra o Oracle real (paridade de dado e hash com o Python) quando o banco voltar. Hash pode divergir se coluna decimal devolver valor inteiro (`10.0` no Python, `10` no Node).
- Os extratores JS não têm nova tentativa interna em queda de sessão; dependem das 3 tentativas do `run.ps1`.

## [1.3.105] - 19/10/2026

Correção dos 8 achados da revisão xhigh do PR 77 e do diff do DML de pontos de controle.

### Corrigido

- **Função sem parênteses nas CLIs Oracle (segurança):** `medir_sql_oracle`, `validar_sql_oracle` (smoke), `validar_partes_oracle` e `oracle_catalog` (`distinct`, `sample --where`) rodam a `consulta_verificacao` do guard antes de executar o SQL, como o MCP já fazia. `SELECT PKG.FN FROM DUAL` saía do guard com exit 0 e executava (no `medir`, N vezes). Veredito ilegível, ou falha da verificação, bloqueia (fail-closed). Fonte única em `Tools/oracle/guard_sql.py` (`verificar_objetos`), usada também pelo MCP.
- **Prazo total no MCP:** `execute_sql`, `get_query_plan`, `list_tables`, `describe_table` e `check_connection` usam `query_deadline` (`call_timeout` por chamada e watchdog do total, ambos `ORACLE_MCP_TIMEOUT`). Com `call_timeout` nativo, a soma dos round-trips não tinha teto: um fetch com CLOB podia prender o loop STDIO por minutos.
- **Conexão presa no MCP:** a configuração de `arraysize`/`prefetchrows` saiu de antes do `try`. Se ela falhasse, a conexão não voltava ao pool (`max=4`, `GETMODE_WAIT`).
- **Precedência do guard:** a cópia versionada `lib/vendor/oracle-sql-guard/` vence o guard do perfil do usuário, que não é versionado. Assim a trava de leitura é a mesma que o CI testa. `ORACLE_SQL_GUARD_CANONICAL` continua tendo precedência.
- **Regra "só função" única:** `guard_sql.so_chamada_de_funcao` (classe `chamada_funcao`) substitui as três versões anteriores, uma por classe e duas pelo texto "chamada a função" do motivo. `oracle_catalog check/explain` passa a aceitar UDF sem pacote no parse, como o `validar`. A exceção de funções auditadas do `medir` reclassifica o SQL com as auditadas trocadas por `NVL(`: qualquer outra função (sem pacote, entre aspas, `TABLE(fn)`) mantém o bloqueio, e literal `q'...'` deixa de fechar a exceção por precaução.
- **`decidir_revisao_sql.sem_ponto_e_virgula`:** usa o texto de guarda do catálogo, que trata `q'[...]'`. `;` dentro desse literal mandava reverter uma reescrita válida.
- **DML de pontos de controle (`dml_alterar_grupo_de_programacao_pontos_de_controle.sql`):** `FLUXO` e `FLUXOGRUPO` voltaram a ser `INNER JOIN` no `SELECT` e no `UPDATE`. O `LEFT JOIN` da edição ampliava em silêncio o escopo do `UPDATE` para pontos sem fluxo ou sem grupo, e os joins viraram filtros de existência documentados. As colunas novas do `SELECT` de conferência foram mantidas. Conferido no Oracle em 19/10/2026: 187 linhas no escopo, igual à versão anterior.
- **`validar_partes_oracle`:** usa o `_guard_texto` do `validar_sql_oracle` (saída inteira, para ler o veredito) e saiu da allowlist de `subprocess` em `Tools/architecture-standard.rules.json`.

## [1.3.104] - 17/10/2026

Correção dos 23 achados da revisão stateless do diff `otimizacao/kpi-acervo-revisao` → `main`.

### Alterado (saída de SQL de produção)

- **SQL de produção só com tabelas indexadas:** nenhuma view (`VW_*`) nem função de pacote nova; as que existiam saíram com paridade medida no Oracle em 17/10/2026.
  - **Receitas Bloqueadas (RB-01):** `VW_SIS_SENHA_USUARIO` → `CRISTAL` (571 de 571 usuários, 0 diferenças) e `VW_LAC_RECPRD_RECLAB` → as tabelas da view, com `LISTAGG` ordenado por `ROWID` de `RECEITAS_ALTERAR` no lugar de `OPTSTRAGGR` (944 de 944 gráficos iguais). Equivalência total contra o HEAD: 31 de 31 linhas, mediana 49,8 → 50,7 ms. **Mudança de saída já presente na v2:** sem o `INNER JOIN UP_ORDEM_MVTO` redundante a consulta deixou de repetir linhas — contra o `main`, 167 → 31 linhas, mesmo conjunto distinto, 829 → 54 ms. Cabeçalho sem a afirmação "58.7% MAIS RÁPIDA".
  - **Montagem de Terceirizados (MT-02):** `VW_ESP_PESO_PADRAO` → `PESO_PADRAO_PECA`/`ENG_PRODG_ACABADO` (228 de 228 reduzidos iguais), `VW_ENU_STATUS_OB_FASES` → `XX2_ENUMERATES`/`XX2_ENUMITEM` (os 5 status presentes em `OB_FASES`, 0 diferenças), `PKGBENF0001.FNC_RETORNA_ULT_CONF_OB` → fase confirmada (4) pelo fim da UP (`UNIDADE_PROGRAMACAO.DTTEMPOFINAL`) e fases 2 e 3 por `TEMPO_*_CONFIR` em minutos desde 01/01/1996 (760 de 760 OBs abertas iguais a `VW_BNF_OBMONTADA.DATA_ULT_CONF`, que chama a função), `OPTSTRAGGR` → `LISTAGG(..., ',')` e `OPTSTRAGGRSEMVIRGULA` → `LISTAGG(..., '')` em ordem de `ROWID` (separador e ordem conferidos contra `VW_LAC_RECPRD_RECLAB` e `VW_ESP_ETQ_MALHARIA`: 944 de 944 e 261 de 261). Hoje nenhuma OB do relatório tem mais de uma NF e todas as observações têm uma linha, então a saída não muda. Pedido e item do cliente saem sempre da mesma fonte e da mesma linha (764 OBs, 0 diferenças). Mediana 1.525 ms, 102 linhas.
  - **Receitas Emitidas (RE-03):** `VW_BNF_FASEATUALOB` → fase atual de `OB_FASES` pela regra da função do ERP (status 0 a 3; 759 de 759 OBs iguais à view) e `FNC_ESP_REC_PES` (que lê `VW_ESP_OB_REC_PES`, sem acesso para a conta de leitura) → existe item de `MOVTO_RECEITA` da fase 40 com quantidade pesada (27 de 27, 49 de 49 e 53 de 53 OBs iguais nas três views que chamam a função; nenhum caso nulo). Equivalência total contra o HEAD com a view: 27 de 27 linhas. Mediana 705 ms.
  - **OBs Restrição Branco (ORB-07):** `VW_EXC_OB_PROD_CLASS_COR` → as tabelas da view, no SQL de produção e no de diagnóstico (504 de 504 OBs com a mesma classificação; diagnóstico 5 de 5 linhas).
  - **OBs Paradas Fase (OBP-04):** fase atual pela regra do ERP (menor sequência com status 0 a 3, senão a última; 759 de 759 OBs iguais a `VW_BNF_FASEATUALOB`); a saída é idêntica ao HEAD (242 de 242 linhas, mediana 94 → 176 ms pela subconsulta da UP). A regra 1 a 3 do `REGRAS_NEGOCIO.md` batia com só 108 de 759, e o documento foi corrigido. Descrição do status por `XX2_ENUMITEM` (4 = `CONFIRMADA`; 5 e 6 deixam de sair nulos) e última confirmação pela regra da função (760 de 760 iguais a `VW_BNF_OBMONTADA`).
- **Trava:** `Orchestrator/tests/test_sql_producao_so_tabelas_unit.py` reprova SQL de produção (automações e templates do Beneficiamento) que use `VW_*`, função de pacote, `FNC_*` ou `OPTSTRAGG*` fora de comentário.
- **Catálogo de consultas:** `CATALOGO_QUERIES.md` regenerado (os fechamentos de químicos tinham sido renomeados com prefixo `pcp_` sem regenerar).

### Alterado

- **`medir_sql_oracle.py`:** `--aceitar-funcoes-somente-leitura <PRIVILEGIOS_JSON>` foi substituído por `--aceitar-funcoes-auditadas`, que só libera a execução quando toda chamada qualificada do SQL está em `Tools/oracle/funcoes_auditadas.json` com evidência de auditoria. Privilégio do usuário não prova leitura: a função roda como o dono (`AUTHID DEFINER`) e pode gravar em transação autônoma. A allowlist começa vazia (o corpo do `PKGBENF0001` não é legível pela conta de leitura).
- **Workflow `revisao-sql-producao-oracle`:** decisão por regra fixa lida dos JSONs de evidência por `Tools/oracle/decidir_revisao_sql.py`; o passo Aplicar só reverte quando o script confirma (`--exigir reverter_head`). A correção aprovada é avaliada antes da paridade (antes era inalcançável).
- **MCP Oracle:** queda de uma conexão descarta só ela (`pool.drop`), sem fechar o pool; `close()` usa `force=True`; falha ao criar o pool tenta de novo após 300 s; `tools/call` sem `id` não é executado nem respondido; `describe_table` usa `ALL_TAB_COLUMNS`; sem caminho padrão do Client 12.2 (Thick exige `ORACLE_CLIENT_LIB_DIR`).
- **`oracle_extract`/`oracle_client`:** no modo auto (Thin) `ORACLE_CLIENT_LIB_DIR` deixa de ser obrigatório; sem host no DSN não há IP fixo de fallback nem sondagem; `ORACLE_DRIVER_MODE=thick` depois de conexão Thin falha com a orientação de reinício; `_ajustar_lote_por_wan` virou `_registrar_saude_wan`; `aplicar_metadados_oci` mudou para `oracle_client`.
- **Prazo de consulta:** `oracle_session.call_timeout_aplicado` e `query_deadline` são a fonte única de `call_timeout` (sempre zerado ao sair), usada por `call_deadline` e pelo runner do Beneficiamento. O `;` final seguido de comentário `/* */` também é removido antes do `FETCH FIRST`.
- **PowerShell:** resolução do endpoint Oracle saiu de `Lib-Logging.psm1` para o novo `lib/Lib-OracleEndpoint.psm1`; leitura de uma chave do `.env` em `Lib-Config.psm1` (`Get-EnvFileValue`). Alias fora do `tnsnames.ora` não vira mais host EZ Connect (dava `Oracle Off` falso) e alias com sufixo de domínio (`.WORLD`) é aceito.
- **Worker:** `get_worker_max_concurrency` mudou para `app/runtime.py`; valor inválido de `WORKER_MAX_CONCURRENCY` emite evento JSON `config.invalid` no stderr e sai com código 78.

### Corrigido (revisão do PR 77)

- **MCP Oracle, segurança:** `execute_sql` roda a `consulta_verificacao` do guard (`ALL_OBJECTS`/`ALL_SYNONYMS`) antes do SQL do usuário e recusa a consulta que cita função, pacote, procedimento ou tipo. Função chamada sem parênteses (`SELECT PKG.FN FROM DUAL`) passava no guard e executava. Acima de 500 nomes, ou se a verificação falhar, a consulta é recusada (fail-closed).
- **MCP Oracle:** o stdin é lido em UTF-8 (no Windows o pipe ficava em cp1252 e corrompia os acentos do SQL); no modo auto, uma conexão de sondagem decide Thin ou Thick antes do `create_pool`, porque em Thin o DPY-3015 só aparecia no `acquire()`, com o modo já fixado; conexão do pool que caiu ou estourou o prazo é descartada em todas as ferramentas, não devolvida; `;` final é removido antes de validar e executar; o lote de busca cabe a linha extra do truncamento.
- **`validar_sql_oracle.py`:** com exit 3 do guard, só função customizada (`classe` = `chamada_funcao`) vai a parse. DDL, DML, PL/SQL e transação bloqueiam: o parse de DDL executa o DDL com commit implícito.
- **`medir_sql_oracle.py`:** a exceção de funções auditadas não se aplica a SQL com identificador entre aspas ou literal `q'...'`, que a extração de chamadas não interpreta.
- **Prazo de consulta:** `query_deadline` sinaliza o estouro do `call_timeout` nativo (DPY-4024/DPI-1067), e o runner do Beneficiamento o converte em `TimeoutError`. `apply_call_timeout`, sem uso, saiu de `oracle_session`.
- **`oracle_extract`:** a sondagem TCP da rota WAN roda uma vez por processo e por (host, porta), não a cada `fetch_all`.
- **SQL de produção:** em MT-02 as linhas de `OBSERVACAO` são concatenadas na ordem de `UN_TEMP` (a sequência da linha, índice `OBSER_IND_CODIGO_SEQORACLE`), não de `ROWID`, que não garante essa ordem; hoje toda observação do relatório tem uma linha, então a saída não muda. Em OBP-04 e MT-02 o enumerado de status usa `LIKE 'TOBFASESSTATUS%'`, o mesmo filtro da antiga `VW_ENU_STATUS_OB_FASES` (antes era `=`); no MT-02 a subconsulta escalar usa `MAX` para não voltar mais de uma linha.
- **Pre-flight (`Lib-Logging.psm1`):** `ORACLE_CONNECT_STRING` do `.env` é lido por `Get-EnvFileValue`, sem aspas nem comentário inline; `-OracleHost` com host simples é testado na porta 1521; `//host:porta/servico` não gera mais o aviso falso de host não configurado.

## [1.3.103] - 16/10/2026

### Adicionado

- **Servidor MCP Oracle somente leitura** (`Tools/oracle/mcp_server.py`, registrado em `.mcp.json`): ferramentas `execute_sql`, `get_query_plan`, `list_tables`, `describe_table` e `check_connection`, com o `guard_sql` em modo fail-closed, SessionPool com fallback para conexão dedicada, prazo por chamada (`call_deadline`) e identificação da sessão em `V$SESSION`. Mensagem JSON-RPC sem `id` é notificação e nunca recebe resposta. Testes em `test_oracle_mcp_caracterizacao_unit.py`, `test_oracle_mcp_dual_mode_unit.py` e `test_oracle_mcp_robustez_unit.py`.
- **Conexão Oracle adaptativa** (`lib/python/oracle_client.connect_adaptive`): `ORACLE_DRIVER_MODE=auto` (padrão) abre em Thin Mode e só ativa o Thick Mode quando o servidor exige o verificador legado (DPY-3015); `thick` força o Thick Mode (rollback sem deploy). A variável entra na allowlist de `subprocess_env.py`. Falha real ao iniciar o Oracle Client passa a ser propagada; caminho de cliente vazio vira `None`.
- **`Tools/oracle/Test-Porta1521.ps1`** (varredura da porta 1521 em lotes de 256 sockets; exit 2 para parâmetro inválido) e **`Tools/oracle/Install-InstantClient19c.ps1`** (exige `-ExpectedSha256`, salvo `-SkipHashCheck` explícito; o backup do `.env` fica com ACL só do usuário atual).
- **`test_sql_cost_regression.py`:** EXPLAIN PLAN real dos SQLs de produção, só com `ORACLE_EXPLAIN_REAL=1` (o `.env` local aponta para o dbprd).
- **`medir_sql_oracle.py`:** passa a aceitar `--aceitar-funcoes-somente-leitura <PRIVILEGIOS_JSON>`, exceção auditável ao guard para SQL que só chama função de pacote. A evidência de privilégios é lida e recusada se trouxer privilégio de escrita em objeto, privilégio de sistema `ANY` ou role além de `CONNECT` e `RESOURCE` (a consulta não expande o conteúdo de roles).
- **Workflows `auditoria-acervo-queries` e `revisao-sql-producao-oracle`** (`.claude/workflows/`): o primeiro exige `args.data` (DD-MM-YYYY) e `args.repo` e casa o escopo de cada achado por caminho normalizado (barras, prefixo da raiz, forma Unicode), para que achado de produção não perca a severidade crítica nem o veto a patch; o segundo restaura o HEAD com `git restore --source=HEAD`, nunca de cópia em disco.

### Alterado

- **SQL de produção** (revisão de 14/10/2026): Receitas Bloqueadas v2, Obs Paradas Fase v2 e Montagem de Terceirizados versão D. Na Obs Paradas Fase, `TO_DATE(EXPEDIREM, 'YYYYMMDD')` continua sem `DEFAULT NULL ON CONVERSION ERROR`: data inválida falha alto, como no HEAD.
- **`fetch_all`:** identifica a sessão em `V$SESSION`, sincroniza `arraysize` e `prefetchrows` com o lote pedido e registra a saúde da rota WAN (1 conexão TCP de teste, antes de conectar, com o nome resolvido uma vez; alias TNS sem `ORACLE_HOST` não é medido). O lote nunca é reduzido pela telemetria: em link lento isso só multiplicaria os round-trips. A conexão não usa `retry_count` do driver: com o banco fora do ar o connect para em ~15 s e o retry de quem chama decide. DSN vazio (`ORACLE_CONNECT_STRING=` ou `force_dsn=""`) passa a ser recusado na resolução de credenciais, com erro registrado.
- **Beneficiamento:** o watchdog de tempo total é armado em toda tentativa, também quando `call_timeout` está disponível (o metadado `oracle_watchdog_applied` passa a ser sempre verdadeiro); o `call_timeout` de cada tentativa é limitado ao orçamento restante. O limite de linhas usa `FETCH FIRST n ROWS ONLY`.
- **`WORKER_MAX_CONCURRENCY`:** lido por `constants.get_worker_max_concurrency()`, que recusa valor não inteiro ou menor que 1 (antes `0` era aceito). O worker não sobe com valor inválido; o diagnóstico registra um finding de erro e a rota de versão segue respondendo com o padrão (4).
- **Retenção de backups:** só remove arquivos `automacoes_backup_YYYYMMDD_HHMMSS.db` (cópias manuais na pasta `Backups` são preservadas) e falha ao remover vira aviso.
- **Guard SQL nas ferramentas de `Tools/oracle`:** `validar_sql_oracle` e `medir_sql_oracle` passam a classificar exatamente o texto executado (o SQL normalizado, enviado ao guard pela entrada padrão), e não o arquivo bruto. Os subcomandos online do `oracle_catalog.py` passam também pelo guard canônico; `check` e `explain`, que não executam a consulta, aceitam chamada de função de pacote (nível só-parse), e `distinct`/`sample` a recusam.
- **Pré-check Oracle (`lib/Lib-Logging.psm1`):** `Test-AutomationPreFlight` deixa de fazer ping (ICMP) no alias do `tnsnames.ora`, que dava `WARN: Oracle (dbprd) Off` falso. Passa a resolver o alias (`Resolve-OracleEndpoint`) e medir a porta TCP real (`Test-OracleTcpEndpoint`). O exit code não muda: esse aviso nunca bloqueou a execução.
- **Beneficiamento, `runner.py --oracle-timeout-ms`:** recusa valor menor ou igual a zero (antes `0` desligava o prazo por chamada).
- **`fac_faltas_e_sobras_faccao.sql`:** escopo restrito ao depósito 95, às máscaras MCP/MCR, à categoria de fornecedor 1 e sem item acabado `BNT`. Validada manualmente no Oracle pelo responsável e revalidada pelo validador em 16/10/2026 (`validacao_status.json` e catálogo atualizados, `status: validated`).

## [1.3.102] - 09/10/2026

### Adicionado

- **13 consultas da malharia no acervo** (`docs/oracle-schema/consultas/03_malharia_teares/`): `mal_agulhas_por_tonelada`, `mal_calendario_producao_diaria`, `mal_disponibilidade_por_maquina`, `mal_eficiencia_teorico_vs_realizado`, `mal_oee_aproximado_grupo`, `mal_paradas_categoria_mes`, `mal_paradas_longas_eventos`, `mal_pareto_paradas_internas`, `mal_producao_malha_por_maquina_mes`, `mal_proporcao_corretiva_maquina`, `mal_qualidade_registro_paradas`, `mal_quebra_agulha_mes` e `mal_scorecard_maquina_12m`. Pelo `validacao_status.json` final (09/10/2026), 11 estão `validated` no Oracle (validador 2.2.0) e 2 estão inconclusivas (`parse_ok_smoke_error` com `network_inconclusive`): `mal_calendario_producao_diaria` e `mal_scorecard_maquina_12m`. As duas executam em cerca de 7 a 9 s, e a rede desta máquina cortou a sessão em cerca de 10 s em todas as 15 tentativas da última rodada. O conjunto de inconclusivas oscilou entre rodadas (de 3 a 6 consultas, e `teorico`, `oee`, `paradas_longas` e `producao_malha` acabaram validando), e a investigação de 09/10 mediu o mesmo plano e o mesmo tempo antes e depois das edições. As duas precisam de nova validação com a rede estável. No acervo inteiro, 210 de 212 consultas estão `validated`. O acervo passa a ter 226 `.sql` em 13 pastas (213 no 1.3.101, mais estas 13).
- **Testes do retry do validador** em `Orchestrator/tests/test_validar_sql_oracle_retry_unit.py` (11 casos, sem Oracle): sucesso na primeira tentativa, queda com espera crescente, esgotamento de tentativas, ORA-00942 sem retry, timeout de conexão e de execução sem retry, `attempts=1` sem espera e limite de `--attempts`.
- **`lib/scripts/aplicar-patches.js`**, que substitui o `patch-package` no `postinstall` do `lib/`: aplicador de patches em Node, sem dependências e idempotente, que confere o contexto, rejeita caminhos fora da raiz, preserva o EOL do arquivo e só grava depois de calcular todos os arquivos. Lê o alvo como UTF-8 estrito, rejeita linha além da contagem do `@@` e reconhece hunk já aplicado no ponto do hunk (idempotência; contexto divergente ali é erro). Aplica `lib/patches/*.patch` (hoje, o de `whatsapp-web.js` 1.34.7; o resultado é idêntico byte a byte ao arquivo em produção). Testes em `lib/tests/aplicar-patches.test.js`.
- **Fork vendorizado do `extract-zip`** em `lib/vendor/extract-zip` (versão `2.0.2-automacoes.1`, licença BSD-2-Clause original preservada), com a correção de CVE-2026-19693 e CVE-2026-56876: rejeita alvo de symlink absoluto ou que sai do diretório de extração, destino que já é symlink (ataque de duas entradas com o mesmo nome) e comparação de prefixo sem separador. A contenção é conferida antes do `mkdir`, no ancestral existente mais próximo: um `mkdir` recursivo seguiria junção ou symlink pré-existente para fora. O `extract-zip` 2.0.1 está abandonado (último commit em 2021) e não tem versão corrigida. `lib/package.json` aponta para o fork por `overrides` (`file:../../../vendor/extract-zip`, relativo ao pacote dependente `@puppeteer/browsers`) e `lib/.npmrc` define `install-links=true`. Testes em `lib/tests/extract-zip-vendor.test.js` (19 casos, 4 deles de symlink real: rodam em Linux, no Windows com Modo de Desenvolvedor e em CI; sem o privilégio no Windows pulam com motivo, e com a variável `CI` definida reprovam; se o fork não carrega, cada caso reprova, salvo com `EXTRACT_ZIP_PULAR_SEM_MODULO=1`) e guarda de dependências em `lib/tests/lib-dependencias.test.js` (5 casos: sem `patch-package`, fork resolvido no lock, `whatsapp-web.js` 1.34.7 e `basic-ftp` 6.2.1 ou superior).
- **Testes e helpers novos:** `Orchestrator/tests/carregadores_modulos.py` (carregamento de módulos por caminho, que consolida os `_carregar`, `_load_module` e `_priv` duplicados em 6 testes; o teste novo `test_validar_sql_oracle_retry_unit.py` também o importa, e `test_tools_guard_sql_unit.py` mantém helper próprio, que além de carregar põe `Tools/oracle` no `sys.path`); `Orchestrator/tests/test_beneficiamento_sql_regras_unit.py` (aplica `validate_static_sql` aos templates do Beneficiamento); teste de log da falha de leitura em `test_automations_ide.py`; no Dashboard, `BaselineAnnunciators.tsx`, `lib/keyboard.ts` e 10 testes novos.

### Alterado

- **Validador SQL Oracle (`Tools/oracle/validar_sql_oracle.py`) 2.1.0 para 2.2.0:** timeout padrão de 20 s para 120 s, por tentativa (pior caso por arquivo: 5 x 125 s + 50 s de espera = 675 s, sem teto global da rodada). Queda de sessão é repetida com conexão nova, até 5 tentativas (`--attempts`), com espera de 5 s x número da tentativa. Timeout de conexão ou de execução sem marcador de queda não é repetido. Quando a queda esgota as tentativas, a evidência marca `network_inconclusive`, para separar falha de rede de reprovação do SQL.
- **Evidência do validador:** `gerar_catalogo_sql.py --evidencia` passa a gravar `attempts` (quando presente) e `network_inconclusive` (só quando verdadeiro) em `validacao_status.json`. Rótulos e colunas do catálogo não mudam.
- **Revalidação de 08/10 e 09/10/2026 (validador 2.2.0):** toda consulta do acervo cujo conteúdo mudou foi revalidada no Oracle pelo validador, e a evidência foi mesclada pelas ferramentas (`validacao_status.json`, `CATALOGO_QUERIES.md` e `core-graph.json` regenerados, nunca editados à mão). No estado final, o hash de todos os `.sql` bate com o registrado (`gerar_catalogo_sql.py --check` e `gerar_core_graph.py --check --include-untracked` passam) e só as 2 consultas da malharia citadas acima (`mal_calendario_producao_diaria` e `mal_scorecard_maquina_12m`) seguem inconclusivas por queda de rede; as demais consultas alteradas (`mal_disponibilidade_por_maquina`, `mal_eficiencia_teorico_vs_realizado`, `mal_oee_aproximado_grupo`, `mal_paradas_longas_eventos`, `mal_pareto_paradas_internas`, `mal_producao_malha_por_maquina_mes`, `mal_proporcao_corretiva_maquina`, `mal_conferencia_ob_montada_teares_e_lotes_alocados`, `mal_consulta_pecas_com_restricao_geradas_na_malharia_ultimos_60d`, `mal_eficiencia_ordens_em_aberto`, as três `mal_estoque_*`, as duas `mal_necessidade_*`, `mal_obs_lotes_teares_misturados`, `fia_fios_consumos_ficha_tecnica` e `qld_obs_montadas_fora_da_regra_de_separacao`) estão `validated`.
- **Cabeçalhos e comentários do acervo (sem mudar o SQL executável):** `mal_scorecard_maquina_12m` (data de referência = data de pesagem; indicadores diários = dias com pesagem); `mal_oee_aproximado_grupo` e `mal_disponibilidade_por_maquina` (turnos T1 e T2 de 8 h 29 min e T3 de 6 h 59 min, e não "3 turnos de 8 h"); as três `mal_estoque_*` (origem inexistente e regra do status de peça 0, 16 e 18); `mal_necessidade_balanco_faltas_sobras` e `mal_necessidade_critica_somente_faltas` (garantia de unicidade medida: soma original igual à deduplicada, razão 1,000000; 58 OBs e 39.076 kg ficam fora da demanda pelo filtro de pedido e cliente, a confirmar com a área); `mal_eficiencia_ordens_em_aberto` (garantia de chave; o fator 68% fixo não tem respaldo na seção 5.3); `mal_eficiencia_teorico_vs_realizado` (causa do antigo `parse_ok_smoke_error` = queda de rede, custo no bloco `PRODUCAO_MAQ_DIA`, produtos de `FICHA_RETILINEA` fora da meta). `mal_disponibilidade_por_maquina.sql` passou de CRLF para LF. O cabeçalho "ARQUIVO ORIGINAL" dos 182 `.sql` que o trazem foi documentado no `README.md` do acervo, com a contagem por categoria (133 para a pasta legada `Comandos SQL - CR`, 5 para `reference\` ou `SQL Reference\`, 5 marcados como referência histórica, 34 para arquivo-pai ausente do acervo e 5 sem arquivo de origem externo identificável: 2 autorreferências, 2 citações de objeto de dicionário ou baseline e 1 texto sem arquivo), e não foi reescrito em massa: o hash do SQL cobre os comentários e cada edição invalidaria a validação.
- **`REGRAS_NEGOCIO.md`:** seção 5 nova, auditada contra o Oracle antes do commit (26 afirmações corrigidas: turnos, peso médio, faixa de RPM, parâmetros da filial, MLC15 contra MLC08, filhas de reagrupamento com status 18 em 256 de 458, entre outras). A seção 5 traz a regra da chave `(SETOR, GRUPO)` de `GRUPO_MAQUINAS`, o estoque por status (5.10, foto de 08/10/2026) e as decisões de negócio em aberto (5.11: status 18 e estoque, meta de 68% fixo contra o percentual do produto, `FICHA_RETILINEA` na meta, `FINALIDADE` 8, 58 OBs fora da demanda, peças internas sem ordem de malha, setor da ficha de fio, agregado por grupo do OEE). O mapeamento de `OB_FASES.DESTINO_RECEITA` para `SGTPRD.DESTINO` fica na seção 3, e a causa do vazio de `mal_consulta_pecas...` na seção 4.
- **Consultas novas da malharia:** os cabeçalhos das 13 trazem `GRÃO` e `TIPO`. Em `mal_proporcao_corretiva_maquina`, `MTTR_MIN` virou `MIN_MEDIO_PARADA_CORRETIVA`, que é duração registrada por evento de corretiva e não tempo de reparo (as paradas não têm vínculo com ordem de manutenção).
- **`mal_estoque_por_agulhas_tear`, `mal_estoque_por_lote_produto` e `mal_estoque_por_tear_maquina`:** o filtro de finalidade passa de `FINALIDADE = 1` para `FINALIDADE IN (1, 8)`, a convenção do acervo para "sem restrição" (como em `mal_necessidade_balanco_faltas_sobras.sql`). Não muda o resultado hoje: zero peças com FINALIDADE 8 nos escopos medidos em 09/10/2026.
- **Lockfiles e dependências npm:** o `package-lock.json` da raiz perdeu `eslint@10.6.0` e a cadeia dele (69 pacotes no total) (o `package.json` raiz não declara dependências desde `f84a98c`); o do Dashboard recebeu `brace-expansion`, `source-map-js`, `undici` 7.30.0 e `vitest` e `@vitest/coverage-v8` 4.1.11 (specs do `package.json` mantidas em `^4.1.10`); o do `lib` perdeu `patch-package` e toda a sua cadeia (44 entradas, incluindo `braces` e `micromatch`) e `qrcode-terminal` (declarada e nunca importada), e passou a ter `basic-ftp` 6.2.1, `brace-expansion` 2.1.7, `ip-address` 10.7.3 e o fork do `extract-zip`. No `lib/package.json`, o `postinstall` passa a ser `node scripts/aplicar-patches.js`. `whatsapp-web.js` segue exatamente em 1.34.7 e nenhuma dependência de runtime mudou de major.
- **Gates da rodada (09/10/2026, estado final):** `pytest` 1403 passed e 3 skipped; Dashboard com `typecheck`, `lint` e 226 testes; `lib` em cópia limpa com `npm ci`: `npm test` com 242 testes, 238 passando e 4 pulados (symlink real, só em Linux/CI), cobertura acima do gate de 90% e `npm audit` com 0 vulnerabilidades; Pester do `lib` 313 passados e 0 pulados; `ValidarAutomacoes.ps1 -OnlyGovernance` verde; `ruff` 0.16.6 (a versão do CI) sem achados no escopo do CI; os três locks Python resolvem com `pip install --dry-run --require-hashes`.

### Corrigido

- **Joins de `GRUPO_MAQUINAS` só por `GRUPO` (a chave única é `(SETOR, GRUPO)`; os grupos 0G020 e 0G021 existem nos setores 4 e 7):** `mal_estoque_por_agulhas_tear` contava 30 linhas para 21 peças reais (com um bucket fantasma de 0 agulhas); `mal_conferencia_ob_montada_teares_e_lotes_alocados` duplicava a OB 190112 (60 em vez de 30 peças; 1.247,22 em vez de 623,61 kg); `fia_fios_consumos_ficha_tecnica` devolvia 597 linhas em vez de 554 (a ficha de fio não tem setor, então para 0G020 e 0G021 a descrição traz as duas, dos setores 4 e 7: decisão de negócio em aberto); `qld_obs_montadas_fora_da_regra_de_separacao` e `mal_obs_lotes_teares_misturados` tinham o defeito latente na subconsulta GRP (95 em vez de 87 linhas), sem mudar a saída atual (40 e 27 linhas idênticas). Os demais joins do acervo e o template de produção do Beneficiamento já usam `SETOR` (conferido: 19.653 linhas com e sem `SETOR`).
- **`mal_consulta_pecas_com_restricao_geradas_na_malharia_ultimos_60d` devolvia sempre 0 linhas:** `CODIGO_REGISTRO = 2` com `INNER JOIN GERAPECACRU` nunca casa (o registro 2 não tem linha em `GERAPECACRU`; o registro 1 tem 7.521 peças restritas em 30 dias). Reescrita sobre o registro 1, com a base por ordem de malha, `FINALIDADE NOT IN (1, 8)` como no resto do acervo, sem o teto de 100 linhas (que escondia 98% do resultado) e com a janela de 60 dias que o nome promete: 6.396 linhas em 30 dias e 11.725 em 60 (fotos de 08/10/2026), em cerca de 9 s.
- **`mal_obs_lotes_teares_misturados` e `qld_obs_montadas_fora_da_regra_de_separacao`:** o `DECODE` de `TP_ORDEM` mandava os valores 3 e 10 de `DESTINO_RECEITA` para o default `0` (já no HEAD, nos dois arquivos). Agora segue o cadastro `SGTPRD.DESTINO` (1 Produção, 2 Reprocesso, 3 Limpeza de máquina, 4 Reclassificação, 10 Consumo, 0 e NULO como "Sem destino cadastrado" e os demais como "Não mapeado"). Em `mal_obs_lotes_teares_misturados`, os rótulos `'Produo'` e `'Reclassificao'` também estavam sem acento: na comparação de 09/10/2026 com o HEAD (23 linhas nos dois, com o mesmo conjunto de OBs), a saída muda só nessa grafia (`'Produo'` para `'Produção'`). Em `qld_obs_montadas_fora_da_regra_de_separacao`, os rótulos já estavam certos e a saída é byte a byte igual à do HEAD (só `'Produção'` e `'Reclassificação'`). A divergência de 0 e NULO com `GRUPO_DESTINO.TIPO_DESTINO` (Produção Normal em `bnf_maiores_producoes_tingimento`) segue pendente: `REGRAS_NEGOCIO.md`, seção 4, item 10.
- **Validador SQL e evidência:** o comentário de `DEFAULT_TIMEOUT` passa a dizer que o prazo é por tentativa e registra o pior caso (675 s por arquivo); `_merge_evidence` grava `attempts` e `network_inconclusive`, e um teste garante que o rótulo do catálogo não muda com esses campos.
- **Registro de `mal_eficiencia_teorico_vs_realizado`:** a causa do `parse_ok_smoke_error` anterior foi queda de sessão de rede, não custo do SQL; na revalidação final de 09/10/2026 ele ficou `validated` (execução de cerca de 8,6 s). O `--check` do catálogo e do `core-graph.json` e o gate `test_catalogo_de_consultas_do_repositorio_esta_em_dia` passam no estado final.
- **Allowlist `python_sqlite_allowlist`** (`Tools/architecture-standard.rules.json`): a entrada de `contracts/_queries.py` saiu, porque o bloco legado que usava `sqlite3` foi removido do arquivo.
- **`snapshots/populate_mock_historico.py` gravava no banco histórico de produção por padrão:** agora exige `BENEFICIAMENTO_HISTORICO_DB` apontando para outro arquivo e recusa o banco de produção.
- **Falha de leitura silenciosa** em `Orchestrator/app/routers/automation_ide.py`: o `except OSError: pass` agora registra o nome do arquivo gerenciado e o tipo do erro (sem caminho absoluto), com teste.
- **Documentação:** link quebrado no README da Produção, períodos e `*.profile.json` descontinuados no mesmo README, caminho de `runner.py` em `docs/logging-standard.md` (`src/runner.py` → `src/beneficiamento/runner.py`, em `Produção Beneficimento/`), comentário "6 skills" do `.gitignore` (são 7), campo `main` inexistente em `Receitas Bloqueadas/package.json` e anti-padrão do join sem `SETOR` na skill `oracle-sql-patterns`. Em consultas novas da malharia: teórico (`mal_oee_aproximado_grupo` e `mal_eficiencia_teorico_vs_realizado`) passa a ser NULL quando `AGULHAS`, `PONTOS_GRAMA_RAPORT`, `CONES` ou `TITULO` é nulo ou menor ou igual a zero, ou `RPM` é nulo ou menor ou igual a zero (hoje nenhum dos 303 produtos de `FICHA_MALHA` é afetado e a saída é idêntica); `NULLS LAST` nos rankings de `mal_pareto_paradas_internas` e `mal_proporcao_corretiva_maquina`; a contagem de paradas sem hora fica registrada no cabeçalho de `mal_disponibilidade_por_maquina` (0 hoje); o Pareto passa a "seguro com cautela" em `REGRAS_NEGOCIO.md` 5.7, porque o MLC07 (lançamento em lote) entra no ranking e lidera por margem pequena (20,1% contra 19,8% e 18,3%).
- **Setor 7 fora da disponibilidade e do OEE aproximado (09/10/2026):** `mal_disponibilidade_por_maquina` e o denominador de A em `mal_oee_aproximado_grupo` usam só o setor 4: os teares tipo 146 do setor 7 não têm parada registrada na janela e entravam com 100% de disponibilidade falsa. Em `mal_oee_aproximado_grupo`, o teórico NULL sai do numerador e do denominador de P (antes o numerador somava esses dias e o denominador não, e P ficava inflado).
- **`mal_eficiencia_teorico_vs_realizado` (09/10/2026):** o TEO passa a ter NULL explícito por fibra e por produto (produto com ficha completa mantém o teórico); N_MAQUINAS e paradas usam só o setor 4 (antes os teares do setor 7 diluíam `PCT_PARADA_GLOBAL`); o sinal é `FICHA_INCOMPLETA` em vez de `EQUILIBRADO` quando falta teórico ou previsão.
- **`mal_calendario_producao_diaria` (09/10/2026):** `PRODUCAO_PARCIAL` compara só as máquinas que produziram e têm meta no dia; antes comparava todas as produtivas, inclusive as sem meta.
- **`mal_paradas_categoria_mes` e `mal_proporcao_corretiva_maquina`:** MLC02 (manutenção preventiva, planejada) sai da manutenção por defeito e vira `0_MANUTENCAO_PREVENTIVA`; a proporção corretiva conta MLC02 à parte (`EVT_PREVENTIVA`).
- **`mal_paradas_longas_eventos`:** `PRODUCAO_DIA` lê pesagens a partir de 3 dias antes da janela (`D_INI_PESAGEM`), sem limite superior, porque a produção aparece pela data de pesagem, defasada, e uma parada que termina no mês corrente não pode ter a produção cortada.
- **`validate_static_sql` (Beneficiamento):** antes procurava `:dt_inicio` e `:dt_fim` em qualquer ponto do texto, então um bind só em comentário ou entre aspas passava. Agora conta só o SQL executável (fora de comentários e de literais) e exige o nome inteiro (`:dt_inicio_x` não conta).
- **Testes Pester do `lib` que se auto-ignoravam:** quatro testes de governança pulavam quando o TEMP estava em formato 8.3, o que dava falso verde; agora resolvem o caminho longo e sempre rodam.

### Removido

- **Código sem nenhum chamador** (provado por busca no repositório inteiro): `get_lib_path` (`runtime.py`), `get_last_execution_status_by_automation` (`metrics_queries.py`), o alias `_mark_task_as_failed` (`worker.py`), as constantes `ACTION_CODE_PURGE`, `ACTION_CODE_PAUSE_ALL` e `ACTION_CODE_RESUME_ALL`, a `_channels_to_csv` duplicada em `automation_preflight.py` (passa a importar a de `portfolio_manifest`), o bloco legado de 266 linhas de `contracts/_queries.py` (`obter_*_historico`), `file_sha256` e `file_mtime` (`snapshot_store.py`), `_wrap_text` (`generate_phase_cards.py`), `New-BatchExecId` (`ValidarAutomacoes.ps1`), `Test-TextNotContains` (`Test-SemanticGovernance.ps1`) e o campo descritivo `refresh_minutes` de `PeriodConfig` (nenhum código o lia, e o valor 2 do diário contradizia os 90 s reais).
- **Dashboard:** o wrapper `baselineTone`, 10 membros de `orchestratorApi` sem chamada (as rotas continuam no backend), 4 interfaces sem uso (`BeneficiamentoSeriesPoint`, `ExecutionLogsResponse`, `BeneficiamentoDashboard` e `BeneficiamentoPeriodPayload`) e o `export` de tipos e constantes sem importador externo. Duplicações extraídas: grade de anunciadores do baseline, handler de teclado, célula "Reproc. %" e `post`/`put` do cliente. O símbolo U+26A0 usado como indicador de status foi trocado pelo mecanismo de sinais do sistema.
- **`lib/`:** `patch-package`, `qrcode-terminal` e a cadeia `braces` e `micromatch`.
- **Arquivos sem nenhum consumidor** (provado por busca no repositório inteiro): `Produção Beneficimento/src/beneficiamento/overview_v1.py` (shim sem importador), `lib/whatsapp-hub-auth-config.json` (nenhum leitor) e `Produção Beneficimento/snapshots/latest/manifest.json` (sem leitor nem gerador, e já desatualizado em relação ao runbook). A exceção do `manifest.json` no `.gitignore` e as citações em `CONTEXT.md` e nos `README.md` saíram junto.

### Segurança

- **npm: `npm audit` zerado nos três projetos** (validado em cópia limpa com `npm ci`): raiz de 1 high para 0, Dashboard de 3 high e 3 moderate para 0, `lib` de 12 high e 1 moderate para 0. No `lib`: a cadeia `braces` e `micromatch` (CVE-2026-93687, sem versão corrigida) saiu junto com o `patch-package`; o `extract-zip` (CVE-2026-19693 e CVE-2026-56876, abandonado e sem versão corrigida) foi substituído pelo fork vendorizado, o que também retirou a marcação de `whatsapp-web.js`, `puppeteer`, `puppeteer-core` e `@puppeteer/browsers`; o `basic-ftp` subiu para 6.2.1 (CVE-2026-41324, CVE-2026-44240 e CVE-2026-102990; o cliente FTP não é usado pelo projeto). O `npm audit` não avalia o fork local: a segurança dele depende dos testes de ataque de symlink e da revisão. **A produção só passa a usar isso depois de `npm ci` em `lib/` com o canal WhatsApp parado**: o `lib/node_modules` instalado nesta máquina ainda tem a árvore antiga.
- **urllib3 2.7.0 para 2.8.0** em `requirements.txt`, `requirements-dev.txt` e `requirements-test.txt`: corrige CVE-2026-97687, CVE-2026-97688 e CVE-2026-97689 (PYSEC-2026-4175/4176/4177), únicas vulnerabilidades do lock Python segundo o `pip-audit`. Só o bloco do `urllib3` mudou (versão e os dois hashes, do wheel `py3-none-any` e do sdist), editado à mão para não rodar `pip-compile` no Windows; os hashes foram conferidos com `pip download --require-hashes`, e o `pip-audit` dos três arquivos passou a não reportar vulnerabilidade. Os três locks resolvem com `pip install --dry-run --require-hashes`. O `.venv` local não foi sincronizado e segue em 2.7.0 até o próximo `pip install -r`.

## [1.3.101] - 07/10/2026

### Adicionado

- **Retry de sessão Oracle no runner do Beneficiamento (`oracle.execute_query`).** Queda de sessão (`DPY-4011`, `ORA-00028`) é tentada de novo com conexão nova, dentro de um orçamento de tempo total dividido entre as tentativas; erro de SQL, de credencial e estouro do orçamento falham na hora. Conexão com prazo (`_connect_within`) e watchdog de cancelamento quando o client Oracle 12.2 não suporta `call_timeout`. Pior caso por análise (não medido sob queda real): ~19 s de orçamento + até 5 s de `timer.join` = ~24 s, abaixo dos 45 s do Orchestrator. Testes: `test_beneficiamento_oracle_retry_unit.py`.
- **Acervo de consultas SQL em `docs/oracle-schema/consultas/`** (213 `.sql` em 13 pastas, catálogo gerado `CATALOGO_QUERIES.md`, `REGRAS_NEGOCIO.md`, evidência em `validacao_status.json`), ao lado do catálogo do schema. O SQL que o runner executa saiu do acervo e fica em `Produção Beneficimento/sql/templates/`; promover uma consulta do acervo a runtime é **mover**, nunca copiar. Só as consultas ✅ são referência canônica. Regra de agente nova: `.agents/rules/consultas-oracle.md`.
- **Ferramentas em `Tools/`:** `validar_sql_oracle.py`, `validar_partes_oracle.py`, `medir_sql_oracle.py`, `comparar_equivalencia.py`, `auditar_acervo_sql.py`, `gerar_catalogo_sql.py`, `gerar_core_graph.py` e o wrapper `guard_sql.py`. O caminho do acervo tem fonte única (`CONSULTAS_ROOT` em `validar_sql_oracle.py`).
- **`lib/python/oracle_session.py`: fonte única de queda de sessão e prazos Oracle.** `SESSION_DROP_MARKERS`/`is_session_drop`, `connect_within` (conexão com prazo), `cancel_after` (watchdog por timer) e `run_with_cancel` (thread + `cancel()`, com `abandoned` quando a thread não desenrola). Substitui a lista que morava no pacote do Beneficiamento (os validadores faziam `sys.path` em `Produção Beneficimento/src` para importá-la) e as quatro cópias do watchdog em `medir_sql_oracle`, `validar_sql_oracle`, `oracle_catalog` (usado também por `validar_partes_oracle`) e no runner. O pacote `beneficiamento.oracle` resolve `lib/python` sozinho; nos testes, o `pythonpath` do `pytest.ini`. Testes: `test_oracle_session_unit.py`.
- **Testes:** template de runtime existente em disco (`test_beneficiamento_sql_template_unit.py`), helpers do teste de regressão do PCP, guard/comando portável (`test_tools_guard_sql_unit.py`) e o catálogo de consultas como gate (`test_catalogo_de_consultas_do_repositorio_esta_em_dia`).

### Alterado

- **Lógica de negócio dos 5 endpoints saiu dos routers** (dívida registrada em `docs/architecture-standard.md`, auditoria de 08/09/2026): `delete_automation`, `start_automation`, `stop_execution`, `telemetry_start` e `telemetry_end` passam a delegar para `automation_repository.ensure_deletable` e `execution_runtime.prepare_manual_start`/`commit_or_conflict`/`terminate_execution`/`build_telemetry_execution`/`finish_telemetry_execution`. Erro de regra: `services/domain_errors.DomainRuleError` (`RequeueValidationError` herda dele); cálculo único de duração em `compute_duration_seconds`. Mensagens, status HTTP e ordem das checagens preservados; o router só traduz o erro, persiste e audita. Escritas ORM nos routers: 33 → 31 (todas escrita fina). Testes: `test_execution_lifecycle_services_unit.py` (19, validados por mutação).
- **Guard SQL: cadeia versionada.** Os validadores usam `Tools/guard_sql.py` (aceita CTE com lista de colunas) que delega ao guard canônico da skill `oracle-sql`; `ORACLE_SQL_GUARD` substitui a cadeia. Wrapper ou canônico ausente é erro de ferramenta (`SystemExit`), nunca `blocked_guard`.
- **CI:** `docs/oracle-schema/consultas` entra em ruff e bandit; `gerar_catalogo_sql.py --check` roda dentro do pytest (ver skill `ci-gates`).
- **Duas consultas sem `SELECT *`** (`est_posicao_acumulada_estoque_total`, `pcp_fechamento_mensal_beneficiamento`): colunas explícitas, exigência do pre-commit. A segunda foi revalidada no Oracle (guard + parse + 1 linha, ✅); a primeira não passa no smoke (sessão derrubada), igual antes da troca.
- **`Orchestrator/tools/` removido.** Só tinha `diagnostics.py`, CLI avulso sem chamador nem teste que o citasse, duplicado por `Infrastructure/Diagnose-Orchestrator.ps1`, `services/system_diagnostics.py` e `/api/system/health/full`, e fora dos gates de lint. Arquivado fora do repositório (`_tmp/arquivado/orchestrator-tools/`, local) e recuperável pelo histórico do git; a entrada `Orchestrator\tools\diagnostics.py` saiu da allowlist de sqlite de `architecture-standard.rules.json`. `Tools/` é o único diretório de ferramentas do repositório.
- **Ferramentas Oracle agrupadas em `Tools/oracle/`** (10 `.py`: catálogo, grafo, validadores, medição, equivalência, guard; ver `Tools/oracle/README.md`). `ROOT` das ferramentas passou a `parents[2]`; allowlists de `architecture-standard.rules.json`, testes, CI, skills e docs apontam para o novo caminho. As entradas antigas deste CHANGELOG citam `Tools/<nome>.py`.
- **`docs/` reagrupado em subpastas:** `docs/governanca/` (governança, segurança, mapa de criticidade, contratos, nomenclatura PowerShell), `docs/qualidade/` (estratégia e cobertura de testes, dashboard, padrão Playwright E2E, CI, baseline) e `docs/operacao/` (release, rollback do Orchestrator, fluxo de desenvolvimento). Ficaram na raiz de `docs/` os arquivos cujo caminho é contrato de hook/validador (`ai-native-context-monitor.md`, `architecture-standard.md`, `logging-standard.md`, `log-event.*`). Referências corrigidas nos scripts de governança, skills, regras e docs; entradas antigas deste CHANGELOG citam os caminhos da época.
- Evidência do validador grava o `command` relativo à raiz, sem caminho absoluto da máquina; saídas soltas vão em `Tools/evidencias/` (ignorada).
- **Custo de contexto dos agentes reduzido:** `docs/ai-native-context-monitor.md` de 95 KB para ~9 KB (histórico integral em `docs/historico/ai-native-context-monitor-ate-07-10-2026.md`); `oracle-sql-patterns` dividida em `SKILL.md` (10 KB) + `references/`; versões até `[1.3.69]` deste arquivo movidas para `docs/historico/CHANGELOG.md`.

### Corrigido

- **Revisão das ferramentas Oracle (07/10/2026).** `gerar_catalogo_sql.py` voltava `ModuleNotFoundError` fora do pytest; `oracle_catalog` repetia erro de SQL e não repetia `DPY-1001` (retry agora só por `is_session_drop`); `run_with_cancel` podia vazar conexão (corrida em `is_alive`) e deixava conexão atrasada executar sem prazo (`abandoned_event`); `comparar_equivalencia` reprovava comparação exata sem chaves/métricas; `--parse-only` gravava `smoke`; `explain_plan` ignorava `--timeout`; `--evidencia` antiga ou mais fraca rebaixava status; `--bind 0012` virava número; `guard_sql.py` lê `ORACLE_SQL_GUARD_CANONICAL` do `.env`; `validar_partes` não colapsa mais o SQL e grava comando portável. `/telemetry/end` tardio responde 409 mas anexa o log real (`[TELEMETRY_END_TARDIO]`) sem trocar o status.
- **`POST /api/executions/telemetry/end/{id}` sobrescrevia execução já finalizada** (por exemplo, FAILED pelo worker virava SUCCESS): agora responde 409 se a execução não está ativa.
- **`validar_sql_oracle.py` podia travar a rodada inteira:** a conexão não tinha prazo e o caminho só-parse (`guard` 3 ou sem `--execute`) rodava `cursor.parse` sem watchdog. Os dois passam a respeitar `--timeout` e gravam `status: timeout`. `medir_sql_oracle.py` também conecta com prazo e recusa arquivo com mais de uma instrução antes de abrir conexão.
- **`PERC_GRUPO` (template de runtime do Beneficiamento) na base 100 também no ramo sem kg/metros.** A `VW_PI_CBPAP02_PRODBENEF` usa `1 / COUNT` e todo consumidor divide por 100: um grupo de 2 OBs valia 0,5% para cada uma e quase zerava MIN_SETUP/MIN_PROCESSO. Medido em produção: 56 de 9135 grupos recentes (112 fases) caem nesse ramo; nenhuma linha da janela de setembro/2026. Evidência no cabeçalho do template.
- **Teste de regressão do PCP mensal falhava aberto.** `build_fixed_window_sql` voltava o SQL inalterado (com `SYSDATE`) se a CTE `JANELA` não casasse, e a comparação com a baseline era pulada com um aviso: o teste passava sem confrontar número algum. Agora aborta se não substituir (ou se apagaria outra CTE), competência divergente e resultado vazio reprovam, linha-base ausente deixa de causar exceção e a parte que consulta o Oracle de produção é opt-in (`BENEFICIAMENTO_LIVE_ORACLE=1`) e passa por `execute_query`. Validação de invariantes refatorada em helpers e comparada com a versão antiga em 400 mutações (resultado idêntico).
- **O gate de mypy/pylint não enxergava arquivos novos** (`Test-PythonGovernance.ps1` usa `git ls-files`): os `.py` novos de `Tools/` tinham 11 violações de ruff e erros de mypy/pylint que só apareceriam no CI.

## [1.3.100] - 07/10/2026

### Alterado

- **CI: `Orchestrator/tests`, `Orchestrator/migrations`, `Produção Beneficimento/snapshots` e `analise_producao_diaria_beneficiamento.py` entram em ruff e bandit.** As 72 violações foram zeradas antes (43 por autofix, o resto à mão ou com `noqa` justificado); `per-file-ignores` em `pyproject.toml` para `E402` (testes e `migrations/env.py`) e para migrações já aplicadas. Ver skill `ci-gates`.

## [1.3.99] - 03/10/2026

### Adicionado

- **`.claude/settings.json`: `SessionStart` e `permissions.ask`.** O `SessionStart` (`shell: bash`) chama `.claude/hooks/session-start.sh`, que só age com `CLAUDE_CODE_REMOTE=true`, então a máquina Windows não é afetada. O hook cria (ou recria, se o existente tiver Python < 3.12) `.venv` com Python 3.12 (os locks exigem ≥3.12, ex.: `numpy 2.5.1`), roda `npm ci --prefix Dashboard` só quando `node_modules` falta ou o lock é mais novo (o `npm install` podia reescrever `Dashboard/package-lock.json` e sujar a árvore), instala `ruff==0.16.6` como no CI, `pwsh` pelo repositório da Microsoft, o alias `powershell`→`pwsh` (que `Tools/ValidarAutomacoes.ps1` exige), o Pester 5.7.1 (via NuGet, porque o PSGallery pode estar bloqueado) e o PSScriptAnalyzer, que só existe no PSGallery: exige `www.powershellgallery.com` **e** `cdn.powershellgallery.com` nos domínios permitidos do ambiente (o `Install-Module` baixa o pacote pelo CDN); as instalações do `pwsh` e do Pester encadeiam com `&&` e só contam como sucesso com `Pester.psd1` presente, e a falha mostra o AVISO e limpa o diretório (em `( ... ) || echo` o `set -e` fica desligado e o AVISO nunca aparecia); sem eles vira aviso e o `Test-PowerShellGovernance` fica sem análise estática. Validado em Ubuntu 24.04: ~66 s na primeira vez, ~12 s depois. `permissions.ask` pede confirmação para `git reset --hard`, `git push --force`/`-f` e `git checkout --`, nas formas `Bash(...)` e `PowerShell(...)`: transforma em enforcement o que o `AGENTS.md § Governança de Git` só dizia em texto. Validado: JSON válido, 69 testes Pester (inclusive `Hooks-SensitiveWriteGuard`, que lê esse arquivo) e o hook executado de ponta a ponta.
- **`AGENTS.md § Modo de Trabalho`.** Contrato curto e comum aos agentes: continuar sem pedir quando o passo não depende do usuário; parar só antes de ação destrutiva, visível a terceiros ou fora do repositório; `TASKS.md` na raiz para tarefa longa; subagentes só para trabalho independente, com a evidência conferida; fechamento em três títulos (Bloqueado em mim, Alterado, Encontrado); marcar o que não foi confirmado. Vem da revisão de diretrizes (roteiro R3, R5–R8). Ganha ainda quatro regras: autorização permanente do dono para instalar dependências de análise e validação (fonte oficial, versão do lock ou do CI, escopo de venv, usuário ou contêiner; nunca fora do venv na máquina de produção; barreira de rede ou do classificador continua valendo), permissão ou ação negada é parada (não se refaz o resultado por outro caminho; conclui-se o que não depende dela, registra-se o bloqueio e pede-se a decisão), edição paralela só com `isolation: worktree` e escopos disjuntos, e uso do `diretrizes-verifier`.
- **`Dashboard/CLAUDE.md § Design — padrões a evitar`.** Cinco padrões a evitar na UI, ancorados em `tokens.css` (cor é sinal, sem gradiente decorativo salvo `.hazard`, sem emoji como ícone, IBM Plex self-hosted, tabela densa em vez de cards). Lista proposta como padrão, editável.
- **`Tools/Test-AgentGuidelines.ps1` + `lib/tests/Test-AgentGuidelines.Tests.ps1` (etapa 7 do `/preflight`).** Verifica o que é mecânico nas diretrizes: `CLAUDE.md` com até 200 linhas, ausência de pedidos permanentes de "pensar mais" ou "mostrar raciocínio" (listas fechadas, ignorando cercas de código e code spans), ausência de effort, `/fast` e `ultrathink` em arquivo de contexto (são ajustes de sessão do usuário), imports `@` que resolvem, `tools:` em todo subagente e `CLAUDE.local.md`/`TASKS.md` no `.gitignore`. Os 8 cenários do Pester foram reproduzidos contra o script com fixtures (conforme, 205 linhas, frase proibida, frase em cerca, `ultrathink`, import quebrado, subagente sem `tools`, `.gitignore` sem entrada) e o repositório real passa. O Pester 5.7.1 (versão do CI) também foi executado: 8/8 passam, e foi ele que pegou um bug do próprio teste (`$PSScriptRoot` é `lib/tests`, então um único `Split-Path -Parent` não chegava à raiz do repo). Fica fora do pre-commit (já tem 15 validações) e dentro do `/preflight`.
- **Subagente `diretrizes-verifier` (somente leitura: `Read, Grep, Glob`).** Confere, sem ver o processo de edição, se cada mudança em arquivo de diretriz tem motivo declarado, se nenhuma regra do projeto foi perdida e se a fonte única foi respeitada.
- **Alias `powershell` → `pwsh` no `session-start.sh`.** `Tools/ValidarAutomacoes.ps1` chama `powershell` (PS 5.1 do Windows); no Linux só há `pwsh`, e a etapa de skills do gate de governança, inclusive o hook `Stop`, falhava por ambiente. Com o alias, `ValidarAutomacoes.ps1 -OnlyGovernance -StagedOnly` termina com exit 0.
- **Gate `Test-AgentGuidelines.ps1` no CI (job `markdown`).** Roda quando o diff altera ou apaga um `.md` (output `has_deleted_md`, à parte do `changed_files_json`, que segue `ACMR` para os outros jobs), ou toca `.gitignore`, `.claude/agents/` ou `Tools/Test-AgentGuidelines.ps1`, depois do `Fix-MarkdownStyle -DryRun`, e reprova o PR se uma diretriz violar as regras (tamanho, frases de "pensar mais", effort em arquivo de contexto, import `@` quebrado, subagente sem `tools:`). Documentado em `.claude/skills/ci-gates/SKILL.md`. O `.gitignore` é gatilho porque o gate confere nele `CLAUDE.local.md` e `TASKS.md`; `.claude/agents/`, porque o gate exige `tools:`. Limitação: só a remoção de `.md` é detectada; apagar outro arquivo do gate não dispara o job.
- **`docs/governance-contracts.md § vários -Paths`.** Com `pwsh -File x.ps1 -Paths a,b` a lista chega como uma única string, os scripts de `Tools/` não a encontram em disco e aprovam com "nenhum arquivo para validar". Registrada a forma correta (`pwsh -Command "& ./Tools/x.ps1 -Paths 'a','b'"`) e o aviso para desconfiar dessa mensagem.

### Alterado

- **Os 4 subagentes revisores** passam a declarar `tools:` (`Read, Grep, Glob`; o `changelog-reviewer` acrescenta `Bash` para `git diff`): eram só de revisão, mas herdavam Edit e Write.
- **`.claude/settings.json`:** `permissions.ask` ganhou as formas `git * reset --hard*`, `git * push * --force*`, `git * push * -f` e `git * checkout -- *` (cobrem `git -C dir ...` e `git -c k=v ...`, que a forma curta não pegava), nas duas famílias `Bash(...)` e `PowerShell(...)`. Sintaxe confirmada em https://code.claude.com/docs/en/permissions (lida em 03/10/2026): `PowerShell(...)` tem o mesmo formato do `Bash(...)`, `*` vale em qualquer posição, a avaliação é deny, depois ask, depois allow. A mesma página diz que essas regras cobrem a forma usual de invocação e não são fronteira de segurança. Segunda leva: `git push * +*` (push forçado por refspec, ex.: `git push origin +main`), `git clean *-f*`, `git branch -D*`, `git restore .` e `git restore -- .` (e as formas `git * ...`), nas duas famílias; `git restore --staged` não é pego. Continua fora, porque regras não são fronteira de segurança: `git clean -n`/`-d` sem `-f` (inofensivo), `git branch -d -f`/`--delete --force`, `git restore <caminho>` e `git restore :/`, `git stash drop/clear`, `git reflog expire`, `git update-ref -d`, comandos por alias, `eval`/`bash -c`, scripts que chamam git e ferramentas não-Bash (ex.: API do GitHub). O plugin `claude-code-setup` saiu de `enabledPlugins` (nunca invocado, ~140 tokens por turno).
- **`Tools/Test-AgentGuidelines.ps1`: falsos positivos removidos.** `effort` só em contexto de configuração (`effort:`, `effort alto/high/max`, `--effort`, `/effort`; "best-effort" passa), `/fast` só como comando isolado ("api/fast" passa), pontuação final do alvo do import é descartada (`@docs/x.md.` resolve igual em Windows e Linux), `@escopo/pacote` sem extensão não é import (`@types/node`), `.claude/worktrees/` fica fora da varredura (o filtro usa o caminho relativo à raiz) e o `tools:` é lido dentro do frontmatter e exige valor. Um caso de teste por correção; os testes agora usam subdiretório novo por teste e resolvem o host do PowerShell por `(Get-Process -Id $PID).Path`.
- **`AGENTS.md § Modo de Trabalho`** deixa de prometer revisores somente leitura sem exceção: o `changelog-reviewer` tem `Bash` irrestrito (usado para `git diff`), então é somente leitura por instrução, não por mecanismo. O `diretrizes-verifier` passa a pedir BOM/EOL ao agente principal (`Tools/Test-SourceEncoding.ps1`), que não dá para conferir só com Read/Grep/Glob. `WhatsApp-AuthPath.Tests.ps1`: o bloco "Trava anti-regressao" (só lê fontes) deixa de ser pulado fora do Windows.
- **`.gitignore`** passa a ignorar `CLAUDE.local.md` (memória pessoal) e `TASKS.md` (checklist local de tarefa longa).
- **Deriva de contagem de skills corrigida.** `lib/tests/Test-SkillsGovernance.Tests.ps1` também listava só 6 skills operacionais na fixture (faltava `log-triage`, adicionada no #69), o que fazia 3 testes falharem no CI Windows. `AGENTS.md` e os comentários de `Tools/New-SkillMirrors.ps1` falavam em 6 skills operacionais e 7 de padrão; são 7 operacionais (`log-triage` não estava na lista) e 9 de padrão. A lógica do script já era derivada dos diretórios; só o texto estava desatualizado.
- **`CLAUDE.md § Princípios Comportamentais`** documenta que `karpathy-guidelines` é skill global da máquina, não versionada aqui. O conteúdo continua sem ser duplicado (decisão do 1.3.58).

### Observação

- **`lib/tests` em Linux (sessões em nuvem): de 6 arquivos com falha para 0.** Pester 5.7.1 rodado arquivo por arquivo. (a) `session-start.sh` agora cria também o alias `powershell.exe`→`pwsh` (além de `powershell`): destrava `Lib-Logging` (2), `Test-ArchitectureStandard` (10) e `Tools-GovernanceGates` (8), que disparam esse nome por `Start-Process`; (b) `WhatsApp-SessionState.Tests.ps1` usa `[System.IO.Path]::GetTempPath()` em vez de `$env:TEMP` (que não existe em Linux), idêntico no Windows; (c) os blocos que testam o contrato do Windows ficam `Skipped` (não `Failed`) em Linux/macOS, via `-Skip:($PSVersionTable.PSEdition -eq 'Core' -and -not $IsWindows)`, que não afeta Windows PowerShell 5.1 nem `pwsh` no Windows: junctions e `powershell.exe` (`New-SkillMirrors`, `Test-SkillsGovernance`), CIM `Win32_Process` e unidade de disco (`Stop-OrchestratorProcesses`) e resolução de caminho do Windows (`WhatsApp-AuthPath`).
- Revisão de diretrizes: nenhuma frase de "pensar mais" ou de effort existe nos arquivos de diretriz; nada foi removido.

## [1.3.98] - 18/09/2026

### Adicionado

- **Cobertura de bordas do coletor de triagem (`tests/test_log_triage_unit.py`, 39 testes).** O `triagem.py` foi para produção com zero teste: toda a verificação dos seis defeitos achados em review viveu em scripts ad-hoc descartáveis, e uma regressão em qualquer daquelas bordas passaria pelo CI em silêncio. Os testes cobrem o que dados de um dia qualquer não exercitam — ordenação cruzando mês e ano, paginação seguindo `pages`, teto `le=5000` do `limit`, `ge=1` do mínimo, erro de leitura de log distinguível de log vazio, `HTTPError` versus indisponibilidade real, `coleta_incompleta`, os quatro estados de `recuperada`, `PARTIAL` contando como entrega, e a classificação do defeito do engine WhatsApp caindo em `ambigua` (o log carrega `timeout` de handshake junto com o erro determinístico). Dois testes amarram o coletor ao backend: `STATUS_FALHA` e `STATUS_ENTREGUE` são comparados com `EXECUTION_FAILED_STATUSES` e `EXECUTION_DELIVERED_STATUSES` de `app.constants`, porque o coletor é script standalone e duplica as listas — divergência silenciosa ali faria a triagem ignorar uma classe de falha inteira. Nenhum teste toca a API real (toda requisição é substituída), e ficam em `Orchestrator/tests/` porque é o único caminho que o CI executa (`pytest "Orchestrator	ests"`), seguindo o precedente de `test_exit_code_contract.py`, que também audita arquivos de fora do `app/`.
- **Validação por mutation testing manual.** Reintroduzi os oito defeitos (os seis do review, mais `recuperada` fixo em `True` e a assinatura do engine WhatsApp removida) e exigi que o teste correspondente falhasse. O primeiro ciclo teve um sobrevivente revelador: o teste de `_ordenar_por_fim` isolada continuava passando quando `_coletar_falhas` voltava a ordenar pela string crua — testava a função certa, mas não o ponto de uso, e é a ordem do relatório que o agente lê como "mais recentes primeiro". Coberto por `test_coletar_falhas_ordena_o_relatorio_cronologicamente`; segundo ciclo detectou 8 de 8.

## [1.3.97] - 18/09/2026

### Adicionado

- **`estado_por_automacao` no relatório de triagem: recuperação confirmada por evidência positiva.** A primeira execução real do agendado de plantão expôs o vazio: o `coletar` só retornava falhas, então o agente inferia recuperação por *ausência de falha nova* e escreveu "nenhuma execução mais recente registrada — parece estabilizado" sobre a OBP-04 quando havia três `SUCCESS` posteriores (17/09 18:35, 17/09 22:31, 18/09 05:32) que ele não tinha como ver. A conclusão acertou por sorte; o raciocínio era cego. Ausência de falha também é o que se observa com automação desabilitada, cron que não disparou ou worker que não pegou a tarefa — não é prova de nada. O relatório agora traz, por automação que falhou na janela, `falhas_na_janela`, `ultima_falha`, `ultimo_sucesso` (+ `ultimo_sucesso_status`) e `recuperada`, com o último sucesso buscado **sem filtro de janela** de propósito, porque a evidência de recuperação costuma estar fora dela. `recuperada: true` significa entrega posterior à última falha; `false` com `ultimo_sucesso` preenchido é automação ainda quebrada (onde requeue e PR se justificam); `false` com `ultimo_sucesso: null` é automação que nunca entregou; `null` é indeterminado (sem `automation_id`) e não deve ser lido como recuperada. A `SKILL.md` passou a exigir a checagem desse campo **antes** de aplicar a tabela de `recovery_action` — agir sobre falha de automação já recuperada gasta orçamento de retry e abre PR para defeito já corrigido, que é exatamente o risco que a primeira execução correu.

## [1.3.96] - 18/09/2026

### Adicionado

- **Triagem autônoma de falhas de execução (`log-triage`) + agendado de plantão.** Analisar por que uma automação falhou exigia abrir o dashboard, achar a execução, ler o log JSONL linha por linha e decidir a recuperação na mão — trabalho mecânico que o operador fazia três vezes por dia. Nova skill operacional `.claude/skills/log-triage/` com o coletor `triagem.py` (`coletar` monta relatório JSON da janela, `logs` traz o log cru de uma execução, `requeue` reenfileira pela rota oficial `POST /api/executions/{id}/requeue` com `requested_by=AGENTE_TRIAGEM` na trilha de auditoria). O relatório é construído em cima do que o Orchestrator já classifica — `recovery_action`/`failure_reason` do `EXIT_CODE_MAP`, `retry_count`/`max_retries`, `requeue_allowed`/`requeue_block_reason` — em vez de reinventar taxonomia de falha, e resume o envelope de log estruturado (`outcome_reason`, `steps_falhos`, `record_counts`, `trace_id`, `mensagens_erro`) porque jogar as linhas JSONL cruas (1-2 KB cada) na janela do agente afogava o diagnóstico no ruído; o log bruto virou `--bruto`, opt-in. A fronteira de autonomia está no `SKILL.md` e é ancorada na `recovery_action`: requeue só para causa transiente com `requeue_allowed`, nunca para `PARTIAL` (duplicaria entrega), nunca cego em `PREFLIGHT_FAILED` (o ambiente está quebrado), e defeito determinístico vira branch + PR — nunca commit em `main` nem merge. Reiniciar o Orchestrator, reautenticar sessão WhatsApp (exige QR), pausar automação, mexer no `.env` e `purge`/`backup`/`worker/recover` continuam checkpoint humano. A heurística `pista` nasceu classificando como transitória a falha de envio de mídia do WhatsApp (o log carrega o `timeout` do handshake junto com o `Data passed to getter must include an id property` do [1.3.94]): as assinaturas de defeito do engine foram adicionadas justamente para esse caso cair em `ambigua` e obrigar a leitura do log em vez de convidar a requeue cego.

### Corrigido

- **Seis defeitos da própria triagem, achados em code review antes do merge.** A validação inicial rodou contra produção e passou, mas o conjunto de dados era benigno e escondeu quatro dos seis. (a) As falhas eram ordenadas por `finished_at` como string, e a API devolve esse campo como `DD/MM/YYYY HH:MM:SS` (`format_dt_br`): a comparação lexicográfica ordenava por dia do mês antes do mês e do ano, então `30/09` vinha depois de `01/10` e a falha mais antiga aparecia no topo da lista que o agente lê como "mais recentes primeiro" — invisível no teste porque todas as falhas eram do mesmo mês. Agora a chave de ordenação parseia a data. (b) `--horas N` era truncado com `.date()`, mas `date_from` é parseado com `datetime.fromisoformat` no backend e aceita timestamp completo: `--horas 14` às 08:00 começava à meia-noite do dia anterior — janela real de ~32 h com `janela_horas` reportando 14, e o agendado, que tem requeue autônomo e raciocina sobre "não reincidente na janela", reavaliava falha que a execução das 19:00 já havia tratado. (c) A listagem pedia uma única página com `per_page=200` e ignorava `pages`, descartando silenciosamente o excedente: uma automação em crashloop com 350 falhas rendia 200 registros e um `total_falhas` que reportava 200 como se fosse o total, justamente onde a contagem de reincidência decide entre requeue e "isto é defeito". (d) Qualquer 429/5xx/422 na leitura de log virava lista vazia, tornando "log ilegível" indistinguível de "execução sem log" — o relatório saía com `envelope: {}` e `pista: "indefinida"` e o agente concluía que o log não dizia nada; agora cada falha carrega `log_erro` e o relatório traz `logs_ilegiveis`. (e) `HTTPError` era reportado como "API nao respondeu", quando significa o oposto (a API respondeu, com código de erro) — e como o prompt do agendado manda parar quando a API não responde, um 422 pontual num único status abortava a triagem inteira com diagnóstico errado, descartando o que já havia sido coletado; erro em um status agora vira `coleta_incompleta`/`erros_parciais` sem derrubar os outros. (f) `linhas * 3` estourava o teto `le=5000` do `limit` acima de 1666 linhas e `--linhas 0` violava `ge=1`, cegando o relatório inteiro com um 422 silencioso; valores fora da faixa passaram a ser recusados na entrada do CLI, em vez de clampados para um mínimo que não caberia nenhum `execution.end`.

## [1.3.95] - 18/09/2026

### Corrigido

- **Gatilhos das regras de `.agents/rules/` deixavam buracos de cobertura.** As quatro regras modulares ganharam frontmatter `trigger: glob`, trocando carregamento incondicional por carregamento condicional — mas dois globs não cobriam o escopo que as próprias regras declaram. (a) `lib-powershell.md` declara no corpo que se aplica a `lib/`, `Infrastructure/` e **todos** os scripts `.ps1`/`.psm1`, e o glob era só `lib/**`: editar `Infrastructure/Start-Orchestrator.ps1`, `Tools/*.ps1` ou qualquer `run.ps1` de automação de domínio não carregava a regra, perdendo os contratos de `.ps1`/`.psm1` em UTF-8 with BOM e da proibição de `Get-Process` para filtrar por linha de comando no PowerShell 5.1 (`CommandLine` não é exposta). Ampliado para `lib/**,Infrastructure/**,**/*.ps1,**/*.psm1`. (b) `producao-beneficiamento.md` usava `Produção Beneficimento/**`, o único glob do conjunto com espaço literal: o campo `globs` desses formatos é lista delimitada, e um parser que separe por espaço (além de vírgula) fatiaria o padrão em dois pedaços que não casam com nada — a regra simplesmente não dispararia, sem erro visível. Trocado o espaço pelo curinga (`Produção*Beneficimento/**`), que sobrevive a qualquer uma das duas estratégias de parsing; **não** reverter para o espaço literal nem envolver em aspas (aspas são removidas por um parser YAML real e preservadas por um parser por regex, quebrando o casamento no segundo caso).

## [1.3.94] - 17/09/2026

### Corrigido

- **Envio de imagem com menção quebrava com `Data passed to getter must include an id property` (0/5 fases entregues na OBP-04, `EXEC_1789679261_8130`).** Investigação do `whatsapp-web.js` 1.34.7 instalado (`lib/node_modules`) confirmou regressão upstream aberta e sem release corrigida: `window.WWebJS.sendMessage` (`src/util/Injected/Utils.js`) espalha `mediaOptions` — o model interno de mídia retornado por `processMediaData`, que carrega um campo próprio `__x_id` — por cima do objeto da mensagem de saída **depois** de `id: newMsgKey`, sobrescrevendo o `id` real da `Msg` e quebrando `getValidatedSender()` na inicialização. Afeta qualquer envio de mídia (imagem/vídeo/áudio), não é específico de menções — só apareceu agora porque é o primeiro card com `@lid` resolvido enviado desde o upgrade do [1.3.91]. Fix idêntico ao PR upstream ainda aberto ([wwebjs/whatsapp-web.js#201923](https://github.com/wwebjs/whatsapp-web.js/pull/201923), sem merge e sem release que o inclua) aplicado via `patch-package` (`lib/patches/whatsapp-web.js+1.34.7.patch`, `postinstall` novo em `lib/package.json`) em vez de editar `node_modules` direto — sobrevive a `npm ci`/reinstalação, mesmo padrão de "regressão upstream sem fix disponível" do [1.3.93].

## [1.3.93] - 17/09/2026

### Corrigido

- **`Tools/Get-WhatsAppGroups.ps1` (modo `LIST_GROUPS`) reescrito — sem upgrade disponível para corrigir** (follow-up do achado do [1.3.92]). Confirmado que `whatsapp-web.js` 1.34.7 é a versão estável mais recente publicada no npm (nada além disso saiu do estágio alpha) e que o problema é uma regressão upstream aberta e sem correção dos mantenedores (issues [wwebjs/whatsapp-web.js#201845](https://github.com/wwebjs/whatsapp-web.js/issues/201845) e [#5733](https://github.com/wwebjs/whatsapp-web.js/issues/5733), mesmo erro minificado `r: r`/`t: t`). Investigação do pacote instalado revelou a causa raiz: a 1.34.7 **removeu `window.Store`** por completo — o substituto interno já usado pela própria API pública (`client.getChats()` → `window.WWebJS.getChats()` → `window.require('WAWebCollections').Chat.getModelsArray()`) reproduz o mesmo `TypeError` na sessão `hub-global`. `executarModoListGroups` (`lib/WhatsApp-Core.js`) agora tenta esse caminho interno primeiro (mesma API que `getChats()`, timeout curto de 5s) e, se as coleções não responderem, cai automaticamente para um modo de captura por eventos de protocolo (`message_create` + `group_join`/`group_leave`/`group_admin_changed`/`group_update`, `LIST_GROUPS_CAPTURE_MS`, padrão 20s) — mesma classe de evento que já confirma o despacho de `sendMessage` quando o retorno normal falha. Contrapartida: no modo de captura só aparecem grupos com atividade real durante a janela (sem nome, só ID) — não há enumeração instantânea de todos os grupos sem tocar Store/Collections. Cobertura nova em `lib/tests/WhatsApp-Core.test.js` (colecoes disponíveis, fallback para captura, filtragem de chats individuais).

## [1.3.92] - 17/09/2026

### Corrigido

- **Alertas de falha/incidente do próprio Hub via WhatsApp nunca funcionavam** (`Orchestrator/app/notifications.py`). `send_whatsapp_alert` (disparado quando uma automação falha) e `send_infra_alert` (worker offline / WAL crítico) chamavam `lib/Send-WhatsApp.ps1` sem nunca passar `-Phone` — o script falhava na validação de destino ausente (`Send-WhatsApp.ps1:136`) e saía com `exit 1` em toda tentativa, desde a introdução da funcionalidade (confirmado via `git log -S`: `-Phone` nunca foi passado nesse call site). Diferente das mensagens de negócio das automações (Receitas Bloqueadas, OBs Paradas Fase etc.), que resolvem o destino via `-ConfigPath`/`whatsapp-config.json` e continuavam funcionando normalmente. Nova env var `AUTOMACAO_ALERT_WHATSAPP` (padrão análogo a `AUTOMACAO_ALERT_EMAIL`, não versionada) passada via `-Phone`; sem ela configurada o alerta de WhatsApp é suprimido com warning em vez de falhar silenciosamente. Não afeta o fix de `whatsapp-web.js` 1.34.7 do [1.3.91] (bug distinto, já corrigido).
- **`Tools/Get-WhatsAppGroups.ps1` (modo `LIST_GROUPS`) quebrado pelo upgrade do `whatsapp-web.js` para 1.34.7**: `window.Store` deixou de ficar disponível a tempo no contexto da página (`Cannot read properties of undefined (reading 'Chat')`), e o mesmo sintoma reproduz com a API pública `client.getChats()` da biblioteca — não é bug específico do script, é regressão da própria lib nessa versão do WhatsApp Web. Não corrigido nesta mudança (fora do escopo do alerta do Hub); ID de grupo necessário para esta correção foi obtido via evento `message_create` (não depende do Store). Ver achado para follow-up.

## [1.3.91] - 14/09/2026

### Corrigido

- **Canal WhatsApp (`lib/WhatsApp-Core.js`): bootstrap travava sem nenhum evento do ciclo de vida.** Desde 13/09 23:00, toda execução com mensagem a enviar (OBs Restrição Branco, OBs Paradas Fase, Receitas Bloqueadas) estourava o deadline de 180s × 3 tentativas sem que `qr`, `ready`, `auth_failure` ou `disconnected` chegassem a disparar — o Chromium subia e navegava normalmente (confirmado ao vivo via `LIST_GROUPS`), mas o `whatsapp-web.js@1.34.6` nunca reconhecia o estado da página, o padrão clássico de uma atualização do WhatsApp Web incompatível com a versão instalada da biblioteca. `whatsapp-web.js` atualizado para `1.34.7` (a versão estável mais recente publicada — nada além disso saiu do estágio alpha) resolve o handshake: `ready` volta a disparar e o `dispatch` completa em ~60-70s, contra os 557s de timeout de antes. Validado com disparo manual das 3 automações afetadas (todas `SUCCESS`, lote represado desde 13/09 entregue).

## [1.3.90] - 14/09/2026

### Corrigido

- **Guardrails do `oracle_catalog.py` (achados do `/code-review` em PR #62).** `sample --where` com comentário (`--`, `/*`) era concatenado antes do `FETCH FIRST` no SQL real e comentava o limite obrigatório de linhas — agora rejeitado antes de montar a query. `check`/`explain` enviavam o SQL cru (com `;` final) ao Oracle depois de validar uma cópia local sem `;`, disparando `ORA-00911` em qualquer arquivo terminado em ponto e vírgula — `_ensure_select_only` agora retorna o SQL já pronto para execução. `find "NOT"`/`"AND"`/`"NEAR"` quebrava com `sqlite3.OperationalError` porque `_sanitize_fts_query` não escapava as palavras-chave do FTS5 — cada termo agora vai entre aspas. O watchdog de timeout dizia cancelar a conexão Oracle mas nunca chamava `.cancel()`; `distinct`/`sample` propagavam traceback bruto em erro de rede em vez do `[ERRO]` padrão dos demais comandos online — ambos corrigidos.
- **`build_oracle_catalog.py`: colisão de `PRIMARY KEY` entre namespaces do Oracle.** `objects.object_name` é chave primária, mas `ALL_OBJECTS` permite o mesmo nome em namespaces distintos (ex.: `TRIGGER` e `TABLE`); a colisão abortava o build inteiro com `sqlite3.IntegrityError`. Objetos duplicados por nome agora são deduplicados por prioridade (tabela/view antes de trigger/function/procedure/package/sequence) antes do insert.
- **`Test-SemanticGovernance.ps1`: contagem de skills hardcoded.** O gate de drift de taxonomia comparava contra needles literais (`"7 skills"`, `"9 skills"`) só em `.github/skills/README.md` e `CONTEXT.md`, exigindo edição manual a cada skill nova e deixando passar `"7 skills"`/`"Sete skills"` obsoletos em `CLAUDE.md`, `AGENTS.md`, `README.md`, `.github/copilot-instructions.md`, `.gemini/README.md` e `ai-native-development-standard/SKILL.md`. O gate agora deriva a contagem de `$script:ActiveSkillNames` em `Tools/Test-SkillsGovernance.ps1` (fonte única) e varre todos esses arquivos — o que também pegou um `"6 skills"` obsoleto em `AGENTS.md` que nenhum achado anterior tinha citado. Todas as menções obsoletas corrigidas para 9.

## [1.3.89] - 14/09/2026

### Adicionado

- **Catálogo local do schema Oracle SGTPRD** (`Tools/build_oracle_catalog.py` + `Tools/oracle_catalog.py`). O schema real tem 3.608 tabelas, 1.729 views, 74.095 colunas, 3.921 FKs — impossível caber em contexto. `build_oracle_catalog.py` extrai o dicionário de dados completo (`ALL_OBJECTS`, `ALL_TAB_COLS`, `ALL_CONSTRAINTS`, `ALL_INDEXES`, `ALL_VIEWS.TEXT`, ...) para `docs/oracle-schema/schema.db` (SQLite + FTS5, ~35MB, gitignored); `oracle_catalog.py` responde perguntas de schema (`table`, `cols`, `find`, `path`, `neighbors`, `view`, `usage`) sem gastar tokens de sessão nem ir ao Oracle, mais quatro subcomandos online com guardrails (`distinct`, `sample`, `check`, `explain` — SELECT-only, LIMIT obrigatório, timeout via watchdog, retry). Substitui `Tools/extract_oracle_schema.py` de uma sessão anterior, que nunca chegou a rodar (log adapter incompatível com `oracle_extract.fetch_all`, sem `load_dotenv`).
- **Padrão de conexão descoberto**: a rede até o Oracle desta máquina derruba qualquer conexão contínua (ORA-00028/ORA-03113) após poucos segundos, independente de atividade. `build_oracle_catalog.py` e os comandos online de `oracle_catalog.py` abrem uma conexão nova por query — mesmo padrão de `lib/python/oracle_extract.fetch_all` — e usam `make_oracle_retry()`, igual aos 6 extratores de domínio.
- **`docs/oracle-schema/`**: `domain-map.md` e `schema-graph.md` (curadoria humana de sessão anterior) tiveram os números e um valor de domínio corrigidos contra o catálogo real — `CLASSIFICACAO_COR` estava documentado como "6=CORES CLARAS, 9=BRANCO"; o valor real é 1=CLARA, 6=BRANCO, 9=BRANCO 2 FIBRAS (confirmado contra o uso real em `OBs Restricao Branco/SQL-DiagnosticoClassificacoes.sql`, que filtra `IN (6, 9)` para "branco"). `core-graph.json` (gerado, substitui o `schema-graph.json` anterior que foi escrito à mão com números fictícios) traz a topologia dos ~92 objetos referenciados pelos `.sql` do repo.
- **Skills `oracle-schema-navigator` e `oracle-sql-patterns`** (`.github/skills/`, de sessão anterior) corrigidas e promovidas à taxonomia ativa: `tags:` removido do frontmatter de `oracle-sql-patterns` (chave não suportada, quebrava `Test-SkillsGovernance.ps1`); `description` reescrita para começar com "Use when"; ambas adicionadas a `$script:ActiveSkillNames`, `.github/skills/README.md` (nova 5ª fronteira "Domínio de Dados (Oracle)") e `.gitignore` (junctions em `.claude/skills/`); seção "Bootstrap de Contexto" reescrita como contrato de economia de tokens (nunca ler o catálogo inteiro; usar o CLI).
- **MCP `oracledb`** registrado no Claude Code em escopo local (`~/.claude.json`, fora do repositório) — mesmo servidor (MCP Toolbox for Databases) já configurado para o Antigravity/Gemini em `~/.gemini/config/mcp_config.json`. Via secundária para exploração ad-hoc; o catálogo local continua sendo o caminho padrão.

## [1.3.88] - 10/09/2026

### Alterado

- **Revisão completa das 7 skills de padrão (`.github/skills/`).** As 7 `SKILL.md` foram reescritas: acentuação PT-BR restaurada em 6 delas (estavam integralmente ASCII-ficadas na prosa, violando `AGENTS.md § Regras de Encoding` sem que nenhum validador pegasse — `Test-SourceEncoding.ps1` só checa BOM/mojibake); listas factuais corrigidas (`enterprise-orchestration-contract` citava 4 automações com `run.ps1`, são 6; `Produção Beneficimento/` — orientada a snapshot, sem `run.ps1` — não aparecia em nenhuma; `powershell-automation-monitor` listava 4 dos 9 módulos `lib/*.psm1`; faltavam `lib/python/oracle_extract.py`, `Lib-OrchestratorRuntime.psm1` e a regra `op.batch_alter_table` do Alembic); densidade elevada ao padrão de `.claude/skills/ci-gates` (cada regra amarrada a um artefato real e a uma decisão); regra transversal duplicada substituída por delegação nomeando arquivo **e** seção (`automation-runtime-safety` reescrevia o contrato de encoding inteiro). Revisão conduzida pela skill `orchestrated-quality-loop` (orquestrador + executores + verificador cego contra rubrica).
- **As 7 skills de padrão passam a ser descobertas pelo Claude Code.** O Claude Code só lê `.claude/skills/`, então as 7 `SKILL.md` de `.github/skills/` ficavam invisíveis para o agente que mais trabalha no repo — foi por isso que envelheceram sem ninguém notar. `Tools/New-SkillMirrors.ps1` ganhou um terceiro par de mirror (`.github/skills` → `.claude/skills/<nome>`, junction, gitignored) que as expõe sem cópia; as 6 skills operacionais reais convivem no mesmo diretório e não são tocadas. `Tools/Test-SkillsGovernance.ps1` (`Test-AgentsSkillMirrors`) passou a ignorar os reparse points de skill de padrão em `.claude/skills` para não exigir mirror `.agents/` deles. `AGENTS.md § Fonte Canônica de Skills` reescrito para descrever as duas árvores e a exposição. Cobertura Pester nova em `lib/tests/New-SkillMirrors.Tests.ps1` e `lib/tests/Test-SkillsGovernance.Tests.ps1`.
- **Skills operacionais (`.claude/skills/`) corrigidas.** `preflight` alinhou o escopo de `ruff`/`bandit` aos 13 caminhos reais do CI (rodava só 2) e passou a usar `.venv\Scripts\python` em vez de `python` puro, com seção explícita do que o preflight **não** cobre; `quality-gate` passou a redirecionar a saída para arquivo e checar `$LASTEXITCODE` (ler exit code de `.ps1` por pipe mascara falha); `run-tests` e `new-automation` alinhados ao `.venv` da raiz e ao campo `criticality`.

## [1.3.87] - 09/09/2026

### Alterado

- **`CLAUDE.md § Princípios Comportamentais`** — os 4 princípios reproduzidos no arquivo (Pensar Antes de Executar, Simplicidade Primeiro, Mudanças Cirúrgicas, Execução Orientada a Metas) foram substituídos por um ponteiro para a skill `karpathy-guidelines`, que já os carrega automaticamente ao escrever/revisar/refatorar código. O `~/.claude/CLAUDE.md` global declara essa skill como fonte única e veta reproduzir o conteúdo em outros arquivos de contexto; a duplicação custava ~185 tokens residentes por sessão. `AGENTS.md § Princípios Comportamentais` passou a citar a skill como fonte primária, mantendo o ponteiro para `CLAUDE.md`. Sem mudança de comportamento — os princípios seguem em vigor pela skill. Identificado pelo `/doctor`.
- **`docs/ai-native-context-monitor.md`** — higienizado para podar relatos históricos antigos e repetidos de maio a julho de 2026 que já constam em `CONTEXT.md` (ADRs 001–019) e no changelog, preservando integralmente o estado atual v1.0.0, guardrails, invariantes e armadilhas técnicas ativas.
- **`.gitignore`** — adicionada regra `message.txt` sob artefatos temporários para evitar tracking acidental de buffers de envio de mensageria.

### Removido

- **Documentação obsoleta e relatórios de PRs passados:**
  - `docs/playwright-e2e-evidence-1357.md` e `docs/playwright-e2e-evidence-1367.md` — evidências pontuais de PRs passados removidas do rastreamento (o padrão e o template continuam canônicos em `docs/playwright-e2e-standard.md` e `docs/playwright-e2e-evidence-template.md`).
  - `docs/progress.md` — rastreamento das 6 ondas de frontend da rodada 2 removido após conclusão e fechamento integral de todas as fases.
  - `docs/plano-supervisao-whatsapp.md` — proposta técnica (RFC) de julho/2026 descontinuada após implementação definitiva do motor WhatsApp nos meses seguintes.
  - Resíduos operacionais locais limpos do workspace: `.claude/consensus/`, `.audit-state/`, `Logs/driver/` e arquivos temporários `message.txt`.

## [1.3.86] - 09/09/2026

### Corrigido

- **Achados residuais da revisão stateless dos PRs [#57]/[#58]** — nenhum era CRÍTICO/ALTO; corrigidos aqui em vez de ficarem em backlog:
  - **`catch` vazio na descoberta de venv em worktree.** `Resolve-HubPythonExe` (`lib/Lib-Process.psm1`) e `Get-PythonTool` (`Tools/Test-PythonGovernance.ps1`) engoliam qualquer falha de `git rev-parse --git-common-dir` / `Resolve-Path` num `catch [System.Exception] { }` — o pré-flight só informava "Path inacessível: python.exe", sem pista de que a descoberta do repositório principal foi tentada. Agora emitem `Write-Warning` no `catch`; o valor de retorno (venv local, o caminho que a mensagem de erro deve apontar) não muda. Novo `lib/tests/Lib-Process.Tests.ps1` trava os dois ramos de retorno e o rastro em warning.
  - **Aliases curtos no padrão de verbo de escrita casavam componente de caminho.** `\bsc\b`/`\bni\b`/`\brm\b`… (`HookCommon.psm1`) casavam o segmento `\sc\` de um caminho (`\` é non-word), então um `Get-Content` de `.env` cujo comando também citasse um caminho com pasta `sc`/`ni`/`mi` — leitura pura — batia em verbo **e** alvo no mesmo segmento e era bloqueado. Trocado `\b` por `(?<![\w\\/]) … (?![\w\\/])` nos aliases e comandos de 2–3 letras: o token só conta como verbo quando é comando (início do segmento, `;`, `|`), não quando é pasta. `truncate`/`shred`/`sed` seguem com `\b` (distintos o bastante). Casos novos em `PreToolUse-Guard.Tests.ps1` e no bloco de convergência de `Hooks-SensitiveWriteGuard.Tests.ps1`.
  - **`.claude/hooks/README.md`** ganhou dois casos conhecidos: alvo sensível dentro de string posicional de um cmdlet de escrita com redirecionamento (`Set-Content "nota .env" > out.txt` — erra para o lado seguro) e fixtures de certificado/chave (`.pem`/`.key`/`.pfx`/`.p12`/`.crt`/`.keystore`/`id_rsa` não editáveis por `Edit`/`Write`; hoje o repositório não tem nenhum).
  - **`.agents/rules/orchestrator.md` e `producao-beneficiamento.md`** trocaram constantes literais (retenção de execuções, `WALL_CLOCK_BUDGET_SECONDS`) por ponteiro à fonte — como `.agents/rules/` virou contrato de nível 3 em `AGENTS.md`, um número divergente do código passava a ter peso de regra.
  - **`lib/python/oracle_extract.py`** — docstring de `fetch_all` deixou de fixar contagem de chamadores.

### Removido

- **`docs/validacao-producao-revisao-08092026.md`** — runbook da validação em produção de 08/09, cujos achados já estão corrigidos e no `CHANGELOG.md` [1.3.82]. Os dois itens que ainda estavam em aberto foram preservados em `docs/ai-native-context-monitor.md`: a discrepância não explicada entre o gate Python full-scan e o de diff, e os 17 `# nosec B608` órfãos em `Produção Beneficimento/src` (este já constava lá).

## [1.3.85] - 08/09/2026

### Corrigido

- **Segunda revisão dos hooks do Antigravity (`.agents/hooks/`):** uma revisão de correção sobre `main...HEAD` com os hooks executados de fato via stdin (não só lidos) encontrou defeitos introduzidos em [1.3.84]/[1.3.83]. Uma terceira passada stateless (sessão limpa, sem histórico da implementação) apontou que a rodada anterior corrigira só o lado Antigravity, deixando `Assert-SensitiveWriteGuard.ps1` divergente. Estado final:
  - **Guard de terminal unificado numa fonte única.** A rotina de detecção de escrita sensível em comando (segmentação por `;`/`&&`/`||`/`|`, fronteira `>`/`>>`, verbo de escrita **e** alvo no mesmo segmento) era copiada e **divergente** nos dois guards: o do Antigravity cobria os aliases nativos do PowerShell (`sc`, `ac`, `ni`, `ri`, `rni`, `cpi`, `mi`, `si`, `clc`) e `[System.IO.File]::`, o do Claude Code cobria `shred` — de modo que `sc .env x` passava no Claude Code e `shred .env` passava no Antigravity. Agora ambos consomem `Get-SensitiveWriteInCommand` de `HookCommon.psm1` (verbo, redirecionamento e alvo numa lista só); a decisão é idêntica por construção, travada por um bloco de convergência em `lib/tests/Hooks-SensitiveWriteGuard.Tests.ps1` que roda os dois guards no mesmo comando.
  - `$DestructiveGitPattern` (`PreToolUse-Guard.ps1`): além de exigir `(?<=\s)` antes do `-` da flag de força (para não bloquear `git push origin feat/novo-fluxo` pelo hífen do nome da branch), agora aceita **opções globais** entre `git` e o subcomando — `git -C . push --force`, `git -c user.name=x reset --hard` e `git.exe push --force` escapavam da governança porque o padrão exigia o subcomando colado no `git`. O grupo de opções só casa tokens que **parecem** opção, não texto livre, para não bloquear `git commit -m "fala em reset --hard"`.
  - O lookbehind `(?<![0-9])` no padrão de redirecionamento excluía **qualquer** `>` precedido de dígito, não só a duplicação de descritor (`2>&1`) que o motivou — `echo x 1> .env` e `cmd 2> .env` (escrita real em arquivo) passavam. Removido; o lookahead `(?!\s*[&$])` já basta para `2>&1`.
  - `id_rsa` reconhecido por **fronteira de token** (`(?:^|[\s\\/'"])`), não só separador de caminho: numa linha de comando `^` é o início do comando inteiro e o espaço não é separador, então `rm id_rsa` escapava. `config/valid_rsa_settings.py` continua liberado (o `l` de "valid" não está na classe de fronteira). As extensões de credencial já rejeitavam outro ponto depois (`cert.pem.md`, `notes.keystore.txt` liberados).
  - O padrão canônico de alvos (`HookCommon.psm1`) foi promovido para bloquear `.env.local`/`.env.production` (antes liberava todo sufixo) e cobrir `.pem`/`.key`/`.pfx`/`.p12`/`.crt`/`.keystore`/`id_rsa`. Como os dois guards e o guard inline de `Edit|Write` do `settings.json` consomem a mesma função, a correção vale para os três.
  - O descarte do conteúdo de `-Value`/`-Body` (dado escrito, não alvo) passou a ser **case-insensitive**: `-value` minúsculo não era removido e o texto voltava a ser inspecionado como alvo, bloqueando `Set-Content nota.md -value "cita orchestrator.pid"`.
  - A mensagem de bloqueio e o `.claude/hooks/README.md` listavam menos arquivos do que o padrão realmente cobre (sem as chaves nem `id_rsa`) — o agente bloqueado num `.key` recebia uma lista sem `.key` e concluía que era falso positivo. Agora ambos derivam de `Get-SensitiveTargetDescription`.
  - Args em formato não reconhecido (ex.: schema aninhado de `multi_replace_file_content`) resultavam em `allow` silencioso, sem nada em stderr. Agora emite `[WARN PreToolUse]`.
  - `hooks.json` invoca os hooks via `pwsh` (PowerShell 7); o contrato Pester testava com `powershell` (5.1). `lib/tests/PreToolUse-Guard.Tests.ps1` agora usa o mesmo host que `hooks.json` declara, com fallback para `powershell`.
  - `PostToolUse-AutoFix.ps1`: o carimbo de BOM UTF-8 em `.ps1`/`.psm1` sem BOM UTF-16 não validava que o corpo já decodificava como UTF-8 — um arquivo gravado por `Set-Content` do PS 5.1 sem `-Encoding` (acentos em CP-1252 de 1 byte) recebia o BOM colado na frente sem transcodificar, passando a se anunciar UTF-8 com corpo que não é. Um arquivo vazio virava arquivo de 3 bytes. Agora valida com o decoder estrito de `Tools/Test-SourceEncoding.ps1` antes de carimbar e não toca no arquivo se a validação falhar ou ele estiver vazio. `isort` passou a rodar **antes** de `black` (ordem canônica) e `$ErrorActionPreference` virou `Continue` (a descoberta de `$repoRoot`, fora de qualquer `try/catch`, passa a reportar falha em stderr em vez de sumir).
  - Testes: `lib/tests/PreToolUse-Guard.Tests.ps1` (48 casos), `lib/tests/Hooks-SensitiveWriteGuard.Tests.ps1` (59 casos, incluindo a convergência dos dois guards e o espelho da cobertura de alvo do padrão canônico) e o novo `lib/tests/PostToolUse-AutoFix.Tests.ps1` (6 casos: carimbo, corpo CP-1252 não mascarado, arquivo vazio, UTF-16, idempotência de BOM).
- **`.agents/workflows/preflight-gate.md`:** o contrato do playbook prometia paridade "cada passo reproduz um job do CI", mas omitia os jobs `gitleaks` e `testes-e2e` — ambos `needs` bloqueantes de `resumo-final`, sem `continue-on-error`. Pior: o antigo Passo 3 rodava `pytest -m "not e2e"`, excluindo ativamente o teste que faltava. Adicionados Passo 2 (gitleaks, com fallback via Docker e nota de pendência quando nenhum dos dois está disponível localmente) e Passo 5 (Testes E2E Playwright, com build do Dashboard antes). O comando do gitleaks passou a `gitleaks git` (o `detect` foi removido na v9) com a tag Docker **fixada** em 8.x, e o Passo 5 roda **da raiz** (`$env:PYTHONPATH = "Orchestrator"` só resolve de lá; de dentro de `Orchestrator/` apontaria para `Orchestrator/Orchestrator/`). Também corrigida a caixa de aviso do Passo 1 sobre `-Paths`: um array PowerShell explícito só sobrevive intacto quando o script é chamado no mesmo processo (`&` sem `-File`) — cruzar para `pwsh -File ... -Paths @(...)`, a forma que todo comando deste playbook usa, colapsa o array para o primeiro elemento (confirmado empiricamente).

## [1.3.84] - 08/09/2026

### Adicionado

- **Hooks de Ciclo de Vida do Antigravity (`.agents/hooks.json`):** implementados hooks nativos para automação de segurança e qualidade no Antigravity:
  - `PreToolUse-Guard.ps1`: intercepta chamadas de edição (`write_to_file`, `replace_file_content`) e comandos (`run_command`), aplicando bloqueio Zero-Trust para `.env` (com exceção nominal para `.env.example`/`.env.template`/`.env.sample`), bancos SQLite locais (`automacoes.db`, `orchestrator.db`), arquivos de processo (`*.pid`), certificados/chaves e comandos Git destrutivos (`reset --hard`, `clean -fd`, `push --force`). Em `run_command` o bloqueio cobre tanto redirecionamento de saída (`>`, `>>`) quanto cmdlets e binários de escrita/remoção (`Set-Content`, `Out-File`, `Remove-Item`, `rm`, `cp`, `sed -i`); leitura permanece liberada, inclusive com redirecionamento para arquivo não sensível.
  - A avaliação de `run_command` é **por segmento** (separados por `;`, `&&`, `||`, `|` e quebra de linha), não pela linha inteira: verbo de escrita e alvo sensível precisam estar no mesmo segmento, e dentro dele `>`/`>>` marca a fronteira entre fonte lida e alvo escrito. Sem isso, `Get-Content <env>; Set-Content saida.txt x` era bloqueado — a promessa de leitura liberada só vale com essa separação. Espelha `.claude/hooks/Assert-SensitiveWriteGuard.ps1`, que já resolvia o mesmo problema. Contrato travado em `lib/tests/PreToolUse-Guard.Tests.ps1` (22 testes, gate de CI): cobre tanto o que deve bloquear quanto o que deve liberar.
  - Limites conhecidos e a verificação pendente da resolução do caminho relativo em `hooks.json` estão em `.agents/README.md` — se o runtime resolver da raiz em vez de `.agents/`, o guard não roda e a falha é silenciosa.
  - `PostToolUse-AutoFix.ps1`: auto-injeção de UTF-8 with BOM para arquivos PowerShell (`.ps1`, `.psm1`), formatação com `black` e `isort` para Python (com checagem de exit code — falha de formatação é reportada em `stderr`, não engolida) e checagem de integridade contra mojibake em Markdown.
- **Servidor MCP SQLite (`.gemini/settings.json`):** configurado o servidor `sqlite-orchestrator` apontando para `Orchestrator/automacoes.db` com a flag `--read-only`, para consultas analíticas sem concorrência ou riscos de lock no SQLite WAL. **A garantia de somente-leitura ainda não foi verificada nesta máquina** — o suporte à flag na versão instalada de `mcp-server-sqlite` depende de confirmação com acesso ao PyPI; ver a ressalva em `.gemini/README.md` antes de usar.
- **Trilogia de Workflows Declarativos (`.agents/workflows/`):** criados playbooks padronizados de execução sequencial:
  - `preflight-gate.md`: bateria pré-commit e pré-PR com **paridade explícita** com `.github/workflows/governanca.yml` — cada passo mapeia um job do CI, e o passo 1 invoca o mesmo `ValidarAutomacoes.ps1 -OnlyGovernance` do pre-commit em vez de reimplementar validações avulsas.
  - `diagnostico-orquestrador.md`: roteiro de smoke test e recuperação segura do Orchestrator sem interrupções desnecessárias.
  - `nova-automacao.md`: guia completo de scaffolding com manifesto obrigatório, SLAs e validação de entrypoint. As chamadas às rotas `/api/automations/*` enviam `X-API-Key` lida de `ORCHESTRATOR_API_KEY`.
  - `fluxo-pr-completo.md`: ciclo branch → commit → PR → CI → merge → cleanup, incluindo a verificação de divergência entre `main` local e `origin/main` antes de criar a branch.

## [1.3.83] - 08/09/2026

### Adicionado

- **Regras de Workspace Modulares para Antigravity e Gemini CLI (`.agents/rules/`):** criação de diretório `.agents/rules/` com regras focadas por subsistema (`dashboard.md`, `orchestrator.md`, `lib-powershell.md` e `producao-beneficiamento.md`), espelhando as diretrizes operacionais de cada domínio para descoberta automática e contextual no Antigravity e Gemini CLI.
- **Alinhamento de Contratos de Governança (`AGENTS.md` e `GEMINI.md`):** atualização da precedência, descoberta recomendada, hierarquia e checklist local para registrar a descoberta nativa de regras em `.agents/rules/`.

## [1.3.82] - 08/09/2026

Execução do runbook `docs/validacao-producao-revisao-08092026.md` na máquina Windows de produção e correção dos achados. A revisão [1.3.81] rodou num container Linux sem `pwsh`, sem rota para o `dbprd` e sem credenciais: tudo que era PowerShell, Oracle ou navegador tinha sido apenas lido. Os 7 passos rodaram; **dois reprovaram**, e o que reprovou primeiro foi o próprio gate de pre-commit do repositório.

Suíte no Windows: **1103 passed, 0 skipped** (eram 1088; +15 testes). Governança: 15 checks verdes. Pester: 200 passed. E2E: 28 passed.

### Corrigido

- **O branch [1.3.81] não commitava.** `Orchestrator/tests/test_ofst.py:751`, adicionado pela própria revisão, reprovava `Test-PythonGovernance.ps1` — o mypy bloqueante do projeto — em dois pontos: o mock `_fetch_obs_todas_rejeitadas` declarava `-> list` (`type-arg` ausente sob `--strict`) e tinha dois argumentos não usados (`W0613`). Sem `pwsh` no container, nem o passo de governança nem o de mypy/pylint chegaram a rodar lá. É a terceira ocorrência da mesma classe nesta revisão (as duas primeiras estão em [1.3.81]: `black` reprovando no `HEAD` e a regressão do OFST-06): **suíte verde não é gate verde**.

- **Os 6 `run.ps1` não rodavam a partir de um worktree.** `$pythonExe` era derivado só de `$projectRoot`, mas o `.venv` vive na raiz do repositório principal e não é versionado — um worktree de agente não tem cópia própria. Toda automação abortava no pré-flight com `Path inacessivel: python.exe`. É a mesma classe que o PR #56 resolveu para `Tools/`, que deixou os `run.ps1` de fora. Nova `Resolve-HubPythonExe` em `lib/Lib-Process.psm1` replica a cadeia de `Get-PythonTool`: venv local primeiro, senão o do repositório principal via `git rev-parse --git-common-dir`. Verificado com a junction de contorno **removida**: o pré-flight do MT-02 reporta `OK: Path: python.exe`.

- **MT-02 deixava execução órfã `RUNNING` no Orchestrator após falha de pré-flight.** O abort do pré-flight acontece **antes** do `try/finally` que fecha a telemetria, e o `Write-Fim` local só emite o log estruturado — não chama a API. A execução ficava `RUNNING` indefinidamente e passava a rejeitar a telemetria de **todos os ciclos seguintes** com `conflict: já existe uma execução ativa`; os ciclos rodavam e concluíam, mas sem telemetria registrada. Observado em produção: a órfã gerada por um pré-flight falho às 16:08 quebrou a telemetria dos dois ciclos seguintes. Vale só para o MT-02 — as outras 5 saem por `Exit-WithCode`, que encaminha para `Exit-AutomationWithCode` e fecha a telemetria antes do `exit`; MT-02 é o único com `exit` cru, por ter múltiplos pontos de saída. `Close-ExecutionTelemetry -Status "ERROR"` adicionado ao ramo de abort.

- **Mesmo defeito do primeiro item em `test_ofst_orb_parity_unit.py:177`** (dois argumentos não usados num mock, `W0613`) — quarta ocorrência da classe nesta revisão. Encontrado pelo **hook de pre-commit**, que roda a governança Python só sobre o diff; o full scan (`ValidarAutomacoes.ps1 -OnlyGovernance`) passou verde no mesmo commit, quatro execuções seguidas, com o defeito presente. **A causa da discordância entre os dois modos não foi determinada** e está registrada como achado 6 no runbook: enquanto não for explicada, full scan verde não substitui um commit real.

- **`$venvActivate` morto em `Receitas Bloqueadas/run.ps1`.** Atribuído e nunca usado. Encontrado pelo teste de contrato novo, não pela correção manual, que já tinha passado por cima dele.

- **`_Template/run.ps1` ficou de fora da correção de venv em worktree.** As 6 automações passaram a usar `Resolve-HubPythonExe`, mas o template seguiu com o caminho fixo e o manteve em `$pathsToCheck` — toda automação criada por `Tools/New-Automation.ps1` nasceria com exatamente o bug recém-corrigido nas existentes. O template não importava `Lib-Process`, então o import entrou junto, antes da chamada. Achado de uma revisão stateless do diff.

- **A docstring do `run.ps1` do OFST-06 contradizia o próprio commit.** Continuava afirmando que o state é commitado "somente apos envio OK" depois que o mesmo PR passou a movê-lo também no ramo idempotente (exit 2) — o caso sem envio. É o primeiro lugar que alguém lê ao investigar idempotência. Agora descreve os dois caminhos de commit e nomeia o único que não commita: extração com linhas rejeitadas.

### Adicionado

- **`Orchestrator/tests/test_run_ps1_bootstrap_unit.py`** — 13 testes que travam os dois contratos de bootstrap dos 6 `run.ps1`: que o interpretador venha de `Resolve-HubPythonExe` (e que ninguém volte a hardcodear o venv em `$projectRoot`), e que todo `run.ps1` que abre telemetria a feche, por helper ou explicitamente. Leem os `.ps1` como texto: não substituem execução — a metade PowerShell segue sem cobertura executável — mas prendem o que a validação encontrou quebrado.

- **Teste que exercita o perfil de retry do MT-02**, em `test_montagem_terceirizados.py`. É o que faltava para validar a mudança de [1.3.81]: os dois ciclos contra o Oracle real rodaram com rede saudável e não emitiram um único `retry.attempt`, porque o evento só aparece sob falha. O teste intercepta `time.sleep`, força três `DatabaseError` e mede a espera acumulada — **1,67s** no perfil atual contra **90,00s** no legado (`wait_initial=30`), medido nos dois. Um segundo teste trava o call site contra a reintrodução do override, ignorando os comentários que descrevem o perfil antigo de propósito.

### Validação em produção

- **OFST-06 validado com dado real, e o dado provou o bug.** O `ofst_state.json` de produção continha a OB `186052`, notificada em 05/09 05:00 e presa havia três dias — exatamente o sintoma que [1.3.81] descreve. Partindo desse mesmo state, o ciclo com o código novo emitiu `State reconciliado sem necessidade de envio` e gravou `notified` vazio. Nenhum `.tmp` residual; o state de produção não foi tocado pelo ciclo do worktree.

- **MT-02: 2 ciclos, `ExitCode=0`, 99 registros lidos, nenhuma notificação** (sem mudança de estado). O caminho de retry não foi exercido — ver o teste acima, que cobre o que o ciclo feliz não cobre. **O critério de rollback de [1.3.81] continua valendo:** o teste mede a espera, não o comportamento do Oracle sob carga. Se o ciclo passar a falhar em segundos onde antes esperava minutos, em horário de pico, o override era necessário.

- **Pre-commit hook: mensagem confirmada.** Commit que viola encoding de propósito, em branch descartável: `[ERRO] Falha na validacao de Governanca. Commit abortado.` apareceu e o commit foi bloqueado.

### Nota operacional (fora do diff)

`core.hooksPath` na máquina de produção aponta para o `.githooks` do repositorio principal por caminho **absoluto**, então worktrees rodam o hook da `main` e não o do branch em revisão. Não é defeito do repositório: `Tools/Install-Hooks.ps1` já configura o valor relativo (`.githooks`) e é idempotente; a máquina ficou com o absoluto por configuração manual antiga. Corrigir com `pwsh -File Tools\Install-Hooks.ps1`. Enquanto não for corrigido, todo branch que altere `.githooks/` não testa o próprio hook.

## [1.3.81] - 08/09/2026

Revisão completa do repositório em três turnos, com executores por área e verificação independente entre turnos. Escopo: aderência arquitetural, consistência transversal entre automações, integridade dos testes e governança viva. Cada achado abaixo foi validado por comando executável ou por teste de mutação; nenhum foi aceito por alegação de quem o corrigiu.

O processo errou duas vezes e as duas foram apanhadas pela verificação independente, não por quem escreveu o código — vale registrar, porque é o argumento a favor de manter a separação: (1) a correção do OFST-06 no primeiro turno introduziu uma regressão com consequência de produção, descrita abaixo; (2) o segundo turno rodou a suíte e as mutações mas não rodou o `black`, e deixou o `HEAD` reprovando o gate de estilo do próprio repositório.

### Corrigido

- **OFST-06 nunca podava o `state` quando não havia OB nova a notificar.** `OBs Fluxo Sem Tingimento/extract_ofst.py` só escrevia `ofst_state.json.tmp` no ramo em que havia OB a notificar — uma OB que saísse da query (montada) permanecia no state indefinidamente se não coincidisse com uma OB nova no mesmo ciclo. Isso viola o contrato escrito no `CONTEXT.md` da própria automação ("o state é podado para conter apenas OBs ainda notificáveis"). A automação-irmã `OBs Restricao Branco` já tinha a correção; a divergência era acidental, não intencional. `_write_result`/`_write_state_tmp` separados, leitura do state anterior movida para antes do `if not obs`, e bloco de reconciliação equivalente ao do ORB-07 adicionado ao `run.ps1`.
- **Query ORM montada dentro do router de execuções.** `Orchestrator/app/routers/executions.py::_apply_execution_filters` montava predicados ORM (`.filter(models.Execution.status == ...)`) no router, contra `router_orm_query_allowlist: []`. O gate não pegava porque `Tools/Test-ArchitectureStandard.ps1` procura o literal `db.query(` e aqui a query nascia em `execution_repository.base_query_with_automation()`. Extraído para `execution_repository.apply_filters()`; o router ficou com validação HTTP apenas.
- **`ruff` e `pip-audit` instalados sem pin no CI.** `governanca.yml` fazia `pip install ruff` e `seguranca-agendada.yml` fazia `pip install pip-audit`, ambos sem versão, enquanto todo o resto do projeto é travado por `pip-compile`. Uma release nova reprovaria o gate sem nenhuma mudança de código, e o resultado não era reproduzível entre execuções. `ruff==0.16.6` pinado no workflow (é ferramenta de CI, não dependência de projeto); `pip-audit` passou a vir de `requirements-dev.txt`, onde já estava pinado em 2.10.1.
- **`.githooks/pre-commit` bloqueava o commit em silêncio.** Com `set -eu` na linha 7, o `if [ $? -ne 0 ]` posterior à chamada do `pwsh` era inalcançável: o script abortava antes, e a mensagem "[ERRO] Falha na validacao de Governanca" nunca era exibida. Trocado por `if ! pwsh ...; then`. O bloqueio já funcionava; só a explicação ao desenvolvedor estava muda.
- **Duas entradas órfãs em `python_subprocess_allowlist`.** `routers/automations.py` e `services/execution_runtime.py` não importam `subprocess` (confirmado por grep e por `git log -S` no histórico). Removidas — o gate ficou mais estrito.
- **Teste que passava por acaso em `test_montagem_terceirizados.py`.** O docstring dizia validar leitura da SQL e gravação dos dados extraídos, mas a única asserção era `sys.exit` não ter sido chamado. `mock_file_sql` nunca configurava `__enter__.return_value`, então `f.read()` no `with open(...) as f` jamais devolvia a string mockada, e o `json.dump` gravava num `MagicMock()` que ninguém inspecionava. Mock corrigido e asserções sobre o payload real adicionadas.
- **Quatro das cinco guardas de Prometheus não eram testadas.** Os testes "indisponivel_retorna_sem_erro" de `test_metrics_prometheus_unit.py` exercitavam `if not _PROMETHEUS_AVAILABLE: return` sem verificar que a guarda impediu a operação. Medido por mutação: neutralizando as 5 guardas em `app/metrics.py`, a suíte anterior detectava 1; a atual detecta 5.
- **Docs vivas com afirmações falsas:** `docs/repository-governance.md` citava um job `governanca` inexistente (o real é `governanca-agregada`) e lhe atribuía as suítes Python/PowerShell, que rodam em jobs dedicados; `docs/testing-strategy.md` e `docs/development-workflow.md` ensinavam `cd Orchestrator` seguido de `.venv\Scripts\python.exe`, contra o aviso do `CLAUDE.md` de que o venv fica na raiz (reincidência da classe de erro registrada em `ai-native-context-monitor.md` em 03/08/2026); `governanca.yml` imprimia "gate de regressao: 82%" com `--cov-fail-under=84`; `docs/test-coverage-map.md` afirmava 81% de cobertura contra 89% medidos.

### Adicionado

- **Testes de regressão para quatro comportamentos que nada prendia.** Validados por mutação — cada um falha quando, e somente quando, o comportamento que deveria proteger é removido: poda do state sem OB nova em OFST-06 e em ORB-07 (a correção mais importante desta revisão não tinha teste algum: desfazendo-a, os 58 testes do OFST seguiam verdes), e os filtros `automation_id` e `date_to` de `execution_repository.apply_filters`, 2 dos 7 predicados sem cobertura — se `GET /api/executions?automation_id=X` parasse de filtrar e devolvesse tudo, nada acusava.
- **`Tools` e `docs/templates` entraram no escopo bloqueante de ruff e bandit.** `Tools/log_event_validator.py` e o template de smoke test são código executável que nascia fora de todo gate — mesma lacuna que `.claude/skills` teve em 03/08/2026. Ambos já passavam limpos.
- **`OBs Restricao Branco` entrou em dois contratos de que estava ausente:** `$ScriptsComBootstrap` em `lib/tests/Python-Bootstrap.Tests.ps1` (6 scripts usavam a forma canônica de bootstrap, só 5 estavam travados contra drift) e `_AUTOMATION_DIRS` em `test_automation_manifests_consistency.py` (a automação mais nova era a única fora do contrato de forma do manifesto; o manifesto já estava em conformidade).

### Corrigido (segundo turno da revisão)

- **Regressão introduzida pela própria revisão, no OFST-06.** A correção de poda de state descrita acima tornou a gravação incondicional no ramo `if not obs`. Mas `_fetch_obs` pode devolver `[]` com `resumo.falhas` populado — quando a query **traz** linhas e todas são rejeitadas na validação (falta de coluna obrigatória levanta `SchemaInvalidoError` antes, então não é esse caso). Nesse caminho, `merge_notified_state(previamente, [], [], agora)` devolve `{}`, e o `run.ps1` commitaria esse state vazio no ramo idempotente: `ofst_state.json` zerado e **todas as OBs já avisadas re-anunciadas no grupo de WhatsApp** assim que o dado normalizasse. O `extract_orb.py` sempre teve a guarda contra isso, com um comentário descrevendo exatamente esse risco; a correção portou o bloco visível do `run.ps1` e não a proteção. Guarda equivalente aplicada ao OFST-06, com teste que falha sob mutação. O caminho não existia antes desta revisão.
- **`black` reprovava no `HEAD`.** `Orchestrator/tests/test_orb.py` e `test_ofst.py` quebrariam o job `lint-python` no primeiro PR — a suíte e as mutações tinham sido rodadas, o gate de estilo do próprio repositório não.
- **`docs/test-coverage-map.md` ainda tinha números falsos na célula vizinha à corrigida:** `services/execution_runtime.py` está em 93%, não 85%; e os três módulos listados como "Lacunas Prioritárias" não são mais lacuna (`routers/websocket.py` 99%, `scheduler_runtime.py` 83%, `database.py` 87%), enquanto os dois realmente abaixo de 60% não eram nomeados (`routers/beneficiamento.py` 57%, `routers/automation_ide.py` 58%).
- **Três entradas órfãs em `python_sqlite_allowlist`** — mesma classe já corrigida na allowlist irmã. Duas removidas; `Orchestrator/app/database.py` permaneceu com justificativa registrada, por ser a camada canônica que manipula a conexão SQLite crua (`dbapi_connection`, `PRAGMA journal_mode=WAL`) no listener `set_sqlite_pragma`.

### Alterado — comportamento de produção (requer validação contra o Oracle)

- **MT-02 (Montagem de Terceirizados) alinhado ao perfil de retry padrão.** Era o único dos 6 extratores a sobrescrever `make_oracle_retry()`: usava `wait_initial=30.0` (300× o default de 0.1s), `wait_max=120.0` (contra 5.0) e `wait_jitter=0.0` (contra 1.0). A revisão procurou a razão em `git log -S`, `CONTEXT.md`, `CHANGELOG.md`, manifesto e `run.ps1` e não encontrou nenhuma; o dono do sistema esclareceu a causa raiz: **MT-02 foi a primeira automação do repositório, escrita antes de `lib/python/oracle_retry.py` consolidar um perfil padrão** — o override é legado, não decisão de resiliência para esta query. Passa a chamar `make_oracle_retry()` sem argumentos, como as outras 5.

  **Mudança de comportamento:** o pior caso de espera entre tentativas cai de ~30s+60s+120s para ~0,1s+0,2s com teto de 5s e jitter de até 1s. A automação passa a desistir em segundos, não em minutos — que é exatamente como as outras 5 já se comportam contra o mesmo banco. O `CircuitBreaker` externo (`fail_max=3`, `reset_timeout=60`) não muda.

  ⚠️ **Validação contra o Oracle real NÃO foi executada.** A revisão rodou em Linux, sem rota para o `dbprd` e sem credenciais. Os 10 testes de `test_montagem_terceirizados.py` passam, mas usam Oracle mockado e não exercitam o retry. Antes de considerar esta mudança validada, rodar na máquina de produção: `pwsh -File ".\Montagem de Terceirizados\run.ps1"` e conferir o log por eventos `retry.attempt`. Se o Oracle rejeitar reconexão rápida sob carga, o sintoma será falha do ciclo em segundos em vez da espera longa anterior — nesse caso o override era necessário e deve voltar, agora com a razão registrada.

### Adicionado (segundo turno da revisão)

- **Travas para as exceções arquiteturais que só existiam em prosa.** `test_router_orm_write_exception_unit.py` falha quando o total de escritas ORM em routers diverge do documentado — nada impedia a 34ª de entrar em silêncio. `test_ofst_orb_parity_unit.py` prende três invariantes contratuais entre OFST-06 e ORB-07, porque a assimetria entre as duas passou despercebida **duas vezes** nesta mesma revisão e ambas as vezes só foi achada por leitura manual. O que difere por design (`todas_falhas_por_montagem`, reservas com janela, `ClassificacaoNaoResolvidaError`) ficou deliberadamente de fora.

### Documentado

- **Escrita ORM nos routers passou a ser exceção explícita.** A regra `ORM_QUERY_IN_API_ROUTER` declara que acesso a dados vive em `services/*_repository.py`, mas detecta apenas `db.query(`. As 33 escritas (`db.add`/`commit`/`refresh`/`delete`) nos routers foram auditadas: 25 são escrita fina sobre payload já validado e ficam registradas como exceção aceita em `docs/architecture-standard.md`; as outras 8, concentradas em 5 endpoints, contêm lógica de negócio real e estão listadas com `arquivo:linha` como candidatas a mover numa mudança dedicada. Mover 33 call sites não cabia numa correção cirúrgica.
- **Escopo não ampliado do lint, com a razão.** `Orchestrator/tests` (59 violações de ruff), `migrations` (7), `tools` (3) e `Produção Beneficimento` (4) seguem fora do gate: incluí-los agora reprovaria o próximo PR por dívida alheia ao diff dele. A decisão e a lista ficaram no próprio workflow.

## [1.3.80] - 07/09/2026

### Corrigido

- **Resolução dinâmica de `.venv` para worktrees de agentes:** em `Tools/Test-PythonGovernance.ps1`, a função `Get-PythonTool` passou a resolver dinamicamente o diretório comum do Git (`git rev-parse --git-common-dir`) quando executada dentro de um git worktree isolado (como os criados pelo Codex ou outros subagentes). Isso garante que o Mypy e o Pylint utilizem as dependências e stubs do ambiente virtual do repositório principal em vez de degradarem para o Python global do sistema.

## [1.3.79] - 04/09/2026

Correção dos 21 achados da revisão stateless da rodada 2 (handoff em `scratch/handoff-correcoes-revisao-04092026.md`). Executada por operadores em sessões isoladas, com supervisão e validação central. Nenhuma cor ou baseline de screenshot mudou.

### Corrigido

- **Gráficos uPlot não repintavam ao trocar de tema:** `readPalette()` só rodava no effect de `structureKey`, que não incluía o tema — o `<canvas>` mantinha cores do tema anterior até remontar. `TimeSeries` passa a consumir `useTheme()` e incluir o tema na `structureKey`. Os 4 baselines de tema claro não pegavam isso porque injetam o `localStorage` **antes** do bundle montar: o gráfico nascia no tema certo e a *transição* nunca era exercitada.
- **`slaTone` pintava SLA rompido de cinza:** tratava `ok|at_risk|violated`, mas `_sla_state` (backend) emite `ok|breached|recovering|unknown`. `breached` e `recovering` caíam no `default`. Falso-verde em painel de instrumentação. Assinaturas de `slaTone`/`executionTone` estreitadas para os unions (`SlaState`/`ExecutionStatus`), que é o que faz o `tsc` acusar a próxima divergência.
- **`attentionRank` deixou de ordenar por SLA:** os degraus mortos (`violated`/`at_risk`) foram removidos na rodada anterior sem substituição pelos valores reais. Reintroduzidos como `attention > breached > high > recovering > medium`. `breached` vem antes de `high` porque criticidade nominal não é proxy de urgência de SLA (OBP-04 é ALTA com SLA de 20 min; OFST-06/ORB-07 são MÉDIA com 15 min).
- **`FAILED_BY_REBOOT` caía no tom neutro** — execução morta por reboot ficava indistinguível de reenfileirada. Agora vermelho.
- **`<tr role="button">` invalidava a semântica da tabela:** sobrescrever o `role="row"` implícito tira a linha do `rowgroup` (`aria-required-children`, impacto *critical*) e o nome acessível vira a concatenação de todas as células. Mantido `role="row"` com `aria-label` por linha (prop `rowLabel` opcional, retrocompatível).
- **`URL.revokeObjectURL` no mesmo tick do `click()`** — download de artefato podia falhar em silêncio no Firefox/Safari.
- **Log ao vivo sem teto:** cada mensagem do WebSocket reparseava todo o acumulado (O(n²)) e `liveLogText` crescia sem limite até os 5 MB permitidos pelo worker. Teto de 3.000 linhas no append.
- **Medição de `rowH` podia oscilar indefinidamente:** `computeWindow` deriva `start` de `rowH`, e o `useLayoutEffect` media a linha `start` e reescrevia `rowH` — laço `A → B → A` com linhas de comprimentos alternados. Agora mede uma vez, com guarda por ref.
- **Chave `"health"` nunca era invalidada:** as 11 ações passavam só `invalidate: "overview"`, então a `StatusBar` global podia servir o `health` pré-ação do cache e *pular* a requisição real (`skipIfFresh`). `pause`/`resume` de automação seguem sem invalidar `health` de propósito — só mexem em `enabled`, não em `pending_tasks`.
- **Ciclo de tema duplicado** em `ThemeContext.CYCLE` e `Shell.NEXT_THEME`: divergir fazia o botão anunciar um destino e trocar para outro — mentira dita justamente a quem depende do rótulo. `nextTheme()` agora é fonte única.
- **`ThemeContext` confiava cegamente no `localStorage`** — valor arbitrário ia direto para `data-theme` e o botão anunciava "Tema: undefined". Validado contra `CYCLE`.
- **`sourcemap: "hidden"` não impede acesso aos `.map`:** o comentário prometia garantia inexistente. `/dashboard` é montado sem dependência de API Key, então basta acrescentar `.map` ao nome público do `.js`. Comentário corrigido para descrever o comportamento real (risco aceito).
- Itens menores: `rateLimitedUntil` não era limpo em erro não-429; `readCache` compartilhava instância mutável entre consumidores; `STATUS_OPTIONS` divergia do union `ExecutionStatus`; separador de `structureSignature` colidia com labels contendo vírgula; `id` de DOM do `CommandPalette` derivado de dados.

### Adicionado

- **Auditoria axe-core em `/execucoes` e `/sistema`**, que ficaram de fora da Onda 4-3 e são onde vivem o drawer de execução, artefatos, trilha de auditoria e card de drift. Inclui um teste com o **drawer aberto** (focus trap, `role="dialog"`, botões de download).
- `ORCHESTRATOR_DASHBOARD_DIST` registra em log qual diretório venceu a resolução.

### Corrigido — testes que não podiam falhar

- **Auditoria de Beneficiamento era falso-verde:** esperava só `text=saúde do snapshot`, nunca os rankings. Se o snapshot viesse vazio, nenhuma `<tr>` clicável chegava ao DOM e o gate acendia sem exercitar nada. Agora aguarda linha populada **ou** estado vazio explícito, e falha dizendo isso em vez de auditar tela vazia.
- **Dois dos três testes de `get_dashboard_path` passavam de qualquer jeito:** asseriam `endswith("Dashboard/dist") or endswith("Dashboard")`, verdadeiro nos dois ramos do fallback. Reescritos com `PROJECT_ROOT` monkeypatchado e asserção de caminho exato.

### Investigado, não alterado

- **`color-contrast` no drawer não é defeito de token.** Auditar o drawer logo após abri-lo media um frame da animação `animate-in` (`fade-in`, opacity 0→1): com o painel translúcido, o `--scrim` escuro composita através dele e o axe lia `#2a6a34` sobre `#cdd8d4` (4,47:1) em vez de `--green` sobre `--surface`. O teste passou a aguardar as animações do diálogo terminarem, e a regra segue **ligada** — desligá-la esconderia regressão real de cor.
- **`format_dt_br` é idempotente:** reparseia o padrão BR num `datetime` naive e `to_br_timezone` devolve naive sem converter, então o `health` embutido no `/overview` não diverge do de `/health/full`.
- **`.audit-state/ultima-auditoria.md` está errado sobre o `.env`.** Afirma "credenciais expostas no `.env` versionado — rotar imediatamente". `git ls-files --error-unmatch .env` não encontra o arquivo e `git log --all -- .env` é vazio: o `.env` nunca esteve em commit nenhum. Não agir sobre aquele achado.
- `TableDensityContext` tem a mesma leitura não validada de `localStorage` que o `ThemeContext` tinha — pré-existente, fora do escopo desta rodada.

## [1.3.78] - 04/09/2026

Frontend rodada 2, Onda 4-3 — tema claro, `ThemeContext` e auditoria de acessibilidade automatizada. Fecha a Onda 4 (e a rodada 2 inteira: Ondas 1–6 todas verificadas). Paleta aprovada pelo usuário via proposta publicada como Artifact antes de qualquer commit em componente (checkpoint humano do plano).

### Adicionado

- **Tema claro real** (`tokens.css`): `[data-theme="light"]` + espelho em `@media (prefers-color-scheme: light)` redefinem só a camada semântica (superfícies, texto, sinais, sombras, bevel) — o escuro (`:root`) não muda um valor. Não é o escuro invertido: mantém a inclinação azul-acinzentada do grafite; os 6 sinais foram recalculados preservando matiz/saturação, escurecidos até bater ≥4,5:1 mesmo contra o próprio tint (`StatusTag` usa a mesma cor como texto e fundo). `--scrim-color` fica igual nos dois temas de propósito.
- **`ThemeContext`** (`system|light|dark`, padrão `system`, mesmo mecanismo do `TableDensityContext`): botão novo no topbar, ao lado do de densidade.
- **Auditoria de acessibilidade automatizada** (axe-core, rodando no DOM real via Playwright — não RTL/jsdom, decisão já registrada no CLAUDE.md) em 4 telas (Painel, Automações, Monitor, Beneficiamento), bloqueante em violações `serious`/`critical`.

### Corrigido

- **`Annunciator`:** `.off { opacity: 0.7 }` amassava o contraste de texto que já roda no piso AA — falhava nos dois temas (achado pela auditoria nova, não é regressão do tema claro). "Apagado" já é comunicado pela lâmpada; texto não precisa ficar ilegível.
- **`DataTable`:** região de scroll horizontal não era alcançável por teclado — `tabIndex`+`role="region"`.
- **`AutomacoesPage`:** `<dl>` com filho `<div>` fora do par `dt`/`dd` válido.
- **`chartPalette.ts`:** grid do uPlot lia `--graphite-700` direto (não acompanharia o tema claro) — trocado para `--border`.

## [1.3.77] - 04/09/2026

Frontend rodada 2, Onda 4-2 — a11y remanescente, responsivo, fontes self-hosted, breakpoint único. Os 4 baselines de screenshot passam sem regeneração a cada commit.

### Corrigido

- **A11y:** Toast (`role="status"` aninhando um filho `role="alert"` causava leitura duplicada em alguns leitores de tela — removido; WCAG 2.2.1, hover agora pausa o timer de 4,2s de sumiço). ConfirmModal (`aria-label` duplicado → `aria-labelledby` apontando pro `<h3>` já visível). CommandPalette (input ganha `role="combobox"`/`aria-expanded`/`aria-controls`/`aria-autocomplete`; cada `<li>` do listbox ganha `role="presentation"`). CommandPalette + ApiKeyGate (`outline: none` sem substituto no input de busca e no campo de senha — removido, `:focus-visible` global volta a aparecer). DataTable e `ClickableTile` (linha clicável só respondia a Enter; Space rolava a página — agora ativa igual, com `role="button"`). AutomacoesPage (motivo de "Disparar" desabilitado só existia no `title` de hover — agora também em `aria-label`).
- **Responsivo:** topbar cortava conteúdo (não só apertava) abaixo de 400px — breakpoint `xnarrow` novo. Grid de `/automacoes` (`minmax(340px)` sem media query) estourava a página inteira na horizontal abaixo de ~372px — colapsa para 1 coluna abaixo de 560px.
- **Performance:** fontes IBM Plex self-hosted — `tokens.css` fazia `@import` do Google Fonts (bloqueante e serial: CSS → import → fonte). 10 arquivos `.woff2` (subset latin, cobre acentuação do português) agora em `src/assets/fonts/`, servidos como asset do próprio bundle.

### Investigado, não alterado

- "Zero `<label>` no app": todo `<Input>`/`<Select>`/`<input>` já tem `aria-label` explícito — `<label>` não é a única forma válida de nome acessível.
- "`title=` como única explicação em 41 lugares": maioria é prop de componente (`Drawer`/`Nameplate`/`ConfirmModal` `title=`, vira `<h3>` visível), não o atributo HTML `title`.
- `Mimico` "exige ~700px": já contém seu próprio `overflow-x: auto` num scroll interno contido — não vaza pra página, é o padrão correto, não um bug.

## [1.3.76] - 04/09/2026

Frontend rodada 2, Onda 4-1 — consolidação estrutural (parte do "reformulação visual", executada antes da paleta nova). Byte-idêntica: nenhuma cor ou pixel muda, só origem do CSS. Os 4 baselines de screenshot passam sem regeneração (verificado a cada commit).

### Alterado

- **6 lâmpadas de status → `<Lamp>`** (`components/ui/Lamp.tsx`). `StatusBar`, `Annunciator`, `AutomacoesPage`, `StatusTag.dot`, `Mimico.laneLamp`/`Mimico.workerLamp` reimplementavam cada uma seu próprio `<span>` com tamanho/forma/animação quase idênticos. A diferença círculo-vs-quadrado é semântica (sinal vs. instrumento) e ficou explícita via prop `shape`. Achado no caminho: `AutomacoesPage` construía `var(--graphite-600)` via template literal — invisível ao gate `--graphite-` por grep da Onda 3B porque o padrão não aparece literalmente no código-fonte. Corrigido para `var(--track-strong)`.
- **3 overlays (Modal/Drawer/CommandPalette) → base `.overlay-scrim`** compartilhada em `tokens.css`; cada `.overlay` local mantém só o que diverge (z-index, alinhamento, padding).
- **`.eyebrow` duplicado (Drawer + Nameplate) → `.label-mono` + modificador.**
- **Input/Select → `Field.module.css` via `composes`.** Achado real durante a verificação: o `composes` inverteu a ordem de cascata que `.withIcon` dependia para vencer `font-family` — medido no CSS compilado, a base ficou depois do modificador no bundle (a ordem no arquivo-fonte não é a ordem no bundle final entre arquivos `.module.css` diferentes). Um input com ícone teria revertido de fonte sans para mono. Corrigido com seletor composto `.input.withIcon` (especificidade vence independente da ordem de bundle).
- **`ApiKeyGate.tsx` (tela de login, 100% inline), `Gauge.tsx`, `MiniViz.tsx` → `.module.css`.** Só o estático virou classe; valores calculados por render (`strokeDasharray`, largura de barra, cor por tom) continuam inline. Verificação manual fora do oráculo de screenshot — `ApiKeyGate` nunca renderiza em nenhum E2E (a fixture injeta a chave direto em `sessionStorage`) e `/sistema` (Gauge) não é uma das 4 telas de baseline.
- Token `--grid-tiles-min` para o único `minmax()` litralmente duplicado (140px, 2 arquivos).

### Investigado, não alterado

- **3 "tiles"**: só existem 2 implementações (`StatTile`, `Annunciator`), com `flex-direction` oposto e `border-radius` diferente — propósitos genuinamente distintos, não forçados a uma base comum.
- **7 "superfícies interativas caseiras"**: busca extensa (`role="button"`, `onClick` fora de componentes compartilhados, `cursor: pointer`) não encontrou nenhuma — tudo já é `<button>` nativo com estilo mínimo intencional, ou está dentro de um `<svg>` (célula do Treemap) e não pode virar `Button`/`IconButton`. Provavelmente já corrigido na rodada de acessibilidade anterior.
- Escala completa de `minmax()` (148/150/300/320/340px): próximos mas servem grades de propósito distinto — arredondar juntos arrisca mudar quantas colunas cabem em larguras que os 4 baselines não cobrem. Fica para a Onda 4-3 (passe visual).

## [1.3.75] - 04/09/2026

Frontend rodada 2, Onda 6 — capacidades novas: leitura e controle que o backend já expõe, nada que escreva arquivo em produção. 8 dos 10 itens do plano; itens 9 (editor de cron) e 10 (busca de OB) adiados para a Onda 4, que restila `/automacoes` e `/beneficiamento` e regenera baseline de qualquer forma. Todas as telas novas ficam fora do conjunto de screenshot — os 4 baselines passam sem regeneração.

### Adicionado

- **`SystemPage`:** botão "Acordar worker" (sempre visível) e `ConfirmModal` no "Recuperar worker" (força-reseta estado — merece confirmação). Card de **controle de emergência** — "Pausar todas as automações" / "Retomar todas", cada um atrás de `ConfirmModal`; o E2E que valida **cancela**, nunca confirma (ação de alcance global em produção). Card **runtime** com versão/schema/contrato/Python e uptime do processo (o rodapé global fica para a Onda 4, que mexe no chrome compartilhado). Card de **drift de portfólio**. Card de **trilha de auditoria** (`GET /system/audit`, teto configurável — não é paginação real, o backend não pagina).
- **Drawer de execução:** **log ao vivo** via `WS /ws/logs/{exec_id}` enquanto a execução está `RUNNING` (o WS manda texto puro, não JSON — diferente do `/ws/events`; replay do histórico + append incremental). Indicador "ao vivo" no cabeçalho. **Artefatos + download**: `<a download href>` não manda o header `X-API-Key`, então o download é via `fetch` → `Blob` → `URL.createObjectURL` → clique sintético. **Timeline** "outras execuções desta automação", clicável (troca o alvo do drawer sem fechá-lo).
- **Corrigido o bug de navegação do Painel:** clicar numa execução recente jogava o operador em `/execucoes` sem abrir o que ele clicou (`ex.id` descartado no `onClick`). Agora navega para `/execucoes?exec_id=...`, que a página lê no mount e abre o drawer certo.
- Contract tests (MSW) + fixtures reais (capturadas da instância viva) para `getVersion`, `getUptime`, `getDrift`, `listExecutionsByAutomation`, `getAuditLog`; fixture sintética documentada para `listExecutionArtifacts` (artefatos variam por automação). 5 E2E novos, todos fora do conjunto de screenshot.

### Observado (não corrigido nesta rodada)

- Checklist "nenhum método de `orchestratorApi` sem chamador": 35/45 cobertos. 3 dos 10 restantes são redundância por desenho (dado já embutido em `getOverview()`). **7 são lacunas de UI genuínas** — `getAutomation`/`getAutomationOverview` (sem drawer de detalhe de automação), `getBeneficiamentoDashboard`, `getExecutionLogs` (paginação), `getScheduledJobs`, `setAutomationTestMode`/`setGlobalTestMode` (toggle de sandbox sem UI — mesma classe de risco do pause-all). Registrado para decisão futura.

## [1.3.74] - 03/09/2026

Frontend rodada 2, Onda 5 — performance de render. Invisível: os 4 baselines de screenshot passam sem regeneração; zero mudança de comportamento visível (verificado por oráculo E2E + revisor independente).

### Alterado

- **`React.memo` nos componentes de lista/tile** — `DataTable`, `StatTile`, `TimeSeries`, `Treemap` (o app não tinha nenhum). Acompanhado da estabilização (`useCallback`/`useMemo`) das props nos consumidores, sem a qual o memo é teatro — cada memo tem teste de contagem de render com caso de controle. Nos call sites quentes (polling de `/execucoes`, keystroke de `/beneficiamento`, mensagem de WS no `/monitor`) o bailout acontece de verdade.
- **`TimeSeries` sem `JSON.stringify` no caminho de render.** Eram 2 serializações por render (6 por mensagem de WS com 3 gráficos no Monitor). `structureSignature` concatena só altura + rótulos do eixo + label/tone das séries; a detecção de mudança de valores passou a ser por referência de `lines` (os consumidores memoizam).
- **Console do Monitor: buffer + `requestAnimationFrame`.** `handleMessage` acumula em `useRef` e agenda um único `setLines` por frame (era uma cópia O(n) + re-render por mensagem). Teto de 600 no buffer para a aba em background (rAF suspenso). Auto-scroll passou a depender do id da última linha.
- **Console do Monitor virtualizado** (`src/lib/virtualWindow.ts`, função pura `computeWindow`). Até 300 nós DOM eram remontados a cada frame; agora só a janela visível + overscan, entre dois espaçadores. `white-space: pre-wrap` mantido (linhas longas quebram), estado vazio idêntico. Única lista longa e de alta frequência do app — nenhuma outra foi virtualizada.
- **`BeneficiamentoPage`: séries de gráfico e hints movidos para `useMemo`** — recalculavam a cada tecla na busca. `TingimentoPanel`: `.slice(0, 50)` defensivo nas 3 tabelas cujo tamanho o backend define.

## [1.3.73] - 03/09/2026

Frontend rodada 2, Onda 3 (parcial — 3A/3B/3C) — fundação de tokens. **Invisível por construção:** os 4 baselines de screenshot passam sem regeneração; toda substituição é byte-idêntica (verificada por oráculo E2E + revisor independente). Consolidação estrutural (3D) e derivação de breakpoint no CSS ficam para decisão.

### Alterado (tokens — sem mudar um pixel)

- **Escala nomeada de z-index** em `tokens.css` (`--z-table-header` … `--z-rail`), valores idênticos aos 10 literais que substituiu. O empate em 80 (Toast / CommandPalette / LogViewer-fullscreen) fica anotado como bug latente para a Onda 4 — mudar o valor moveria pixel se algum dia se sobrepuserem.
- **Escala de font-weight** (`--fw-regular` … `--fw-bold`); 20 literais em `*.module.css` + o reset trocados por token (mapeamento exato).
- **Fonte única de breakpoint em JS** (`src/styles/breakpoints.ts`), consumida por `Shell.tsx`. O CSS ainda usa os literais — derivação real (`@custom-media`) é decisão pendente.
- **20 referências diretas a `--graphite-*`** fora de `tokens.css` → aliases semânticos (`--surface-sunken`, `--surface-shimmer`, `--track`, `--track-strong` + os já existentes). Grep de `--graphite-` fora de `tokens.css`: zero (só o espelho JS de `TimeSeries`).
- **Tints, glows e `rgba()` de cor-de-sinal → `color-mix(in srgb, var(--cor) N%, transparent)`** — 21 conversões, todas byte-idênticas (revisor independente conferiu canal por canal). Overlay de modal/gaveta tokenizado (`--scrim`, `--scrim-strong`, `--scrim-color: #070A0D` — cor fria fora da rampa, de propósito).
- **`TimeSeries.tsx` lê a paleta de `tokens.css` via `getComputedStyle`** em vez dos 12 hex fixos (o canvas do uPlot não resolve `var()`). Fallbacks documentados para jsdom. Único ponto do app com hex fora de `src/styles/` — agora só 8 fallbacks de teste.
- **Tokens aditivos** sem consumidor ainda (para a Onda 4): `--container-max: 1440px` (casou com o `max-width` existente), `--opacity-disabled: 0.4` (dominante em `:disabled`), `--focus-ring`, `--dur-slow`, `--icon-sm/md/lg`.
- **Código morto removido de `tokens.css`:** `--sp-7`, `.blueprint-grid`, `.nameplate` (0 usos).

## [1.3.72] - 03/09/2026

Frontend rodada 2, Onda 2 — camada de dados: memória e menos requisição, sem framework novo. Os 4 baselines de screenshot passam **sem regeneração**.

### Alterado

- **`useDiagnostics` reescrito sobre `usePolling`.** Era o único hook do app sem `AbortController` nem guarda de sequência — e roda em toda aba aberta (tick de 10 s); uma resposta atrasada sobrescrevia uma mais nova. Agora herda aborto, guarda de sequência e backoff de 429. Cobertura foi de 0 % para 100 %, com teste de corrida (resposta N-1 chegando depois da N não escreve estado).
- **`getWorkerStatus()` saiu do polling fixo.** `worker` passa a vir de `getHealth().worker` (`SystemHealth` já o carrega). O método fica tipado para a Onda 6.
- **Dedupe do `/health/full` via `skipIfFresh`.** `getOverview` (Painel/Sistema) já traz `health` no payload; enquanto uma dessas telas está aberta, `useDiagnostics` usa esse valor e não faz a própria requisição. **Aba parada em `/painel`: 18 → 6 req/min** (medido no dev server; teto é 120 req/min por IP). Auto-cura fora dessas telas (o cache vence o TTL).
- **Cache stale-while-revalidate leve** (`src/lib/resourceCache.ts`): `Map` de módulo com TTL, chave escolhida pelo chamador. `/painel → /sistema → /painel` deixa de refazer `getOverview` do zero com `Loading` de tela cheia — a remontagem semeia `data` da última resposta. `useAction` ganha `invalidate` (chaves a limpar pós-ação, antes do `onDone`); ações que mutam estado do sistema invalidam `"overview"`.
- **`LiveStatusContext` dividido em dois** — `LiveDataCtx` (health/worker/wsStatus, muda a cada tick) e `LiveEventsCtx` (só `subscribe`, valor estável). `useLiveEvents` consome só o segundo e não re-renderiza no tick de 10 s. `loading`/`error` saem do contexto (sem consumidor).
- **`usePolling.refresh()` durante backoff de 429** deixa de ser no-op silencioso: enfileira para o fim da janela (dispara sozinho, inclusive com `intervalMs=0`) e expõe `refreshQueued`, que o `FreshnessTag` mostra. O mesmo `return` pulava o `finally` e podia prender `loading` em `true` — corrigido.
- **403 de path safety não derruba mais a sessão.** `client.ts` chamava o handler de "não autorizado" (→ `clearKey` → tela de login) para qualquer 401/403. O backend nunca retorna 401 e usa 403 também para path traversal em download de artefato — origem do surto de 403 de 07/08/2026. Agora só derruba em 401 ou 403 cujo corpo casa `/api key/i`.
- Os 2 fetch manuais restantes (`ExecucoesPage` detalhe, `RunbookDrawer` de `AutomacoesPage`) migrados para `useAsyncResource` — nenhum cancelava de verdade a requisição em voo.

## [1.3.71] - 03/09/2026

Frontend rodada 2, Onda 1 — gates e fundação de build (invisível: os 4 baselines de screenshot passam **sem regeneração**).

### Adicionado

- **`ORCHESTRATOR_DASHBOARD_DIST`** sobrepõe `get_dashboard_path()` (`Orchestrator/app/runtime.py`) quando aponta para um diretório existente: `override > Dashboard/dist > Dashboard/`. `Dashboard/dist` é servido ao vivo pela instância de produção desta máquina (`RevalidatedStaticFiles`, `no-cache`), então `npm run build` era efetivamente um deploy e o `pytest -m e2e` não tinha como exercitar um build novo sem trocar a UI de produção. Agora o E2E aponta para um build temporário. 3 testes unitários de precedência.
- Contract tests (`Dashboard/src/__tests__/contract.test.ts`) para `getOverview` e `listExecutions`, com fixtures capturadas da instância viva. Os arrays `EXECUTION_STATUSES`/`OPERATIONAL_STATES`/`SLA_STATUSES` no teste são o gate: se o backend renomear um estado, o teste falha em vez de a UI cair no ramo cinza.

### Alterado (governança / build)

- **ESLint type-aware ligado.** `parserOptions.projectService` + `@typescript-eslint/no-floating-promises`, `no-misused-promises`, `await-thenable` como `error` (estavam inativos num app inteiro sobre promises); `no-for-in-array`, `no-implied-eval`, `no-unnecessary-type-assertion`, `unbound-method` como `warn`. 31 erros corrigidos — em react-router 7 `navigate()` devolve Promise, e `useAction.run`/`usePolling.refresh` são fire-and-forget (`void` no call site).
- **`tsconfig.json`:** `noUncheckedIndexedAccess` + `exactOptionalPropertyTypes`. 71 erros; 2 bugs latentes reais (`logParser.parseLog` e `useFocusTrap` acessavam índice fora de guarda que o TS não enxergava).
- **`vite.config.ts`:** `manualChunks` (função — a forma de objeto quebra no Vite 8/rolldown) separa `react`/`uplot`/`lucide`; `target: es2020`, `sourcemap: "hidden"`, `chunkSizeWarningLimit`. `TimeSeries` sai do barrel `components/ui` (reexportá-lo arrastava o uPlot para o chunk inicial via as páginas estáticas). Resultado medido: chunk `index` de ~105 KB → **22,1 KB gzip**, uPlot em chunk próprio ausente do `index`.
- **Unions do backend viram tipos literais** (`ExecutionStatus`, `OperationalState`, `SlaStatus`, `SlaState`, `HealthStatus`) — o `tsc` passa a acusar comparação contra estado que o backend nunca emite. Achado: `attentionRank` em `/automacoes` comparava `sla_state` contra `"violated"`/`"at_risk"`, valores que `_sla_state` nunca produz (`ok|breached|recovering|unknown`) — o SLA nunca influenciou a ordenação. Comparações mortas removidas (ranks mantidos monotônicos, zero mudança visual); wiring real de `breached`/`recovering` fica para a Onda 4.

## [1.3.70] - 03/09/2026

### Corrigido

- **ORB-07 falhava a execução inteira quando todas as OBs do lote estavam em montagem.** Incidente de 03/09/2026, ciclo das 07:00: a query devolveu 2 linhas, ambas com `CD_CLASSIFICACAO_COR` nulo; nenhuma sobreviveu à validação e a guarda de 26/08 abortou com `exit 1`. Resultado: 3 tentativas, `ExitCode=3` e execução marcada `operator_severity: HIGH` no dashboard — por um caso que se resolve sozinho no ciclo seguinte.
  - A causa é transitória e conhecida: a OB sai de `VW_EXC_OB_PROD_CLASS_COR` **antes** de `PEDPRODUCAOOB.OBMONTADA` virar para `'1'`, então por alguns segundos ela ainda entra na query (LEFT JOIN) sem classificação. Na tentativa 2 a OB #186003 já havia sumido da query — foi montada em 34 segundos. O que tornou o caso visível foi o universo pequeno (2 OBs) somado à cadência horária de [1.3.62].
  - Nova `ClassificacaoNaoResolvidaError`, subclasse de `DadoIncompletoError`: o caminho normal (pular a OB) não muda, mas o extrator passa a distinguir "todas as linhas eram OB em montagem" de "todas as linhas estavam quebradas". A distinção é por **exceção tipada**, não por casamento de string na mensagem.
  - Quando todo o lote é rejeitado por classificação ausente, a execução termina em `exit 2` (nada a notificar). Basta uma linha rejeitada por outro motivo para voltar a `exit 1`.
  - **A guarda de 26/08 continua íntegra**: em nenhum dos dois caminhos o state é tocado. As OBs sumiram da query por estarem montando, e commitar um `orb_state.json.tmp` vazio apagaria as reservas vivas das demais OBs — que era exatamente o bug que a guarda evita.
  - Cobertura: 4 testes novos — exceção tipada distinguindo NULL de valor fora do domínio, separação no `RelatorioValidacao`, o lote todo em montagem virando exit 2 com state preservado, e o lote misto ainda abortando com exit 1.
  - Numerada `1.3.70` (era `1.3.64` no commit `dd8d814`): a revisão geral do frontend, que estava commitada só no `main` local e subiu junto no PR #53, já ocupava de `1.3.64` a `1.3.69`. A mensagem daquele commit preserva o número antigo — corrigi-la exigiria reescrever histórico já publicado.
