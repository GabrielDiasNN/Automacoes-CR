# Cartão Transversal: Datas, Enums, Views → Tabelas e Funções

> Nível 1 de `oracle-schema-navigator`. Referência rápida de convenções transversais verificadas ao vivo no Oracle SGTPRD (dez/2026). Para decisão de negócio crítica, confirme sempre com `oracle_catalog.py distinct <TABELA> <COLUNA> --with-desc`.

## 1. Mapa de Formatos de Data (Armadilha #1 do SGTPRD)

Nunca aplique `TRUNC()`, `TO_CHAR()` ou `TO_DATE()` sobre a coluna no `WHERE` — converta o parâmetro para o tipo real da coluna:

| Formato Real | Época / Conversão | Tabelas e Colunas Principais |
| :--- | :--- | :--- |
| **`NUMBER(10)` `YYYYMMDD`** | Comparar com `TO_NUMBER(TO_CHAR(:dt, 'YYYYMMDD'))` | `OB.DATA_ENTREGA_PEDIDO`, `OB_FASES.DATA_EMISSAO`, `GERAPECASPRODUTO.DATA_DA_ENTRADA_PECA`/`DTSAIDAPECA`, `ROMANEIO.DATAEMISSAO`/`DATA_CONFIRMACAO`/`DATA_EXPEDICAO`, `PEDIDOCOMERCIAL.EMITIDOEM`/`DATAOPERACAO`/`DTENTREGA`, `ITENSPEDIDOQTDES.EXPEDIREM`, `PARADAS_MAQUINA.DATA_INICIO`/`DATA_TERMINO`, `REQUISICAO.DATA_REQUISICAO` |
| **`NUMBER` serial (min)** | **Minutos desde `01/01/1996`**: `TO_DATE('01/01/1996', 'DD/MM/YYYY') + col / 1440` | `OB.TEMPO_*`, `OB_FASES.TEMPO_*` (ex.: `TEMPO_FINAL_CONFIRMA`) |
| **`FLOAT(126)` serial (dias)** | **Dias desde `30/12/1899`**: `TO_DATE('30/12/1899', 'DD/MM/YYYY') + col` | `UNIDADE_PROGRAMACAO.TEMPOINICIAL`/`TEMPOFINAL`/`TEMPOINICONFIRMADO`/`TEMPOFINALCONFIRMADO`, `ORDEM_PRODUCAO_MALHA`/`FIACA.DATAHORAALTEROUQTD` |
| **`DATE` nativo** | Faixa direta: `col >= :ini AND col < :fim` | `NOTAFISCALCAPA.DTEMISSAO`/`DTSAIDA`, `GERAMOVIMENTOESTOQUE.DTDOCUMENTO`, `GERAPECAROMSAIDA.DTALOCACAO`, `BD_PRD_MOVPROD.PRODUCAO_DATA`, `BD_FAT_FATURAMENTO.DATA_DA_EMISSAO`, `BD_BNF_PRODUCAO_FASE.DATA_FIM`/`DATA_HORA_FIM` |
| **Híbridas (`DATE` + `NUMBER`)** | Preferir a coluna `DATE` quando indexada | `MOVTO_RECEITA` (`DT_EMISSAO`/`DT_PESAGEM`/`DT_CONFIRMACAO` DATE vs `DATAEMISSAO` NUMBER); `LAB_SOLIC_LAUDOS` (`DTINICIAL`/`DTFINAL` DATE vs `TEMPO_INICIAL` NUMBER) |

## 2. Enums Confirmados ao Vivo (147 views `VW_ENU_*` via `XX2_ENUMERATES`/`XX2_ENUMITEM`)

| Coluna / Origem | Valores Confirmados |
| :--- | :--- |
| `OB.STATUS` (`VW_ENU_STATUS_OB`) | `0`=Encerrada · `1`=Emitida · `2`=Pré OB · `3`=Programada · `4`=Bloqueada · `5`=Interditada Kanban |
| `OB.TIPO_ORDEM` (`VW_ENU_OB_TIPO_ORDEM`, enum 480) | `0`=Produção · `1`=Prod. s/ prog. · `2`=Receita simples · `3`=Receita lab · `4`=Químico Composto · `5`=Estamparia · `6`=Reprocesso · `7`=Limpeza Máquina · `8`=Prod. Lavanderia · `9`=Reproc. Lavanderia |
| `OB_FASES.STATUS` (`VW_ENU_STATUS_OB_FASES`) | `0`=Programada · `1`=Emitida · `2`=Pesada · `3`=Em Execução · `4`=Confirmada · `5`=Cancelada · `6`=Confirmada Consumo Estamparia |
| `DESTINO` (`GRUPO_DESTINO`) | `1`=PRODUCAO (`TIPO_DESTINO=0`) · `2`=REPROCESSOS FORA DE COR (`1`) · `3`=LIMPEZA DE MAQUINA (`4`) · `4`=REPROCESSOS P/ RECLASSIFICACAO (`1`) · `10`=CONSUMO · `20`=AJUSTE · `30`=TRANSF. · `40`=BAIXAS MALHARIA |
| `ROMANEIO.STATUS` (`VW_ENU_STATUS_ROM_SAIDA`) | `0`=Normal · `1`=Emitido Sep. · `2`=Esp. Cobertura · `3`=Confirmado · `4`=Faturado · `5`=Cancelado · `6`=Expedido · `7`=Integrado · `8`=Conf. e Emitido · `9`=Devolvido · `10`=Qtd Conf. · `11`=Prep. DANFE · `12`=Bloq. Análise |
| `GERAPECASPRODUTO.STPECAPRODUTO` (`GERASTPECAPRODUTO`) | 20 estados: `0`=Normal · `4`=Utilizada · `7`=Revisada · `8`=Transferida/Reproc. · `9`=Origem OB em Processo · `12`=Estornada · `13`=Reservada Rom. Saída · `14`=Reservada Ped. Venda · `15`=Bloq. Manual · `19`=Testada/Classificada |
| `CLASSIFICACAO_COR` | 18 códigos: `1`=CLARA · `2`=MEDIA · `3`=ESPECIAL · `5`=ESCURA · `6`=BRANCO · `9`=BRANCO 2 FIBRAS · `14`=PRETO |

## 3. Views Pesadas (`VW_*`) → Tabelas Físicas Equivalentes

Use `oracle_catalog.py view <VW_NOME>` apenas para inspecionar lógica offline; nunca consulte estas views em produção:

| View Pesada (Deps) | Substituição em Tabelas Base |
| :--- | :--- |
| `VW_NIVEIS_MASC_INSUMO` (189) / `VW_BAS_NIVEIS_REDUZ` (105) | `BD_BAS_MASCPRODACAB` + `ENGEITEMESTOARTCRU`/`COR`/`NIVELGE9` |
| `VW_PI_CFATC01_FAT` (76) | `NOTAFISCALCAPA` + `NOTAFISCALITENS` (`TIITENSFATU=0`) + `BD_FAT_FATURAMENTO` + `PRODUTO_ROMANEIO` |
| `VW_ESP_OB_PED_ROM` (74) | `OB`/`OB_FASES` + cadeia `PEDPRODUCAOOB`→`ITENSPEDIDOCOMERCIAL` + `GERAPECAROMSAIDA`/`ROMANEIO` |
| `VW_PI_CCMLC03_PED_ABE` / `10_PED_DIG` / `12_CARTEIRA` (71–73) | `PEDIDOCOMERCIAL` + `ITENSPEDIDOCOMERCIAL` + `ITENSPEDIDOGRADE`/`ITENSPEDIDOQTDES` |
| `VW_PI_CBPAP01_PROCBENEF` (58) / `VW_PI_CBPAP02_PRODBENEF` (52) | `BD_BNF_PRODUCAO_FASE` + `OB` + `OB_FASES` + `OB_PRODUTO` + `FASES_FLUXO` + `DESTINO` |
| `VW_BNF_OBMONTADA` (20) | `OB` + `OB_FASES` + `GERAPECAORIGEMOB` |
| `VW_EXC_OB_PROD_CLASS_COR` | `OB_FASES` + `CADASTRO_RECEITAS` + `CLASSIFICACAO_COR` + `XX2_ENUMERATES`/`XX2_ENUMITEM` |
| `VW_CR_OBPEDIDO` / `VW_ESP_OBPEDIDO` | **Bugs conhecidos** (join errado / filtro oculto `QUANTIDADE_ATUAL <> 0`) — usar cadeia base comercial |

## 4. Funções Escalares do Schema

- `SGTPRD.FNC_ESP_REC_PES(numero_ob)` — retorna `0` (não pesada) ou `1` (pesada).
- **Agregação de strings:** em SQL novo, usar sempre `LISTAGG(col, ',' ON OVERFLOW TRUNCATE) WITHIN GROUP (...)` (Oracle 12.2+). Evitar `SGTPRD.OPTSTRAGGR*` e `WM_CONCAT` (funções PL/SQL por linha; manter apenas em código legado).
