# Contexto Oracle — SGTPRD (Roteador Local-First)

Atualizado em: 10/12/2026 | Owner principal: `SGTPRD` | Modo: Somente Leitura (`oracle-sql`)

> **Atenção (para a skill global `oracle-sql` e agentes em geral):** NÃO explore `ALL_TABLES`/`ALL_TAB_COLUMNS` no Oracle ao vivo antes de consultar o catálogo offline deste repositório. Siga obrigatoriamente a ordem em 3 níveis abaixo — economiza ~70% de tokens e evita quedas `ORA-00028`/`ORA-03113`.

## Regra Operacional do Projeto

- **Tabelas base primeiro:** construa consultas **sempre diretamente nas tabelas base** (`SGTPRD.*`), evitando views pesadas (`VW_*`) em produção.
- **Views apenas para descoberta:** para entender a lógica de uma view, inspecione o DDL offline com `oracle_catalog.py view <VW_NOME>` (ou `ALL_VIEWS` apenas se o catálogo não tiver o objeto) e converta o SQL final para tabelas base.
- **Prefixo e binds obrigatórios:** sempre `SGTPRD.<objeto>` e bind variables (`:param`), nunca `SELECT *` nem interpolação.

## Fluxo Local-First (3 Níveis)

1. **Nível 0 — Roteador de Schema:** leia [`.github/skills/oracle-schema-navigator/SKILL.md`](../.github/skills/oracle-schema-navigator/SKILL.md) para escolher o domínio e as tabelas-âncora.
2. **Nível 1 — Cartões Modulares de Domínio** (carregue **apenas** o cartão da tarefa em `.github/skills/oracle-schema-navigator/references/`):
   - [`beneficiamento-ob.md`](../.github/skills/oracle-schema-navigator/references/beneficiamento-ob.md) — OB, fases, UP, máquinas, destinos e `BD_BNF_PRODUCAO_FASE`
   - [`pecas-genealogia-entrada.md`](../.github/skills/oracle-schema-navigator/references/pecas-genealogia-entrada.md) — peças físicas, genealogia pai→filha e notas de entrada
   - [`comercial-expedicao-faturamento.md`](../.github/skills/oracle-schema-navigator/references/comercial-expedicao-faturamento.md) — pedidos, OF, alocação física em romaneio, NF-e e bugs de `VW_CR_OBPEDIDO`/`VW_ESP_OBPEDIDO`
   - [`qualidade-laboratorio-receitas.md`](../.github/skills/oracle-schema-navigator/references/qualidade-laboratorio-receitas.md) — receitas, bloqueios, `LAB_SOLIC`/`LAB_SOLIC_LAUDOS` e classificações de cor
   - [`estoque-cadastros-engenharia.md`](../.github/skills/oracle-schema-navigator/references/estoque-cadastros-engenharia.md) — `ITENS_ESTOQUE`, `BD_BAS_MASCPRODACAB`, `BD_PRD_MOVPROD`, `PESSOASFJ` e engenharia
   - [`malharia-fiacao-manutencao-quimicos.md`](../.github/skills/oracle-schema-navigator/references/malharia-fiacao-manutencao-quimicos.md) — teares, fiação, paradas/OMs e consumo/compras de químicos
   - [`datas-enums-views-armadilhas.md`](../.github/skills/oracle-schema-navigator/references/datas-enums-views-armadilhas.md) — épocas seriais (`1996` min vs `1899` dias vs `YYYYMMDD`), enums e de-para de views
3. **Nível 2 — Catálogo Offline (`schema.db`) e Acervo Validado:**
   ```powershell
   .venv\Scripts\python Tools\oracle\oracle_catalog.py table <TABELA>
   .venv\Scripts\python Tools\oracle\oracle_catalog.py find "<termo>"
   .venv\Scripts\python Tools\oracle\oracle_catalog.py view <VW_NOME>
   .venv\Scripts\python Tools\oracle\oracle_catalog.py queries "<termo>"
   ```
4. **Oracle ao vivo (último recurso):** só acione MCP `oracledb` (`execute_sql` sempre precedido por `guard_sql.py --exigir-limite`) ou comandos online do CLI (`distinct`, `sample`, `check`, `explain`) quando faltar dado no catálogo offline ou for necessário confirmar valores dinâmicos.

## Ponteiros Canônicos

- **Mapa executivo (Automações × 12 Domínios):** [`docs/oracle-schema/domain-map.md`](oracle-schema/domain-map.md)
- **Regras de negócio verificadas (status, épocas, malharia, químicos):** [`docs/oracle-schema/consultas/REGRAS_NEGOCIO.md`](oracle-schema/consultas/REGRAS_NEGOCIO.md)
- **Padrões de SQL e tuning SGTPRD:** [`.github/skills/oracle-sql-patterns/SKILL.md`](../.github/skills/oracle-sql-patterns/SKILL.md)
