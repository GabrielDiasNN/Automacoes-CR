# Contexto: Gargalo Receitas Tingimento (CP-03)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/gargalo-receitas-tingimento.json`).
- **Calibração:** exceção restrita a `SITUACAO_RECEITA == "SEM RECEITA ATIVA"` com renotificação a cada `12h` e `cor_header = "#38BDF8"`. Painel com 9 colunas (`NUMERO_OB`..`KG_PROGRAMADO`) e cadência Seg-Sex (`0-4`) às `07:36`, `11:36`, `14:36` e `17:36`.
