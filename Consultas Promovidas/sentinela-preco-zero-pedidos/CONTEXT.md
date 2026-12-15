# Contexto Operacional — Sentinela de Preço R$ 0,01 (`CP-09`)

- **Objetivo:** auditar pedidos comerciais em aberto de clientes externos (`IDPESSOAFJ <> 1`) cadastrados com preço simbólico `R$ 0,01`, evitando faturamento com valor incorreto.
- **Chave de idempotência:** `CDPEDIDO` + `CDITEMPEDIDO` com renotificação após 24h.
- **Snapshot:** `Consultas Promovidas/snapshots/latest/sentinela-preco-zero-pedidos.json`.
- **Modo inicial:** `sombra` (roteado para `AUTOMACAO_ALERT_WHATSAPP`).
- **Card e legenda (12/12/2026):** design comum do grupo de alertas, declarado em `promocao.json` (`sigla`, `excecao.natureza`, `verbo`, `assunto`, `colunas_card` tipadas, `severidade`, `kpis_card`, `legenda_destaque`). Legenda = manchete `emoji *VERBO* · assunto · totais` + até 3 destaques; card claro de 980 px com cabeçalho na cor da natureza. Os campos `tema`, `cor_header`, `legenda_curta` e `colunas_unidade` saíram.
