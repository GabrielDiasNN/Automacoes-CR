# Cartão de Domínio: Qualidade, Laboratório e Receitas

> Nível 1 de `oracle-schema-navigator`. Cobre o domínio **4. Qualidade / Laboratório / Receitas / Classificação de Cor**.

## Tabelas Físicas Centrais

| Tabela (`SGTPRD.*`) | Linhas | Papel e Chaves |
| :--- | ---: | :--- |
| `MOVTO_RECEITA` | 1,3M | Movimentação/pesagem de receitas (`NUMEROORDEM = OB_FASES.NUMEROORDEMMOVIMENTO`, `IDOPE_PESAGEM`, `MOVCONFIRMADO`, `STATUSPESAGEMRECEITA`). |
| `MOVTO_REC_ENC` | 217K | Encerramento de movimentos de receita. |
| `CADASTRO_RECEITAS` | 6,7K | Mestre de receitas (PK composta 6 campos). `PROCESSO_ATIVO_PRODU` é `VARCHAR2` `'0'`/`'1'`. Liga a `CLASSIFICACAO_COR`. |
| `LIGA_CADREC_ITEMREC` | 6,7K | Liga cadastro de receitas ao laboratório (`USUARIO_ALTEROU` → `VW_SIS_SENHA_USUARIO.CODREDUSUARIO`). |
| `LABRECEITA_BLOQUEADA` | 7,3K | Bloqueios de receita no laboratório (`BLOQUEIO_RECEITA = 0` bloqueada; flag `CBRECEITALIBERADA`). |
| `LAB_SOLIC` | 302K | Solicitações de teste laboratorial por fase (`IDLAB_SOLIC`, `CDFILIAL`, `TIPOSTQUALIDADE`, `NUMERO_DOCUMENTO`, `SEQUENCIA_FASE`, `STATUS`). |
| `LAB_SOLIC_LAUDOS` | 1,1M | Laudos/resultados por item de teste (`IDLAB_SOLIC`, `IDITEMTESTE`, `STATUS_EXECUCAO`, `INDICADOR_APROVACAO`, `VALOR_RESULTADO`). |
| `LAB_SOLIC_LAUDOS_MOT` / `OB_QUALIDADE` | 1,1M / 25K | Motivos de laudos e ocorrências de qualidade da OB. |
| `CLASSIFICACAO_COR` | 18 | Cadastro de cores (`CODIGO_CLASSIFICACAO`: `1=CLARA`, `2=MEDIA`, `5=ESCURA`, `6=BRANCO`, `9=BRANCO 2 FIBRAS`, `14=PRETO`). |
| `COR_FINALIDADE` / `TIPO_FINALIDADE_FIO` | — | Relação cor × finalidade de depósito (`IDFINALIDADE IN (3, 4)` = claras/branco no dep. 95). |
| `BENLOTEFINALIDADE` / `BENDETLOTEFINALIDADE` | 31K / 61K | Lotes de finalidade de beneficiamento (`IDLOTEFINALIDADE`). |

## Junções Canônicas

```sql
-- 1. Movimentação de receita (nomes de coluna DIFERENTES!)
JOIN SGTPRD.MOVTO_RECEITA M ON M.NUMEROORDEM = OBF.NUMEROORDEMMOVIMENTO

-- 2. Classificação de cor da OB (substitui a antiga VW_EXC_OB_PROD_CLASS_COR)
JOIN SGTPRD.CADASTRO_RECEITAS REC
  ON REC.PROCESSOINDUSTRIAL  = OBF.CODIGO_FASE || OBF.TIPO_PROCESSO
 AND TRIM(REC.CODCOR)        = TRIM(OBF.CODIGO_COR_DESENHO)
 AND REC.ESPECIFICACAO_PRODUT = OBF.ESPECIFICACAO_PRODUT
 AND REC.PROCESSO_ESPECIFICO  = OBF.PROCESSO_ESPECIFICO
JOIN SGTPRD.CLASSIFICACAO_COR CCC
  ON CCC.CODIGO_CLASSIFICACAO = REC.CODIGO_CLASSIFICACAO

-- 3. Testes laboratoriais por fase (ex.: Fase 160 - Gramatura)
-- Índice LABSOLIC_INDORDEMSOLIC: (CDFILIAL, TIPOSTQUALIDADE, NUMERO_DOCUMENTO, SEQUENCIA_FASE)
LEFT JOIN SGTPRD.LAB_SOLIC LS
  ON LS.CDFILIAL = :filial
 AND LS.TIPOSTQUALIDADE = 0
 AND LS.NUMERO_DOCUMENTO = OBF.NUMERO_OB
 AND LS.SEQUENCIA_FASE   = OBF.SEQUENCIA
LEFT JOIN SGTPRD.LAB_SOLIC_LAUDOS LSL
  ON LSL.IDLAB_SOLIC = LS.IDLAB_SOLIC AND LSL.IDITEMTESTE = 1
```

## Enums e Regras Críticas

- **`LAB_SOLIC.STATUS` (enum 151):** `0=Planejada`, `1=Programada`, `2=Iniciada`, `3=Finalizada`, `4=Cancelada`.
- **`LAB_SOLIC_LAUDOS.STATUS_EXECUCAO` (enum 150):** `0=Planejar`, `1=Programado`, `2=Iniciado`, `3=Finalizado` (`VALOR_RESULTADO` válido).
- **`LAB_SOLIC_LAUDOS.INDICADOR_APROVACAO` (enum 351):** `0=Sem Aval.`, `1=Reprov. Auto`, `2=Aprov. Auto`, `3=Reprov. Manual`, `4=Aprov. Manual`, `5=Aguardando`.
- **Principais `IDITEMTESTE` (`ITEM_TESTE`):** `1=GRAMATURA`, `3=ENCOLHIMENTO LARGURA`, `4=TORÇÃO`, `5=CONF. COR (MOLHADO)`, `6=ENCOLHIMENTO COMPRIMENTO`, `8=LARGURA ACABADA`, `9=LARGURA CRUA`, `15=AVALIAR FELPA`, `17=ALTURA ACABADA`.
- **Índice de `LAB_SOLIC`:** sempre incluir `CDFILIAL` e `TIPOSTQUALIDADE = 0` (OB) para evitar Skip/Full Scan.
- **Receita ativa:** `CADASTRO_RECEITAS.PROCESSO_ATIVO_PRODU = '1'` (`VARCHAR2` — nunca `= 1` nem `= 'S'`).
- **Consumo real de receita/químico:** usar `MOVCONFIRMADO = 1` e `STATUSPESAGEMRECEITA = 3` (não confiar isoladamente em `PESADA`; ver `docs/oracle-schema/quimicos/mapeamento_regras_consumo_quimicos.md`).
- **Colunas de data híbridas:** `MOVTO_RECEITA` tem `DT_EMISSAO`/`DT_PESAGEM`/`DT_CONFIRMACAO` (`DATE`) e `DATAEMISSAO`/`TEMPO_PESAGEM` (`NUMBER`); `LAB_SOLIC_LAUDOS` tem `DTINICIAL`/`DTFINAL` (`DATE`) e `TEMPO_INICIAL` (`NUMBER`).
