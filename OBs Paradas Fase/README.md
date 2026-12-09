# OBs Paradas Fase (OBP-04)

Monitora Ordens de Beneficiamento paradas por fase no processo produtivo e envia cards visuais via WhatsApp para o grupo de PCP/Produção.

## Funcionamento

1. **Extração Oracle** — `extract_obs.py` consulta o banco Oracle (host via `ORACLE_CONNECT_STRING` no `.env`) e grava `obs_result.json`
2. **Geração de cards** — `generate_phase_cards.py` gera um PNG 2× (`800 px`, 2 linhas por OB, tema claro sem zebra com cabeçalho `#4472C4`, subbar `#EFF4FC`, linhas `#FFFFFF` / `#FEF2F2` em urgentes e rodapé `#F4F6FA`) por fase com Pillow, utilizando títulos acentuados por `obp_config.normalize_fase`
3. **Idempotência** — `delivery_state.json` evita reenvio do mesmo lote
4. **Envio WhatsApp** — sessão `hub-global` envia todas as fases em lote único (BATCH mode)

## Runner Python

O `run.ps1` é um shim: resolve o `.venv` do projeto e chama `run_obs_paradas.py`, que faz o pre-flight, o lock `OBP-04`, o extract, o transform (`generate_phase_cards.py`), o envio BATCH pelo `lib/Send-WhatsApp.ps1` e o commit do estado. O shim repassa o exit code ao worker.

Validação manual, sem envio e sem gravação de estado: `powershell.exe -NoProfile -File "OBs Paradas Fase\run.ps1" -DryRun` (pre-flight, extract e transform rodam de verdade; o envio e o commit só são logados).

## Configuração

| Arquivo | Finalidade |
|---------|-----------|
| `whatsapp-config.json` | chatId do grupo e clientId da sessão |
| `config.json` | threshold de dias parados por fase |

## Pré-requisitos Python

- **Pillow** — geração de cards PNG (`pip install pillow`)

## Autenticação WhatsApp

```
.\lib\Authenticate-WhatsApp.bat
```

## Agendamento

Todos os dias às 05:30 e 14:00; terceiro disparo às 22:30 (Segunda a Sábado) ou 23:00 (Domingo) — America/Sao_Paulo

## Exit Codes

| Código | Significado |
|--------|-------------|
| 0 | Sucesso — todas as fases enviadas |
| 2 | Idempotência — sem alterações desde o último envio |
| 3 | Falha Oracle após 3 tentativas |
| 4 | Falha no envio WhatsApp |
| 9 | Falha no pre-flight |
| 21 | Sessão WhatsApp expirada — reautenticar |
| 22 | WhatsApp adiado por lock ou cooldown da sessão — reenfileirável |
| 26 | Worker Oracle offline no modo queue (reenfileirado quando o heartbeat voltar) |
| 27 | Timeout da fila Oracle |
| 24 | Chrome não inicializa — verificar processos zumbi e reautenticar |

---

## 🧠 Gestão de Contexto (AI-Native)
- **Obrigação:** Atualizar este README após mudanças nas fases monitoradas (`config.json`), no cron real ou no protocolo de exit codes.
- **Fases monitoradas:** inclui a fase **47-UMM (UMEDECIMENTO DE MALHA)**, adicionada em 07/07/2026 (`threshold_dias: 0.5`, responsável `lider_reserva_3_turno`), além das fases já monitoradas historicamente.
- **Cron real:** todos os dias às 05:30 e 14:00, com terceiro disparo às 22:30 (Segunda a Sábado) ou 23:00 (Domingo) — America/Sao_Paulo (ver `automation.manifest.json`).
- **Objetivo:** Garantir que a IA entenda o modo BATCH de envio (sessão Chrome única para todas as fases) e a idempotência via `delivery_state.json` sem reanalisar o código Python.
