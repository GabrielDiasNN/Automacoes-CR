/* =============================================================================
OBJETIVO: Sentinela de quimicos: estoque, consumo previsto, ruptura projetada e necessidade de compra consolidados por grupo de contratipo
DOMÍNIO: 09_pcp_kpis_gestao
TIPO: Auditoria/Sentinela
GRÃO: 1 linha por grupo de contratipo (CHAVE_GRUPO = 'CT:' || TRIM(ITENS_ESTOQUE.NOME_DETALHADO2) ou 'ID:' || CD_REDUZIDO quando sem contratipo), no deposito de tinturaria (PARAMETROS.DEPOSITO) com estoque somado ao deposito reserva (PARAMETROS.DEPOSITO_RESERVA).
      Entregas pendentes e receitas pendentes sao agregadas antes da consolidacao (sem multiplicacao de quantidades).
PARÂMETROS / BINDS: CTE PARAMETROS (valores literais; ajustar antes de executar).
TABELAS PRINCIPAIS: SGTPRD.GERAMOVIMENTOESTOQUE, SGTPRD.GERAPARAMSISTFILIAL, SGTPRD.AR_ESTOQUE_QUIMICO (view - pendencia conhecida), SGTPRD.MOVTO_RECEITA, SGTPRD.OB, SGTPRD.OB_FASES, SGTPRD.OB_PRODUTO, SGTPRD.UP_ORDEM_MVTO, SGTPRD.UNIDADE_PROGRAMACAO, SGTPRD.CADASTRO_RECEITAS, SGTPRD.LIGA_CADREC_ITEMREC, SGTPRD.ITENS_CADASTRO_RECEI, SGTPRD.MAQUINA, SGTPRD.PEDIDOCOMERCIAL, SGTPRD.ITENSPEDIDOCOMERCIAL, SGTPRD.ENGEITEMESTOCOR, SGTPRD.ITENSPEDIDOGRADE, SGTPRD.ITENSPEDIDOQTDES, SGTPRD.OFPEDIDO, SGTPRD.OFORDENS, SGTPRD.PEDPRODUCAO, SGTPRD.PEDPRODUCAOOB, SGTPRD.ENTREGAS_PEDIDO_COMP, SGTPRD.ITENS_PEDIDO_COMPRA, SGTPRD.SOLICITACAO, SGTPRD.SOLICITACAO_ENTREGA, SGTPRD.ESTOQUE_FILIAIS, SGTPRD.ITENS_ESTOQUE, SGTPRD.UNIDADE_MEDIDA
CUIDADOS OPERACIONAIS: Somente leitura. Regras de negocio em consultas/REGRAS_NEGOCIO.md (secao Quimicos). Mapeamento completo em docs/oracle-schema/quimicos/mapeamento_regras_consumo_quimicos.md.
FONTES (validadas no Oracle SGTPRD):
  - GERAPARAMSISTFILIAL      data de fechamento de estoque (DATA_FECHAMENTO_EST) por filial
  - GERAMOVIMENTOESTOQUE     movimentos de estoque pos-fechamento para saldo fisico e disponivel por deposito, kg
  - AR_ESTOQUE_QUIMICO       view de quimicos do setor TINTURARIA (pendencia conhecida de migracao de view; DDL ausente em docs/oracle-schema/)
  - MOVTO_RECEITA            consumo real (QUANTIDADEPESADA, kg) e receitas emitidas nao pesadas (QUANTIDADE, PESADA=0, STATUSPESAGEMRECEITA<>3)
  - OB / OB_FASES / OB_PRODUTO  status da OB/fase 40 e kilos programados das OBs sem receita e vinculadas a carteira
  - UP_ORDEM_MVTO / UNIDADE_PROGRAMACAO  programacao cronologica na fase 40 (setor 5) para PROXIMO_TINGIMENTO e HORARIO_FALTA
  - CADASTRO_RECEITAS / LIGA_CADREC_ITEMREC / ITENS_CADASTRO_RECEI / MAQUINA  receita e dosagem teorica por OB/carteira
  - PEDIDOCOMERCIAL / ITENSPEDIDOCOMERCIAL / ENGEITEMESTOCOR / ITENSPEDIDOGRADE / ITENSPEDIDOQTDES / OFPEDIDO / OFORDENS / PEDPRODUCAO / PEDPRODUCAOOB  carteira comercial aberta e rateio de OBs vinculadas
  - ENTREGAS_PEDIDO_COMP     entregas de pedidos de compra abertos (QTDPEDIDA, QTDRECEBIDA, DATAENTREGA yyyymmdd)
  - ITENS_PEDIDO_COMPRA      liga item de compra ao insumo (CODINSREDUZIDO), status (PEDIDOENCERRADO=0) e prazo (PRAZOENTREGA)
  - SOLICITACAO / SOLICITACAO_ENTREGA  solicitacoes de compra ainda sem pedido (STATUS 3 = aprovada aguardando pedido,
                             4 = em cotacao/aguardando aprovacao; 5 e 9 = canceladas, com motivo em SUPRSOLICANCOBSE;
                             7 e 8 = ja convertidas em pedido, com SOLICITACAO_ENTREGA.IDITENSPEDIDOCOMPRAS preenchido)
  - ESTOQUE_FILIAIS          prazo medio de entrega (PRAZOMEDIOENTREGA), estoque de seguranca e minimo no deposito
  - ITENS_ESTOQUE            descricao, grupo de contratipo (NOME_DETALHADO2) e unidade (IDUNIDADEMEDIDA -> UNIDADE_MEDIDA.DSSIGLA)

PARAMETROS (CTE PARAMETROS, literais):
  DEPOSITO            deposito do estoque de tinturaria (20 = deposito observado nos dados)
  DEPOSITO_RESERVA    deposito reserva somado ao estoque disponivel e fisico (29)
  JANELA_DIAS         janela do consumo historico real (90 dias)
  HORIZONTE_DIAS      horizonte de receitas emitidas consideradas como previsto (30 dias)
  SEGURANCA_KG        piso de estoque de seguranca em kg (fallback quando ESTOQUE_FILIAIS = 0)
  COBERTURA_MIN_DIAS  limiar minimo adicional de ALERTA (0 = usa prazo de reposicao e seguranca do ERP)
  MIN_PARTIDAS_ATIVAS minimo de partidas na janela para caracterizar demanda recorrente (evita falsos alertas pontuais)
  PRAZO_PADRAO_DIAS   fallback global quando nem ITENS_PEDIDO_COMPRA nem ESTOQUE_FILIAIS possuem prazo (NULL)
  TOLERANCIA_ATRASO_DIAS janela em dias para considerar pedido em aberto recem-vencido como entrada ativa (7 dias)

REGRAS:
  Contratipo        = agrupa itens que compartilham TRIM(ITENS_ESTOQUE.NOME_DETALHADO2) numerico (REGEXP_LIKE '^[0-9]+$').
                      Saldo, consumo real, previsto, OBs sem receita, carteira sem OB e entradas pendentes sao somados no grupo;
                      o CD_REDUZIDO exibido e o item ativo do grupo (maior saldo disponivel -> entrada futura -> consumo).
  Consumo real      = SUM(QUANTIDADEPESADA) com DEPOSITO = :DEPOSITO, MOVCONFIRMADO = 1 e
                      STATUSPESAGEMRECEITA = 3 (pesagem confirmada), janela exata [HOJE - :JANELA_DIAS, HOJE) por DT_CONFIRMACAO.
  Previsto confirmado = SUM(QUANTIDADE) de receitas emitidas com MOVCONFIRMADO IN (0, 1) de OB/fase ativa
                      (OB.STATUS <> 0 e OBF.STATUS <> 4), ainda nao pesadas (NVL(STATUSPESAGEMRECEITA, 0) <> 3 e NVL(PESADA, 0) = 0),
                      emitidas nos ultimos :HORIZONTE_DIAS no :DEPOSITO.
  OBs sem receita   = demanda de OBs ativas na fase 40 (tinturaria) ainda sem MOVTO_RECEITA no :DEPOSITO (KG_OB_SEM_REC),
                      com horario do proximo tingimento programado (PROXIMO_TINGIMENTO) e contagem (QTD_OBS_FILA).
  Carteira sem OB   = demanda de pedidos comerciais em carteira ainda sem OB aberta (KG_CARTEIRA_SEM_OB),
                      descontando KG_EM_OB rateado proporcionalmente ao SALDO_PENDENTE por NUMEROOB.
  Demanda comprometida = PREVISTO_CONFIRMADO_KG + KG_OB_SEM_REC.
  Emitido nao confirmado = subconjunto de PREVISTO com MOVCONFIRMADO = 0. Mostrado separado para visibilidade.
  Entrada pedido    = QTDPEDIDA - QTDRECEBIDA (nunca negativo) de pedidos abertos (PEDIDOENCERRADO = 0)
                      com DATAENTREGA >= hoje - :TOLERANCIA_ATRASO_DIAS (inclui atrasos recentes de ate 7 dias).
  Entrada solicitacao = SOLICITACAO_ENTREGA.QUANTIDADE de solicitacoes STATUS IN (3, 4) ainda sem pedido
                      (IDITENSPEDIDOCOMPRAS IS NULL e NUMEROPEDIDO = 0), na mesma unidade do item e com
                      DATA_DA_ENTREGA >= hoje - :TOLERANCIA_ATRASO_DIAS. Sem dupla contagem: ao virar pedido a
                      solicitacao passa a STATUS 7/8 e a quantidade entra apenas por ENTREGAS_PEDIDO_COMP.
  Entrada futura    = entrada pedido + entrada solicitacao (as duas parcelas sao expostas em colunas proprias).
  Entrada atrasada  = mesma conta com PEDIDOENCERRADO = 0 e DATAENTREGA < hoje. Mostrada separada para validacao com compras.
  Prazo de reposicao = COALESCE(media ponderada PRAZOENTREGA > 0, MAX(ESTOQUE_FILIAIS.PRAZOMEDIOENTREGA > 0), :PRAZO_PADRAO_DIAS).
  Seguranca efetiva  = GREATEST(MAX(ESTOQUE_FILIAIS.ESTOQUE_SEGURANCA), MAX(ESTOQUE_FILIAIS.ESTOQUE_MINIMO), :SEGURANCA_KG).
  Consumo medio diario = consumo real / :JANELA_DIAS (media simples, sem sazonalidade).
  Cobertura / ruptura = (disponivel - previsto confirmado) / consumo medio diario; quando HORARIO_FALTA IS NOT NULL,
                      DATA_RUPTURA_PROJETADA e limitada por LEAST(..., TRUNC(HORARIO_FALTA)).
  Quantidade sugerida = max(0, max(consumo medio * prazo, OBs sem receita + carteira sem OB) + seguranca efetiva
                            + previsto confirmado - disponivel - entrada futura).
  Demanda ativa     = QT_PARTIDAS >= :MIN_PARTIDAS_ATIVAS OR DEMANDA_COMPROMETIDA_KG > 0.

ALERTAS:
  CRITICO           ruptura imediata em OB dentro do prazo de reposicao (HORARIO_FALTA sem entrada futura e sem prazo ou
                    TRUNC(HORARIO_FALTA) - CEIL(prazo) <= hoje), ou FALTA_KG > 0 sem HORARIO_FALTA e sem entrada futura,
                    ou demanda ativa com (disponivel - demanda comprometida) <= 0 sem entrada futura,
                    ou ruptura projetada antes de hoje + prazo sem entrada futura
  ALERTA            HORARIO_FALTA ou FALTA_KG > 0 nao criticos (ex.: falta alem do prazo ou com entrada futura),
                    ou demanda ativa com data-limite vencida com entrada futura OU cobertura < :COBERTURA_MIN_DIAS
                    OU (disponivel - demanda comprometida + entrada futura < seguranca efetiva com cobertura < GREATEST(prazo, 30))
  DADOS_INCOMPLETOS sem consumo historico (<= 0) sem falta imediata em OBs, ou sem prazo de reposicao
  NORMAL            demais casos (inclui itens com consumo pontual de 1 partida e sem receita pendente)
============================================================================= */

WITH PARAMETROS AS (
    SELECT 20   AS DEPOSITO,
           29   AS DEPOSITO_RESERVA,
           90   AS JANELA_DIAS,
           30   AS HORIZONTE_DIAS,
           0    AS SEGURANCA_KG,
           0    AS COBERTURA_MIN_DIAS,
           2    AS MIN_PARTIDAS_ATIVAS,
           CAST(NULL AS NUMBER) AS PRAZO_PADRAO_DIAS,
           7    AS TOLERANCIA_ATRASO_DIAS,
           TRUNC(SYSDATE) AS HOJE
      FROM DUAL
),
FECHAMENTO AS (
    SELECT /*+ MATERIALIZE */ CDFILIAL, DATA_FECHAMENTO_EST
      FROM SGTPRD.GERAPARAMSISTFILIAL
),
CONSUMO_REAL AS (
    -- Materializado uma unica vez para evitar duplo full scan em MOVTO_RECEITA.
    SELECT /*+ MATERIALIZE */
           R.CODINSREDUZIDO                                         AS CD_REDUZIDO,
           SUM(R.QUANTIDADEPESADA)                                  AS CONSUMO_REAL_KG,
           COUNT(DISTINCT R.NUMEROORDEM || '-' || R.SEQUENCIAFASEOB) AS QT_PARTIDAS,
           MAX(R.DT_CONFIRMACAO)                                    AS ULTIMO_CONSUMO
      FROM SGTPRD.MOVTO_RECEITA R
     CROSS JOIN PARAMETROS P
     WHERE R.DEPOSITO = P.DEPOSITO
       AND R.MOVCONFIRMADO = 1
       AND R.STATUSPESAGEMRECEITA = 3
       AND R.DT_CONFIRMACAO >= P.HOJE - P.JANELA_DIAS
       AND R.DT_CONFIRMACAO <  P.HOJE
     GROUP BY R.CODINSREDUZIDO
),
PREVISTO AS (
    -- Receitas emitidas de OBs/fases ativas e ainda nao pesadas (PESADA = 0 e STATUSPESAGEMRECEITA <> 3).
    -- Usa EXISTS para nao multiplicar linhas de MOVTO_RECEITA e considera MOVCONFIRMADO IN (0, 1)
    -- apenas para OB/fase ativa (OB.STATUS <> 0 e OBF.STATUS <> 4), evitando receitas de OBs encerradas.
    SELECT /*+ MATERIALIZE */
           R.CODINSREDUZIDO AS CD_REDUZIDO,
           SUM(CASE WHEN NVL(R.PESADA, 0) = 0
                    THEN NVL(R.QUANTIDADE, 0) ELSE 0 END) AS PREVISTO_CONFIRMADO_KG,
           SUM(CASE WHEN R.MOVCONFIRMADO = 0 AND NVL(R.PESADA, 0) = 0
                    THEN NVL(R.QUANTIDADE, 0) ELSE 0 END) AS EMITIDO_NAO_CONFIRMADO_KG
      FROM SGTPRD.MOVTO_RECEITA R
     CROSS JOIN PARAMETROS P
     WHERE R.DEPOSITO = P.DEPOSITO
       AND R.DT_EMISSAO >= P.HOJE - P.HORIZONTE_DIAS
       AND R.MOVCONFIRMADO IN (0, 1)
       AND NVL(R.STATUSPESAGEMRECEITA, 0) <> 3
       AND NVL(R.PESADA, 0) = 0
       AND EXISTS (
           SELECT 1
             FROM SGTPRD.OB_FASES OBF
             JOIN SGTPRD.OB OB
               ON OB.NUMERO_OB = OBF.NUMERO_OB
            WHERE OBF.NUMEROORDEMMOVIMENTO = R.NUMEROORDEM
              AND OBF.SEQUENCIAORDEMMOVIME = R.SEQUENCIAFASEOB
              AND OB.STATUS <> 0
              AND OBF.STATUS <> 4
       )
     GROUP BY R.CODINSREDUZIDO
),
OBS_SEM_REC AS (
    -- OBs ativas na fase 40 (tinturaria) ainda sem receita emitida em MOVTO_RECEITA.
    -- Deduplicada por NUMERO_OB (menor SEQUENCIA) para manter cardinalidade 1:1 com OB_PESO.
    SELECT /*+ MATERIALIZE */
           OSR.NUMERO_OB,
           OSR.SEQUENCIA,
           OSR.PROCESSO_INDUSTRIAL,
           OSR.COR,
           OSR.EP,
           OSR.PE,
           OSR.NUMERO_MAQUINA
      FROM (
          SELECT OBF.NUMERO_OB,
                 OBF.SEQUENCIA,
                 OBF.CODIGO_FASE * 10 + OBF.TIPO_PROCESSO AS PROCESSO_INDUSTRIAL,
                 OBF.CODIGO_COR_DESENHO                   AS COR,
                 OBF.ESPECIFICACAO_PRODUT                 AS EP,
                 OBF.PROCESSO_ESPECIFICO                  AS PE,
                 OBF.NUMERO_MAQUINA,
                 ROW_NUMBER() OVER (
                     PARTITION BY OBF.NUMERO_OB
                     ORDER BY OBF.SEQUENCIA
                 ) AS RN
            FROM SGTPRD.OB OB
            JOIN SGTPRD.OB_FASES OBF
              ON OBF.NUMERO_OB = OB.NUMERO_OB
           CROSS JOIN PARAMETROS P
           WHERE OB.STATUS <> 0
             AND OBF.CODIGO_FASE = 40
             AND OBF.STATUS <> 4
             AND NOT EXISTS (
                 SELECT 1
                   FROM SGTPRD.MOVTO_RECEITA MR
                  WHERE MR.NUMEROORDEM = OBF.NUMEROORDEMMOVIMENTO
                    AND MR.SEQUENCIAFASEOB = OBF.SEQUENCIAORDEMMOVIME
                    AND MR.DEPOSITO = P.DEPOSITO
             )
      ) OSR
     WHERE OSR.RN = 1
),
OB_PESO AS (
    SELECT /*+ MATERIALIZE */
           OBP.NUMERO_OB,
           SUM(NVL(OBP.KILOS_PROGRAMADOS, 0)) AS KG_OB
      FROM SGTPRD.OB_PRODUTO OBP
     WHERE OBP.NUMERO_OB IN (SELECT NUMERO_OB FROM OBS_SEM_REC)
     GROUP BY OBP.NUMERO_OB
),
OB_PROG AS (
    SELECT /*+ MATERIALIZE */
           UOM.NUMEROORDEMREAL                AS NUMERO_OB,
           UOM.SEQUENCIAORDEMREAL             AS SEQUENCIA,
           MIN(
               CASE
                   WHEN UPR.DTTEMPOINICIAL > DATE '1900-01-01' THEN UPR.DTTEMPOINICIAL
                   WHEN UPR.DTTEMPOINIPROGRAMADO > DATE '1900-01-01' THEN UPR.DTTEMPOINIPROGRAMADO
                   WHEN UPR.DTTEMPOINIPLANEJADO > DATE '1900-01-01' THEN UPR.DTTEMPOINIPLANEJADO
               END
           )                                  AS DT_INI_PROG
      FROM SGTPRD.UP_ORDEM_MVTO UOM
      JOIN SGTPRD.UNIDADE_PROGRAMACAO UPR
        ON UPR.NUMEROUP = UOM.NUMEROUP
     WHERE UOM.NUMEROORDEMREAL IN (SELECT NUMERO_OB FROM OBS_SEM_REC)
       AND UPR.SETOR = 5
       AND UPR.CODIGOFASE = 40
       AND UPR.TIPOUP = 0
       AND UPR.EXCLUIDA = 0
       AND UPR.STATUS IN (1, 2, 3)
       AND (
           UPR.DTTEMPOINICIAL > DATE '1900-01-01'
           OR UPR.DTTEMPOINIPROGRAMADO > DATE '1900-01-01'
           OR UPR.DTTEMPOINIPLANEJADO > DATE '1900-01-01'
       )
     GROUP BY UOM.NUMEROORDEMREAL,
              UOM.SEQUENCIAORDEMREAL
),
RECEITA_ATIVA AS (
    SELECT /*+ MATERIALIZE */
           CRE.PROCESSOINDUSTRIAL             AS PROCESSO_INDUSTRIAL,
           SUBSTR(CRE.CODCOR, 1, 11)          AS COR,
           CRE.ESPECIFICACAO_PRODUT           AS EP,
           CRE.PROCESSO_ESPECIFICO            AS PE,
           MIN(LCR.ID_LIGA_CADREC_ITEMR)      AS ID_LIGA_CADREC_ITEMR
      FROM SGTPRD.CADASTRO_RECEITAS CRE
      JOIN SGTPRD.LIGA_CADREC_ITEMREC LCR
        ON LCR.CODIGO_REDUZIDO_RECE = CRE.CODIGO_REDUZIDO_RECE
     WHERE CRE.PROCESSO_ATIVO_PRODU = '1'
       AND CRE.PROCESSOINDUSTRIAL IN (SELECT PROCESSO_INDUSTRIAL FROM OBS_SEM_REC)
     GROUP BY CRE.PROCESSOINDUSTRIAL,
              SUBSTR(CRE.CODCOR, 1, 11),
              CRE.ESPECIFICACAO_PRODUT,
              CRE.PROCESSO_ESPECIFICO
),
DEMANDA_OBS_DETALHE AS (
    -- Necessidade por grupo de contratipo e OB (com horario na UP quando programada).
    SELECT /*+ MATERIALIZE */
           CASE
               WHEN REGEXP_LIKE(TRIM(IE.NOME_DETALHADO2), '^[0-9]+$') THEN 'CT:' || TRIM(IE.NOME_DETALHADO2)
               ELSE 'ID:' || TO_CHAR(IE.CODIGO_REDUZIDO)
           END AS CHAVE_GRUPO,
           MIN(IE.CODIGO_REDUZIDO) AS CD_REDUZIDO_REF,
           OSR.NUMERO_OB,
           PRG.DT_INI_PROG,
           SUM(
               CASE ICR.FATORCALCULO
                   WHEN 11 THEN NVL(OP.KG_OB, 0) * NVL(ICR.CONCENTRACAO, 0) / 100
                   WHEN 22 THEN NVL(OP.KG_OB, 0) * NVL(NULLIF(MAQ.RELACAO_BANHO0, 0), 8) * NVL(ICR.CONCENTRACAO, 0) / 1000
                   ELSE 0
               END
           ) AS KG_OB_QUIMICO
      FROM OBS_SEM_REC OSR
      JOIN OB_PESO OP
        ON OP.NUMERO_OB = OSR.NUMERO_OB
      JOIN RECEITA_ATIVA REC
        ON REC.PROCESSO_INDUSTRIAL = OSR.PROCESSO_INDUSTRIAL
       AND REC.COR = OSR.COR
       AND REC.EP = OSR.EP
       AND REC.PE = OSR.PE
      JOIN SGTPRD.ITENS_CADASTRO_RECEI ICR
        ON ICR.ID_LIGA_CADREC_ITEMR = REC.ID_LIGA_CADREC_ITEMR
      JOIN SGTPRD.ITENS_ESTOQUE IE
        ON IE.CODIGO_REDUZIDO = NVL(NULLIF(ICR.CODINSREDUZIDO_EM_US, 0), ICR.CODINSREDUZIDO_PADRA)
      LEFT JOIN SGTPRD.MAQUINA MAQ
        ON MAQ.NUMERO_MAQUINA = OSR.NUMERO_MAQUINA
      LEFT JOIN OB_PROG PRG
        ON PRG.NUMERO_OB = OSR.NUMERO_OB
       AND PRG.SEQUENCIA = OSR.SEQUENCIA
     WHERE ICR.FATORCALCULO IN (11, 22)
     GROUP BY CASE
                  WHEN REGEXP_LIKE(TRIM(IE.NOME_DETALHADO2), '^[0-9]+$') THEN 'CT:' || TRIM(IE.NOME_DETALHADO2)
                  ELSE 'ID:' || TO_CHAR(IE.CODIGO_REDUZIDO)
              END,
              OSR.NUMERO_OB,
              PRG.DT_INI_PROG
),
DEMANDA_OBS AS (
    -- Demanda consolidada das OBs em fila sem receita e horario do proximo tingimento.
    SELECT CHAVE_GRUPO,
           MIN(CD_REDUZIDO_REF)         AS CD_REDUZIDO_REF,
           ROUND(SUM(KG_OB_QUIMICO), 3) AS KG_OB_SEM_REC,
           MIN(DT_INI_PROG)             AS PROXIMO_TINGIMENTO,
           COUNT(DISTINCT NUMERO_OB)    AS QTD_OBS_FILA
      FROM DEMANDA_OBS_DETALHE
     GROUP BY CHAVE_GRUPO
),
PEDIDOS_CARTEIRA AS (
    SELECT /*+ MATERIALIZE */
           PED.PEDIDO
      FROM SGTPRD.PEDIDOCOMERCIAL PED
     WHERE PED.TIPOPEDIDO IN (1, 2, 3)
       AND PED.SITUACAO NOT IN (6, 12, 13, 14, 18)
),
ITENS_CARTEIRA AS (
    SELECT /*+ MATERIALIZE */
           IPC.PEDIDO,
           IPC.ITEMPEDIDO,
           IPC.REDUZIDOITEM,
           TRIM(EIC.CDCOR) AS CODCOR,
           ITE.ESPECIFICACAOPRODUTO AS EP,
           GREATEST(0, NVL(IPC.QUANTIDADE, 0) - NVL(IPC.FATURADO, 0) - NVL(IPC.QTDECANCELADAITEMPED, 0)) AS SALDO_PENDENTE
      FROM SGTPRD.ITENSPEDIDOCOMERCIAL IPC
      JOIN PEDIDOS_CARTEIRA PC ON PC.PEDIDO = IPC.PEDIDO
      JOIN SGTPRD.ITENS_ESTOQUE ITE ON ITE.CODIGO_REDUZIDO = IPC.REDUZIDOITEM
      LEFT JOIN SGTPRD.ENGEITEMESTOCOR EIC ON EIC.CDREDUZIDO = IPC.REDUZIDOITEM
     WHERE IPC.SITUACAOITEM NOT IN (6, 10, 12, 13, 14, 18)
),
VINCULO_OB_ITEM AS (
    SELECT /*+ MATERIALIZE */
           IPG.PEDIDO,
           IPG.ITEMPEDIDO,
           PPOB.NUMEROOB
      FROM SGTPRD.ITENSPEDIDOGRADE IPG
      JOIN SGTPRD.ITENSPEDIDOQTDES IPX ON IPX.IDITEMPEDGRADE = IPG.IDITENSPEDIDOGRADE
      JOIN SGTPRD.OFPEDIDO OFP ON OFP.IDITENSPEDIDOQTDES = IPX.IDITENSPEDIDOQTDES
      JOIN SGTPRD.OFORDENS OFO ON OFO.NUMEROOF = OFP.NUMEROOF AND OFO.NIVEL = OFP.NIVEL AND OFO.REDUZIDO = OFP.REDUZIDO
      JOIN SGTPRD.PEDPRODUCAO PP ON PP.NUMERO = OFO.NUMEROPEDPRODUCAO
      JOIN SGTPRD.PEDPRODUCAOOB PPOB ON PPOB.NUMERO = PP.NUMERO AND PPOB.REDUZIDO = OFO.REDUZIDO
      JOIN SGTPRD.OB OB ON OB.NUMERO_OB = PPOB.NUMEROOB
      JOIN PEDIDOS_CARTEIRA PC ON PC.PEDIDO = IPG.PEDIDO
     WHERE OB.STATUS <> 0
     GROUP BY IPG.PEDIDO, IPG.ITEMPEDIDO, PPOB.NUMEROOB
),
COBERTURA_OB_ITEM AS (
    SELECT /*+ MATERIALIZE */
           R.PEDIDO,
           R.ITEMPEDIDO,
           SUM(R.KG_RATEADO) AS KG_EM_OB
      FROM (
          SELECT V.PEDIDO,
                 V.ITEMPEDIDO,
                 CASE
                     WHEN SUM(NVL(IC.SALDO_PENDENTE, 0)) OVER (PARTITION BY V.NUMEROOB) > 0
                          THEN NVL(OBP.KG_OB, 0) * NVL(IC.SALDO_PENDENTE, 0)
                               / SUM(NVL(IC.SALDO_PENDENTE, 0)) OVER (PARTITION BY V.NUMEROOB)
                     ELSE NVL(OBP.KG_OB, 0) / COUNT(*) OVER (PARTITION BY V.NUMEROOB)
                 END AS KG_RATEADO
            FROM VINCULO_OB_ITEM V
            JOIN ITENS_CARTEIRA IC
              ON IC.PEDIDO = V.PEDIDO
             AND IC.ITEMPEDIDO = V.ITEMPEDIDO
            LEFT JOIN (
                SELECT NUMERO_OB,
                       SUM(NVL(KILOS_PROGRAMADOS, 0)) AS KG_OB
                  FROM SGTPRD.OB_PRODUTO
                 WHERE NUMERO_OB IN (SELECT NUMEROOB FROM VINCULO_OB_ITEM)
                 GROUP BY NUMERO_OB
            ) OBP
              ON OBP.NUMERO_OB = V.NUMEROOB
      ) R
     GROUP BY R.PEDIDO, R.ITEMPEDIDO
),
SALDO_CARTEIRA_SEM_OB AS (
    SELECT /*+ MATERIALIZE */
           IC.CODCOR,
           IC.EP,
           GREATEST(0, IC.SALDO_PENDENTE - NVL(COB.KG_EM_OB, 0)) AS KG_A_PROGRAMAR
      FROM ITENS_CARTEIRA IC
      LEFT JOIN COBERTURA_OB_ITEM COB
        ON COB.PEDIDO = IC.PEDIDO
       AND COB.ITEMPEDIDO = IC.ITEMPEDIDO
     WHERE GREATEST(0, IC.SALDO_PENDENTE - NVL(COB.KG_EM_OB, 0)) > 0
),
RECEITA_MESTRE AS (
    SELECT /*+ MATERIALIZE */
           TRIM(CRE.CODCOR) AS CODCOR,
           CRE.ESPECIFICACAO_PRODUT AS EP,
           MAX(CRE.CODIGO_REDUZIDO_RECE) KEEP (
               DENSE_RANK FIRST ORDER BY
                   CASE WHEN CRE.PROCESSOINDUSTRIAL = 401 THEN 0 ELSE 1 END,
                   CRE.PROCESSOINDUSTRIAL,
                   CRE.PROCESSO_ESPECIFICO,
                   CRE.CODIGO_REDUZIDO_RECE
           ) AS CODIGO_REDUZIDO_RECE
      FROM SGTPRD.CADASTRO_RECEITAS CRE
     WHERE CRE.PROCESSO_ATIVO_PRODU = '1'
       AND EXISTS (
           SELECT 1
             FROM SALDO_CARTEIRA_SEM_OB SC
            WHERE SC.CODCOR = TRIM(CRE.CODCOR)
              AND SC.EP = CRE.ESPECIFICACAO_PRODUT
       )
     GROUP BY TRIM(CRE.CODCOR), CRE.ESPECIFICACAO_PRODUT
),
LIGA_UNICA AS (
    SELECT /*+ MATERIALIZE */
           LCR.CODIGO_REDUZIDO_RECE,
           MIN(LCR.ID_LIGA_CADREC_ITEMR) AS ID_LIGA_CADREC_ITEMR
      FROM SGTPRD.LIGA_CADREC_ITEMREC LCR
     WHERE LCR.CODIGO_REDUZIDO_RECE IN (SELECT CODIGO_REDUZIDO_RECE FROM RECEITA_MESTRE)
     GROUP BY LCR.CODIGO_REDUZIDO_RECE
),
DEMANDA_CARTEIRA AS (
    -- Demanda de quimicos da carteira comercial ainda sem OB aberta (banho padrao 8 L/kg).
    SELECT CASE
               WHEN REGEXP_LIKE(TRIM(IE.NOME_DETALHADO2), '^[0-9]+$') THEN 'CT:' || TRIM(IE.NOME_DETALHADO2)
               ELSE 'ID:' || TO_CHAR(IE.CODIGO_REDUZIDO)
           END AS CHAVE_GRUPO,
           MIN(IE.CODIGO_REDUZIDO) AS CD_REDUZIDO_REF,
           ROUND(SUM(
               CASE
                   WHEN ICR.FATORCALCULO = 11 THEN SC.KG_A_PROGRAMAR * NVL(ICR.CONCENTRACAO, 0) / 100
                   WHEN ICR.FATORCALCULO = 22 THEN SC.KG_A_PROGRAMAR * 8 * NVL(ICR.CONCENTRACAO, 0) / 1000
                   ELSE 0
               END
           ), 3) AS KG_CARTEIRA_SEM_OB
      FROM SALDO_CARTEIRA_SEM_OB SC
      JOIN RECEITA_MESTRE RM
        ON RM.CODCOR = SC.CODCOR
       AND RM.EP = SC.EP
      JOIN LIGA_UNICA LU
        ON LU.CODIGO_REDUZIDO_RECE = RM.CODIGO_REDUZIDO_RECE
      JOIN SGTPRD.ITENS_CADASTRO_RECEI ICR
        ON ICR.ID_LIGA_CADREC_ITEMR = LU.ID_LIGA_CADREC_ITEMR
      JOIN SGTPRD.ITENS_ESTOQUE IE
        ON IE.CODIGO_REDUZIDO = NVL(NULLIF(ICR.CODINSREDUZIDO_EM_US, 0), ICR.CODINSREDUZIDO_PADRA)
     WHERE ICR.FATORCALCULO IN (11, 22)
     GROUP BY CASE
                  WHEN REGEXP_LIKE(TRIM(IE.NOME_DETALHADO2), '^[0-9]+$') THEN 'CT:' || TRIM(IE.NOME_DETALHADO2)
                  ELSE 'ID:' || TO_CHAR(IE.CODIGO_REDUZIDO)
              END
),
UNIVERSO_ITENS AS (
    -- Uniao: quimico do setor, consumido na janela, com receita prevista, OB em fila ou carteira.
    SELECT /*+ MATERIALIZE */ CD_REDUZIDO FROM SGTPRD.AR_ESTOQUE_QUIMICO
    UNION
    SELECT CD_REDUZIDO FROM CONSUMO_REAL
    UNION
    SELECT CD_REDUZIDO FROM PREVISTO WHERE PREVISTO_CONFIRMADO_KG > 0
    UNION
    SELECT CD_REDUZIDO_REF AS CD_REDUZIDO FROM DEMANDA_OBS WHERE KG_OB_SEM_REC > 0
    UNION
    SELECT CD_REDUZIDO_REF AS CD_REDUZIDO FROM DEMANDA_CARTEIRA WHERE KG_CARTEIRA_SEM_OB > 0
),
MAPA_CT AS (
    -- Mapeia cada item para seu grupo de contratipo numerico (NOME_DETALHADO2) ou ID proprio.
    SELECT /*+ MATERIALIZE */
           U.CD_REDUZIDO,
           CASE
               WHEN REGEXP_LIKE(TRIM(ITE.NOME_DETALHADO2), '^[0-9]+$') THEN 'CT:' || TRIM(ITE.NOME_DETALHADO2)
               ELSE 'ID:' || TO_CHAR(U.CD_REDUZIDO)
           END AS CHAVE_GRUPO
      FROM UNIVERSO_ITENS U
      LEFT JOIN SGTPRD.ITENS_ESTOQUE ITE ON ITE.CODIGO_REDUZIDO = U.CD_REDUZIDO
),
UNIVERSO AS (
    -- Expande para incluir todos os contratipos irmaos dos grupos presentes no universo.
    SELECT /*+ MATERIALIZE */ M.CD_REDUZIDO, M.CHAVE_GRUPO
      FROM MAPA_CT M
    UNION
    SELECT ITE.CODIGO_REDUZIDO AS CD_REDUZIDO,
           'CT:' || TRIM(ITE.NOME_DETALHADO2) AS CHAVE_GRUPO
      FROM SGTPRD.ITENS_ESTOQUE ITE
     WHERE REGEXP_LIKE(TRIM(ITE.NOME_DETALHADO2), '^[0-9]+$')
       AND ('CT:' || TRIM(ITE.NOME_DETALHADO2)) IN (SELECT M.CHAVE_GRUPO FROM MAPA_CT M)
),
SALDO AS (
    -- Saldo fisico e disponivel nos depositos (principal + reserva) via tabela fisica indexada.
    SELECT /*+ LEADING(F M) INDEX(M IDX_GME_01) */
           M.CDREDUZIDO AS CD_REDUZIDO,
           ROUND(SUM(CASE WHEN M.STGERAESTOBLOQ IN ('0', '1') AND M.STMOVIMENTO = 0
                          THEN CASE WHEN M.TIOPERACAO = 2 THEN -M.QTMOVIMENTO ELSE M.QTMOVIMENTO END
                          ELSE 0 END), 6) AS ESTOQUE_FISICO_KG,
           ROUND(SUM(CASE WHEN M.STGERAESTOBLOQ = '0' AND M.STMOVIMENTO = 0
                          THEN CASE WHEN M.TIOPERACAO = 2 THEN -M.QTMOVIMENTO ELSE M.QTMOVIMENTO END
                          ELSE 0 END), 6) AS ESTOQUE_DISPONIVEL_KG
      FROM FECHAMENTO F
      JOIN SGTPRD.GERAMOVIMENTOESTOQUE M
        ON M.CDFILIAL = F.CDFILIAL
       AND M.DTDOCUMENTO > F.DATA_FECHAMENTO_EST
     CROSS JOIN PARAMETROS P
     WHERE M.CDDEPOSITO IN (P.DEPOSITO, P.DEPOSITO_RESERVA)
       AND (M.TIOPERACAO IN (1, 2) OR M.NRTIPOMOVIMENTO = 999)
       AND NOT (M.NRTIPOMOVIMENTO = 999 AND M.DTDOCUMENTO > F.DATA_FECHAMENTO_EST + 2)
     GROUP BY M.CDREDUZIDO
),
EF_PARAM AS (
    -- Parametros cadastrados no ERP por deposito (prazo medio de entrega, seguranca e minimo).
    SELECT EF.CODINSREDUZIDO AS CD_REDUZIDO,
           ROUND(MAX(NULLIF(EF.PRAZOMEDIOENTREGA, 0)), 1) AS PRAZO_EF_DIAS,
           MAX(GREATEST(NVL(EF.ESTOQUE_SEGURANCA, 0), NVL(EF.ESTOQUE_MINIMO, 0))) AS SEGURANCA_EF_KG
      FROM SGTPRD.ESTOQUE_FILIAIS EF
     CROSS JOIN PARAMETROS P
     WHERE EF.CODIGO_DEPOSITO = P.DEPOSITO
     GROUP BY EF.CODINSREDUZIDO
),
COMPRA_ITEM AS (
    -- Soma e contagem de prazos de reposicao por insumo (dias) em pedidos abertos.
    SELECT I.CODINSREDUZIDO AS CD_REDUZIDO,
           SUM(CASE WHEN I.PRAZOENTREGA > 0 THEN I.PRAZOENTREGA END) AS SOMA_PRAZO,
           COUNT(CASE WHEN I.PRAZOENTREGA > 0 THEN 1 END)            AS QT_PRAZO
      FROM SGTPRD.ITENS_PEDIDO_COMPRA I
     WHERE NVL(I.PEDIDOENCERRADO, 0) = 0
       AND I.CODINSREDUZIDO IN (SELECT U.CD_REDUZIDO FROM UNIVERSO U)
     GROUP BY I.CODINSREDUZIDO
),
ENTREGA_PENDENTE AS (
    -- Quantidade ainda nao recebida de pedidos abertos (PEDIDOENCERRADO = 0).
    -- Considera como entrada ativa entregas futuras e atrasos recentes (<= TOLERANCIA_ATRASO_DIAS).
    SELECT I.CODINSREDUZIDO AS CD_REDUZIDO,
           SUM(CASE WHEN E.DATAENTREGA >= TO_NUMBER(TO_CHAR(P.HOJE - P.TOLERANCIA_ATRASO_DIAS, 'YYYYMMDD'))
                    THEN GREATEST(NVL(E.QTDPEDIDA, 0) - NVL(E.QTDRECEBIDA, 0), 0) ELSE 0 END) AS ENTRADA_FUTURA_KG,
           SUM(CASE WHEN E.DATAENTREGA > 0
                     AND E.DATAENTREGA < TO_NUMBER(TO_CHAR(P.HOJE, 'YYYYMMDD'))
                    THEN GREATEST(NVL(E.QTDPEDIDA, 0) - NVL(E.QTDRECEBIDA, 0), 0) ELSE 0 END) AS ENTRADA_ATRASADA_KG,
           MIN(CASE WHEN E.DATAENTREGA >= TO_NUMBER(TO_CHAR(P.HOJE - P.TOLERANCIA_ATRASO_DIAS, 'YYYYMMDD'))
                     AND NVL(E.QTDPEDIDA, 0) > NVL(E.QTDRECEBIDA, 0)
                    THEN TO_DATE(TO_CHAR(E.DATAENTREGA) DEFAULT NULL ON CONVERSION ERROR, 'YYYYMMDD') END) AS PROXIMA_ENTREGA
      FROM SGTPRD.ENTREGAS_PEDIDO_COMP E
      JOIN SGTPRD.ITENS_PEDIDO_COMPRA I ON I.ID = E.IDITENSPEDIDOCOMPRA
     CROSS JOIN PARAMETROS P
     WHERE NVL(I.PEDIDOENCERRADO, 0) = 0
       AND NVL(E.QTDPEDIDA, 0) > NVL(E.QTDRECEBIDA, 0)
       AND I.CODINSREDUZIDO IN (SELECT U.CD_REDUZIDO FROM UNIVERSO U)
     GROUP BY I.CODINSREDUZIDO
),
SOLICITACAO_PENDENTE AS (
    -- Solicitacoes de compra ainda nao convertidas em pedido (STATUS 3 = aprovada aguardando pedido,
    -- 4 = em cotacao/aguardando aprovacao). STATUS 5/9 sao canceladas e 7/8 ja viraram pedido
    -- (contadas em ENTREGA_PENDENTE); a trava IDITENSPEDIDOCOMPRAS IS NULL impede dupla contagem.
    -- A unidade da solicitacao precisa ser a do item em estoque (sem conversao de unidade).
    SELECT S.CODINSREDUZIDO AS CD_REDUZIDO,
           SUM(GREATEST(NVL(SE.QUANTIDADE, 0), 0)) AS ENTRADA_SOLICITACAO_KG,
           MIN(TO_DATE(TO_CHAR(SE.DATA_DA_ENTREGA) DEFAULT NULL ON CONVERSION ERROR, 'YYYYMMDD')) AS PROXIMA_ENTREGA_SOLIC
      FROM SGTPRD.SOLICITACAO S
      JOIN SGTPRD.SOLICITACAO_ENTREGA SE ON SE.NUMERO_SOLICITACAO = S.NUMERO_SOLICITACAO
      JOIN SGTPRD.ITENS_ESTOQUE ITE      ON ITE.CODIGO_REDUZIDO = S.CODINSREDUZIDO
     CROSS JOIN PARAMETROS P
     WHERE S.STATUS IN (3, 4)
       AND SE.IDITENSPEDIDOCOMPRAS IS NULL
       AND NVL(SE.NUMEROPEDIDO, 0) = 0
       AND NVL(SE.QUANTIDADE, 0) > 0
       AND S.IDUNIDADEMEDIDA = ITE.IDUNIDADEMEDIDA
       AND SE.DATA_DA_ENTREGA >= TO_NUMBER(TO_CHAR(P.HOJE - P.TOLERANCIA_ATRASO_DIAS, 'YYYYMMDD'))
       AND S.CODINSREDUZIDO IN (SELECT U.CD_REDUZIDO FROM UNIVERSO U)
     GROUP BY S.CODINSREDUZIDO
),
DETALHE_CT AS (
    -- Lista os contratipos com saldo disponivel > 0 quando o grupo possui 2+ codigos com estoque.
    SELECT U.CHAVE_GRUPO,
           LISTAGG(
               U.CD_REDUZIDO || ' · ' || REPLACE(TRIM(ITE.DESCRICAO), ';', ' ')
               || ' (' || TO_CHAR(ROUND(SAL.ESTOQUE_DISPONIVEL_KG, 2), 'FM999999990.00')
               || ' ' || LOWER(NVL(UM.DSSIGLA, 'kg')) || ')',
               ' ; '
               ON OVERFLOW TRUNCATE '...' WITHOUT COUNT
           ) WITHIN GROUP (ORDER BY SAL.ESTOQUE_DISPONIVEL_KG DESC, U.CD_REDUZIDO) AS DETALHE_CONTRATIPOS
      FROM UNIVERSO U
      JOIN SALDO SAL ON SAL.CD_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN SGTPRD.ITENS_ESTOQUE ITE ON ITE.CODIGO_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN SGTPRD.UNIDADE_MEDIDA UM ON UM.IDUNIDADEMEDIDA = ITE.IDUNIDADEMEDIDA
     WHERE NVL(SAL.ESTOQUE_DISPONIVEL_KG, 0) > 0
     GROUP BY U.CHAVE_GRUPO
    HAVING COUNT(*) >= 2
),
CONSOLIDADO AS (
    -- Consolida saldo, consumo, previsto, OBs sem receita, carteira e compras no grupo de contratipo.
    -- O CD_REDUZIDO representante e o codigo ativo (maior saldo disponivel -> entrada futura -> consumo).
    SELECT U.CHAVE_GRUPO,
           MAX(U.CD_REDUZIDO) KEEP (
               DENSE_RANK LAST ORDER BY
                   NVL(SAL.ESTOQUE_DISPONIVEL_KG, 0),
                   NVL(EP.ENTRADA_FUTURA_KG, 0) + NVL(SP.ENTRADA_SOLICITACAO_KG, 0),
                   NVL(CR.CONSUMO_REAL_KG, 0),
                   -U.CD_REDUZIDO
           ) AS CD_REDUZIDO,
           SUM(NVL(SAL.ESTOQUE_FISICO_KG, 0))        AS ESTOQUE_FISICO_KG,
           SUM(NVL(SAL.ESTOQUE_DISPONIVEL_KG, 0))    AS ESTOQUE_DISPONIVEL_KG,
           SUM(NVL(CR.CONSUMO_REAL_KG, 0))           AS CONSUMO_REAL_KG,
           SUM(NVL(CR.QT_PARTIDAS, 0))               AS QT_PARTIDAS,
           MAX(CR.ULTIMO_CONSUMO)                    AS ULTIMO_CONSUMO,
           SUM(NVL(PR.PREVISTO_CONFIRMADO_KG, 0))    AS PREVISTO_CONFIRMADO_KG,
           SUM(NVL(PR.EMITIDO_NAO_CONFIRMADO_KG, 0)) AS EMITIDO_NAO_CONFIRMADO_KG,
           MAX(NVL(DO.KG_OB_SEM_REC, 0))             AS KG_OB_SEM_REC,
           MAX(DO.PROXIMO_TINGIMENTO)                AS PROXIMO_TINGIMENTO,
           MAX(NVL(DO.QTD_OBS_FILA, 0))              AS QTD_OBS_FILA,
           MAX(NVL(DC.KG_CARTEIRA_SEM_OB, 0))        AS KG_CARTEIRA_SEM_OB,
           ROUND(SUM(CI.SOMA_PRAZO) / NULLIF(SUM(CI.QT_PRAZO), 0), 1) AS PRAZO_COMPRA_DIAS,
           MAX(EFP.PRAZO_EF_DIAS)                    AS PRAZO_EF_DIAS,
           MAX(NVL(EFP.SEGURANCA_EF_KG, 0))          AS SEGURANCA_EF_KG,
           SUM(NVL(EP.ENTRADA_FUTURA_KG, 0))         AS ENTRADA_PEDIDO_KG,
           SUM(NVL(SP.ENTRADA_SOLICITACAO_KG, 0))    AS ENTRADA_SOLICITACAO_KG,
           SUM(NVL(EP.ENTRADA_FUTURA_KG, 0))
             + SUM(NVL(SP.ENTRADA_SOLICITACAO_KG, 0)) AS ENTRADA_FUTURA_KG,
           SUM(NVL(EP.ENTRADA_ATRASADA_KG, 0))       AS ENTRADA_ATRASADA_KG,
           LEAST(NVL(MIN(EP.PROXIMA_ENTREGA), MIN(SP.PROXIMA_ENTREGA_SOLIC)),
                 NVL(MIN(SP.PROXIMA_ENTREGA_SOLIC), MIN(EP.PROXIMA_ENTREGA))) AS PROXIMA_ENTREGA,
           MAX(DCT.DETALHE_CONTRATIPOS)              AS DETALHE_CONTRATIPOS
      FROM UNIVERSO U
      LEFT JOIN SALDO SAL           ON SAL.CD_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN CONSUMO_REAL CR     ON CR.CD_REDUZIDO  = U.CD_REDUZIDO
      LEFT JOIN PREVISTO PR         ON PR.CD_REDUZIDO  = U.CD_REDUZIDO
      LEFT JOIN DEMANDA_OBS DO      ON DO.CHAVE_GRUPO  = U.CHAVE_GRUPO
      LEFT JOIN DEMANDA_CARTEIRA DC ON DC.CHAVE_GRUPO  = U.CHAVE_GRUPO
      LEFT JOIN COMPRA_ITEM CI      ON CI.CD_REDUZIDO  = U.CD_REDUZIDO
      LEFT JOIN EF_PARAM EFP        ON EFP.CD_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN ENTREGA_PENDENTE EP ON EP.CD_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN SOLICITACAO_PENDENTE SP ON SP.CD_REDUZIDO = U.CD_REDUZIDO
      LEFT JOIN DETALHE_CT DCT      ON DCT.CHAVE_GRUPO = U.CHAVE_GRUPO
     GROUP BY U.CHAVE_GRUPO
),
CALCULO AS (
    SELECT B.CHAVE_GRUPO,
           B.CD_REDUZIDO,
           B.ESTOQUE_FISICO_KG,
           B.ESTOQUE_DISPONIVEL_KG,
           B.CONSUMO_REAL_KG,
           B.QT_PARTIDAS,
           B.ULTIMO_CONSUMO,
           B.PREVISTO_CONFIRMADO_KG,
           B.EMITIDO_NAO_CONFIRMADO_KG,
           B.KG_OB_SEM_REC,
           B.PROXIMO_TINGIMENTO,
           B.QTD_OBS_FILA,
           B.KG_CARTEIRA_SEM_OB,
           B.PREVISTO_CONFIRMADO_KG + B.KG_OB_SEM_REC                          AS DEMANDA_COMPROMETIDA_KG,
           COALESCE(B.PRAZO_COMPRA_DIAS, B.PRAZO_EF_DIAS, P.PRAZO_PADRAO_DIAS) AS PRAZO_REPOSICAO_DIAS,
           GREATEST(B.SEGURANCA_EF_KG, P.SEGURANCA_KG)                         AS SEGURANCA_EFETIVA_KG,
           B.ENTRADA_FUTURA_KG,
           B.ENTRADA_PEDIDO_KG,
           B.ENTRADA_SOLICITACAO_KG,
           B.ENTRADA_ATRASADA_KG,
           B.PROXIMA_ENTREGA,
           B.DETALHE_CONTRATIPOS,
           ROUND(B.CONSUMO_REAL_KG / NULLIF(P.JANELA_DIAS, 0), 3)              AS CONSUMO_MEDIO_DIA_KG,
           P.HOJE                                                              AS DATA_REFERENCIA
      FROM CONSOLIDADO B CROSS JOIN PARAMETROS P
),
FILA_CRONOLOGICA AS (
    -- Consumo acumulado cronologico das OBs com horario na UP (STATUS 1, 2 e 3).
    SELECT D.CHAVE_GRUPO,
           D.DT_INI_PROG,
           SUM(D.KG_OB_QUIMICO) OVER (
               PARTITION BY D.CHAVE_GRUPO
               ORDER BY D.DT_INI_PROG, D.NUMERO_OB
               ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
           ) AS ACUMULADO_KG
      FROM DEMANDA_OBS_DETALHE D
     WHERE D.DT_INI_PROG IS NOT NULL
       AND D.KG_OB_QUIMICO > 0
),
RUPTURA_HORARIO AS (
    -- Horario da primeira OB com horario na UP que fica sem saldo disponivel.
    SELECT F.CHAVE_GRUPO,
           MIN(CASE
                   WHEN F.ACUMULADO_KG > (C.ESTOQUE_DISPONIVEL_KG - C.PREVISTO_CONFIRMADO_KG)
                        THEN F.DT_INI_PROG
               END) AS HORARIO_FALTA
      FROM FILA_CRONOLOGICA F
      JOIN CALCULO C ON C.CHAVE_GRUPO = F.CHAVE_GRUPO
     GROUP BY F.CHAVE_GRUPO
),
PROJECAO AS (
    SELECT C.CHAVE_GRUPO,
           C.CD_REDUZIDO,
           C.ESTOQUE_FISICO_KG,
           C.ESTOQUE_DISPONIVEL_KG,
           C.CONSUMO_REAL_KG,
           C.QT_PARTIDAS,
           C.ULTIMO_CONSUMO,
           C.PREVISTO_CONFIRMADO_KG,
           C.EMITIDO_NAO_CONFIRMADO_KG,
           C.KG_OB_SEM_REC,
           C.PROXIMO_TINGIMENTO,
           C.QTD_OBS_FILA,
           C.KG_CARTEIRA_SEM_OB,
           C.DEMANDA_COMPROMETIDA_KG,
           ROUND(GREATEST(C.DEMANDA_COMPROMETIDA_KG - C.ESTOQUE_DISPONIVEL_KG, 0), 1) AS FALTA_KG,
           RH.HORARIO_FALTA,
           C.PRAZO_REPOSICAO_DIAS,
           C.SEGURANCA_EFETIVA_KG,
           C.ENTRADA_FUTURA_KG,
           C.ENTRADA_PEDIDO_KG,
           C.ENTRADA_SOLICITACAO_KG,
           C.ENTRADA_ATRASADA_KG,
           C.PROXIMA_ENTREGA,
           C.DETALHE_CONTRATIPOS,
           C.CONSUMO_MEDIO_DIA_KG,
           C.DATA_REFERENCIA,
           CASE WHEN NVL(C.CONSUMO_MEDIO_DIA_KG, 0) > 0
                THEN ROUND((C.ESTOQUE_DISPONIVEL_KG - C.PREVISTO_CONFIRMADO_KG) / NULLIF(C.CONSUMO_MEDIO_DIA_KG, 0), 1)
           END AS DIAS_COBERTURA,
           CASE
               WHEN RH.HORARIO_FALTA IS NOT NULL
                    THEN LEAST(
                        NVL(
                            CASE WHEN NVL(C.CONSUMO_MEDIO_DIA_KG, 0) > 0
                                 THEN C.DATA_REFERENCIA + FLOOR((C.ESTOQUE_DISPONIVEL_KG - C.PREVISTO_CONFIRMADO_KG) / NULLIF(C.CONSUMO_MEDIO_DIA_KG, 0))
                            END,
                            TRUNC(RH.HORARIO_FALTA)
                        ),
                        TRUNC(RH.HORARIO_FALTA)
                    )
               WHEN NVL(C.CONSUMO_MEDIO_DIA_KG, 0) > 0
                    THEN C.DATA_REFERENCIA + FLOOR((C.ESTOQUE_DISPONIVEL_KG - C.PREVISTO_CONFIRMADO_KG) / NULLIF(C.CONSUMO_MEDIO_DIA_KG, 0))
           END AS DATA_RUPTURA_PROJETADA
      FROM CALCULO C
      LEFT JOIN RUPTURA_HORARIO RH ON RH.CHAVE_GRUPO = C.CHAVE_GRUPO
),
CLASSIFICACAO AS (
    SELECT PJ.CHAVE_GRUPO,
           PJ.CD_REDUZIDO,
           PJ.ESTOQUE_FISICO_KG,
           PJ.ESTOQUE_DISPONIVEL_KG,
           PJ.PREVISTO_CONFIRMADO_KG,
           PJ.EMITIDO_NAO_CONFIRMADO_KG,
           PJ.CONSUMO_REAL_KG,
           PJ.QT_PARTIDAS,
           PJ.CONSUMO_MEDIO_DIA_KG,
           PJ.PRAZO_REPOSICAO_DIAS,
           PJ.ENTRADA_FUTURA_KG,
           PJ.ENTRADA_PEDIDO_KG,
           PJ.ENTRADA_SOLICITACAO_KG,
           PJ.ENTRADA_ATRASADA_KG,
           PJ.PROXIMA_ENTREGA,
           PJ.DIAS_COBERTURA,
           PJ.DATA_RUPTURA_PROJETADA,
           CASE WHEN PJ.PRAZO_REPOSICAO_DIAS IS NOT NULL
                THEN PJ.DATA_RUPTURA_PROJETADA - CEIL(PJ.PRAZO_REPOSICAO_DIAS)
           END AS DATA_LIMITE_PEDIDO,
           CASE WHEN NVL(PJ.CONSUMO_MEDIO_DIA_KG, 0) <= 0 OR PJ.PRAZO_REPOSICAO_DIAS IS NULL
                THEN NULL
                ELSE ROUND(GREATEST(GREATEST(PJ.CONSUMO_MEDIO_DIA_KG * PJ.PRAZO_REPOSICAO_DIAS, PJ.KG_OB_SEM_REC + PJ.KG_CARTEIRA_SEM_OB)
                                    + PJ.SEGURANCA_EFETIVA_KG + PJ.PREVISTO_CONFIRMADO_KG
                                    - PJ.ESTOQUE_DISPONIVEL_KG - PJ.ENTRADA_FUTURA_KG, 0), 1)
           END AS QTD_SUGERIDA_COMPRA_KG,
           CASE
               WHEN PJ.HORARIO_FALTA IS NOT NULL
                    AND PJ.ENTRADA_FUTURA_KG = 0
                    AND (PJ.PRAZO_REPOSICAO_DIAS IS NULL OR TRUNC(PJ.HORARIO_FALTA) - CEIL(PJ.PRAZO_REPOSICAO_DIAS) <= P.HOJE)
                    THEN 'CRITICO'
               WHEN PJ.HORARIO_FALTA IS NOT NULL
                    THEN 'ALERTA'
               WHEN PJ.FALTA_KG > 0 AND PJ.ENTRADA_FUTURA_KG = 0
                    THEN 'CRITICO'
               WHEN PJ.FALTA_KG > 0
                    THEN 'ALERTA'
               WHEN NVL(PJ.CONSUMO_MEDIO_DIA_KG, 0) <= 0
                    THEN 'DADOS_INCOMPLETOS'
               WHEN PJ.QT_PARTIDAS < P.MIN_PARTIDAS_ATIVAS AND PJ.DEMANDA_COMPROMETIDA_KG = 0
                    THEN 'NORMAL'
               WHEN (PJ.ESTOQUE_DISPONIVEL_KG - PJ.DEMANDA_COMPROMETIDA_KG) <= 0
                    AND PJ.ENTRADA_FUTURA_KG = 0
                    THEN 'CRITICO'
               WHEN PJ.PRAZO_REPOSICAO_DIAS IS NULL
                    THEN 'DADOS_INCOMPLETOS'
               WHEN PJ.DATA_RUPTURA_PROJETADA - CEIL(PJ.PRAZO_REPOSICAO_DIAS) < P.HOJE
                    AND PJ.ENTRADA_FUTURA_KG = 0
                    THEN 'CRITICO'
               WHEN PJ.ENTRADA_FUTURA_KG > 0
                    AND (
                        PJ.DATA_RUPTURA_PROJETADA < NVL(PJ.PROXIMA_ENTREGA, P.HOJE)
                        OR (PJ.DATA_RUPTURA_PROJETADA + FLOOR(PJ.ENTRADA_FUTURA_KG / NULLIF(PJ.CONSUMO_MEDIO_DIA_KG, 0))) - CEIL(PJ.PRAZO_REPOSICAO_DIAS) < P.HOJE
                    )
                    THEN 'ALERTA'
               WHEN PJ.DIAS_COBERTURA < P.COBERTURA_MIN_DIAS
                    THEN 'ALERTA'
               WHEN PJ.SEGURANCA_EFETIVA_KG > 0
                    AND (PJ.ESTOQUE_DISPONIVEL_KG - PJ.DEMANDA_COMPROMETIDA_KG + PJ.ENTRADA_FUTURA_KG) < PJ.SEGURANCA_EFETIVA_KG
                    AND PJ.DIAS_COBERTURA < GREATEST(NVL(PJ.PRAZO_REPOSICAO_DIAS, 0), 30)
                    THEN 'ALERTA'
               ELSE 'NORMAL'
           END AS SITUACAO_ALERTA,
           CASE
               WHEN NVL(PJ.CONSUMO_MEDIO_DIA_KG, 0) <= 0 THEN 'Sem consumo real na janela: sem base de previsao'
               WHEN PJ.QT_PARTIDAS < P.MIN_PARTIDAS_ATIVAS AND PJ.DEMANDA_COMPROMETIDA_KG = 0 THEN 'Consumo pontual (< 2 partidas na janela): fora do alerta'
               WHEN PJ.PRAZO_REPOSICAO_DIAS IS NULL THEN 'Sem prazo de reposicao cadastrado em compras/filial'
               WHEN PJ.ENTRADA_ATRASADA_KG > 0      THEN 'Entrega atrasada pendente: validar com compras'
               WHEN PJ.ENTRADA_SOLICITACAO_KG > 0   THEN 'Entrada futura inclui solicitacao de compra sem pedido: acompanhar aprovacao'
               ELSE 'Dados suficientes'
           END AS OBSERVACAO_DADOS,
           PJ.KG_OB_SEM_REC,
           PJ.KG_CARTEIRA_SEM_OB,
           PJ.PROXIMO_TINGIMENTO,
           PJ.QTD_OBS_FILA,
           PJ.DEMANDA_COMPROMETIDA_KG AS DEMANDA_OBS_KG,
           PJ.FALTA_KG,
           PJ.HORARIO_FALTA,
           PJ.DETALHE_CONTRATIPOS
      FROM PROJECAO PJ
     CROSS JOIN PARAMETROS P
)
SELECT CL.CHAVE_GRUPO,
       CL.CD_REDUZIDO,
       ITE.DESCRICAO,
       UM.DSSIGLA                                              AS UNIDADE_ESTOQUE,
       CL.ESTOQUE_FISICO_KG,
       CL.ESTOQUE_DISPONIVEL_KG,
       CL.PREVISTO_CONFIRMADO_KG,
       CL.EMITIDO_NAO_CONFIRMADO_KG,
       CL.CONSUMO_REAL_KG,
       CL.QT_PARTIDAS,
       CL.CONSUMO_MEDIO_DIA_KG,
       CL.PRAZO_REPOSICAO_DIAS,
       CL.ENTRADA_FUTURA_KG,
       CL.ENTRADA_PEDIDO_KG,
       CL.ENTRADA_SOLICITACAO_KG,
       CL.ENTRADA_ATRASADA_KG,
       CL.PROXIMA_ENTREGA,
       CL.DIAS_COBERTURA,
       CL.DATA_RUPTURA_PROJETADA,
       CL.DATA_LIMITE_PEDIDO,
       CL.QTD_SUGERIDA_COMPRA_KG,
       CL.SITUACAO_ALERTA,
       CL.OBSERVACAO_DADOS,
       CL.KG_OB_SEM_REC,
       CL.KG_CARTEIRA_SEM_OB,
       CL.PROXIMO_TINGIMENTO,
       CL.QTD_OBS_FILA,
       CL.DEMANDA_OBS_KG,
       CL.FALTA_KG,
       CL.HORARIO_FALTA,
       CL.DETALHE_CONTRATIPOS
  FROM CLASSIFICACAO CL
  LEFT JOIN SGTPRD.ITENS_ESTOQUE ITE ON ITE.CODIGO_REDUZIDO = CL.CD_REDUZIDO
  LEFT JOIN SGTPRD.UNIDADE_MEDIDA UM ON UM.IDUNIDADEMEDIDA = ITE.IDUNIDADEMEDIDA
 ORDER BY CASE CL.SITUACAO_ALERTA
              WHEN 'CRITICO' THEN 1
              WHEN 'ALERTA' THEN 2
              WHEN 'NORMAL' THEN 3
              ELSE 4
          END,
          CL.HORARIO_FALTA NULLS LAST,
          CL.DIAS_COBERTURA NULLS LAST,
          CL.CD_REDUZIDO
