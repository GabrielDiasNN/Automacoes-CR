# Contexto: Risco Atraso Ramas (CP-01)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/rama-risco-atraso.json`).
- **Calibração:** disparo de exceção restrito a `CLASSIFICACAO_RISCO == "1. CRÍTICO: DATA DE EXPEDIÇÃO JÁ VENCIDA"` (`renotificar_apos_horas = 24`, `cor_header = "#F59E0B"`). Painel exibe 9 colunas operacionais (`NUMERO_OB`..`QTD_PEDIDOS`). Cadência escalonada no minuto `:06` (`0-4` Seg-Sex e `5` Sáb em APScheduler).
