# Contexto: Pecas Restricao Montagem (CP-06)

- **Modo atual:** `sombra` (envios WhatsApp redirecionados para `AUTOMACAO_ALERT_WHATSAPP`).
- **Arquitetura:** Modelo 2 (`run.ps1` shim -> `promovidas.run_promocao` -> snapshot em `Consultas Promovidas/snapshots/latest/qualidade-pecas-restricao-montagem.json`).
- **Correções SQL e calibração:** `consulta.sql` filtra apenas OBs abertas (`OB.STATUS <> 0`), aplica `DISTINCT` em `OBS_ALVO` para evitar duplicidade 1:N em `OBSERVACAO` e usa `FASE_ATUAL` canônica (`OBF.STATUS <> 4`, `ORDER BY OBF.SEQUENCIA`, expondo `ST_FASE`). Card configurado com `cor_header = "#F97316"` e colunas `["NUMERO_OB", "ARTIGO", "PECAS_COM_RESTRICAO", "FASE_ATUAL", "OPERADOR"]`; cadência Seg-Sáb (`0-5`) a cada 2h das `06:22` às `18:22`.
