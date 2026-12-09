# OBs Prioridade Carregamento (OPC-08)

Monitora Ordens de Beneficiamento (OBs) vinculadas a pedidos prioritários de carregamento — **Filiais** (`CR-%`, exceto matriz, unidade industrial e confecção) em carregamentos noturnos (`22h→06h`) e **Clientes externos** (`NOT LIKE 'CR-%'`) em venda de malha e beneficiamento de terceiros em horário comercial — com cards visuais separados e paginados no WhatsApp via `cards_manifest.json` e snapshot JSON estruturado (`opc_result.json`).

| Item | Valor |
| :--- | :--- |
| ID / Slug | `OPC-08` (`obs-prioridade-carregamento`) |
| Entrypoint | `run.ps1` (shim fino → `run_obs_prioridade_carregamento.py` → `lib/python/obs_cards_runner.py`) |
| Módulos | `queries/obs_prioridade_carregamento.sql`, `extract_opc.py`, `opc/` (`config.py`, `rules.py`, `card.py`, `caption.py`), `format_message.py` |
| Artefatos | `opc_result.json`, `opc_state.json`, `cards_manifest.json`, `Logs/Opc.jsonl` |
| Canal | WhatsApp — piloto em `AUTOMACAO_ALERT_WHATSAPP`; produção em `PCP - TINTURARIA` (`OPC_WHATSAPP_TARGET`) |
| Agenda planejada | A cada 2 horas, 24/7 (`0 */2 * * *` — `America/Sao_Paulo`) |
| Limite por card | 20 OBs por PNG (`config.json` → `geral.max_obs_por_card`) |

## Escopo Oracle

Consulta somente leitura em tabelas físicas indexadas (`queries/obs_prioridade_carregamento.sql`, CTE `OB_DESTINO`, zero views), excluindo pedidos cancelados (`NVL(PED.SITUACAO, 0) <> 6`) e alinhando cada OB à data `ITENSPEDIDOQTDES.EXPEDIREM` mais urgente:

- **Filiais (`CR-%`, exceto `CR-MATRIZ%`, `CR-TEX%`, `CR-CONFECCAO%`):** `PED.TIPOPEDIDO = 2`, `PED.CD_SUBTIPOPED = 1`.
- **Clientes externos (`NOT LIKE 'CR-%'`):**
  - Venda de Malha: `PED.TIPOPEDIDO = 0`, `PED.CD_SUBTIPOPED IN (4, 5)`.
  - Beneficiamento de Terceiros: `PED.TIPOPEDIDO = 3`, `PED.CD_SUBTIPOPED IN (2, 3, 6)`.

## Configuração em Blocos e Regras de Negócio

O arquivo `config.json` organiza os parâmetros em três blocos: `geral`, `filiais` e `clientes`.

- **Bloco Filiais (carregamento noturno `22h→06h`):**
  - **Dia operacional (virada às `06:00`):** entre `00:00` e `05:59`, `data_op = hoje - 1 dia`, evitando que carregamentos noturnos em andamento virem `ATRASADO` à meia-noite.
  - **`ATRASADO` (`-7d..-1d`) e `D0` (`== data_op`):** listagem integral das OBs abertas, incluindo `150-EXP` (`0h`, tag `FALTA EMBALAR`).
  - **`D-1` (`== data_op + 1d`):** oculto dos alertas e do placar do card quando houver qualquer OB de filiais em `ATRASADO` ou `D0` (o placar completo permanece em `opc_result.json`). Quando só há `D-1` no bloco: `10-MTG` (`0h`), `20-RMC` (`> 4h`), `40-TIN` (`> 24h`), pós-tingimento (`> 12h`), `160-CDQ` com `NC CQ` (`0h`), excluindo `150-EXP`.
- **Bloco Clientes (horário comercial):**
  - **Dia operacional (virada às `00:00`):** segue o calendário real (`00:00`), com alertas `24h` para `ATRASADO` (`-7d..-1d`) e `D0` integrais (incluindo `150-EXP` com `FALTA EMBALAR`).
  - **Ocultação independente:** a presença de `ATRASADO`/`D0` em Filiais **não** oculta `D-1` de Clientes; apenas `ATRASADO`/`D0` do próprio bloco Clientes ocultam `D-1` de Clientes.
  - **Madrugada e critérios de `D-1`:** silêncio na madrugada (`00:00–05:59`) aplicado apenas quando só há `D-1` no bloco. Quando só há `D-1` de clientes: `10-MTG` (`0h`), `20-RMC` (`> 2h`), `40-TIN` (`> 12h`), pós-tingimento (`> 6h`), `160-CDQ` com `NC CQ` (`0h`), excluindo `150-EXP`.
- **Silenciamento independente por bloco:** a guarda de madrugada (`00:00–05:59` quando só há `D-1`) e a supressão de `D-1` sem mudança relevante (OB nova, troca de fase ou `NC CQ` nova/alterada) são avaliadas separadamente em `filiais` e `clientes`, preservando em `opc_state.json` o estado do bloco silenciado. Se ambos os blocos forem silenciados ou não tiverem alertas, `opc_result.json` é atualizado e o processo encerra com `exit 2` sem gravar `opc_state.json.tmp`.

## Apresentação WhatsApp

Os cards PNG 2x (`1140px`, LANCZOS) adotam o padrão visual claro sem zebra da `MPT-09` (fundo `#FFFFFF`, cabeçalho e tabela `#4472C4` com filete/pill `#2F5597`, bordas `#B4C6E7`, divisores `#E2E8F0`, faixas `#EFF4FC` / `#F6F9FE` com indicadores `ATRASADO` vermelho / `D0` laranja / `D-1` azul, total geral `#F1F5F9`, barras `#63BE7B` sobre `#E6ECF5`, pílulas claras de alto contraste e rodapé `#F4F6FA`). São enviados no mesmo disparo via `cards_manifest.json`, separados por classificação (Filiais primeiro; Clientes depois apenas quando houver alerta de cliente) e paginados a cada 20 OBs:

- **Card Filiais:** título `OBs Vendas Programadas · Filiais`, coluna `Filial`, legenda `*VENDAS PROGRAMADAS · FILIAIS*`.
- **Card Clientes:** título `OBs Clientes · Venda e Terceiros`, coluna `Cliente` (razão social abreviada), tag discreta `TERC` para `TIPOPEDIDO = 3`, legenda `*CLIENTES · VENDA / TERCEIROS*`.

## Validação Segura (`-DryRun`)

```powershell
powershell.exe -NoProfile -File "OBs Prioridade Carregamento\run.ps1" -DryRun
```

Executa pre-flight, extração Oracle somente leitura e geração dos cards PNG localmente sem enviar WhatsApp nem confirmar `opc_state.json`.

## Promoção Piloto → Produção

Em `whatsapp-config.json`, o envio inicia em modo piloto (`AUTOMACAO_ALERT_WHATSAPP`). Para promover para `PCP - TINTURARIA`, configure `OPC_WHATSAPP_TARGET` no `.env` e altere `target.contactIdEnv` para `"OPC_WHATSAPP_TARGET"`.

Runbook: [docs/runbooks/obs-prioridade-carregamento-runbook.md](../docs/runbooks/obs-prioridade-carregamento-runbook.md).
