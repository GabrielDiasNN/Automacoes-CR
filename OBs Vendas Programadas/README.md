# OBs Vendas Programadas (OVP-08)

Monitora Ordens de Beneficiamento (OBs) vinculadas a pedidos de vendas programadas para as filiais (`CR-%`, exceto matriz, unidade industrial e confecção), priorizando carregamentos noturnos (22h até amanhecer) com alertas visuais paginados no WhatsApp e snapshot JSON estruturado.

| Item | Valor |
| :--- | :--- |
| ID | `OVP-08` |
| Entrypoint | `run.ps1` (shim fino → `run_obs_vendas_programadas.py` → `lib/python/obs_cards_runner.py`) |
| Canal | WhatsApp — piloto em `AUTOMACAO_ALERT_WHATSAPP`; produção em `PCP - TINTURARIA` |
| Agenda planejada | A cada 2 horas, 24/7 (`0 */2 * * *` — `America/Sao_Paulo`) |
| Limite por card | 20 OBs por PNG (`config.json` → `max_obs_por_card`) |

## Regras de Negócio

- **Escopo Oracle:** `PED.TIPOPEDIDO = 2`, `PED.CD_SUBTIPOPED = 1`, `IDFILIALRESPONSAVEL` com `NOMEFANTASIA LIKE 'CR-%'` (excluindo `CR-MATRIZ%`, `CR-TEX%`, `CR-CONFECCAO%`), data de carregamento `ITENSPEDIDOQTDES.EXPEDIREM`.
- **Dia Operacional (virada às 06:00):** entre `00:00` e `05:59`, `data_operacional = hoje - 1 dia`, evitando que carregamentos noturnos em andamento (22h→06h) virem `ATRASADO` à meia-noite.
- **Janelas de Alerta (`OB.STATUS <> 0` — emitidas, programadas e interditadas):**
  - **ATRASADO** (`data_op - 7d` a `data_op - 1d`): todas as OBs fora de `150-EXP`, ou em `150-EXP` com `HORAS_PARADO > 15h`.
  - **D0 (Carrega HOJE)** (`== data_op`): todas as OBs fora de `150-EXP`, ou em `150-EXP` com `HORAS_PARADO > 15h`.
  - **D-1 (Carrega AMANHÃ)** (`== data_op + 1d`): fases pré-tingimento (`10-MTG`, `20-RMC`), fase `40-TIN` somente se parada **`> 48h`** (`>48h TIN`), fases pós-tingimento (exceto `150-EXP`) com `HORAS_PARADO > 4h`, ou `150-EXP` com `HORAS_PARADO > 15h`.
- **Guarda de madrugada (`00:00–05:59`):** quando não há nenhuma OB em `ATRASADO` nem em `D0` (apenas `D-1`), o disparo encerra silenciosamente com `exit 2`.
- **Card PNG + Legenda:** placar de progresso por filial no topo (`prontas/total`) e colunas `OB | Kanban | Prog. | Filial | Entrega | Alt. | Descrição | Pçs | Kg | Parado | Status` (`NOVA`, `AVANÇOU`, `TRAVADA`, `PRÉ-TIN`, `>4h PÓS-TIN`, `>48h TIN`, `>15h EXP`, `COMPL`, `NC CQ`), paginado a cada 20 OBs, acompanhado de legenda curta pesquisável pelo nº da OB.
- **Snapshot JSON:** `ovp_result.json` registra o retrato completo do ciclo para integração futura com o Dashboard (`/pcp`).

## Validação Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "OBs Vendas Programadas\run.ps1" -DryRun
```

Executa pre-flight, extração Oracle somente leitura e geração dos cards PNG localmente sem enviar WhatsApp nem confirmar `ovp_state.json`.

Runbook: [docs/runbooks/obs-vendas-programadas-runbook.md](../docs/runbooks/obs-vendas-programadas-runbook.md).
