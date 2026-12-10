# Schema Graph — Oracle SGTPRD

> Curadoria sobre o catálogo real do Oracle SGTPRD (verificado em 10/12/2026 via
> `Tools/oracle/build_oracle_catalog.py` + `Tools/oracle/gerar_core_graph.py`).
> Schema completo: **3.598 tabelas**, **1.725 views**, **74.967 colunas visíveis**.
> Este documento mostra a topologia em **tabelas físicas base** dos **12 domínios funcionais**
> (regra operacional: tabelas base primeiro; `VW_*` apenas para descoberta offline via
> `oracle_catalog.py view`). Para detalhes de colunas, enums e armadilhas, abra o cartão do
> domínio em `.github/skills/oracle-schema-navigator/references/`; para o grafo programático
> (`224` objetos, `291` FKs + `logical_edges`), use `docs/oracle-schema/core-graph.json` via
> `Tools/oracle/oracle_catalog.py domains|table|path|neighbors`.

---

## Grafo Geral em Tabelas Base (12 Domínios SGTPRD)

```mermaid
graph TB
  subgraph D1_D2["1. Beneficiamento (OB) · 2. Programação (UP)"]
    OB["OB (185K)\nNUMERO_OB"]
    OB_FASES["OB_FASES (1.3M)\nNUMERO_OB + SEQUENCIA"]
    OB_PRODUTO["OB_PRODUTO (185K)\nResumo Acabado"]
    FASES_FLUXO["FASES_FLUXO (38)\nCODIGO_FASE"]
    UNIDADE_PROGRAMACAO["UNIDADE_PROGRAMACAO (1.6M)\nNUMEROUP"]
    UP_ORDEM_MVTO["UP_ORDEM_MVTO (1.5M)\nNUMEROORDEMREAL"]
    DESTINO["DESTINO / GRUPO_DESTINO\nNormal · Reproc. · Limpeza"]
  end

  subgraph D3_D10["3. Peças & Genealogia · 10. Entrada / NF / Facção"]
    GERAPECASPRODUTO["GERAPECASPRODUTO (14.0M)\nIDPECASPRODUTO"]
    GERAPECAORIGEMOB["GERAPECAORIGEMOB (5.5M)\nOB Filha / Entrada"]
    GERAPECADESTINOOB["GERAPECADESTINOOB (5.5M)\nOB Mãe / Saída"]
    GERAPECAORIGEM["GERAPECAORIGEM (5.7M)\nDesdobro"]
    GERAPECANOTAENTRADA["GERAPECANOTAENTRADA (2.3M)\nPeça x Lote NF"]
    LOTE_ITENS_NOTA_ENTR["LOTE_ITENS_NOTA_ENTR (174K)\nMESTRE_NOTA_ENTRADA (93K)"]
  end

  subgraph D4["4. Qualidade / Laboratório / Receitas"]
    MOVTO_RECEITA["MOVTO_RECEITA (1.3M)\nNUMEROORDEM"]
    CADASTRO_RECEITAS["CADASTRO_RECEITAS (6.7K)\nLIGA_CADREC_ITEMREC"]
    LABRECEITA_BLOQUEADA["LABRECEITA_BLOQUEADA (7.3K)\nBloqueios Lab"]
    CLASSIFICACAO_COR["CLASSIFICACAO_COR (18)\nXX2_ENUMERATES/ENUMITEM"]
    LAB_SOLIC["LAB_SOLIC (302K)\nLAB_SOLIC_LAUDOS (1.1M)"]
  end

  subgraph D8_D9["8. Comercial / Pedidos / OF · 9. Expedição / Faturamento"]
    PEDPRODUCAOOB["PEDPRODUCAOOB (197K)\nPEDPRODUCAO (206K)"]
    OFORDENS["OFORDENS (188K)\nOFPEDIDO (152K)"]
    ITENSPEDIDOGRADE["ITENSPEDIDOQTDES/GRADE (190K)\nPEDIDOCOMERCIAL (17K)"]
    GERAPECAROMSAIDA["GERAPECAROMSAIDA (6.8M)\nGERAPECAPEDCOMERCIAL"]
    ROMANEIO["PRODUTO_ROMANEIO (239K)\nROMANEIO (223K)"]
    NOTAFISCALCAPA["NOTAFISCALCAPA (69K)\nNOTAFISCALITENS (223K)"]
  end

  subgraph D5_D11_D12["5. Estoque · 11. Engenharia/Paradas · 12. DW (BD_*)"]
    ITENS_ESTOQUE["ITENS_ESTOQUE (25K)\nCODIGO_REDUZIDO"]
    BD_BAS_MASCPRODACAB["BD_BAS_MASCPRODACAB\nENGEITEMESTO*"]
    MAQUINA["MAQUINA / GRUPO_MAQUINAS\nUNIDADE_FABRIL"]
    PARADAS_MAQUINA["PARADAS_MAQUINA (163K)\nMOTIVOS_PARADAS (139)"]
    ORDEMMANUTENCAO["ORDEMMANUTENCAO\nMANUTENCAO"]
    BD_FATOS["BD_BNF_PRODUCAO_FASE (3.7M)\nBD_PRD_MOVPROD (61.5M)\nBD_FAT_FATURAMENTO (230K)"]
    PESSOASFJ["PESSOASFJ / OPERADOR"]
  end

  subgraph D6_D7["6. Malharia · 7. Fiação · 5b. Químicos/Compras"]
    ORDEM_PRODUCAO_MALHA["ORDEM_PRODUCAO_MALHA (16K)\nGERAPECAORDEMMALHA (4.2M)"]
    ORDEM_PRODUCAO_FIACA["ORDEM_PRODUCAO_FIACA (6.4K)\nGERAPECAFIO (1.5M)"]
    QUIMICOS_COMPRAS["PEDIDO_COMPRA / ITENS\nCUSTMOVICONSUMOQUIM (35K)"]
  end

  %% Beneficiamento e UP
  OB_FASES -->|"NUMERO_OB [logical]"| OB
  OB_PRODUTO -->|"NUMERO_OB [logical]"| OB
  OB_FASES -->|"CODIGO_FASE [logical]"| FASES_FLUXO
  OB_FASES -->|"DESTINO_RECEITA [logical]"| DESTINO
  UP_ORDEM_MVTO -->|"NUMEROORDEMREAL [logical]"| OB
  UP_ORDEM_MVTO -->|"NUMEROUP [fk]"| UNIDADE_PROGRAMACAO

  %% Peças, Genealogia e Entrada NF
  GERAPECAORIGEMOB -->|"NUMERO_OB [fk]"| OB
  GERAPECADESTINOOB -->|"NUMERO_OB [fk]"| OB
  GERAPECAORIGEMOB -->|"IDPECASPRODUTO [fk]"| GERAPECASPRODUTO
  GERAPECADESTINOOB -->|"IDPECASPRODUTO [fk]"| GERAPECASPRODUTO
  GERAPECAORIGEM -->|"IDPECASPRODUTOORIGEM"| GERAPECASPRODUTO
  GERAPECANOTAENTRADA -->|"IDLOTEITENSNFE [fk]"| LOTE_ITENS_NOTA_ENTR
  GERAPECANOTAENTRADA -->|"IDPECASPRODUTO [fk]"| GERAPECASPRODUTO

  %% Qualidade, Receitas e Laboratório
  OB_FASES -->|"NUMEROORDEMMOVIMENTO = NUMEROORDEM [logical]"| MOVTO_RECEITA
  OB_FASES -->|"PROCESSOINDUSTRIAL + CODCOR"| CADASTRO_RECEITAS
  CADASTRO_RECEITAS -->|"CODIGO_CLASSIFICACAO"| CLASSIFICACAO_COR
  CADASTRO_RECEITAS -->|"LIGA_CADREC_ITEMREC"| LABRECEITA_BLOQUEADA
  OB_FASES -->|"NUMERO_DOCUMENTO + SEQUENCIA_FASE [logical]"| LAB_SOLIC

  %% Comercial, Expedição e Faturamento
  PEDPRODUCAOOB -->|"NUMEROOB = NUMERO_OB [logical]"| OB
  OFORDENS -->|"NUMEROPEDPRODUCAO [fk]"| PEDPRODUCAOOB
  OFORDENS -->|"IDITENSPEDIDOQTDES"| ITENSPEDIDOGRADE
  GERAPECAROMSAIDA -->|"IDPECASPRODUTO [fk]"| GERAPECASPRODUTO
  GERAPECAROMSAIDA -->|"IDPRODUTO_ROMANEIO [fk]"| ROMANEIO
  NOTAFISCALCAPA -->|"BD_FAT_FATURAMENTO [logical]"| ROMANEIO

  %% Estoque, Engenharia, DW, Malharia e Manutenção
  OB -->|"CODIGO_REDUZIDO [logical]"| BD_BAS_MASCPRODACAB
  GERAPECASPRODUTO -->|"CODIGO_REDUZIDO_PROD [fk]"| ITENS_ESTOQUE
  OB_FASES -->|"NUMERO_MAQUINA [logical]"| MAQUINA
  PARADAS_MAQUINA -->|"SETOR + CODIGO_PARADA [logical]"| MAQUINA
  ORDEM_PRODUCAO_MALHA -->|"GERAPECAORDEMMALHA [fk]"| GERAPECASPRODUTO
  BD_FATOS -->|"NUMERO_MAQUINA / OPERADOR_FINAL [logical]"| PESSOASFJ
```

---

## Mapa de Automações Ativas (Tabelas Base)

```mermaid
graph LR
  subgraph RB01["RB-01 Receitas Bloqueadas"]
    R1_A["CADASTRO_RECEITAS"] --> R1_B["LIGA_CADREC_ITEMREC"]
    R1_B --> R1_C["LABRECEITA_BLOQUEADA"]
  end

  subgraph RE03["RE-03 Receitas Emitidas"]
    R3_A["UP_ORDEM_MVTO"] --> R3_B["UNIDADE_PROGRAMACAO"]
    R3_C["OB_FASES"] --> R3_D["MOVTO_RECEITA"]
    R3_C --> R3_E["OB"]
  end

  subgraph ORB07["ORB-07 Restrição Branco"]
    R7_A["OB_FASES"] --> R7_B["CADASTRO_RECEITAS"]
    R7_B --> R7_C["CLASSIFICACAO_COR"]
    R7_A --> R7_D["GERAPECASPRODUTO"]
  end

  subgraph MT02["MT-02 Montagem Terceirizados"]
    M2_A["OB"] --> M2_B["PEDPRODUCAOOB"]
    M2_B --> M2_C["OFORDENS / OFPEDIDO"]
    M2_C --> M2_D["ITENSPEDIDOGRADE"]
  end

  subgraph BNF["Produção Beneficiamento"]
    B_A["BD_BNF_PRODUCAO_FASE"] --> B_B["OB / OB_FASES"]
    B_A --> B_C["MAQUINA / OPERADOR"]
  end
```

---

## Legenda e Navegação

| Símbolo / Recurso | Significado |
| :--- | :--- |
| `[fk]` | Foreign Key formal registrada no dicionário Oracle (`schema.db`) |
| `[logical]` | Junção natural canônica sem FK formal (indexada em `core-graph.json` v2.2.0 e `oracle_catalog.py path`/`neighbors`) |
| Cartões Nível 1 | `.github/skills/oracle-schema-navigator/references/*.md` (7 cartões cobrindo os 12 domínios) |
| Catálogo offline | `.venv\Scripts\python Tools\oracle\oracle_catalog.py domains \| table \| path \| neighbors \| view` |
