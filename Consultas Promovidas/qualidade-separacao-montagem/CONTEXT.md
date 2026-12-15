# Contexto: Qualidade Separacao Montagem (CP-05)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/qualidade-separacao-montagem.json`).
- **Calibração e SQL:** `consulta.sql` consolida as regras violadas na coluna `REGRAS_VIOLADAS`, usada no painel (9 colunas) e no card (`colunas_card` com 7 colunas). Toda linha retornada é exceção (`condicoes = []`, TTL `24h`). Cadência Seg-Sáb (`0-5`) a cada 2h das `06:16` às `18:16`.
- **Card e legenda (12/12/2026):** design comum do grupo de alertas, declarado em `promocao.json` (`sigla`, `excecao.natureza`, `verbo`, `assunto`, `colunas_card` tipadas, `severidade`, `kpis_card`, `legenda_destaque`). Legenda = manchete `emoji *VERBO* · assunto · totais` + até 3 destaques; card claro de 980 px com cabeçalho na cor da natureza. Os campos `tema`, `cor_header`, `legenda_curta` e `colunas_unidade` saíram.
