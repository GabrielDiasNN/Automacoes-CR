# Contexto: Gargalo Receitas Tingimento (CP-03)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/gargalo-receitas-tingimento.json`).
- **Calibração:** exceção restrita a `SITUACAO_RECEITA == "SEM RECEITA ATIVA"` com renotificação a cada `12h`. Painel com 9 colunas (`NUMERO_OB`..`KG_PROGRAMADO`) e cadência Seg-Sex (`0-4`) às `07:36`, `11:36`, `14:36` e `17:36`.
- **Card e legenda (12/12/2026):** design comum do grupo de alertas, declarado em `promocao.json` (`sigla`, `excecao.natureza`, `verbo`, `assunto`, `colunas_card` tipadas, `severidade`, `kpis_card`, `legenda_destaque`). Legenda = manchete `emoji *VERBO* · assunto · totais` + até 3 destaques; card claro de 980 px com cabeçalho na cor da natureza. Os campos `tema`, `cor_header`, `legenda_curta` e `colunas_unidade` saíram.
