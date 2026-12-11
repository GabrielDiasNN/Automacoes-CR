# Controle de Químicos (CP-04)

Consulta promovida gerenciada pelo motor declarativo `lib/python/promovidas/`.

- **Configuração:** `promocao.json` (chave `CHAVE_GRUPO`, renotificação após `20h`, card PNG em tema claro `tema: "light"` com `cor_header: "#4472C4"`, colunas do card `CD_REDUZIDO`, `DESCRICAO`, `SITUACAO_ALERTA`, `ESTOQUE_DISPONIVEL_KG`, `DEMANDA_OBS_KG`, `FALTA_KG`, `HORARIO_FALTA`, `ENTRADA_FUTURA_KG`, que soma pedidos abertos e solicitações de compra ainda sem pedido)
- **Consulta Oracle:** `consulta.sql` (movida de `docs/oracle-schema/consultas/09_pcp_kpis_gestao/pcp_sentinela_quimicos_ruptura_compra.sql`)
- **Contexto técnico:** `CONTEXT.md` (inclui regras vigentes e pendência conhecida de migração da view `SGTPRD.AR_ESTOQUE_QUIMICO`)
- **Runbook:** `docs/runbooks/quimicos-ruptura-compra-runbook.md`
