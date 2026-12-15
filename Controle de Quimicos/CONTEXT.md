# CONTEXT.md — Controle de Químicos (`CQ-11`)

- **Origem:** Oficializada a partir da consulta promovida `CP-04` (`quimicos-ruptura-compra`), mantendo integralmente a query SQL validada e o card claro legado (`#4472C4`, `"Itens em alerta"`, legenda `*Controle de Químicos* — N item(ns)`).
- **Arquitetura oficial:** `run.ps1` → `run_controle_quimicos.py` → `lib/python/obs_cards_runner.py` (pre-flight, lock global `CQ-11`, rotação de log, extract 3x, transform sem retry, dispatch AUTO/BATCH via `whatsapp-config.json` e commit atômico de `cq_state.json`).
- **Chave e renotificação:** `CHAVE_GRUPO` (`CT:<NOME_DETALHADO2>` ou `ID:<CD_REDUZIDO>`), com janela de `20h` (`renotificar_apos_horas: 20`) para o cron fixo das `08:18` (Seg-Sex).
- **Regras Oracle SGTPRD:**
  - Saldo soma depósito principal `20` e reserva `29` via tabelas físicas `GERAPARAMSISTFILIAL` e `GERAMOVIMENTOESTOQUE`.
  - Entrada futura (`ENTRADA_FUTURA_KG`) soma pedidos abertos (`ENTREGAS_PEDIDO_COMP`, tolerância de 7 dias) e solicitações de compra sem pedido (`SOLICITACAO_PENDENTE`, `STATUS IN (3, 4)`).
  - Sublinhas `DETALHE_CONTRATIPOS` exibem os componentes do grupo quando há `>= 2` contratipos com saldo.
- **Destino WhatsApp:** contato individual `CQ_WHATSAPP_TARGET` no `.env` local (Júlio Santos); placeholder `550000000000@c.us` em `whatsapp-config.json`.
