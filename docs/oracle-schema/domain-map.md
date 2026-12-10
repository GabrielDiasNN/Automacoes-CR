# Mapa Executivo de Domínios — Schema Oracle SGTPRD

> Atualizado em: **10/12/2026** (verificado contra Oracle SGTPRD ao vivo e catálogo local `docs/oracle-schema/schema.db`).
> Schema real: **3.598 tabelas, 1.725 views, 50 funções, 3 packages, 74.967 colunas visíveis**.
> Este documento é o **mapa executivo** (Automações × 12 Domínios SGTPRD). Os joins detalhados, volumes, enums e armadilhas de cada domínio vivem nos **7 cartões modulares** em [`.github/skills/oracle-schema-navigator/references/`](../../.github/skills/oracle-schema-navigator/references/).

---

## Como Usar (Contexto Progressivo Local-First)

1. **Identifique o domínio** na tabela abaixo e abra **apenas** o cartão correspondente em `.github/skills/oracle-schema-navigator/references/`.
2. **Confirme colunas, tipos, índices e DDL de views offline** via CLI (`schema.db`):
   ```powershell
   .venv\Scripts\python Tools\oracle\oracle_catalog.py table OB
   .venv\Scripts\python Tools\oracle\oracle_catalog.py find "receita bloqueada"
   .venv\Scripts\python Tools\oracle\oracle_catalog.py path OB ITENSPEDIDOGRADE
   .venv\Scripts\python Tools\oracle\oracle_catalog.py view VW_BNF_FASEATUALOB
   .venv\Scripts\python Tools\oracle\oracle_catalog.py queries "tingimento"
   ```
3. **Vá ao Oracle ao vivo somente se faltar dado** (valores dinâmicos via `oracle_catalog.py distinct/sample` ou MCP `oracledb` com `guard_sql.py --exigir-limite`).

---

## Os 12 Domínios Funcionais do SGTPRD

| # | Domínio Funcional | Tabelas Base Principais (`SGTPRD.*`) | Cartão de Referência (Nível 1) |
|---:|---|---|---|
| 1 | **Produção / Beneficiamento (OB)** | `OB`, `OB_FASES`, `OB_PRODUTO`, `FASES_FLUXO`, `DESTINO`, `GRUPO_DESTINO`, `BD_BNF_PRODUCAO_FASE` | [`beneficiamento-ob.md`](../../.github/skills/oracle-schema-navigator/references/beneficiamento-ob.md) |
| 2 | **Programação / Chão de Fábrica (UP)** | `UNIDADE_PROGRAMACAO`, `UP_ORDEM_MVTO`, `MAQUINA`, `GRUPO_MAQUINAS`, `OPERADOR` | [`beneficiamento-ob.md`](../../.github/skills/oracle-schema-navigator/references/beneficiamento-ob.md) |
| 3 | **Peças e Genealogia** | `GERAPECASPRODUTO`, `GERAPECAORIGEMOB`, `GERAPECADESTINOOB`, `GERAPECAORIGEM`, `GERAPECACOMPLPECA`, `GERASTPECAPRODUTO` | [`pecas-genealogia-entrada.md`](../../.github/skills/oracle-schema-navigator/references/pecas-genealogia-entrada.md) |
| 4 | **Entrada / NF / Facção** | `GERAPECANOTAENTRADA`, `MESTRE_NOTA_ENTRADA`, `ITENS_NOTA_ENTRADA`, `LOTE_ITENS_NOTA_ENTR`, `UNIDADE_FABRIL` | [`pecas-genealogia-entrada.md`](../../.github/skills/oracle-schema-navigator/references/pecas-genealogia-entrada.md) |
| 5 | **Comercial / Pedidos / OF** | `PEDIDOCOMERCIAL`, `ITENSPEDIDOCOMERCIAL`, `ITENSPEDIDOGRADE`, `ITENSPEDIDOQTDES`, `OFPEDIDO`, `OFORDENS`, `PEDPRODUCAO`, `PEDPRODUCAOOB` | [`comercial-expedicao-faturamento.md`](../../.github/skills/oracle-schema-navigator/references/comercial-expedicao-faturamento.md) |
| 6 | **Expedição / Romaneio / Faturamento** | `ROMANEIO`, `PRODUTO_ROMANEIO`, `GERAPECAROMSAIDA`, `GERAPECAPEDCOMERCIAL`, `NOTAFISCALCAPA`, `NOTAFISCALITENS`, `BD_FAT_FATURAMENTO` | [`comercial-expedicao-faturamento.md`](../../.github/skills/oracle-schema-navigator/references/comercial-expedicao-faturamento.md) |
| 7 | **Qualidade / Laboratório / Receitas** | `MOVTO_RECEITA`, `CADASTRO_RECEITAS`, `LIGA_CADREC_ITEMREC`, `LABRECEITA_BLOQUEADA`, `LAB_SOLIC`, `LAB_SOLIC_LAUDOS`, `OB_QUALIDADE`, `CLASSIFICACAO_COR`, `COR_FINALIDADE` | [`qualidade-laboratorio-receitas.md`](../../.github/skills/oracle-schema-navigator/references/qualidade-laboratorio-receitas.md) |
| 8 | **Estoque / Cadastros / DW** | `ITENS_ESTOQUE`, `BD_BAS_MASCPRODACAB`, `BD_PRD_MOVPROD`, `GERAMOVIMENTOESTOQUE`, `PESSOASFJ`, `UNIDADE_MEDIDA` | [`estoque-cadastros-engenharia.md`](../../.github/skills/oracle-schema-navigator/references/estoque-cadastros-engenharia.md) |
| 9 | **Engenharia de Produto** | `ENG_PRODG_ACABADO`, `ENG_PRODG_CRU`, `ENGEITEMESTOARTCRU`, `ENGEITEMESTOCOR`, `ENGEITEMESTONIVELGE9`, `VARIANTE_DESENHO` | [`estoque-cadastros-engenharia.md`](../../.github/skills/oracle-schema-navigator/references/estoque-cadastros-engenharia.md) |
| 10 | **Malharia e Teares** | `ORDEM_PRODUCAO_MALHA`, `GERAPECAORDEMMALHA`, `GERAPECACRU`, `FICHA_MALHA`, `FICHA_RETILINEA`, `QUEBRA_AGULHA_MALHAR`, `TB_ESP_PROD_TEOR_MAL` | [`malharia-fiacao-manutencao-quimicos.md`](../../.github/skills/oracle-schema-navigator/references/malharia-fiacao-manutencao-quimicos.md) |
| 11 | **Fiação, Paradas e Manutenção** | `ORDEM_PRODUCAO_FIACA`, `PARADAS_MAQUINA`, `MOTIVOS_PARADAS`, `BD_PRD_PARADAS_MAQ`, `ORDEMMANUTENCAO`, `TABELA_PRD_TURNOS` | [`malharia-fiacao-manutencao-quimicos.md`](../../.github/skills/oracle-schema-navigator/references/malharia-fiacao-manutencao-quimicos.md) |
| 12 | **Químicos e Compras** | `MOVTO_RECEITA`, `ENTREGAS_PEDIDO_COMP`, `ITENS_PEDIDO_COMPRA`, `PEDIDO_COMPRA`, `ITENS_CADASTRO_RECEI` | [`malharia-fiacao-manutencao-quimicos.md`](../../.github/skills/oracle-schema-navigator/references/malharia-fiacao-manutencao-quimicos.md) |

> **Referência transversal (datas seriais, enums `XX2_ENUMERATES`/`XX2_ENUMITEM`, de-para de views pesadas → tabelas base e armadilhas):** [`datas-enums-views-armadilhas.md`](../../.github/skills/oracle-schema-navigator/references/datas-enums-views-armadilhas.md).

---

## Mapa de Automações e Consultas Promovidas × Domínio

| Automação / Consulta Promovida | Domínios | Tabelas Base Principais |
|---|---|---|
| Produção Beneficiamento (runtime) | Produção + Engenharia | `OB`, `OB_FASES`, `OB_PRODUTO`, `FASES_FLUXO`, `DESTINO`, `GRUPO_DESTINO`, `MAQUINA`, `BD_BNF_PRODUCAO_FASE` |
| Receitas Emitidas | Produção + Qualidade | `OB`, `OB_FASES`, `MOVTO_RECEITA`, `UP_ORDEM_MVTO`, `UNIDADE_PROGRAMACAO`, `ITENS_ESTOQUE` |
| Receitas Bloqueadas / Gargalo Receitas | Qualidade + Produção | `OB`, `OB_FASES`, `OB_PRODUTO`, `CADASTRO_RECEITAS`, `LIGA_CADREC_ITEMREC`, `LABRECEITA_BLOQUEADA` |
| OBs Paradas Fase / Fila Tingimento | Produção + Programação | `OB`, `OB_FASES`, `OB_PRODUTO`, `UNIDADE_PROGRAMACAO`, `UP_ORDEM_MVTO`, `MAQUINA`, `GERAPECAORIGEMOB` |
| OBs Restrição Branco (ORB-07) | Qualidade + Peças | `OB`, `OB_FASES`, `OB_PRODUTO`, `CADASTRO_RECEITAS`, `CLASSIFICACAO_COR`, `GERAPECASPRODUTO`, `COR_FINALIDADE`, `TIPO_FINALIDADE_FIO` |
| Montagem de Terceirizados / Risco Ramas | Produção + Comercial + Peças | `OB`, `OB_FASES`, `OB_PRODUTO`, `PEDPRODUCAOOB`, `PEDPRODUCAO`, `OFORDENS`, `OFPEDIDO`, `ITENSPEDIDOQTDES`, `ITENSPEDIDOGRADE`, `PEDIDOCOMERCIAL` |
| Sincronismo Malha × Ribana | Produção + Comercial + Expedição | `OB`, `OB_FASES`, `OB_PRODUTO`, `PEDIDOCOMERCIAL`, `ITENSPEDIDOCOMERCIAL`, `GERAPECADESTINOOB`, `ROMANEIO`, `BD_BAS_MASCPRODACAB` |
| Controle / Ruptura de Químicos | Químicos + Estoque + Compras | `MOVTO_RECEITA`, `OB_FASES`, `ENTREGAS_PEDIDO_COMP`, `ITENS_PEDIDO_COMPRA`, `PEDIDO_COMPRA`, `ITENS_ESTOQUE` |
| Qualidade na Montagem / Restrição | Qualidade + Peças + Malharia | `OB`, `OB_FASES`, `GERAPECAORIGEMOB`, `GERAPECASPRODUTO`, `GERAPECACRU`, `GRUPO_MAQUINAS`, `MAQUINA` |
| Sentinela Preço Zero Pedidos | Comercial + Estoque | `PEDIDOCOMERCIAL`, `ITENSPEDIDOCOMERCIAL`, `ITENSPEDIDOGRADE`, `ITENS_ESTOQUE`, `PESSOASFJ`, `XX2_ENUMITEM` |

---

## Regras Críticas de SQL no SGTPRD

1. **Tabelas base primeiro:** escreva SQL contra tabelas físicas (`SGTPRD.*`). Use views (`VW_*`) apenas para descobrir regras/joins via `oracle_catalog.py view <VW_NOME>` — nunca como dependência de produção (muitas views `VW_PI_*` e `VW_ESP_*` encapsulam 50–189 objetos e derrubam sessões por `ORA-00028`).
2. **Prefixo e binds obrigatórios:** sempre `SGTPRD.<objeto>` e bind variables (`:param`), nunca interpolação nem `SELECT *`.
3. **Colunas corretas (bugs já corrigidos):**
   - Produto na `OB`: `OB.CODIGO_REDUZIDO` (em `OB_PRODUTO` é `CODPRO_REDUZIDO`; **não** existe `OB.CODPRO_REDUZIDO`).
   - Status da `OB`: `OB.STATUS` (`STATUS <> 0` = aberta; **não** existe `OB.SITUACAO`).
   - Descrição da fase: `FASES_FLUXO.DESCRICAO_FASE` (**não** existe `FASES_FLUXO.DESCRICAO`).
   - Chave de operador: `OPERADOR.CODIGO` (**não** existe `OPERADOR.IDOPERADOR`).
4. **Joins não-FK críticos:** `OB_FASES.NUMEROORDEMMOVIMENTO = MOVTO_RECEITA.NUMEROORDEM`; `UP_ORDEM_MVTO.NUMEROORDEMREAL = OB.NUMERO_OB`; `OFORDENS.NUMEROPEDPRODUCAO = PEDPRODUCAO.NUMERO`; `GRUPO_MAQUINAS` sempre por `(SETOR, GRUPO)`.
5. **Agregação de strings:** use `LISTAGG(col, ', ' ON OVERFLOW TRUNCATE '...') WITHIN GROUP (ORDER BY ...)`. Evite `SGTPRD.OPTSTRAGGR*` e `WM_CONCAT` (gargalo PL/SQL linha a linha; mantidos apenas em legado).
6. **Datas seriais e regras de negócio:** consulte [`datas-enums-views-armadilhas.md`](../../.github/skills/oracle-schema-navigator/references/datas-enums-views-armadilhas.md) e [`consultas/REGRAS_NEGOCIO.md`](consultas/REGRAS_NEGOCIO.md) — **não** duplique valores voláteis aqui.
