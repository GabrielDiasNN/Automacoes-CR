# Cartão de Domínio: Peças, Genealogia e Entrada (NF / Facção)

> Nível 1 de `oracle-schema-navigator`. Cobre os domínios **3. Peças & Genealogia** e **10. Entrada / NF / Facção (Terceiros)**. Tabelas de alto volume (5M–62M linhas) — filtro seletivo indexado é obrigatório.

## Tabelas Físicas Centrais

| Tabela (`SGTPRD.*`) | Linhas | Papel e Chaves |
| :--- | ---: | :--- |
| `GERAPECASPRODUTO` | **14,0M** | Cadastro/estado atual de cada peça física. PK `IDPECASPRODUTO`. Liga ao item via `CODIGO_REDUZIDO_PROD`. Estado em `STPECAPRODUTO` e `PADRAO_QUALIDADE_SIN`. |
| `GERAPECAMOVIMENTO` | **62,6M** | Histórico de movimentos físicos de peças (mov. `23`, `50`, `55`, `145`, `157`, `670`, `695`, `945`). Filtrar sempre por `IDPECASPRODUTO` já reduzido. |
| `GERAPECACOMPLPECA` | 12,8M | Complemento técnico da peça (`IDPECASPRODUTO`). |
| `GERAPECAORIGEMOB` | 5,5M | **OB Filha / Consumidora** (peça entrou como insumo). Chaves: `NUMERO_OB`, `IDPECASPRODUTO`. |
| `GERAPECADESTINOOB` | 5,5M | **OB Mãe / Geradora** (peça saiu como destino). Chaves: `NUMERO_OB`, `IDPECASPRODUTO`. |
| `GERAPECAORIGEM` | 5,7M | Transformação/desdobro de peças: `IDPECASPRODUTOORIGEM` (gerada) → `IDPECASPRODUTO` (consumida). |
| `GERAPECACRU` / `GERAPECAACABADA` | 6,3M / 5,5M | Atributos específicos da peça crua e da peça acabada (`IDPECASPRODUTO`). |
| `GERAPECAREVISAO` | 11,1M | Revisão de qualidade de peças (`IDPECASPRODUTO`). |
| `GERAPECANOTAENTRADA` | 2,3M | Vínculo físico peça × lote de NF de entrada: `IDLOTEITENSNFE = LOTE_ITENS_NOTA_ENTR.ID`. |
| `LOTE_ITENS_NOTA_ENTR` | 174K | Lotes de NF de entrada (PK `ID`). `STFINALIZACAO = 2` indica lote finalizado com peças geradas. |
| `ITENS_NOTA_ENTRADA` / `MESTRE_NOTA_ENTRADA` | 169K / 93K | Itens e capa da NF de entrada (`NUMERO_NOTA`, `SERIE_NOTA`, `IDPESSOAFJ` / `IDPESSOAFJ_CLIENTE`). |
| `TERCMESTRETERCEIROS` / `TERCITEMTERCEIROS` | 18K / 22K | Controle de terceirização/facção. |

## Junções Canônicas

```sql
-- 1. Peças de origem/destino de uma OB (SEMPRE entrar pela OB antes de GERAPECASPRODUTO)
JOIN SGTPRD.GERAPECAORIGEMOB GPO ON GPO.NUMERO_OB = OB.NUMERO_OB
JOIN SGTPRD.GERAPECASPRODUTO GPP ON GPP.IDPECASPRODUTO = GPO.IDPECASPRODUTO

-- 2. Genealogia física entre OBs (OB Mãe -> OB Filha)
-- Continuidade (mesmo IDPECASPRODUTO):
JOIN SGTPRD.GERAPECADESTINOOB DO
  ON DO.IDPECASPRODUTO = GPO.IDPECASPRODUTO AND DO.NUMERO_OB <> OB.NUMERO_OB
-- Desdobro/transformação (IDPECASPRODUTOORIGEM -> IDPECASPRODUTO):
LEFT JOIN SGTPRD.GERAPECAORIGEM GO ON GO.IDPECASPRODUTO = GPO.IDPECASPRODUTO
LEFT JOIN SGTPRD.GERAPECADESTINOOB DOM
  ON DOM.IDPECASPRODUTO = GO.IDPECASPRODUTOORIGEM AND DOM.NUMERO_OB <> OB.NUMERO_OB

-- 3. Rastreabilidade de lote de NF de entrada (Facção / Depósito 95)
JOIN SGTPRD.MESTRE_NOTA_ENTRADA MNE
  ON MNE.NUMERO_NOTA = LOT.NUMERO_NOTA
 AND MNE.SERIE_NOTA  = LOT.SERIE_NOTA
 AND MNE.IDPESSOAFJ_CLIENTE = LOT.IDPESSOAFJ
LEFT JOIN SGTPRD.GERAPECANOTAENTRADA GPN ON GPN.IDLOTEITENSNFE = LOT.ID
LEFT JOIN SGTPRD.GERAPECASPRODUTO GPP    ON GPP.IDPECASPRODUTO = GPN.IDPECASPRODUTO
```

## Regras Críticas e Armadilhas

- **Nunca varrer `GERAPECASPRODUTO` diretamente por `CODIGO_REDUZIDO_PROD`:** sempre entrar por `GERAPECAORIGEMOB`/`GERAPECADESTINOOB`, por `GERAPECANOTAENTRADA.IDLOTEITENSNFE` ou por faixa indexada em `DATA_DA_ENTRADA_PECA` (NUMBER `YYYYMMDD`, índice `GRPCPROD_INDIDATAENTRPECA` — comparar com `TO_NUMBER(TO_CHAR(:dt, 'YYYYMMDD'))`).
- **Genealogia multigeracional (anti-`ORA-00028`):** em recursões N1→N2→N3, usar obrigatoriamente a arquitetura em duas fases (`CYCLE` no grafo de ordens → materializar `UniversoOrdens` → `USE_NL` nas arestas físicas; CTE pronta em `oracle-sql-patterns/references/ctes-canonicas.md`).
- **Reprocesso / troca de cor:** uma OB pai encerrada sem fase 160 pode transferir peças (`STPECAPRODUTO = 8`) via `GERAPECADESTINOOB` para a OB filha (`TIPO_ORDEM = 6`) em `GERAPECAORIGEMOB`.
- **Filiação histórica de lote de NF:** determinada estritamente por `GPN.IDLOTEITENSNFE = LOT.ID`. **Nunca** filtrar `GPP.PADRAO_QUALIDADE_SIN = 1` no join: peças reclassificadas para 2ª qualidade (mov. 695) continuam pertencendo ao lote e devem abater seu saldo.
- **Quantidade da NF no lote:** se `STFINALIZACAO = 2` e há peças geradas, contar `COUNT(GPN.IDPECASPRODUTO)`; caso contrário, usar `LOT.VOLUMES`.
- **Enum de status da peça:** tabela física `GERASTPECAPRODUTO` ou view `VW_ENU_PECAS_STPECAPRODUTO` (20 estados; ver `references/datas-enums-views-armadilhas.md`).
