# Runbook Operacional — Controle de Químicos (`CQ-11`)

- **ID / Slug:** `CQ-11` / `controle-quimicos`
- **Criticidade:** Alta (`SLA 180 min`)
- **Agenda:** Segunda a Sexta às `08:18` (`18 8 * * 0-4`, `America/Sao_Paulo`)
- **Canal:** WhatsApp (contato individual definido em `CQ_WHATSAPP_TARGET`)

## Diagnóstico Rápido

1. Verifique logs em `Controle de Quimicos/Logs/ControleQuimicos.jsonl` e eventos estruturados no Dashboard.
2. Execute validação local sem envio:
   ```powershell
   powershell.exe -NoProfile -File "Controle de Quimicos/run.ps1" -DryRun
   ```
3. Códigos de saída:
   - `0`: card gerado e enviado com sucesso.
   - `2`: nenhum químico novo em `CRITICO` ou `ALERTA` (sucesso sem envio).
   - `3`: falha na extração Oracle após 3 tentativas.
   - `4`: falha de transformação ou despacho WhatsApp.
   - `9`: falha de pre-flight (`.venv`, `whatsapp-config.json` ou `CQ_WHATSAPP_TARGET` ausente).
   - `21` / `22`: sessão WhatsApp desconectada / daemon ocupado (adiado).

## Contingência

- **Falha de sessão WhatsApp (`21`):** reautenticar com `Keep-WhatsApp-Open.ps1` / `Authenticate-WhatsApp.bat` (parando o daemon antes, se ativo).
- **Falha Oracle (`3`):** verificar conectividade/fila SMB e credenciais `ORACLE_READONLY_*` no `.env`.
