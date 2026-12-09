# Mix Programacoes Tingimento (MPT-09)

Consolida semanalmente as programações de tingimento emitidas na semana ISO (segunda a sexta-feira) a partir do ERP Oracle (`SGTPRD`), calculando o mix por **Fluxo** (`TUBULAR` / `RAMADO`), por **Processo de Tingimento** (`QTDEPADRAO` em kg e `% Total`) e listando as programações únicas (agregadas por `(origem, programação)` com menor data de emissão e ordenadas naturalmente) separadas entre **Matriz** (`PED.TIPOPEDIDO = 2`) e **Clientes** (`PED.TIPOPEDIDO <> 2`) com quantidade em kg em um card PNG 2x (tema claro sem zebra) enviado ao WhatsApp com resposta em quote à semana anterior.

| Item | Valor |
| :--- | :--- |
| ID / Slug | `MPT-09` (`mix-programacoes-tingimento`) |
| Entrypoint | `run.ps1` (shim fino → `run_mix_programacoes_tingimento.py`) |
| Módulos | `queries/mix_programacoes.sql`, `extract_mpt.py`, `mpt/` (`config.py`, `rules.py`, `card.py`, `state.py`) |
| Artefatos | `mpt_result.json`, `mpt_state.json`, `card.png`, `message.txt`, `send_result.json`, `Logs/Mpt.jsonl` |
| Canal | WhatsApp — piloto em `AUTOMACAO_ALERT_WHATSAPP`; produção a definir após aprovação final |
| Agenda planejada | Semanal às sextas-feiras às 16:00 (`0 16 * * 4` — `America/Sao_Paulo`) |

## Escopo Oracle e Idempotência

Consulta somente leitura em tabelas físicas indexadas (`queries/mix_programacoes.sql`, zero views), filtrando `IPC.SITUACAOITEM <> 6`, `IPC.IDUMDIGITACAO <> 1`, `ITE.TIPO_ITEM = 10` e janela `IPC.DATAEMISSAO >= :dt_inicio AND IPC.DATAEMISSAO < :dt_fim` (segunda `00:00` até sábado `00:00` exclusivo), trazendo `TIPOPEDIDO` e `ORIGEM_PROGRAMACAO` (`MATRIZ` | `CLIENTES`).

- **Deduplicação intra-semana:** linhas repetidas por `(NRPEDIDO, ITEMPEDIDO)` são descartadas antes da agregação (`deduplicate_rows`).
- **Idempotência entre semanas:** itens já registrados em `sent_items` de outra semana em `mpt_state.json` são filtrados (`filter_unsent_items`), com retenção das últimas 12 semanas enviadas, e conteúdos idênticos ao último hash (`last_content_hash`) são ignorados (`SKIPPED_DUPLICATE_CONTENT`), salvo `--force`.

## Validação Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "Mix Programacoes Tingimento\run.ps1" -DryRun -Week "2026-W49" -Force
```

Runbook: [docs/runbooks/mix-programacoes-tingimento-runbook.md](../docs/runbooks/mix-programacoes-tingimento-runbook.md).
