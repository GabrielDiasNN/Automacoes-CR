# Contexto Operacional — Sincronismo Malha × Ribana (`CP-08`)

- **Objetivo:** monitorar o sincronismo entre malha principal e ribana na rede de lojas Costa Rica (`CODIGO_GRUPO`), interceptando descasamentos críticos antes da expedição incompleta.
- **Regra de faturamento/expedição:** peça só conta como expedida quando o romaneio está em `SGTPRD.ROMANEIO.STATUS IN (4, 6)` (`4 = Romaneio Faturado`, `6 = Expedido`). Romaneios confirmados/emitidos sem faturamento (`STATUS 0/1/2/3/8/10/11/12`) e cancelados/devolvidos (`5/9`) não entram como expedidos; conjuntos com produção encerrada aguardando faturamento permanecem na régua normal de prazo (`ATRASADO`, `VENCE_HOJE`, `URGENTE`, `NO_PRAZO`) e exibem fase `FATURADO / EXPEDIDO`, `ROMANEIO NÃO FATURADO` ou `OB ENCERRADA (SEM ROMANEIO)`.
- **Chave de idempotência:** `CODIGO_GRUPO` com renotificação após 24h (`ORDEM_PRIORIDADE <= 2`).
- **Snapshot:** `Consultas Promovidas/snapshots/latest/sincronismo-malha-ribana.json`.
- **Modo inicial:** `sombra` (roteado para `AUTOMACAO_ALERT_WHATSAPP` até validação de limiares).
