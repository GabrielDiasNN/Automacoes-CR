# Contexto: Qualidade Separacao Montagem (CP-05)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/qualidade-separacao-montagem.json`).
- **Calibração e SQL:** `consulta.sql` consolida as regras violadas na coluna `REGRAS_VIOLADAS`, usada no painel (9 colunas) e no card (`colunas_card` com 6 colunas, `cor_header = "#F97316"`). Toda linha retornada é exceção (`condicoes = []`, TTL `24h`). Cadência Seg-Sáb (`0-5`) a cada 2h das `06:16` às `18:16`.
