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
  - **ATRASADO** (`data_op - 7d` a `data_op - 1d`): todas as OBs abertas, inclusive `150-EXP` (`0h`, tudo que ainda falta embalar/encerrar).
  - **D0 (Carrega HOJE)** (`== data_op`): todas as OBs abertas, inclusive `150-EXP` (`0h`, tudo que ainda falta embalar/encerrar).
  - **D-1 (Carrega AMANHÃ)** (`== data_op + 1d`): **oculto dos alertas e do placar do card quando houver qualquer OB em `ATRASADO` ou `D0`** (o placar completo continua em `ovp_result.json` para o Dashboard). Quando não houver `ATRASADO` nem `D0`, lista: `10-MTG` (`0h`), `20-RMC` (`HORAS_PARADO > 4h`), `40-TIN` (`HORAS_PARADO > 24h`), `160-CDQ` com `NC CQ` (`0h`) e demais pós-tingimento (`HORAS_PARADO > 12h`), **excluindo `150-EXP`** (que já conta como pronta em `D-1`).
- **Guardas quando só há `D-1` (`ATRASADO=0` e `D0=0`):**
  - **Madrugada (`00:00–05:59`):** encerra silenciosamente com `exit 2`.
  - **Demais horários (`06:00–23:59`):** envia WhatsApp somente se houver mudança relevante em relação ao último estado (`ovp_state.json`: OB nova em alerta, troca de fase ou `NC CQ` nova/alterada); caso contrário, atualiza `ovp_result.json` e encerra silenciosamente com `exit 2`.
- **Card PNG + Legenda:** placar de progresso por filial no topo (`prontas/total`; em `ATRASADO`/`D0` só `OB_STATUS == 0` conta como pronta) e colunas `OB | Kanban | Prog. | Filial | Entrega | Alt. | Descrição | Pçs | Kg | Parado | Status` (`NOVA`, `AVANÇOU`, `TRAVADA`, `FALTA EMBALAR`, `PRÉ-TIN`, `>4h RMC`, `>12h PÓS-TIN`, `>24h TIN`, `COMPL`, `NC CQ`), paginado a cada 20 OBs, acompanhado de legenda curta pesquisável pelo nº da OB.
- **Snapshot JSON:** `ovp_result.json` registra o retrato completo do ciclo para integração futura com o Dashboard (`/pcp`).

## Validação Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "OBs Vendas Programadas\run.ps1" -DryRun
```

Executa pre-flight, extração Oracle somente leitura e geração dos cards PNG localmente sem enviar WhatsApp nem confirmar `ovp_state.json`.

Runbook: [docs/runbooks/obs-vendas-programadas-runbook.md](../docs/runbooks/obs-vendas-programadas-runbook.md).
