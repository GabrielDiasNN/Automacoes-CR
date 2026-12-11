# Contexto: Montagem Segunda Qualidade (MSQ-10)

## Por que existe

Lotes de OB montados com peças cruas de 2ª qualidade precisam estar em
programação de 2ª (sufixo `-S` no número da programação) e ter exatamente os
defeitos pedidos na observação da OB. Até 11/12/2026 ninguém conferia isso.

## Decisões do usuário (11/12/2026)

- `FALHA DE PLATINA` (texto da observação) e `RISCO PLATINA` (cadastro) são o
  mesmo defeito → tabela de equivalências em `config.json`.
- Confere defeito **e** quantidade.
- Peça de 1ª qualidade em OB `-S` também é erro.
- Agenda: a cada 30 min, 05:00–23:00, todos os dias.
- O aviso repete a cada ciclo até a OB ser corrigida (ou encerrada).
- Card no layout B (bloco por OB), até 20 OBs por card, com artigo cru, contador
  de avisos e números das peças erradas.
- Destino: grupo Expedição Tinturaria (`OFST_WHATSAPP_TARGET`) desde 11/12/2026.
  O usuário dispensou o piloto no grupo de alertas depois de validar o card e o
  dry-run (a OB 196935, único erro da amostra, teve a observação ajustada).

## Fatos de schema confirmados no Oracle

- Programação: `PEDPRODUCAOOB.NUMEROOB` → `OFORDENS` → `OFPEDIDO` →
  `ITENSPEDIDOQTDES` → `ITENSPEDIDOGRADE` → `PEDIDOCOMERCIAL.PEDIDOCLIENTE`
  (mesma cadeia da ORB-07).
- Peças montadas: `GERAPECAORIGEMOB` (índice por `NUMERO_OB`) →
  `GERAPECASPRODUTO.PADRAO_QUALIDADE_SIN`.
- Defeito da peça crua: `GERAPECAREVISAO (GRUPO_DEFEITO, TIPO_DEFEITO)` →
  `TIPO_DEFEITO_QUALIDA.DESCRICAO_TIPO`. O mesmo nome pode existir em grupos
  diferentes (`FIO DUPLO` no grupo 2 e no 6): a comparação é pelo nome, não pelo código.
- Observação: `OB.CODIGO_OBSERVACAO` → `OBSERVACAO.CODIGO`, `TEXTO` de 64
  caracteres por linha, ordenado por `UN_TEMP`, com `\r\n` e preenchimento.
- `OB.STATUS`: 0 encerrada, 1 emitida, 3 programada.
- Consulta da janela de 30 dias: ~0,5 s, 20 OBs relevantes (11/12/2026).

## Pontos em aberto

- Confirmar no piloto que `IDPECASPRODUTO` é o número de peça que o operador usa.
- OB já tingida mas não encerrada continua sendo avisada até encerrar.
- Em lote paginado com falha parcial, o motor tira do `.tmp` as OBs das páginas
  não entregues: essas OBs voltam ao contador "1º aviso" no ciclo seguinte.
