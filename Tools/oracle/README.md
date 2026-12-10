# Tools/oracle/

Ferramentas Python do acervo e do catálogo Oracle (`SGTPRD`). Rodar sempre da raiz do repositório, com o `.venv` do projeto: `.venv\Scripts\python Tools\oracle\<ferramenta>.py`.

| Ferramenta | Para quê |
| :--- | :--- |
| `oracle_catalog.py` | Consultar o catálogo local (`docs/oracle-schema/schema.db` + `core-graph.json`) sem ir à rede: `domains` (lista os 12 domínios e seus cartões Nível 1), `table` (ficha completa + cabeçalho enriquecido com `Domain`/`Card`/`Tier`/`Usage`/`Logical joins`), `cols`, `find`, `path` e `neighbors` (mostram arestas `[fk]` e `[logical]`), `view` (DDL offline), `usage`, `queries` (busca em `CATALOGO_QUERIES.md`); e 4 subcomandos online com guard fail-closed (`distinct`, `sample`, `check`, `explain`) |
| `build_oracle_catalog.py` | Reconstruir `docs/oracle-schema/schema.db` contra o Oracle ao vivo (~20–30 s) |
| `gerar_core_graph.py` | Gerar e validar (`--check`) `docs/oracle-schema/core-graph.json` (v2.2.0: nós enriquecidos com `domain`, `domain_card`, `usage_count`, `volume_tier` + `logical_edges` não-FK validadas contra `schema.db` + filtro de DDL de índices) |
| `validar_sql_oracle.py` | Guard + parse + execução de 1 linha das consultas do acervo; define `CONSULTAS_ROOT` (fonte única do caminho do acervo) |
| `validar_partes_oracle.py` | Conferir trechos críticos de consultas pesadas |
| `medir_sql_oracle.py` / `auditar_acervo_sql.py` | Medir o custo do fetch completo (mediana de N runs) e varrer o acervo |
| `comparar_equivalencia.py` | Provar que uma reescrita devolve exatamente a mesma saída |
| `gerar_catalogo_sql.py` | Gerar `docs/oracle-schema/consultas/CATALOGO_QUERIES.md` (`--check` roda no pytest; `--evidencia <json>` atualiza `validacao_status.json`; `--prune-orphans` remove entradas órfãs de queries promovidas/removidas) |
| `guard_sql.py` | Wrapper versionado do guard SQL (aceita CTE com lista de colunas); delega ao guard canônico da skill `oracle-sql`, fonte única da regra de `GROUP BY GROUPING SETS (` |
| `mcp_server.py` | Servidor MCP nativo JSON-RPC 2.0 (STDIO) para Oracle (ERP SGT / Data Center Unifique) com driver adaptativo Thin/Thick, WAN tuning, watchdog e proteção Read-Only |
| `Install-InstantClient19c.ps1` | Instala o Instant Client 19c a partir de um ZIP já baixado (não baixa nada), replica `tnsnames.ora`/`sqlnet.ora` e atualiza `ORACLE_CLIENT_LIB_DIR`, `ORACLE_CLIENT_PATH` e `TNS_ADMIN` no `.env` (backup fora do repositório). `-DryRun` mostra o plano |

Fluxo completo de validação: `docs/oracle-schema/consultas/README.md`. Arquitetura de contexto progressivo (3 níveis): `.github/skills/oracle-schema-navigator/SKILL.md`. Saídas soltas de execução vão em `Tools/evidencias/` (ignorada pelo git).
