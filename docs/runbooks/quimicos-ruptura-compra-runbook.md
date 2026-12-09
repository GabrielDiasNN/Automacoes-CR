# Runbook Operacional: Controle de Químicos (CP-04)

[⬅️ Voltar para o Hub Central](../../README.md)

- **Componente / Diretório:** `Consultas Promovidas/quimicos-ruptura-compra`
- **Criticidade:** `HIGH`
- **SLA de Recuperação:** `180 minutos`
- **Horários de Disparo:** `Seg-Sex as 08:18 [modo sombra]`
- **Dono do Negócio:** `PCP / Compras / Tinturaria`
- **Modo de Validação:** `sombra` (grupo de alerta `AUTOMACAO_ALERT_WHATSAPP`; chave `CHAVE_GRUPO`, renotificação `20h`; card exibe `CD_REDUZIDO`, `DESCRICAO`, `SITUACAO_ALERTA`, `ESTOQUE_DISPONIVEL_KG`, `DEMANDA_OBS_KG`, `FALTA_KG`, `HORARIO_FALTA` e `ENTRADA_FUTURA_KG`)

## Recuperação

1. Verifique logs em `Logs/quimicos-ruptura-compra.jsonl` e diagnósticos no Dashboard.
2. Teste localmente com `powershell.exe -NoProfile -File "Consultas Promovidas/quimicos-ruptura-compra/run.ps1" -DryRun`.
3. Faça **Requeue** na aba Execuções após normalizar o Oracle/WhatsApp.
4. **Limitação conhecida em sombra:** enquanto `SEGURANCA_KG=0`, `COBERTURA_MIN_DIAS=0` e `PRAZO_PADRAO_DIAS=NULL` na `CTE PARAMETROS` de `consulta.sql`, rupturas imediatas em OBs (`HORARIO_FALTA` dentro do horizonte de reposição ou sem prazo cadastrado, ou `FALTA_KG > 0` sem `HORARIO_FALTA` e sem entrada futura) e saldos zerados com consumo ativo geram `CRITICO`/`ALERTA` mesmo sem histórico de consumo; itens sem falta imediata e sem prazo em `ITENS_PEDIDO_COMPRA`/`ESTOQUE_FILIAIS` ficam como `DADOS_INCOMPLETOS` até calibração com PCP/Compras.
5. **Pendência conhecida de banco:** `SGTPRD.AR_ESTOQUE_QUIMICO` ainda é referenciada apenas como universo complementar em `UNIVERSO_ITENS` (DDL ausente em `docs/oracle-schema/`, pendente de mapeamento para substituição segura por tabela física).
