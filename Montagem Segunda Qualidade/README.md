# Montagem Segunda Qualidade (MSQ-10)

Confere a montagem das OBs que usam peças cruas de 2ª qualidade e avisa no
WhatsApp quando a montagem está errada. O aviso se repete a cada ciclo até a
OB ser corrigida ou encerrada.

| Item             | Valor                                                                                   |
| ---------------- | --------------------------------------------------------------------------------------- |
| ID               | `MSQ-10`                                                                                |
| Entrypoint       | `run.ps1` (shim que chama `run_montagem_segunda_qualidade.py`)                          |
| Motor            | `lib/python/obs_cards_runner.py` (o mesmo da OFST-06, ORB-07 e OPC-08)                  |
| Canal            | WhatsApp — grupo Expedição Tinturaria (`OFST_WHATSAPP_TARGET`), como OFST-06 e ORB-07  |
| Agenda           | A cada 30 min, 05:00–23:00, todos os dias (`*/30 5-22 * * *` + `0 23 * * *`)            |
| Estado           | Criada em 11/12/2026; cadastrada e ativa no Orchestrator (`id=19`)                      |

## Regras

Para cada OB montada (`PEDPRODUCAOOB.OBMONTADA = '1'`), não encerrada
(`OB.STATUS <> 0`) e programada nos últimos `janela_dias` (30, em `config.json`):

1. **2ª fora de -S** — peça com `PADRAO_QUALIDADE_SIN = 2` em OB cuja programação
   (`PEDIDOCOMERCIAL.PEDIDOCLIENTE`) não termina em `-S`.
2. **1ª em -S** — peça de 1ª qualidade em OB de programação `-S`.
3. **Defeito divergente** — em OB `-S`, os defeitos e quantidades das peças
   montadas (`GERAPECAREVISAO` → `TIPO_DEFEITO_QUALIDA.DESCRICAO_TIPO`) têm de ser
   iguais aos da observação da OB. Acusa defeito não pedido, a mais ou faltando.
   Peça de 2ª sem defeito na revisão sai como **Sem defeito registrado**.
4. **Observação ilegível** — OB `-S` cuja observação não tem nenhum item `N-DEFEITO`.

A observação segue o formato `N-DEFEITO [- N-DEFEITO ...] ->DESTINO`. A comparação
ignora acento, caixa e as palavras `DE/DA/DO/DAS/DOS/E` (`FALHA ELASTANO` =
`FALHA DE ELASTANO`). Nomes diferentes para o mesmo defeito ficam em
`config.json` → `equivalencias_defeito` (hoje: `FALHA DE PLATINA` = `RISCO PLATINA`).

Exemplo real: a OB 196935 (prog. `2552-S`) pede `3-FALHA ELASTANO` e foi montada
com 2 peças de falha de elastano e 1 de falha de agulha (peça 14158238).

## Card (layout B, aprovado em 11/12/2026; sistema comum em 12/12/2026)

Cabeçalho vermelho `Corrigir • Montagem 2ª Qualidade` com subtítulo `O aviso repete até a OB ficar certa` e pílula `N OBs · X pçs erradas`.
Um bloco por OB: número e pílula `Art. · Red.`; selo do tipo de erro e selo `Nº AVISO`
(neutro no 1º, vermelho claro no 2º, sólido do 3º em diante); programação, horário da
montagem e "pendente desde"; três colunas — "Pedido na observação", "Montado" (o que
confere em verde, o que diverge em vermelho) e "Ajuste" (`tirar` o que veio não pedido
ou a mais, `pôr` o que falta) —; números das peças erradas (`IDPECASPRODUTO`). Até 20 OBs por card;
mais que isso vai em lote paginado. A legenda é enxuta: uma linha por OB, só
`OB 196939 · montada 11/12 17:28`. O horário é o fim da UP de montagem (setor 5,
fase 10: `UNIDADE_PROGR_PROD.DATA_HORA_FINAL`).

## Arquivos

| Arquivo | Papel |
| --- | --- |
| `queries/montagem_segunda_qualidade.sql` | Uma linha por peça das OBs relevantes; só tabelas, bind `:dias` |
| `observacao.py` | Leitura da observação e normalização dos nomes de defeito |
| `conferencia.py` | Regras 1–4 |
| `extract_msq.py` | Oracle → `msq_result.json` + `msq_state.json.tmp` (exit 0 com erro, 2 sem erro) |
| `format_message.py` | Card(s) PNG, `message.txt`, `cards_manifest.json` |
| `config.json` | Janela, limite por card, equivalências de defeito |
| `whatsapp-config.json` | Destino (`contactIdEnv`) |

## Execução manual

```powershell
powershell.exe -NoProfile -File "Montagem Segunda Qualidade\run.ps1" -DryRun
```

`-DryRun` consulta o Oracle e gera o card, mas não envia nem grava state.

## State

`msq_state.json` guarda, por OB com erro, o primeiro aviso e quantos avisos já
saíram. Não suprime reenvio: serve para o card mostrar há quanto tempo a OB está
pendente. O `.tmp` só vira definitivo depois do envio confirmado; OB que deixou de
ter erro sai do state no ciclo seguinte.

## Destino

Oficializada direto no grupo Expedição Tinturaria em 11/12/2026, sem piloto no
grupo de alertas. Para testar mudanças de card sem incomodar o grupo, use
`run.ps1 -DryRun`, ou troque temporariamente `target.contactIdEnv` em
`whatsapp-config.json` para `"AUTOMACAO_ALERT_WHATSAPP"`.

Runbook: [docs/runbooks/montagem-segunda-qualidade-runbook.md](../docs/runbooks/montagem-segunda-qualidade-runbook.md).
