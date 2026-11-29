# Runbook — OBs Vendas Programadas (`OVP-08`)

- **ID:** `OVP-08`
- **Área dona:** PCP - Tinturaria
- **Criticidade:** `high` | **Queue group:** `oracle`
- **Entrypoint:** `OBs Vendas Programadas/run.ps1`
- **Agenda:** `0 */2 * * *` (a cada 2 horas, 24/7 — `America/Sao_Paulo`)

## Verificação Manual Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "OBs Vendas Programadas\run.ps1" -DryRun
```

Confirme em `OBs Vendas Programadas\`:
- `ovp_result.json` gerado com `data_operacional`, `placar_filiais` e `rows`.
- `card.png` (ou `card_01.png`..`card_NN.png`), `message.txt` e `cards_manifest.json`.

## Promoção de Piloto para Produção

1. Validar os cards no grupo piloto (`AUTOMACAO_ALERT_WHATSAPP`).
2. Configurar `OVP_WHATSAPP_TARGET` no `.env` com o JID do grupo `PCP - TINTURARIA`.
3. Atualizar `target.contactIdEnv` em `OBs Vendas Programadas/whatsapp-config.json` para `"OVP_WHATSAPP_TARGET"`.

## Protocolo de Exit Codes

| Código | Significado | Ação |
| :--- | :--- | :--- |
| `0` | Sucesso — card(s) enviados e `ovp_state.json` atualizado | Nenhuma |
| `2` | Sem OBs em alerta, madrugada silenciada ou envio desabilitado | Normal (silencioso) |
| `3` | Falha na etapa `extract` (Oracle após 3 tentativas ou erro de `config.json`) | Checar conectividade, fila Oracle, `OBs Vendas Programadas\config.json` e `OBs Vendas Programadas\Logs\Ovp.jsonl` |
| `4` | Falha na etapa `transform`, lock ocupado ou envio WhatsApp (`NoneSent`/`PartialSent`) | Checar `OBs Vendas Programadas\Logs\Ovp.jsonl`, `ovp_result.json`, sessão `hub-global` e estado parcial |
| `9` | Falha de pre-flight | Verificar `.venv`, `.env`, disco/paths e fila Oracle |
| `21` | Sessão WhatsApp expirada (ou `PartialSent`/`NoneSent` com reautenticação) | Executar `lib\Authenticate-WhatsApp.bat` |
| `22` | WhatsApp adiado por lock/cooldown | Reenfileirável automaticamente |
| `26` | Worker da fila Oracle offline (`ORACLE_WORKER_OFFLINE`) | Verificar fila/worker Oracle no TSplus |
| `27` | Timeout na fila Oracle (`ORACLE_QUEUE_TIMEOUT`) | Verificar carga do worker Oracle / `obs_vendas_programadas.sql` |
