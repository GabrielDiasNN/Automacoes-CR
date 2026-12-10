# docs/oracle-schema/

Grafo de contexto e catálogo local do schema Oracle SGTPRD. Existe para que
nenhuma sessão precise reexplorar o dicionário de dados do Oracle (3.598
tabelas, 1.725 views, 74.967 colunas visíveis em 10/12/2026) para escrever SQL novo.

## Arquitetura de Contexto Progressivo (3 Níveis)

Para economizar tokens (~70–76% no bootstrap) e evitar quedas de rede (`ORA-00028`)
durante exploração, o contexto Oracle é organizado em 3 níveis carregados sob demanda:

| Nível | Camada | Onde vive | Quando carregar |
|---|---|---|---|
| **Nível 0** | Roteador ultracompacto | [`.github/skills/oracle-schema-navigator/SKILL.md`](../../.github/skills/oracle-schema-navigator/SKILL.md) (e ponteiro em [`docs/oracle-contexto.md`](../oracle-contexto.md)) | Sempre ao iniciar uma tarefa Oracle no repo |
| **Nível 1** | 7 cartões modulares de domínio | [`.github/skills/oracle-schema-navigator/references/`](../../.github/skills/oracle-schema-navigator/references/) | Carregar **somente** o cartão do domínio da tarefa (55–85 linhas cada) |
| **Nível 2** | Catálogo completo, grafo e acervo | `schema.db` (via CLI `oracle_catalog.py`), `core-graph.json`, `consultas/CATALOGO_QUERIES.md`, `consultas/REGRAS_NEGOCIO.md` | Consultar sob demanda via CLI — nunca ler `schema.db`, `core-graph.json` ou `CATALOGO_QUERIES.md` inteiros |

## O que é versionado e o que não é

| Arquivo | Versionado? | Como é gerado |
|---|---|---|
| `domain-map.md` | Sim | Mapa executivo (Automações × 12 Domínios); aponta detalhes para os 7 cartões do Nível 1 |
| `schema-graph.md` | Sim | Curadoria humana (diagramas Mermaid das automações centrais) |
| `core-graph.json` | Sim | Gerado — objetos referenciados via `SGTPRD.<nome>` pelos `.sql` do repo + FKs entre eles |
| `schema.db` | **Não** (gitignored, ~35MB) | Gerado — catálogo completo do schema real (tabelas, views, colunas, índices, FKs, DDL de views) |

`schema.db` e `core-graph.json` nunca devem ser lidos diretamente por um agente —
a interface é sempre `Tools/oracle/oracle_catalog.py`, que devolve só o que foi pedido.

## Consultas de referência

O acervo de consultas SQL validadas e catalogadas (13 pastas por processo, catálogo gerado, evidência de validação no Oracle) vive em [`consultas/`](consultas/README.md), junto deste catálogo do schema. Para buscar consultas existentes sem carregar `consultas/CATALOGO_QUERIES.md` inteiro, use `Tools/oracle/oracle_catalog.py queries "<termo>"`: só as consultas ✅ são referência canônica; as demais são inventário não validado.

## Como reconstruir

```powershell
# Catalogo completo (schema.db) — ~30s, uma conexao Oracle por query
.venv\Scripts\python Tools\oracle\build_oracle_catalog.py

# Build rapido, sem o texto das views
.venv\Scripts\python Tools\oracle\build_oracle_catalog.py --skip-view-source

# Regenerar core-graph.json a partir do schema.db + .sql versionaveis do repo
.venv\Scripts\python Tools\oracle\gerar_core_graph.py
# Antes do PR que adiciona/altera .sql: falha se o JSON nao refletir o repo
.venv\Scripts\python Tools\oracle\gerar_core_graph.py --check
```

`core-graph.json` conta toda ocorrência de `SGTPRD.<nome>` nos `.sql` rastreados
ou não ignorados pelo git — inclusive em comentários (ex.: um
`--CREATE OR REPLACE VIEW` desativado). Nomes que não existem no `schema.db`
vão para `unknown_references` em vez de virarem nós; confira cada um antes de
tratá-lo como drift real do ERP.

Rode o rebuild quando o ERP mudar de forma perceptível (nova automação usa
tabela desconhecida, `Tools/oracle/oracle_catalog.py usage` reporta drift, ou uma
coluna/tabela documentada nos cartões de domínio não é encontrada pelo CLI).

## Como consultar

Ver `Tools/oracle/oracle_catalog.py --help` e a skill `oracle-schema-navigator`
(`.github/skills/oracle-schema-navigator/SKILL.md`) para o contrato completo (8 comandos offline + 4 online):

```powershell
# Offline (contra schema.db / acervo local — instantaneo, zero risco de ORA-00028)
.venv\Scripts\python Tools\oracle\oracle_catalog.py table OB
.venv\Scripts\python Tools\oracle\oracle_catalog.py find "receita bloqueada"
.venv\Scripts\python Tools\oracle\oracle_catalog.py path OB ITENSPEDIDOGRADE
.venv\Scripts\python Tools\oracle\oracle_catalog.py neighbors OB
.venv\Scripts\python Tools\oracle\oracle_catalog.py view VW_BNF_FASEATUALOB
.venv\Scripts\python Tools\oracle\oracle_catalog.py queries "tingimento"
.venv\Scripts\python Tools\oracle\oracle_catalog.py usage

# Online (Oracle ao vivo, com guard_sql + retry — usar so quando faltar dado offline)
.venv\Scripts\python Tools\oracle\oracle_catalog.py distinct CLASSIFICACAO_COR CODIGO_CLASSIFICACAO --with-desc
```

## Nota sobre a rede até o Oracle

A conexão desta máquina ao Oracle de produção é derrubada
(`ORA-00028`/`ORA-03113`) após poucos segundos de uso contínuo,
independentemente de haver atividade — medido durante a construção deste
catálogo. Por isso `build_oracle_catalog.py` e os comandos online de
`oracle_catalog.py` abrem uma conexão nova por query (nunca reusam uma
conexão entre chamadas) e decoram cada chamada com o mesmo circuit
breaker + retry (`lib/python/oracle_retry.make_oracle_retry`) usado pelos
extratores de domínio em produção. Isso não é uma escolha de design — é
uma restrição desta rede, aprendida por tentativa e erro.

## MCP `oracledb` (via Antigravity) como alternativa pontual

Existe um servidor MCP (`oracledb`, MCP Toolbox for Databases) configurado
para o Antigravity/Gemini em `~/.gemini/config/mcp_config.json`, apontando
para o mesmo banco. Ele expõe `execute_sql`, `list_tables`, `get_query_plan`
e afins — útil para exploração ad-hoc ou para pegar um plano de execução real
vindo do banco, mas **não substitui o catálogo**: `execute_sql` roda o SQL
que você já escreveu (sempre após `guard_sql.py --exigir-limite`), não substitui
a descoberta offline nos cartões/CLI, e cada ferramenta MCP declarada custa
tokens em toda sessão mesmo sem uso. O caminho padrão continua sendo o fluxo
Local-First (Cartão → CLI `oracle_catalog.py` → Oracle ao vivo só se necessário).
Se for registrar esse MCP no Claude Code, use escopo local (nunca `.mcp.json`
do projeto — a config do Antigravity traz usuário e senha em texto puro) e
mantenha-o desabilitado por padrão, ligando via `/mcp` só quando precisar.
