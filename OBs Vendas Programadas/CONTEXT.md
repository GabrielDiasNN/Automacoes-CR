# CONTEXT.md — OBs Vendas Programadas (`OVP-08`)

- **Propósito:** dar prioridade operacional às OBs de vendas programadas para filiais (carregamentos noturnos 22h→06h) antes que falhem a data `EXPEDIREM`.
- **Motor compartilhado:** delega toda a orquestração (pre-flight, lock `OVP-08`, retry de extração, render, dispatch AUTO/BATCH e commit de estado) para `lib/python/obs_cards_runner.py` com `prefixo="ovp"`.
- **Separação de responsabilidades:**
  - `queries/obs_vendas_programadas.sql`: consulta somente leitura em tabelas físicas indexadas (`:dt_ini`, `:dt_fim`).
  - `rules.py`: regras puras sem I/O (dia operacional às 06:00, janelas ATRASADO/D0/D-1, ocultação de D-1 quando há ATRASADO/D0, `150-EXP` integral em ATRASADO/D0 e excluída em D-1, D-1 com `10-MTG` 0h + `20-RMC` `> 4h` + `40-TIN` `> 24h` + pós-tingimento `> 12h` + `160-CDQ` com `NC CQ` 0h, placar por filial, tags de evolução e detecção de mudança relevante para D-1).
  - `extract_ovp.py`: extração Oracle + persistência atômica de `ovp_result.json` e `ovp_state.json.tmp`.
  - `format_message.py`: geração de cards PNG (até 20 OBs/card) + legenda curta + `cards_manifest.json`.
- **Piloto vs. Produção:** `whatsapp-config.json` inicia apontando para `AUTOMACAO_ALERT_WHATSAPP` (grupo piloto compartilhado com `quimicos-atributo-4`). Para promover para `PCP - TINTURARIA`, alterar apenas `contactIdEnv` para `OVP_WHATSAPP_TARGET`.
