# Cartão de Domínio: Estoque, Cadastros, Engenharia e Fatos DW (`BD_*`)

> Nível 1 de `oracle-schema-navigator`. Cobre os domínios **5. Estoque / Almoxarifado**, **11. Engenharia / Cadastros / Máquinas** e **12. DW / Fatos Materializados (`BD_*`)**.

## Tabelas Físicas Centrais

| Tabela (`SGTPRD.*`) | Linhas | Papel e Chaves |
| :--- | ---: | :--- |
| `ITENS_ESTOQUE` | 25K | Master universal de itens (122 usos no acervo). Chave natural `CODIGO_REDUZIDO`. Contém `DESCRICAO`, `TIPO_ITEM`, `SITUACAO`, `LINHA_PRODUTO`. |
| `BD_BAS_MASCPRODACAB` | — | **Decodificador de produto acabado** (`CODIGO_REDUZIDO`): `ARTIGO`, `COR`, `ESTRUTURA`, `DESCR_COR`, `DESCR_CLASSIF_COR`, `CODIGO_ALTERNATIVO`. |
| `ENGEITEMESTOARTCRU` / `COR` / `NIVELGE9` | 10K / 4,4K / 4,4K | Níveis de máscara de engenharia do item (substituem `VW_NIVEIS_MASC_INSUMO` — 189 deps — e `VW_BAS_NIVEIS_REDUZ` — 105 deps). |
| `ENG_PRODG_ACABADO` / `VARIANTE_DESENHO` | — | Especificações técnicas do produto acabado (`REDUZIDO_AGRUPADOR`: gramatura, largura) e variantes (`MAQ_PADRAO_PRODUCAO → MAQUINA`). |
| `TB_FICHA_TECNICA_PROD` | 4,3M | Ficha técnica detalhada de produtos. |
| `MAQUINA` / `GRUPO_MAQUINAS` / `UNIDADE_FABRIL` | — | Máquinas `(SETOR, NUMERO_MAQUINA)`, grupos `(SETOR, GRUPO)` e unidades fabris. |
| `PESSOASFJ` / `OPERADOR` | — | Clientes/fornecedores (`IDPESSOAFJ`) e operadores (`CODIGO` — **não** `IDOPERADOR`). |
| `GERAMOVIMENTOESTOQUE` / `GERAMOVIESTOOPER` | **120M / 304M** | Movimentos de estoque (`DTDOCUMENTO` DATE) e operações. **Extremamente massivas — filtrar sempre por janela curta indexada.** |
| `REQUISICAO` | **73,8M** | Requisições de estoque/almoxarifado (`DATA_REQUISICAO` NUMBER `YYYYMMDD`). |
| `FECHAMENTO_ESTOQUE_A` / `ESTOQUE_FILIAIS` | 781K / 25K | Saldos de fechamento mensal e estoque por filial (preferir frente a `VW_ESTO_SALDO`). |
| `BD_PRD_MOVPROD` | **61,5M** | Fato DW de movimentação de produção/estoque (ex.: mov. 37). Filtro temporal indexado obrigatório em `PRODUCAO_DATA` (`DATE`). |
| `BD_PRD_PECAS_CRUACA` / `REVCRU` / `REVACA` | 11,7M / 5,6M / 5,5M | Fatos DW de peças cruas, acabadas e revisões. |

## Junções Canônicas

```sql
-- 1. Decodificador de produto acabado (evita VW_BAS_NIVEIS_REDUZ / VW_NIVEIS_MASC_INSUMO)
LEFT JOIN SGTPRD.BD_BAS_MASCPRODACAB BP ON BP.CODIGO_REDUZIDO = OB.CODIGO_REDUZIDO

-- 2. Máquina -> Grupo de Máquinas (SEMPRE chave composta SETOR + GRUPO!)
JOIN SGTPRD.MAQUINA MAQ          ON MAQ.NUMERO_MAQUINA = OBF.NUMERO_MAQUINA
JOIN SGTPRD.GRUPO_MAQUINAS GRM   ON GRM.SETOR = MAQ.SETOR AND GRM.GRUPO = MAQ.GRUPO
LEFT JOIN SGTPRD.UNIDADE_FABRIL UF ON UF.CODIGO_UNIDADE_FABRI = GRM.UNIDADE_FABRIL

-- 3. Operador (chave é CODIGO, não IDOPERADOR)
LEFT JOIN SGTPRD.OPERADOR OP ON OP.CODIGO = VPF.OPERADOR_FINAL

-- 4. Usuário do sistema (lookup leve)
LEFT JOIN SGTPRD.VW_SIS_SENHA_USUARIO VSU ON VSU.CODREDUSUARIO = LCR.USUARIO_ALTEROU
```

## Regras Críticas e Armadilhas

- **Chave composta de `GRUPO_MAQUINAS`:** **sempre** `(SETOR, GRUPO)`. Os grupos `0G020` e `0G021` existem nos setores 4 e 7 — juntar apenas por `GRUPO` duplica linhas silenciosamente.
- **Zeros à esquerda em `CODIGO_ALTERNATIVO` e `NUMERO_MAQUINA`:** `BD_BAS_MASCPRODACAB.CODIGO_ALTERNATIVO` (ex.: `'04252'`) e `NUMERO_MAQUINA` (`'000000SC01'`) são `VARCHAR2` com zeros à esquerda; preservar como texto em exportações (Excel `@`) e usar `TRIM(LTRIM(NUMERO_MAQUINA, '0'))` só na exibição.
- **Pré-agregação antes de cadastro (`BD_PRD_MOVPROD` 61,5M):** nunca juntar `ITENS_ESTOQUE` ou `ENGEITEMESTONIVELGE9` (nem aplicar `UPPER(...) LIKE`) linha a linha antes de agregar movimentos. Agregue primeiro por `(dia, turno, codigo_reduzido)` e só então junte o cadastro.
- **Múltiplos consumidores de `BD_PRD_MOVPROD`:** crie uma única CTE pré-agregada no grão mínimo comum em vez de varrer a tabela física duas vezes (ver `oracle-sql-patterns/references/performance-e-anti-patterns.md`).
- **Tabela descontinuada:** evitar `ENG_AGRUPAITENSESTOQ` (ver `docs/oracle-schema/consultas/REGRAS_NEGOCIO.md`).
- **Exclusão de usuário técnico:** em rankings de operadores, excluir Fase 40 e filtrar `UPPER(OP.NOME) NOT LIKE '%ORGATEX%'`.
