# Controle de Químicos (`CQ-11`)

Automação oficial de monitoramento de ruptura e programação de compra de produtos químicos (corantes e auxiliares) do depósito da tinturaria, com envio de card PNG e legenda no WhatsApp para o contato configurado em `CQ_WHATSAPP_TARGET`.

## Arquitetura

- **Entrypoint:** [`run.ps1`](run.ps1) → [`run_controle_quimicos.py`](run_controle_quimicos.py) → motor comum `lib/python/obs_cards_runner.py`
- **Extração:** [`extract_cq.py`](extract_cq.py) executa [`queries/controle_quimicos.sql`](queries/controle_quimicos.sql) via `promovidas.extracao` (guard SQL somente leitura + retry) e aplica renotificação de 20 h (`cq_state.json`)
- **Formatação:** [`format_message.py`](format_message.py) gera `card.png` (cabeçalho `#4472C4`, tema claro), `message.txt` (`*Controle de Químicos* — N item(ns)`) e `cards_manifest.json` via `promovidas.card_legado`
- **Entrega WhatsApp:** [`whatsapp-config.json`](whatsapp-config.json) com `target.type = "contact"` e `contactIdEnv = "CQ_WHATSAPP_TARGET"` (Júlio Santos, nunca versionado)
- **Agenda:** `Seg-Sex as 08:18` (`18 8 * * 0-4`, America/Sao_Paulo)
- **Runbook:** [`docs/runbooks/controle-quimicos-runbook.md`](../docs/runbooks/controle-quimicos-runbook.md)
