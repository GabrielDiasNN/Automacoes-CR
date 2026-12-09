# Runbook — Mix Programacoes Tingimento (`MPT-09`)

- **ID / Slug:** `MPT-09` (`mix-programacoes-tingimento`)
- **Área dona:** PCP / Tinturaria
- **Criticidade:** `medium` | **Queue group:** `oracle`
- **Entrypoint:** `Mix Programacoes Tingimento/run.ps1` (via `run_mix_programacoes_tingimento.py`)
- **Agenda:** `0 16 * * 4` (semanal às sextas-feiras às 16:00 — `America/Sao_Paulo`)

## Verificação Manual Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "Mix Programacoes Tingimento\run.ps1" -DryRun -Force -Week "2026-W48"
```

Para gerar os dois previews visuais (`card_preview_dark.png` e `card_preview_light.png`):

```powershell
.venv\Scripts\python.exe "Mix Programacoes Tingimento\run_mix_programacoes_tingimento.py" --dry-run --force --week 2026-W48 --preview-both
```

Confirme em `Mix Programacoes Tingimento\`:
- `mpt_result.json` gerado com `week`, `total_kg`, `fluxos`, `processos` e `programacoes`.
- `card.png`, `message.txt` (`MIX SEMANA XX`) e, com `--preview-both`, `card_preview_dark.png` e `card_preview_light.png`.
- `mpt_state.json` não é criado nem alterado durante `-DryRun`.

## Reenvio Manual e Seleção de Semana

- Reenviar uma semana já registrada em `mpt_state.json`:

```powershell
powershell.exe -NoProfile -File "Mix Programacoes Tingimento\run.ps1" -Force -Week "2026-W48"
```

- Alterar o tema padrão (`"dark"` ou `"light"`): editar `"theme"` em `Mix Programacoes Tingimento/config.json`.

## Protocolo de Exit Codes

| Código | Significado | Ação |
| :--- | :--- | :--- |
| `0` | Sucesso — card enviado e `mpt_state.json` atualizado (ou `--dry-run` concluído) | Nenhuma |
| `2` | Semana já enviada (sem `--force`), `total_kg <= 0` ou WhatsApp desabilitado | Normal (silencioso) |
| `3` | Falha na etapa `extract` (Oracle após 3 tentativas ou circuit breaker) | Checar conectividade, fila Oracle e `Mix Programacoes Tingimento\Logs\Mpt.jsonl` |
| `4` | Falha na etapa `transform`, lock ocupado ou envio WhatsApp | Checar `Logs\Mpt.jsonl`, `mpt_result.json` e sessão `hub-global` |
| `9` | Falha de pre-flight | Verificar `.venv`, `.env`, `config.json`, `whatsapp-config.json` e fila Oracle |
| `21` | Sessão WhatsApp expirada | Executar `lib\Authenticate-WhatsApp.bat` |
| `22` | WhatsApp adiado por lock/cooldown | Reenfileirável automaticamente |
| `26` | Worker da fila Oracle offline (`ORACLE_WORKER_OFFLINE`) | Verificar worker Oracle no TSplus |
| `27` | Timeout na fila Oracle (`ORACLE_QUEUE_TIMEOUT`) | Verificar carga do worker Oracle / `queries/mix_programacoes.sql` |
