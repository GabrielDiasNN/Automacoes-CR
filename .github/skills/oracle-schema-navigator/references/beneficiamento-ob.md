# Cartão de Domínio: Beneficiamento (OB) e Programação (UP)

> Nível 1 de `oracle-schema-navigator`. Cobre os domínios **1. Produção/Beneficiamento (OB)** e **2. Programação/UP**. Volumes medidos no Oracle SGTPRD em dez/2026.

## Tabelas Físicas Centrais

| Tabela (`SGTPRD.*`) | Linhas | Papel e Chaves |
| :--- | ---: | :--- |
| `OB` | 177K | Mestre de Ordens de Beneficiamento. PK `NUMERO_OB`. Usa `CODIGO_REDUZIDO`, `STATUS`, `TIPO_ORDEM`, `CODIGO_FLUXO`. (**Não existe** `SITUACAO` nem `CODPRO_REDUZIDO`.) |
| `OB_FASES` | 1,3M | Fases da OB (`NUMERO_OB`, `SEQUENCIA`). Contém `CODIGO_FASE`, `STATUS`, `DESTINO_RECEITA`, `NUMEROORDEMMOVIMENTO`, `KILOS_PRODUZIDOS`, `CODIGO_PLACA`. |
| `OB_PRODUTO` | 177K | Resumo acabado da OB (`NUMERO_OB`): `CODPRO_REDUZIDO`, `KILOS_PROGRAMADOS`, `KILOS_ACABADOS`, `TOTAL_PECAS_CONFIRM`, `IDPESSOAFJ`. |
| `FASES_FLUXO` | 38 | Cadastro de fases: `CODIGO_FASE`, `DESCRICAO_FASE` (**não** `DESCRICAO`), `GRUPO_FASES`. |
| `UNIDADE_PROGRAMACAO` | 1,6M | Partidas/barcas no chão de fábrica (`NUMEROUP`, `SETOR`, `NUMERO_MAQUINA`, `DTPRODFIM`, `STATUS`, `EXCLUIDA`, `TIPOUP`). |
| `UP_ORDEM_MVTO` | 1,5M | Vínculo 1:N entre UP e OBs (`NUMEROUP`, `SETOR`, `NUMEROORDEMREAL`, `SEQUENCIAORDEMREAL`). |
| `BD_BNF_PRODUCAO_FASE` | ~3,7M | Fato materializado de apontamento de fase (substitui `VW_PI_CBPAP02_PRODBENEF`). PK `(NUMEROUP, NUMERO_OB, SEQUENCIA)`. |
| `DESTINO` / `GRUPO_DESTINO` | 8 / 5 | Classificação cadastral de produção normal (`TIPO_DESTINO=0`), reprocesso (`1`) e limpeza (`4`). |
| `LOG_OBFASES` | 13,4M | Histórico de transições de fase da OB. Filtrar sempre por `NUMERO_OB`. |
| `BENEFOTOPRG` / `OBSERVACAO` | 3,6M / 263K | Programação auxiliar de beneficiamento e observações textuais (`OBSERVACAO.CODIGO = OB.CODIGO_OBSERVACAO`). |

## Junções Canônicas (Sem FK Formal na Maioria)

```sql
-- 1. OB -> OB_FASES -> FASES_FLUXO
JOIN SGTPRD.OB_FASES OBF     ON OBF.NUMERO_OB = OB.NUMERO_OB
JOIN SGTPRD.FASES_FLUXO FFL  ON FFL.CODIGO_FASE = OBF.CODIGO_FASE

-- 2. UP -> UP_ORDEM_MVTO -> OB_FASES (atenção: NUMEROORDEMREAL != NUMERO_OB!)
JOIN SGTPRD.UP_ORDEM_MVTO UOM
  ON UOM.NUMEROUP = UPR.NUMEROUP AND UOM.SETOR = UPR.SETOR
JOIN SGTPRD.OB_FASES OBF
  ON OBF.NUMERO_OB = UOM.NUMEROORDEMREAL
 AND OBF.SEQUENCIA = UOM.SEQUENCIAORDEMREAL

-- 3. Classificação de destino e reprocesso (chão de fábrica)
LEFT JOIN SGTPRD.DESTINO DEX       ON DEX.DESTINO = OBF.DESTINO_RECEITA
LEFT JOIN SGTPRD.GRUPO_DESTINO GDX ON GDX.CODIGO_GRUPO = DEX.CODIGO_GRUPO
-- Normal: NVL(GDX.TIPO_DESTINO, 0) = 0 | Reprocesso: NVL(GDX.TIPO_DESTINO, 0) = 1 | Limpeza: 4

-- 4. Apontamento físico de produção (substitui VW_PI_CBPAP02_PRODBENEF)
JOIN SGTPRD.BD_BNF_PRODUCAO_FASE VPF
  ON VPF.DATA_FIM >= :dt_ini AND VPF.DATA_FIM < :dt_fim AND VPF.STATUS = 0
LEFT JOIN SGTPRD.OPERADOR OP  ON OP.CODIGO = VPF.OPERADOR_FINAL
LEFT JOIN SGTPRD.MAQUINA MAQ  ON MAQ.NUMERO_MAQUINA = VPF.NUMERO_MAQUINA
```

## Regras Críticas e Armadilhas

- **Grão de tingimento (`UP` × `OB_FASES`):** uma barca (`UNIDADE_PROGRAMACAO`) agrupa até 15 OBs (`1:N` com `UP_ORDEM_MVTO`). Para fases concluídas (`OB_FASES.STATUS = 4`), `OB_FASES` ↔ `UP_ORDEM_MVTO` é `1:1` — agregue `OBF.KILOS_PRODUZIDOS` no grão de `OB_FASES` para não multiplicar quilos.
- **Colunas reais de `BD_BNF_PRODUCAO_FASE`:** `OPERADOR_FINAL` (não `OPERADOR`), `KILOS` (não `QUANT_PROD` nem `PESO_PADRAO`), `NUMERO_MAQUINA` com zeros à esquerda (`'000000SC01'`, não `CODIGO_MAQUINA`). `DATA_FIM` é truncada em `00:00:00` — use `DATA_HORA_FIM` para ordem cronológica.
- **Índice de `BD_BNF_PRODUCAO_FASE`:** **não** possui índice iniciado por `NUMERO_OB`. Evite `EXISTS` correlacionado por OB; filtre por `DATA_FIM`/`DATA_HORA_FIM` ou materialize o conjunto pequeno de OBs antes.
- **De-para `VW_PI_CBPAP02_PRODBENEF` → `BD_BNF_PRODUCAO_FASE`:** `DATA_PROD→DATA_FIM`, `TURNO_PROD→TURNO_FIM`, `QUANT_PROD→KILOS`, `PI→PI_REC`, `REPROCESSO→TIPO_DESTINO`, `TIPO_PROD→TIPO_PRODUCAO` (`'P'`/`'T'`).
- **Hierarquia de OB:** `OB.NUMERO_OB_PRINCIPAL` é inativa (zerada); genealogia entre OBs vem das peças (`references/pecas-genealogia-entrada.md`).
- **Datas seriais:** `OB.TEMPO_*` e `OB_FASES.TEMPO_*` = minutos desde `01/01/1996`; `UNIDADE_PROGRAMACAO.TEMPO*` = dias (`FLOAT`) desde `30/12/1899` (detalhes em `references/datas-enums-views-armadilhas.md`).
