---
trigger: glob
globs:
  - "**/*.sql"
  - "**/*oracle*.py"
  - "**/extract_*.py"
  - "**/contracts/_queries*.py"
  - "docs/oracle-schema/**"
---

# Regra de Workspace: Oracle SGTPRD Local-First

Antes de consultar o Oracle ao vivo ou escrever SQL contra `SGTPRD`, siga obrigatoriamente a ordem **Contexto Progressivo (3 Níveis)**:

1. **Nível 0/1 (Roteador + 1 Cartão):** consulte `.github/skills/oracle-schema-navigator/SKILL.md` e carregue **somente** o cartão do domínio necessário em `.github/skills/oracle-schema-navigator/references/` (e `oracle_catalog.py queries "<termo>"` para checar o acervo).
2. **Nível 2 (Catálogo offline):** confirme colunas, tipos, índices, chaves ou DDL de views em `schema.db` via `.venv\Scripts\python Tools\oracle\oracle_catalog.py` (`table`, `cols`, `find`, `path`, `neighbors`, `view`) — **zero rede**.
3. **Oracle ao vivo (último recurso):** use `oracle_catalog.py distinct|sample|check|explain` ou MCP `oracledb` (sempre via `guard_sql.py --exigir-limite`) apenas quando faltar dado dinâmico ou para validar a consulta final.
4. **Tabelas base primeiro:** nunca use views pesadas (`VW_*`) em consultas finais; qualifique tudo com `SGTPRD.` e use bind variables (`:param`).
