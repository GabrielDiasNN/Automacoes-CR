# Runbook — Sincronismo Malha × Ribana (`CP-08`)

- **Criticidade:** Média (`sla_minutes = 120`)
- **Área dona:** PCP / Lojas
- **Motor:** `lib/python/promovidas/` (`Modelo 2`)
- **Regra de faturamento:** apenas `SGTPRD.ROMANEIO.STATUS IN (4, 6)` conta como faturado/expedido; romaneios confirmados sem faturar (`3`/`8`) mantêm o conjunto na régua de prazo (`ATRASADO`/`VENCE_HOJE`/`URGENTE`) sem falso crítico de expedição descasada.

## Sintomas e diagnóstico rápido

1. Verificar o log da execução no Dashboard (`/execucoes`) ou em `Logs/sincronismo-malha-ribana.jsonl`.
2. Validar manualmente sem envio de WhatsApp:
   ```powershell
   pwsh -File ".\Consultas Promovidas\sincronismo-malha-ribana\run.ps1" -DryRun
   ```
3. Conferir se o snapshot local foi atualizado em `/pcp`.
