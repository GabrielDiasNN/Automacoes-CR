# CONTEXT.md — OBs Vendas Programadas (`OVP-08`)

- **Propósito:** dar prioridade operacional às OBs de vendas programadas para filiais (carregamentos noturnos 22h→06h) antes que falhem a data `EXPEDIREM`.
- **Motor compartilhado:** delega toda a orquestração (pre-flight, lock `OVP-08`, retry de extração, render, dispatch AUTO/BATCH e commit de estado) para `lib/python/obs_cards_runner.py` com `prefixo="ovp"`.
- **Separação de responsabilidades:**
  - `queries/obs_vendas_programadas.sql`: consulta somente leitura em tabelas físicas indexadas (`:dt_ini`, `:dt_fim`).
  - `rules.py`: regras puras sem I/O (dia operacional às 06:00, janelas ATRASADO/D0/D-1, corte de `150-EXP > 15h`, D-1 com pré-tingimento + tingimento `> 48h` + pós-tingimento `> 4h`, placar por filial e tags de evolução).
  - `extract_ovp.py`: extração Oracle + persistência atômica de `ovp_result.json` e `ovp_state.json.tmp`.
  - `format_message.py`: geração de cards PNG (até 20 OBs/card) + legenda curta + `cards_manifest.json`.
- **Piloto vs. Produção:** `whatsapp-config.json` inicia apontando para `AUTOMACAO_ALERT_WHATSAPP` (grupo piloto compartilhado com `quimicos-atributo-4`). Para promover para `PCP - TINTURARIA`, alterar apenas `contactIdEnv` para `OVP_WHATSAPP_TARGET`.
