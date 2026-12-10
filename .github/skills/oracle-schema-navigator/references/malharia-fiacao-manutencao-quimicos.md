# Cartão de Domínio: Malharia, Fiação, Manutenção, Paradas e Químicos

> Nível 1 de `oracle-schema-navigator`. Cobre os domínios **5b. Químicos/Compras**, **6. Malharia/Teares**, **7. Fiação** e **11b. Paradas/Manutenção**.

## Tabelas Físicas Centrais

| Domínio | Tabela (`SGTPRD.*`) | Linhas | Papel e Chaves |
| :--- | :--- | ---: | :--- |
| **Malharia** | `ORDEM_PRODUCAO_MALHA` | 16K | Ordens de produção de malharia/teares (`DATAHORAALTEROUQTD` FLOAT 1899). |
| **Malharia** | `GERAPECAORDEMMALHA` | 4,2M | Peças físicas geradas por ordem de malharia (`IDPECASPRODUTO`). |
| **Malharia** | `LPM_TECELAGEM` | 295K | Apontamentos de produção/tecelagem. **Atenção:** coluna `GRUPO` é vazia — não fazer `INNER JOIN` com `GRUPO_MAQUINAS` por ela! |
| **Malharia** | `QUEBRA_AGULHA_MALHAR` | 103K | Ocorrências de quebra de agulha nos teares. |
| **Malharia** | `FICHA_MALHA` / `FIOS_FICHA_MALHARIA_` | 301 / 570 | Ficha técnica de malharia e composição de fios. `TCLI_META_MALHARIA` (2,4K) guarda metas. |
| **Fiação** | `ORDEM_PRODUCAO_FIACA` / `LOTES_FIO_ETIQUETA` | 6,4K / 184K | Ordens de fiação (`LOTES_FIO_PRODUTO` 7,8K) e etiquetas de lotes de fio. |
| **Fiação** | `GERAPECAFIO` / `GERAPECANOTALOTEFIO` | 1,5M / 1,9M | Peças/lotes de fio (`BD_PRD_PECAS_FIO` 1,5M, `GERAPECAFARDO` 698K). |
| **Fiação** | `RESULTADOS_TESTE_FAR` / `FIACTAKEUPAMOSTRA` | 5,3M / 792K | Testes de laboratório da fiação e amostras (`LEITURA_PONTOS_FIACA` 295K). |
| **Paradas** | `PARADAS_MAQUINA` / `BD_PRD_PARADAS_MAQ` | 163K / 190K | Registro de paradas (`DATA_INICIO`/`DATA_TERMINO` NUMBER `YYYYMMDD`, `SETOR`, `CODIGO_PARADA`). |
| **Paradas** | `MOTIVOS_PARADAS` | 139 | Cadastro oficial de motivos de parada. Chave única 1:1 comprovada: `(SETOR, CODIGO_PARADA)`. |
| **Manutenção** | `ORDEMMANUTENCAO` / `MANUTENCAO` | — | Ordens de manutenção industrial (`OM.MANUTENCAO = M.CODIGOMANUTENCAO` → `M.DESCRICAOMANUTENCAO`; `TIPO_MANUTENCAO` não existe!). |
| **Químicos** | `CUSTMOVICONSUMOQUIM` | 35K | Movimentos de custo/consumo químico. |
| **Compras** | `PEDIDO_COMPRA` / `ITENS_PEDIDO_COMPRA` / `ENTREGAS_PEDIDO_COMP` | 33K / 82K / — | Pedidos, itens e entregas de compras (OTIF de insumos/químicos). |

## Junções Canônicas

```sql
-- 1. Paradas de máquina -> Cadastro oficial de motivos (chave composta 1:1!)
JOIN SGTPRD.MOTIVOS_PARADAS MP
  ON MP.SETOR = PAR.SETOR
 AND MP.CODIGO_PARADA = PAR.CODIGO_PARADA

-- 2. Malharia -> Peças cruas -> OB de Beneficiamento (rastreabilidade ponta a ponta)
JOIN SGTPRD.GERAPECAORDEMMALHA GPM ON GPM.NUMERO_ORDEM_MALHA = OPM.NUMERO_ORDEM
JOIN SGTPRD.GERAPECASPRODUTO GPP   ON GPP.IDPECASPRODUTO = GPM.IDPECASPRODUTO
LEFT JOIN SGTPRD.GERAPECAORIGEMOB GPO ON GPO.IDPECASPRODUTO = GPP.IDPECASPRODUTO
```

## Regras Críticas e Armadilhas

- **Motivos de parada sem rótulo hardcoded:** sempre juntar `SGTPRD.MOTIVOS_PARADAS` por `(SETOR, CODIGO_PARADA)` e usar `DESCRICAO_PARADA` oficial do ERP (zero duplicidade comprovada).
- **`LPM_TECELAGEM` × `GRUPO_MAQUINAS`:** `LPM_TECELAGEM.GRUPO` vem vazio; `INNER JOIN` com `GRUPO_MAQUINAS` zera a consulta (caso real corrigido em `fia_top_5_producao_diaria_fiacao`). Se precisar de grupo, passe por `MAQUINA` usando `(SETOR, GRUPO)`.
- **Consumo de químicos:** o consumo efetivo de receitas químicas exige `MOVCONFIRMADO = 1` e `STATUSPESAGEMRECEITA = 3` em `MOVTO_RECEITA` (não usar apenas flag `PESADA`). Detalhamento completo em `docs/oracle-schema/quimicos/mapeamento_regras_consumo_quimicos.md`.
- **Evitar views de saldo químico:** `VW_ESTO_SALDO` e `AR_ESTOQUE_QUIMICO` encapsulam `GERASALDOESTOQUE`; para saldos fechados ou analíticos rápidos, preferir `FECHAMENTO_ESTOQUE_A`, `ESTOQUE_FILIAIS` ou `GERAMOVIMENTOESTOQUE` com filtro temporal indexado.
- **Colunas de `ORDEMMANUTENCAO`:** antes de escrever KPIs de manutenção (MTTR/backlog), confirmar nomes exatos com `oracle_catalog.py table ORDEMMANUTENCAO` (a coluna `TIPO_MANUTENCAO` gera `ORA-00904`; a tabela `TIPOSMANUTENCAO` foi removida do SGTPRD).
