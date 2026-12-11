# Runbook Operacional: Montagem Segunda Qualidade (MSQ-10)

[⬅️ Voltar para o Hub Central](../../README.md)

> [!NOTE]
> Runbook de operação e contingência da automação **Montagem Segunda Qualidade**
> (`Montagem Segunda Qualidade/`). Regras de negócio no
> [README da automação](../../Montagem%20Segunda%20Qualidade/README.md).

---

## 📋 Ficha Técnica e Metadados

* **Componente / Diretório:** `Montagem Segunda Qualidade`
* **ID:** `MSQ-10`
* **Criticidade:** `MEDIUM`
* **SLA de Recuperação:** `30 minutos`
* **Horários de Disparo:** a cada 30 min, 05:00–23:00, todos os dias (`*/30 5-22 * * *` e `0 23 * * *`, `America/Sao_Paulo`, fila `oracle`, Orchestrator `id=19`)
* **Dono do Negócio:** `PCP / Expedicao Tinturaria`
* **Canal:** WhatsApp — grupo Expedição Tinturaria (`OFST_WHATSAPP_TARGET`)

---

## 🎯 Visão Geral e Impacto de Negócio

### O que esta Automação Faz?
Confere as OBs montadas com peças cruas de 2ª qualidade: a programação precisa
terminar em `-S` e os defeitos/quantidades das peças precisam bater com a
observação da OB. OB errada vai para o card do WhatsApp a cada ciclo até ser
corrigida ou encerrada.

### Impacto de Parada
Montagens erradas (peça de 2ª em lote de 1ª, defeito diferente do pedido pelo
cliente) seguem para o tingimento sem ninguém perceber, e o lote sai com
reclamação ou retrabalho.

---

## 🛠️ Arquitetura e Dependências Técnicas

```mermaid
graph TD
    A[Orchestrator] -->|run.ps1| B[run_montagem_segunda_qualidade.py]
    B -->|obs_cards_runner| C[extract_msq.py]
    C -->|Oracle Queue| D[(SGTPRD)]
    C --> E[msq_result.json + msq_state.json.tmp]
    B --> F[format_message.py → card.png / cards_manifest.json]
    B -->|Send-WhatsApp.ps1| G[WhatsApp]
```

### 🗂️ Mapeamento de Arquivos e Recursos
* **Script de Inicialização:** `run.ps1` → `run_montagem_segunda_qualidade.py`
* **Lógica Principal:** `extract_msq.py`, `conferencia.py`, `observacao.py`, `queries/montagem_segunda_qualidade.sql`
* **Configuração:** `config.json` (janela, limite por card, equivalências), `whatsapp-config.json`, `.env`
* **Logs de Operação:** `Montagem Segunda Qualidade/Logs/` (JSONL, retenção de 15 dias)
* **State:** `msq_state.json` (primeiro aviso e contador por OB)

---

## 🚦 Matriz de Exit Codes e Resiliência

| Exit Code | Significado | Ação do Operador |
| :--- | :--- | :--- |
| **0** | Card enviado (há OB com erro) | Nenhuma. |
| **2** | Nenhuma OB com erro — nada a enviar | Nenhuma. É o resultado normal. |
| **3** | Falha definitiva de extração Oracle (após 3 tentativas: 30/60/120 s) | Ver Cenário A. |
| **4** | Falha de orquestração, formatação ou envio | Ver Cenário B. State não é gravado: as OBs voltam no próximo ciclo. |
| **9** | Pre-flight (Python, arquivos, fila Oracle, destino WhatsApp) | Conferir `.venv`, `.env` e o worker da fila Oracle. |
| **21** | WhatsApp pede reautenticação | Rodar `Authenticate-WhatsApp.bat` e escanear o QR. |
| **22** | WhatsApp adiado (lock/cooldown da sessão `hub-global`) | Nenhuma; o próximo ciclo reenvia. |

---

## 🩺 Procedimentos de Troubleshooting

### Cenário A: Falha no Oracle (Exit Code 3)
1. Procure `ORA-` ou `OracleQueue` no log JSONL do dia.
2. Confira se o worker da fila (TSplus) está com heartbeat: o pre-flight mostra o estado.
3. Simule sem enviar: `powershell.exe -NoProfile -File "Montagem Segunda Qualidade\run.ps1" -DryRun`.

### Cenário B: Erro no envio WhatsApp (Exit Code 4/21/22)
1. Veja o `ExitCode` do motor no evento `dispatch` do log.
2. Reautenticação (21): `Authenticate-WhatsApp.bat`.
3. Em lote paginado parcial, as OBs das páginas que falharam são reavaliadas no próximo ciclo.

### Cenário C: Falso positivo de defeito
Se a observação usa outro nome para um defeito já cadastrado (como `FALHA DE
PLATINA` x `RISCO PLATINA`), inclua o par em `config.json` →
`equivalencias_defeito` e registre no `CHANGELOG.md`.

---

## 🔄 Fluxo de Recuperação

### 1. Via Dashboard Operacional (Recomendado)
Em `http://127.0.0.1:8000/dashboard/`, localize a execução com falha e use **Requeue**.

### 2. Via PowerShell (Emergência)
```powershell
powershell.exe -NoProfile -File "Montagem Segunda Qualidade\run.ps1"
```

### 3. Testar sem incomodar o grupo
Use `run.ps1 -DryRun` (gera o card e não envia) ou troque temporariamente
`target.contactIdEnv` em `whatsapp-config.json` para `AUTOMACAO_ALERT_WHATSAPP`.
