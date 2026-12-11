# Mapa de Criticidade e SLAs de Automações

[⬅️ Voltar para o Hub Central](../../README.md)

> [!NOTE]
> Este documento estabelece formalmente a classificação de criticidade, os Acordos de Nível de Serviço (SLAs) para resposta/resolução de falhas e o impacto operacional de cada automação integrada ao Hub de Automações.

---

## 🎯 Definição de Níveis de Criticidade

Classificamos nossas automações de negócio em quatro níveis com base no impacto financeiro, operacional e na experiência do cliente em caso de interrupção:

| Criticidade | Descrição | SLA de Resolução | Escalonamento Técnico |
| :--- | :--- | :--- | :--- |
| **🚨 CRÍTICA (Tier 1)** | Falha causa parada imediata da linha de produção ou bloqueio fiscal/faturamento direto. | **1 hora** | Suporte N3, Product Owner e Gerência de TI. |
| **⚠️ ALTA (Tier 2)** | Falha afeta fluxos operacionais importantes (expedição, controle de terceiros, laboratório), gerando gargalos ou atrasos em menos de 12 horas. | **3 horas** | Suporte N2, Desenvolvedor e Product Owner. |
| **💡 MÉDIA (Tier 3)** | Falha impacta relatórios de suporte ao planejamento, auditorias internas ou consultas diárias sem parada operacional. | **6 horas** | Suporte N2 e Desenvolvedor. |
| **📘 BAIXA (Tier 4)** | Rotinas semanais, arquivamentos históricos ou limpezas automáticas de logs. | **24 horas** | Suporte N1 e fila de desenvolvimento. |

---

## 🗺️ Matriz Geral de Automações do Hub

A tabela abaixo consolida a governança, cadência e prazos operacionais das automações ativas no ecossistema. Os dados de criticidade, SLA e cadência devem refletir os `automation.manifest.json`.

| Código / ID | Automação | Criticidade | SLA de Recuperação | Cadência / Disparo | Área de Negócio Impactada | Consequência da Parada |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`RB-01`** | **[Receitas Bloqueadas](../runbooks/receitas-bloqueadas-runbook.md)** | **⚠️ ALTA** | **3 horas** | Seg-Sex às 07:00, 11:00, 14:00 e 17:00 | Laboratório de Receitas, PCP e Tinturaria | Atraso no tingimento de Ordens de Beneficiamento (OBs) liberadas, ociosidade em teares e perda de visibilidade de receitas retidas. |
| **`MT-02`** | **[Montagem de Terceirizados](../runbooks/montagem-de-terceirizados-runbook.md)** | **⚠️ ALTA** | **3 horas** | Seg-Sáb, a cada 30 min, 05:00 às 21:30, em horários redondos | Faturamento, Controladoria e Expedição de Terceirizados | Risco de divergências fiscais na entrada de NFs de parceiros/facções, atraso na liberação de estoque de produtos acabados. |
| **`RE-03`** | **[Receitas Emitidas](../runbooks/receitas-emitidas-runbook.md)** | **💡 MÉDIA** | **6 horas** | Sex às 07:05 | Planejamento, Tinturaria e PCP | Perda de visibilidade das receitas expedidas para a produção no dia, afetando a acurácia do planejamento produtivo do dia seguinte. |
| **`OBP-04`** | **[OBs Paradas Fase](../runbooks/obs-paradas-fase-runbook.md)** | **⚠️ ALTA** | **20 min** | Todos os dias às 05:30 e 14:00; 22:30 (Seg-Sáb) ou 23:00 (Dom) | PCP / Producao Beneficiamento | Falta de visibilidade de OBs paradas por fase no Beneficiamento, risco de atraso na producao e acumulo de estoque intermediario. |
| **`OFST-06`** | **[OBs Fluxo Sem Tingimento](../runbooks/obs-fluxo-sem-tingimento-runbook.md)** | **💡 MÉDIA** | **15 min** | A cada 120 minutos, das 05:00 as 19:00, Seg-Sex e Sab das 05:00 as 13:00 | PCP / Expedicao Tinturaria | Perda de visibilidade de OBs de fluxo 204 (sem tingimento) prontas para montagem no deposito 95; peca disponivel fica parada e a montagem atrasa sem que a Expedicao saiba. |
| **`ORB-07`** | **[OBs Restrição Branco](../runbooks/obs-restricao-branco-runbook.md)** | **💡 MÉDIA** | **15 min** | A cada 60 minutos, das 05:00 as 19:00, Seg-Sex e Sab das 05:00 as 13:00 (Orchestrator `id=6`, fila `oracle`) | PCP / Expedicao Tinturaria | Perda de visibilidade de OBs classificadas como BRANCO ou BRANCO 2 FIBRAS com peça de finalidade 3 (CORES CLARAS) ou 4 (BRANCO) disponível no depósito 95; a peça elegível deixa de ser aproveitada em tempo hábil. |
| **`OPC-08`** | **[OBs Prioridade Carregamento](../runbooks/obs-prioridade-carregamento-runbook.md)** | **⚠️ ALTA** | **3 horas** | A cada 2 horas, 24/7 (0 */2 * * *) | PCP - Tinturaria | Perda de visibilidade de OBs prioritárias em atraso, D0 ou D-1 para carregamentos noturnos de filiais (`CR-%`) e clientes externos (venda de malha e terceiros), causando falha na data `EXPEDIREM`. |
| **`MSQ-10`** | **[Montagem Segunda Qualidade](../runbooks/montagem-segunda-qualidade-runbook.md)** | **💡 MÉDIA** | **30 min** | A cada 30 minutos, das 05:00 as 23:00, todos os dias (seg-dom) (Orchestrator `id=19`, fila `oracle`) | PCP / Expedicao Tinturaria | Montagem com peça crua de 2ª fora de programação `-S`, peça de 1ª em OB `-S` ou defeitos diferentes da observação da OB seguem para o tingimento sem conferência, gerando reclamação ou retrabalho do lote. |
| **`MPT-09`** | **[Mix Programacoes Tingimento](../runbooks/mix-programacoes-tingimento-runbook.md)** | **💡 MÉDIA** | **3 horas** | Semanal as sextas-feiras as 16:00 (0 16 * * 4) | PCP / Tinturaria | Perda de visibilidade semanal do mix de programações de tingimento (Fluxo, Processo e Programações Matriz vs Clientes em kg). |
| **`CP-01`** | **[Risco Atraso Ramas](../runbooks/rama-risco-atraso-runbook.md)** | **⚠️ ALTA** | **60 min** | A cada 2h das 05:06 as 19:06 (Seg-Sex) e 05:06 as 13:06 (Sab) [modo sombra] | PCP / Acabamento | Atrasos em pedidos comerciais por falta de visibilidade das OBs pendentes nas ramas vs data EXPEDIREM. |
| **`CP-02`** | **[Pulmao e Autonomia Ramas](../runbooks/rama-pulmao-autonomia-runbook.md)** | **💡 MÉDIA** | **60 min** | A cada 2h das 05:12 as 19:12 (Seg-Sex) e 05:12 as 13:12 (Sab) [modo sombra] | PCP / Acabamento | Parada seca de rama por falta de buffer pronto no abridor ou queda de autonomia abaixo do limiar. |
| **`CP-03`** | **[Gargalo Receitas Tingimento](../runbooks/gargalo-receitas-tingimento-runbook.md)** | **⚠️ ALTA** | **120 min** | Seg-Sex as 07:36, 11:36, 14:36 e 17:36 [modo sombra] | Laboratorio de Receitas / Tinturaria | OBs paradas aguardando receita ativa ou desbloqueio sem visibilidade consolidada fora da sexta-feira. |
| **`CP-04`** | **[Controle de Químicos](../runbooks/quimicos-ruptura-compra-runbook.md)** | **⚠️ ALTA** | **180 min** | Seg-Sex as 08:18 [modo sombra] | PCP / Compras / Tinturaria | Ruptura de corante/auxiliar gerando parada de tingimento ou compra emergencial. |
| **`CP-05`** | **[Qualidade Separacao Montagem](../runbooks/qualidade-separacao-montagem-runbook.md)** | **⚠️ ALTA** | **60 min** | A cada 2h das 06:16 as 18:16 (Seg-Sab) [modo sombra] | Qualidade / Beneficiamento | OBs montadas fora da regra de separacao seguem para tingimento gerando reprocesso. |
| **`CP-06`** | **[Pecas Restricao Montagem](../runbooks/qualidade-pecas-restricao-montagem-runbook.md)** | **⚠️ ALTA** | **60 min** | A cada 2h das 06:22 as 18:22 (Seg-Sab) [modo sombra] | Qualidade / Beneficiamento | Uso indevido de pecas com restricao em OBs brancas antes do tingimento. |
| **`CP-07`** | **[Fila Maquina Tingimento](../runbooks/fila-maquina-tingimento-runbook.md)** | **💡 MÉDIA** | **60 min** | A cada 2h das 05:24 as 19:24 (Seg-Sex) e 05:24 as 13:24 (Sab) [modo sombra] | PCP / Tinturaria | Falta de visibilidade da fila programada e UPs atrasadas por máquina de tingimento. |
| **`CP-08`** | **[Sincronismo Malha Ribana](../runbooks/sincronismo-malha-ribana-runbook.md)** | **💡 MÉDIA** | **120 min** | Seg-Sab as 07:42 e 14:42 [modo sombra] | PCP / Lojas | Descasamento entre malha principal e ribana travando expedição das lojas. |
| **`CP-09`** | **[Sentinela Preco Zero Pedidos](../runbooks/sentinela-preco-zero-pedidos-runbook.md)** | **⚠️ ALTA** | **60 min** | A cada 2h das 07:48 as 19:48 (Seg-Sex) [modo sombra] | Comercial / Faturamento | Pedidos em aberto cadastrados com preço simbólico R$ 0,01 chegam ao faturamento. |
| **`CP-10`** | **[Quimicos Atributo 4](../runbooks/quimicos-atributo-4-runbook.md)** | **⚠️ ALTA** | **60 min** | Seg-Sex a cada 1h das 07:52 as 17:52 [modo sombra] | Laboratorio de Receitas / Tinturaria / Almoxarifado | Entrada de produto químico no depósito 20 com atributo 4 (sem lote/concentração) prejudica a emissão e o controle de receitas. |

---

## 📈 Protocolo de Escalonamento e Monitoramento de SLAs

### 1. Monitoramento Automático (Watchdog)
O script de auditoria diária `Tools/Audit-DailyStatus.ps1` e o endpoint `/api/system/diagnostics` monitoram continuamente o tempo de resposta e as falhas operacionais:
* Se uma execução com criticidade **CRÍTICA** ou **ALTA** falhar, o orquestrador tenta o autorecovery e o requeue automático (limite configurado por `max_retries`).
* Caso a falha persista após as tentativas automáticas, um alerta crítico é enviado para o canal de suporte via e-mail e WhatsApp em menos de 10 minutos.

### 2. Fluxo de Ações por Criticidade
* **Para Incidentes Tier 1 (🚨 CRÍTICO):**
  1. O operador de plantão deve ser acionado via ligação/WhatsApp.
  2. O procedimento de contingência manual ou o requeue forçado deve ser executado no painel da Control Tower.
  3. Caso o banco Oracle ou a infraestrutura do servidor esteja inoperante, o suporte de infraestrutura/DBA deve ser envolvido imediatamente.
* **Para Incidentes Tier 2 (⚠️ ALTO):**
  1. Triagem dos logs em `Logs/NomeDaAutomacao.log` e diagnóstico via `/api/system/diagnostics`.
  2. Execução das ações descritas no Runbook da automação afetada em até 1 hora.
  3. Reexecução segura (idempotente) via botão **Requeue** no Dashboard.

---

## 🧠 Gestão de Contexto (AI-Native)
* **Obrigação:** Manter este mapa atualizado sempre que uma nova automação for adicionada ao Hub ou quando as cadências e SLAs de atendimento forem repactuados com as áreas de negócio.
* **Objetivo:** Permitir que o orquestrador inteligente e os agentes priorizem automaticamente alertas de fila, ordens de execução e incidentes em conformidade com as regras de prioridade estabelecidas.
