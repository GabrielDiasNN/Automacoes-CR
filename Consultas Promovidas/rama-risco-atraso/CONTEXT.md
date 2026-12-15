# Contexto: Risco Atraso Ramas (CP-01)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/rama-risco-atraso.json`).
- **Calibração:** disparo de exceção restrito a `CLASSIFICACAO_RISCO == "1. CRÍTICO: DATA DE EXPEDIÇÃO JÁ VENCIDA"` (`renotificar_apos_horas = 24`). Painel exibe 9 colunas operacionais (`NUMERO_OB`..`QTD_PEDIDOS`). Cadência escalonada no minuto `:06` (`0-4` Seg-Sex e `5` Sáb em APScheduler).
- **Card e legenda (12/12/2026):** design comum do grupo de alertas, declarado em `promocao.json` (`sigla`, `excecao.natureza`, `verbo`, `assunto`, `colunas_card` tipadas, `severidade`, `kpis_card`, `legenda_destaque`). Legenda = manchete `emoji *VERBO* · assunto · totais` + até 3 destaques; card claro de 980 px com cabeçalho na cor da natureza. Os campos `tema`, `cor_header`, `legenda_curta` e `colunas_unidade` saíram.
