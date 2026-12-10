---
name: oracle-schema-navigator
description: Use when discovering tables, columns, joins, enums, date formats, or business domains in Oracle SGTPRD before writing SQL, or when navigating the local schema catalog instead of querying the live database.
---

## Purpose

Roteador **Nível 0** de contexto progressivo para o schema Oracle `SGTPRD` (3.598 tabelas, 1.725 views, ~75 mil colunas). Permite localizar rapidamente tabelas base, chaves de junção não óbvias, enums e armadilhas sem carregar o dicionário inteiro nem gastar consultas de descoberta no Oracle ao vivo.

## When to Use

Ativar sempre antes de escrever ou revisar SQL contra o Oracle `SGTPRD`:

- Identificar em qual domínio de negócio estão os dados desejados
- Obter tabelas físicas base, volumes reais e junções canônicas de um domínio
- Confirmar nomes exatos de colunas, tipos, índices, chaves ou DDL de views localmente
- Verificar se já existe consulta validada no acervo antes de escrever uma nova

## Do Not Use When

- Para CTEs complexas, tuning de performance, anti-patterns ou benchmark SQL: use `oracle-sql-patterns`.
- Para executar SQL ao vivo via MCP `oracledb` (trava `guard_sql.py` e limite de linhas): siga a skill global `oracle-sql`.
- Para substituir views pesadas por tabelas indexadas em lote com prova de equivalência: siga a skill global `revisao-queries-oracle`.
- Para padrões Python (`oracle_extract.py`, batch, mypy): use `python-enterprise-standard`.
- Para segurança de runtime, segredos e logging estruturado: use `automation-runtime-safety`.

## Fluxo Local-First (3 Níveis)

Regra operacional central: **tabelas físicas base primeiro; views (`VW_*`) apenas para descoberta de lógica/DDL** (via `oracle_catalog.py view`, sem consultar a view em produção).

1. **Nível 0 — Roteamento e acervo (este arquivo + busca rápida):**
   - Antes de criar SQL novo, busque consultas já validadas (evita ler `CATALOGO_QUERIES.md` inteiro):
     ```powershell
     .venv\Scripts\python Tools\oracle\oracle_catalog.py queries "<termo>"
     ```
2. **Nível 1 — Cartão do domínio (carregar SOMENTE 1 cartão em `references/`):**
   - Identifique o domínio na tabela abaixo e abra apenas o cartão correspondente (~60–85 linhas).
3. **Nível 2 — Catálogo offline `schema.db` (~35 MB, nunca ler diretamente):**
   - Confirme fatos pontuais (coluna existe? tipo? índice? FK? DDL de view?) com custo mínimo e **zero rede**:
     ```powershell
     .venv\Scripts\python Tools\oracle\oracle_catalog.py domains
     .venv\Scripts\python Tools\oracle\oracle_catalog.py table <OBJETO>
     .venv\Scripts\python Tools\oracle\oracle_catalog.py cols <TABELA> --like <PADRAO>
     .venv\Scripts\python Tools\oracle\oracle_catalog.py find "<termo>"
     .venv\Scripts\python Tools\oracle\oracle_catalog.py path <ORIGEM> <DESTINO>
     .venv\Scripts\python Tools\oracle\oracle_catalog.py neighbors <TABELA>
     .venv\Scripts\python Tools\oracle\oracle_catalog.py view <VW_NOME>
     .venv\Scripts\python Tools\oracle\oracle_catalog.py usage
     ```
4. **Online (somente se faltar dado dinâmico ou para validar SQL real):**
   - Comandos online do CLI (passam pelo guard fail-closed): `distinct`, `sample`, `check`, `explain`.
   - Para consultas exploratórias ad-hoc via MCP `oracledb`, aplique estritamente o protocolo da skill global `oracle-sql` (`guard_sql.py --exigir-limite`).

## Índice de Domínios (12 Domínios → 7 Cartões)

| Domínios do ERP SGTPRD | Tabelas-Âncora | Cartão (Nível 1) |
| :--- | :--- | :--- |
| **1. Beneficiamento/OB · 2. Programação/UP** | `OB`, `OB_FASES`, `OB_PRODUTO`, `FASES_FLUXO`, `UNIDADE_PROGRAMACAO`, `UP_ORDEM_MVTO`, `BD_BNF_PRODUCAO_FASE`, `DESTINO`, `GRUPO_DESTINO` | `references/beneficiamento-ob.md` |
| **3. Peças & Genealogia · 10. Entrada/NF/Facção** | `GERAPECASPRODUTO` (14M), `GERAPECAORIGEMOB`, `GERAPECADESTINOOB`, `GERAPECAORIGEM`, `GERAPECANOTAENTRADA`, `LOTE_ITENS_NOTA_ENTR`, `MESTRE_NOTA_ENTRADA` | `references/pecas-genealogia-entrada.md` |
| **8. Comercial/Pedidos/OF · 9. Expedição/Romaneio/Faturamento** | `PEDIDOCOMERCIAL`, `ITENSPEDIDOGRADE`, `OFORDENS`, `OFPEDIDO`, `PEDPRODUCAOOB`, `ROMANEIO`, `PRODUTO_ROMANEIO`, `GERAPECAROMSAIDA`, `NOTAFISCALCAPA`, `BD_FAT_FATURAMENTO` | `references/comercial-expedicao-faturamento.md` |
| **4. Qualidade / Laboratório / Receitas** | `MOVTO_RECEITA`, `CADASTRO_RECEITAS`, `LIGA_CADREC_ITEMREC`, `LABRECEITA_BLOQUEADA`, `LAB_SOLIC`, `LAB_SOLIC_LAUDOS`, `CLASSIFICACAO_COR`, `OB_QUALIDADE` | `references/qualidade-laboratorio-receitas.md` |
| **5. Estoque · 11. Cadastros/Engenharia · 12. DW (`BD_*`)** | `ITENS_ESTOQUE`, `BD_BAS_MASCPRODACAB`, `BD_PRD_MOVPROD` (61,5M), `GERAMOVIMENTOESTOQUE` (120M), `ENGEITEMESTO*`, `MAQUINA`, `GRUPO_MAQUINAS`, `PESSOASFJ` | `references/estoque-cadastros-engenharia.md` |
| **5b. Químicos/Compras · 6. Malharia · 7. Fiação · 11b. Paradas/Manutenção** | `ORDEM_PRODUCAO_MALHA`, `GERAPECAORDEMMALHA`, `ORDEM_PRODUCAO_FIACA`, `PARADAS_MAQUINA`, `MOTIVOS_PARADAS`, `ORDEMMANUTENCAO`, `PEDIDO_COMPRA`, `CUSTMOVICONSUMOQUIM` | `references/malharia-fiacao-manutencao-quimicos.md` |
| **Transversal: Datas, Enums, Views → Tabelas e Funções** | Datas `NUMBER`/`FLOAT`/`DATE`, `XX2_ENUMERATES`, `VW_ENU_*`, de-para de views pesadas (`VW_PI_*`, `VW_ESP_*`) | `references/datas-enums-views-armadilhas.md` |

## Related Skills

- `oracle-sql-patterns` para CTEs canônicas, filtros validados, anti-patterns de performance e benchmarks.
- `python-enterprise-standard` para extração Python com `lib/python/oracle_extract.py` e qualidade de código.
- `automation-runtime-safety` para segurança de runtime, bind variables e logging estruturado.
- `ai-native-development-standard` para atualizar documentação viva após mudanças no schema.

## Non-Negotiable Rules

- **Prefixo obrigatório:** qualificar todo objeto com `SGTPRD.<objeto>` (ausência causa `ORA-00942`).
- **Bind variables:** usar `:param` em código de produção; nunca interpolar valores em strings SQL.
- **Tabelas base primeiro:** evitar `VW_*` pesadas em consultas finais; usar `oracle_catalog.py view` apenas para inspecionar a DDL.
- **Colunas confirmadas em `OB` e `FASES_FLUXO`:** usar `OB.CODIGO_REDUZIDO` (não `CODPRO_REDUZIDO`), `OB.STATUS <> 0` (não `SITUACAO`), `FASES_FLUXO.DESCRICAO_FASE` (não `DESCRICAO`) e `OPERADOR.CODIGO` (não `IDOPERADOR`).
- **Tabelas massivas (>5M linhas):** nunca acessar `GERAPECASPRODUTO` (14M), `BD_PRD_MOVPROD` (61,5M) ou `GERAMOVIMENTOESTOQUE` (120M) sem filtro seletivo indexado; `BD_BNF_PRODUCAO_FASE` não tem índice iniciado por `NUMERO_OB` (filtrar por `DATA_FIM`/`DATA_HORA_FIM` ou pré-filtrar OBs).
- **Conexão Python:** usar sempre `lib/python/oracle_extract.py` (nunca recriar lógica de conexão ou retry).

## Repo-Specific Constraints

- Camada versionada: cartões em `.github/skills/oracle-schema-navigator/references/`, mapa executivo em `docs/oracle-schema/domain-map.md`, grafo programático em `docs/oracle-schema/core-graph.json` (nunca ler inteiro no chat — ~95k tokens) e regras de negócio detalhadas em `docs/oracle-schema/consultas/REGRAS_NEGOCIO.md`.
- Camada completa offline (gitignored): `docs/oracle-schema/schema.db`, reconstruída via `.venv\Scripts\python Tools\oracle\build_oracle_catalog.py`.
- Mirrors desta skill em `.gemini/skills/oracle-schema-navigator/` e `.claude/skills/oracle-schema-navigator/` são junctions (não editar diretamente).
- Para qualquer valor de domínio usado em decisão de negócio, confirmar com `oracle_catalog.py distinct <TABELA> <COLUNA> --with-desc` antes de confiar em texto estático.

## Validation

```powershell
# Confirmar catálogo offline (zero rede)
.venv\Scripts\python Tools\oracle\oracle_catalog.py table OB
.venv\Scripts\python Tools\oracle\oracle_catalog.py queries "romaneio"

# Sincronizar mirrors e validar governança de skills
pwsh -NoProfile -ExecutionPolicy Bypass -File Tools/New-SkillMirrors.ps1
pwsh -NoProfile -ExecutionPolicy Bypass -File Tools/Test-SkillsGovernance.ps1 -BasePath .

# Reconstruir catálogo contra o Oracle ao vivo (~30s)
.venv\Scripts\python Tools\oracle\build_oracle_catalog.py
```

## Troubleshooting

- **ORA-00942**: faltou o prefixo `SGTPRD.` ou o objeto não existe/foi removido — confirmar com `oracle_catalog.py find`.
- **ORA-00904**: nome de coluna divergente (`OB.SITUACAO`, `OB.CODPRO_REDUZIDO`, `OPERADOR.IDOPERADOR` não existem) — confirmar com `oracle_catalog.py cols <TABELA> --like <PADRAO>`.
- **Catálogo não encontrado**: reconstruir `docs/oracle-schema/schema.db` com `build_oracle_catalog.py`.
- **ORA-00028 / sessão derrubada (4–6 s)**: consulta excedeu o budget de rede — ver `oracle-sql-patterns` (`references/performance-e-anti-patterns.md`).

## Pre-Delivery Checklist

- O domínio foi consultado no cartão correto de `references/` e os nomes exatos foram confirmados no catálogo?
- Todos os objetos usam tabelas físicas base com prefixo `SGTPRD.`?
- Junções não-FK (`NUMEROORDEMREAL`, `NUMEROORDEMMOVIMENTO`, `NUMEROOB`, `(SETOR, GRUPO)`) estão corretas?
- Tabelas acima de 1M linhas possuem filtro seletivo indexado e sem função sobre a coluna?
- Parâmetros usam bind variables (`:param`) e o SQL foi checado com `oracle_catalog.py check`?
