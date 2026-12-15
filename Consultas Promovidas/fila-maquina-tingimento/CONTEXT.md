# Contexto Operacional — Fila Programada por Máquina de Tingimento (`CP-07`)

- **Objetivo:** dar visibilidade da fila programada à frente por máquina de tingimento (UPs ainda não iniciadas) e sinalizar quando há UPs atrasadas (`QT_ATRASADAS > 0`).
- **Chave de idempotência:** `MQ` com renotificação após 12h.
- **Snapshot:** `Consultas Promovidas/snapshots/latest/fila-maquina-tingimento.json`.
- **Modo inicial:** `sombra` (roteado para `AUTOMACAO_ALERT_WHATSAPP` até validação de limiares).
- **Card e legenda (12/12/2026):** design comum do grupo de alertas, declarado em `promocao.json` (`sigla`, `excecao.natureza`, `verbo`, `assunto`, `colunas_card` tipadas, `severidade`, `kpis_card`, `legenda_destaque`). Legenda = manchete `emoji *VERBO* · assunto · totais` + até 3 destaques; card claro de 980 px com cabeçalho na cor da natureza. Os campos `tema`, `cor_header`, `legenda_curta` e `colunas_unidade` saíram.
