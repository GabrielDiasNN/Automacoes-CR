# Runbook — OBs Prioridade Carregamento (`OPC-08`)

- **ID / Slug:** `OPC-08` (`obs-prioridade-carregamento`)
- **Área dona:** PCP - Tinturaria
- **Criticidade:** `high` | **Queue group:** `oracle`
- **Entrypoint:** `OBs Prioridade Carregamento/run.ps1` (via `run_obs_prioridade_carregamento.py`)
- **Agenda:** `0 */2 * * *` (a cada 2 horas, 24/7 — `America/Sao_Paulo`)

## Verificação Manual Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "OBs Prioridade Carregamento\run.ps1" -DryRun
```

Confirme em `OBs Prioridade Carregamento\`:
- `opc_result.json` gerado com `data_operacional`, `data_operacional_clientes`, `placar_filiais`, `placar_clientes` e `blocos` (`filiais` e `clientes`).
- `card.png` (ou `card_01.png`..`card_NN.png`), `message.txt` e `cards_manifest.json` (cards de Filiais listados primeiro; cards de Clientes adicionados em seguida apenas quando houver alerta ativo em `blocos.clientes`).

## Regras de Silenciamento Independente

- Os blocos `filiais` (virada às `06:00`) e `clientes` (virada às `00:00`) avaliam separadamente a ocultação de `D-1`, a guarda de madrugada (`00:00–05:59` quando só há `D-1`) e a mudança relevante em `D-1`.
- Se apenas um bloco for silenciado, somente o bloco ativo é renderizado e enviado no WhatsApp, enquanto o estado anterior do bloco silenciado é preservado em `opc_state.json`.
- Quando nenhum dos dois blocos possuir alerta notificável, `opc_result.json` é atualizado e a execução encerra silenciosamente com `exit 2` sem gravar `opc_state.json.tmp`.

## Promoção de Piloto para Produção

1. Validar os cards separados (`Filiais` e `Clientes`) no grupo piloto (`AUTOMACAO_ALERT_WHATSAPP`).
2. Configurar `OPC_WHATSAPP_TARGET` no `.env` com o JID do grupo `PCP - TINTURARIA`.
3. Atualizar `target.contactIdEnv` em `OBs Prioridade Carregamento/whatsapp-config.json` para `"OPC_WHATSAPP_TARGET"`.

## Protocolo de Exit Codes

| Código | Significado | Ação |
| :--- | :--- | :--- |
| `0` | Sucesso — card(s) enviados e `opc_state.json` atualizado | Nenhuma |
| `2` | Sem OBs em alerta nos dois blocos, ambos silenciados ou envio desabilitado | Normal (silencioso) |
| `3` | Falha na etapa `extract` (Oracle após 3 tentativas ou erro de `config.json`) | Checar conectividade, fila Oracle, `OBs Prioridade Carregamento\config.json` e `OBs Prioridade Carregamento\Logs\Opc.jsonl` |
| `4` | Falha na etapa `transform`, lock ocupado ou envio WhatsApp (`NoneSent`/`PartialSent`) | Checar `OBs Prioridade Carregamento\Logs\Opc.jsonl`, `opc_result.json`, sessão `hub-global` e estado parcial |
| `9` | Falha de pre-flight | Verificar `.venv`, `.env`, disco/paths e fila Oracle |
| `21` | Sessão WhatsApp expirada (ou `PartialSent`/`NoneSent` com reautenticação) | Executar `lib\Authenticate-WhatsApp.bat` |
| `22` | WhatsApp adiado por lock/cooldown | Reenfileirável automaticamente |
| `26` | Worker da fila Oracle offline (`ORACLE_WORKER_OFFLINE`) | Verificar fila/worker Oracle no TSplus |
| `27` | Timeout na fila Oracle (`ORACLE_QUEUE_TIMEOUT`) | Verificar carga do worker Oracle / `queries/obs_prioridade_carregamento.sql` |
