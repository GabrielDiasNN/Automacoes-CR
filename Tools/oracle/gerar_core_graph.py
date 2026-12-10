"""Gera `docs/oracle-schema/core-graph.json`: subgrafo dos objetos SGTPRD citados
pelos `.sql` versionáveis do repositório, lido do catálogo local `schema.db`.

- referências: `SGTPRD.<nome>` (sem diferenciar maiúsculas, mesma regra do
  `Tools/oracle/oracle_catalog.py usage`) em cada `.sql` do índice do git (`git ls-files -c`,
  inclui arquivos staged) — `.loop-state/`, `SQL Reference/` e backups ficam de
  fora. `SGTPRD.<a>.<b>` (função de pacote, ex.: `SGTPRD.PKG.FUNC`) não conta como
  objeto: só referências simples;
- reprodutibilidade: por padrão a saída depende só do índice, logo é igual no CI
  e no checkout de outra pessoa. `--include-untracked` usa `git ls-files -co`
  (índice + não rastreados não ignorados) e serve para regenerar localmente o
  grafo do working tree que ainda vai ser commitado (antes do `git add`);
  `--check` sem a flag é o modo canônico local (exige o `schema.db`
  gitignored; o JSON embute a data de extração do catálogo, então só compara
  com o mesmo catálogo — não roda no CI);
- nós: tipo, linhas, comentário e colunas `nome:tipo` de cada objeto citado;
- arestas: FKs entre objetos citados (não expande vizinhança, ver `note`).

Nomes citados que não existem no `schema.db` saem em `unknown_references`
(drift entre o SQL do repo e o catálogo, ou catálogo desatualizado).

Uso:
    .venv/Scripts/python Tools/oracle/gerar_core_graph.py           # grava o JSON
    .venv/Scripts/python Tools/oracle/gerar_core_graph.py --check   # falha se desatualizado
    .venv/Scripts/python Tools/oracle/gerar_core_graph.py --include-untracked  # working tree ainda não adicionado ao índice
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DB = ROOT / "docs" / "oracle-schema" / "schema.db"
OUTPUT = ROOT / "docs" / "oracle-schema" / "core-graph.json"
# `(?!\.[A-Za-z_])`: `SGTPRD.PKG.FUNC` é função de pacote, não o objeto `PKG`.
SCHEMA_PREFIX_RE = re.compile(
    r"\bSGTPRD\.([A-Za-z_][A-Za-z0-9_]*)\b(?!\.[A-Za-z_])", re.IGNORECASE
)
# DDL de índice (`CREATE/DROP/ALTER [UNIQUE|BITMAP] INDEX SGTPRD.<nome>`): o nome do
# índice não é tabela/view/função em `ALL_OBJECTS` e não deve gerar falso positivo em `unknown_references`.
INDEX_DDL_RE = re.compile(
    r"\b(?:CREATE\s+(?:(?:UNIQUE|BITMAP)\s+)?|DROP\s+|ALTER\s+)INDEX\s+SGTPRD\.[A-Za-z_][A-Za-z0-9_]*\b",
    re.IGNORECASE,
)
VERSION = "2.2.0"
NOTE = (
    "Subgrafo dos objetos referenciados via SGTPRD.<nome> pelos .sql do repo -- TOPOLOGIA enriquecida "
    "(colunas 'nome:tipo', domain, domain_card, usage_count, volume_tier, edges FK e logical_edges). "
    "Para ficha completa de uma tabela, rode 'Tools/oracle/oracle_catalog.py table <NOME>' contra o catalogo "
    "completo (schema.db, gitignored, gerado por Tools/oracle/build_oracle_catalog.py). Nao expande vizinhanca "
    "de FK alem dos objetos core: um salto a partir de tabelas centrais (ex.: OB) alcanca centenas de objetos no "
    "schema real (3.6 mil tabelas). Use 'Tools/oracle/oracle_catalog.py neighbors <TABELA>' ou 'path <DE> <PARA>'. "
    "Regenerar: Tools/oracle/gerar_core_graph.py."
)

CARDS_BASE = ".github/skills/oracle-schema-navigator/references"

# Joins canônicos não-FK comprovados no SGTPRD (validados contra schema.db na geração).
# Tupla: (from_table, from_columns, to_table, to_columns, name, note)
CANONICAL_LOGICAL_EDGES: tuple[
    tuple[str, tuple[str, ...], str, tuple[str, ...], str, str], ...
] = (
    (
        "OB_FASES",
        ("NUMERO_OB",),
        "OB",
        ("NUMERO_OB",),
        "fase_para_ob",
        "Fases produtivas da OB",
    ),
    (
        "OB_PRODUTO",
        ("NUMERO_OB",),
        "OB",
        ("NUMERO_OB",),
        "produto_para_ob",
        "Resumo de produto acabado da OB",
    ),
    (
        "OB_FASES",
        ("CODIGO_FASE",),
        "FASES_FLUXO",
        ("CODIGO_FASE",),
        "fase_ob_para_cadastro_fase",
        "Descrição da fase (DESCRICAO_FASE)",
    ),
    (
        "OB_FASES",
        ("NUMERO_MAQUINA",),
        "MAQUINA",
        ("NUMERO_MAQUINA",),
        "fase_ob_para_maquina",
        "Máquina da fase produtiva",
    ),
    (
        "OB_FASES",
        ("NUMEROORDEMMOVIMENTO",),
        "MOVTO_RECEITA",
        ("NUMEROORDEM",),
        "fase_ob_para_receita",
        "Join de fase com movimentação de receita (nomes diferentes)",
    ),
    (
        "UP_ORDEM_MVTO",
        ("NUMEROORDEMREAL",),
        "OB",
        ("NUMERO_OB",),
        "up_movimento_para_ob",
        "Liga Unidade de Programação (UP) à OB",
    ),
    (
        "PEDPRODUCAOOB",
        ("NUMEROOB",),
        "OB",
        ("NUMERO_OB",),
        "ped_producao_ob_para_ob",
        "Liga OB ao Pedido de Produção (NUMEROOB sem underline)",
    ),
    (
        "OFPEDIDO",
        ("NUMEROOF", "NIVEL", "REDUZIDO"),
        "OFORDENS",
        ("NUMEROOF", "NIVEL", "REDUZIDO"),
        "of_pedido_para_of_ordens",
        "Alocação da OF no pedido comercial",
    ),
    (
        "GERAPECADESTINOOB",
        ("IDPECASPRODUTO",),
        "GERAPECAORIGEMOB",
        ("IDPECASPRODUTO",),
        "genealogia_ob_pai_para_filha",
        "Rastreabilidade física de reprocesso OB pai -> OB filha",
    ),
    (
        "GERAPECAROMSAIDA",
        ("NUMERO_ROMANEIO_SAID",),
        "ROMANEIO",
        ("NUMERO_ROMANEIO",),
        "peca_romaneio_para_capa_romaneio",
        "Alocação física da peça na capa do romaneio de saída",
    ),
    (
        "OB_FASES",
        ("DESTINO_RECEITA",),
        "DESTINO",
        ("DESTINO",),
        "fase_ob_para_destino",
        "Classificação de destino da fase (produção/reprocesso/limpeza)",
    ),
    (
        "DESTINO",
        ("CODIGO_GRUPO",),
        "GRUPO_DESTINO",
        ("CODIGO_GRUPO",),
        "destino_para_grupo_destino",
        "Agrupamento de destinos (TIPO_DESTINO=1 indica reprocesso)",
    ),
    (
        "OB_FASES",
        ("NUMERO_OB", "SEQUENCIA"),
        "LAB_SOLIC",
        ("NUMERO_DOCUMENTO", "SEQUENCIA_FASE"),
        "fase_ob_para_solicitacao_lab",
        "Solicitação de teste laboratorial da fase",
    ),
    (
        "PARADAS_MAQUINA",
        ("SETOR", "CODIGO_PARADA"),
        "MOTIVOS_PARADAS",
        ("SETOR", "CODIGO_PARADA"),
        "parada_para_motivo_parada",
        "Descrição e tempo padrão do motivo de parada",
    ),
    (
        "BD_BNF_PRODUCAO_FASE",
        ("OPERADOR_FINAL",),
        "OPERADOR",
        ("CODIGO",),
        "prod_fase_para_operador",
        "Operador responsável pelo encerramento da fase",
    ),
    (
        "BD_BNF_PRODUCAO_FASE",
        ("NUMERO_MAQUINA",),
        "MAQUINA",
        ("NUMERO_MAQUINA",),
        "prod_fase_para_maquina",
        "Máquina registrada no fato de produção de beneficiamento",
    ),
    (
        "OB",
        ("CODIGO_REDUZIDO",),
        "BD_BAS_MASCPRODACAB",
        ("CODIGO_REDUZIDO",),
        "ob_para_mascara_produto",
        "Decodificação de artigo/cor/código alternativo da OB",
    ),
    (
        "GERAPECASPRODUTO",
        ("CODIGO_REDUZIDO_PROD",),
        "BD_BAS_MASCPRODACAB",
        ("CODIGO_REDUZIDO",),
        "peca_para_mascara_produto",
        "Decodificação de artigo/cor/código alternativo da peça",
    ),
)

_EXACT_DOMAIN_MAP: dict[str, tuple[str, str]] = {
    # Produção / Beneficiamento
    "OB": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "OB_FASES": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "OB_PRODUTO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FASES_FLUXO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "DESTINO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_DESTINO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "OB_REPROCESSO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "LOG_OBFASES": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_FASES": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_FLUXO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_FLUXO_FASES": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FLUXO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FLUXOGRUPO": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FLUXO_FASES": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FLUXO_FASE_MAQUINAS": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "PROCESSO_INDUSTRIAL": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "PKGBENF0001": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "RELACAO_BANHO_EP": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "PTS_CONTROLE": ("beneficiamento_ob", f"{CARDS_BASE}/beneficiamento-ob.md"),
    # Programação / UP
    "UNIDADE_PROGRAMACAO": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "UNIDADE_PROGR_PROD": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "UP_ORDEM_MVTO": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "MAQUINA": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_MAQUINAS": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "GRUPO_FLUXO_MAQUINAS": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "MOVIMENTO_MAQUINA": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "TIPOSMAQUINAS": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "FAMILIA_MAQUINA": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "VW_PI_CENGA04_CARGAMAQ": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "OPERADOR": ("programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "TABELA_PRD_TURNOS": (
        "programacao_up",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "CALSEMANATURNO": (
        "programacao_up",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    # Peças / Genealogia
    "GERASTPECAPRODUTO": (
        "pecas_genealogia",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "LOTES_PRODUTO": ("pecas_genealogia", f"{CARDS_BASE}/pecas-genealogia-entrada.md"),
    # Entrada / NF / Facção
    "GERAPECANOTAENTRADA": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "LOTE_ITENS_NOTA_ENTR": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "MESTRE_NOTA_ENTRADA": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "ITENS_NOTA_ENTRADA": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "UNIDADE_FABRIL": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "VW_F7_PRD_PROD_EXTERNA": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "TERCORDEMSERVICO": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "TERCITENSORDEMSERV": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    "TERCITEMORDESERVOBFA": (
        "entrada_nf_faccao",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    # Comercial / Pedidos
    "PEDIDOCOMERCIAL": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "ITENSPEDIDOCOMERCIAL": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "ITENSPEDIDOGRADE": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "ITENSPEDIDOQTDES": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "OFORDENS": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "OFPEDIDO": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "OFITENS": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "PEDPRODUCAO": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "PEDPRODUCAOOB": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "GERAPECAPEDCOMERCIAL": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "LINHAPRODUTOCOMERCIA": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "COLECOES": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "TB_ESP_TABPRECO_TOTVS": (
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    # Expedição / Faturamento
    "ROMANEIO": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "PRODUTO_ROMANEIO": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "GERAPECAROMSAIDA": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "PECAS_ROMANEIO_SAIDA": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "NOTAFISCALCAPA": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "NOTAFISCALITENS": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "TIPO_ACONDICIONAMENT": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "TTIPOACONITEMESTO": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "GRUPO_ACONDICIONAM": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "EMBALAGENS": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "NATUREZA_OPERACAO": (
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    # Qualidade / Laboratório / Receitas
    "MOVTO_RECEITA": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "CADASTRO_RECEITAS": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "ITENS_CADASTRO_RECEI": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "LIGA_CADREC_ITEMREC": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "LABRECEITA_BLOQUEADA": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "LAB_SOLIC": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "LAB_SOLIC_LAUDOS": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "ITEM_TESTE": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "OB_QUALIDADE": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "CLASSIFICACAO_COR": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "COR_FINALIDADE": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "TIPO_FINALIDADE_FIO": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "COR": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "COR_FAMILIA": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "GRUPO_DEFEITO_QUALID": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "TIPO_DEFEITO_QUALIDA": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "LIGACAO_COLORMASTER": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "RECEITAS_ALTERAR": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "RECEITA_VARIAVEL": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    "REC_VARIAVEL_MESTRE": (
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    # Estoque / Químicos / Compras
    "ITENS_ESTOQUE": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ITENS_COMPLEMENTO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ITENS_COMPLEMENTO_FI": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ITENS_DESCENDENCIA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GRUPO_PRODUTO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GRUPO_INSUMO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "SUBGRUPO_INSUMO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CLASSE_INSUMO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "LINHA_PRODUTO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "TCLI_ITENS_TOTVS": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "MASCARAS": ("estoque_quimicos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    "MASCARA_TIPO_INSUMO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "PESSOASFJ": ("estoque_quimicos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    "PESSOASFJ_FILIAIS": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "UNIDADE_MEDIDA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "FILIAIS": ("estoque_quimicos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    "BOX": ("estoque_quimicos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    "DEPOTIPOITEM": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "TIPO_MOVIMENTO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "MOVIMENTACAO_VALOR": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "FECHAMENTO_VALOR": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GERAMOVIMENTOESTOQUE": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GERASALDOESTOQUE": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GERAATRIBUTOESTOQUE": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GERAREQUESTOITEMNOTA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "GERAREQUESTOTIPO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ESTOQUE_FILIAIS": (
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "REQUISICAO": ("estoque_quimicos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    "AR_ESTOQUE_QUIMICO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "VW_ESTO_SALDO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "ENTREGAS_PEDIDO_COMP": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "ITENS_PEDIDO_COMPRA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "PEDIDO_COMPRA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "CUSTMOVICONSUMOQUIM": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "SUPRCONTITEM": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "SUPRCONTITEMENTR": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "SUPRCONTRATO": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "SUPRTIPOOPERNATUREZA": (
        "estoque_quimicos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    # Malharia
    "ORDEM_PRODUCAO_MALHA": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "GERAPECAORDEMMALHA": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "GERAPECACRU": ("malharia", f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md"),
    "FICHA_MALHA": ("malharia", f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md"),
    "FICHA_RETILINEA": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "FIOS_FICHA_MALHARIA_": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "QUEBRA_AGULHA_MALHAR": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "AGULHAS": ("malharia", f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md"),
    "TB_ESP_PROD_TEOR_MAL": (
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    # Fiação
    "ORDEM_PRODUCAO_FIACA": (
        "fiacao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "LPM_TECELAGEM": ("fiacao", f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md"),
    "LOTES_FIO_PRODUTO": (
        "fiacao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    # Engenharia / Manutenção
    "PARADAS_MAQUINA": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "MOTIVOS_PARADAS": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "ORDEMMANUTENCAO": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "MANUTENCAO": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "MANUTENCAO_MAQUINA": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "MAN_CALENDARIO": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "VARIANTE_DESENHO": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ENGEITEMARTIGOCRU": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "PESO_PADRAO_PECA": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "VW_ESP_PESO_PADRAO": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "COMPOSICAO_FIBRAS": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "COMPOSICAO_ITEM": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "ESPECIFICACAO_PRODUT": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CRISTAL": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CUSTO_PRODUCAO_QUANT": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CUSTO_PRODUCAO_VALOR": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CUSTO_PROD_MPGGF_QT": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "CUSTO_PROD_MPGGF_VL": (
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    # DW / Fatos
    "BD_BNF_PRODUCAO_FASE": ("dw_fatos", f"{CARDS_BASE}/beneficiamento-ob.md"),
    "BD_FAT_FATURAMENTO": (
        "dw_fatos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    "BD_PRD_PARADAS_MAQ": (
        "dw_fatos",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    "BD_BAS_MASCPRODACAB": (
        "dw_fatos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    "BD_PRD_MOVPROD": ("dw_fatos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
}


_PREFIX_DOMAIN_RULES: tuple[tuple[tuple[str, ...], str, str], ...] = (
    (("BD_BNF_",), "dw_fatos", f"{CARDS_BASE}/beneficiamento-ob.md"),
    (("BD_FAT_",), "dw_fatos", f"{CARDS_BASE}/comercial-expedicao-faturamento.md"),
    (("BD_",), "dw_fatos", f"{CARDS_BASE}/estoque-cadastros-engenharia.md"),
    (
        ("OB_", "BEN", "VW_BNF_", "VW_PI_CBPAP"),
        "beneficiamento_ob",
        f"{CARDS_BASE}/beneficiamento-ob.md",
    ),
    (("UP_",), "programacao_up", f"{CARDS_BASE}/beneficiamento-ob.md"),
    (
        ("GERAPECAROM", "ROMANEIO", "NOTAFISCAL", "VW_PI_CFATC"),
        "expedicao_faturamento",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    (
        ("GERAPECA", "PECAS_"),
        "pecas_genealogia",
        f"{CARDS_BASE}/pecas-genealogia-entrada.md",
    ),
    (
        ("COML_", "ITENSPEDIDO", "PEDIDOCOM", "VW_PI_CCMLC", "VW_ESP_OB"),
        "comercial_pedidos",
        f"{CARDS_BASE}/comercial-expedicao-faturamento.md",
    ),
    (
        ("LAB", "VW_LAC_", "VW_EXC_"),
        "qualidade_lab_receitas",
        f"{CARDS_BASE}/qualidade-laboratorio-receitas.md",
    ),
    (
        ("ENG_", "ENGEITEMESTO"),
        "engenharia_manutencao",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    (
        ("MALH", "TCLI_META_MALH"),
        "malharia",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    (
        ("FIAC", "FIO", "TCLI_META_FIAC"),
        "fiacao",
        f"{CARDS_BASE}/malharia-fiacao-manutencao-quimicos.md",
    ),
    (
        ("ESTOQUE", "GERAMOVI", "FECHAMENTO_ESTOQUE", "DEPOSITO"),
        "estoque_quimicos",
        f"{CARDS_BASE}/estoque-cadastros-engenharia.md",
    ),
    (
        ("XX2_ENUM", "VW_ENU_", "FNC_", "OPTSTRAGGR"),
        "outros",
        f"{CARDS_BASE}/datas-enums-views-armadilhas.md",
    ),
)

_VOLUME_TIERS: tuple[tuple[int, str], ...] = (
    (10_000_000, "massiva"),
    (1_000_000, "grande"),
    (100_000, "media"),
)


def _classify_domain(name: str) -> tuple[str, str | None]:
    if name in _EXACT_DOMAIN_MAP:
        return _EXACT_DOMAIN_MAP[name]
    for prefixes, domain, card in _PREFIX_DOMAIN_RULES:
        if name.startswith(prefixes):
            return (domain, card)
    return ("outros", None)


def _volume_tier(obj_type: str, num_rows: int | None) -> str:
    type_tiers = {"VIEW": "view", "FUNCTION": "func", "PACKAGE": "func"}
    if obj_type in type_tiers:
        return type_tiers[obj_type]
    if num_rows is None:
        return "desconhecido"
    for threshold, label in _VOLUME_TIERS:
        if num_rows >= threshold:
            return label
    return "pequena"


def repo_sql_files(include_untracked: bool = False) -> list[str]:
    """`.sql` do índice do git (`-c`), em caminho relativo com `/`.

    Com `include_untracked`, usa `-co --exclude-standard` (também os não
    rastreados e não ignorados).
    """
    flags = ["-co", "--exclude-standard"] if include_untracked else ["-c"]
    out = subprocess.run(
        ["git", "ls-files", *flags, "-z", "--", "*.sql"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return sorted(p for p in out.split("\0") if p and (ROOT / p).is_file())


def _strip_sql_comments(text: str) -> str:
    """Remove `-- ...` e `/* ... */` fora de literais '...' (escape '' do Oracle).

    Percorre o texto uma única vez: literais são preservados na saída, cada
    comentário vira um espaço e as quebras de linha são mantidas.

    Limitação conhecida: o quoting alternativo do Oracle (`q'[...]'`) não é
    reconhecido; um `--` ou `'` dentro dele pode mascarar referências da mesma
    linha. Nenhum .sql versionado usa `q'`.
    """
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "'":
            j = i + 1
            while j < n:
                if text[j] == "'":
                    if j + 1 < n and text[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            out.append(text[i : j + 1])
            i = j + 1
        elif text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j == -1 else j
            out.append(" ")
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            end = n if j == -1 else j + 2
            out.append(" " + "\n" * text.count("\n", i, end))
            i = end
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def references(files: list[str]) -> dict[str, set[str]]:
    refs: dict[str, set[str]] = {}
    for rel in files:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="replace")
        # Remove comentários e DDL de índices para evitar falsos positivos de
        # objetos comentados/desativados em `unknown_references`.
        cleaned = _strip_sql_comments(text)
        cleaned = INDEX_DDL_RE.sub("", cleaned)
        found = {m.upper() for m in SCHEMA_PREFIX_RE.findall(cleaned)}
        if found:
            refs[rel] = found
    return refs


def _node(conn: sqlite3.Connection, name: str, usage_count: int) -> dict[str, Any]:
    row = conn.execute(
        "SELECT object_type, num_rows, comment FROM objects WHERE object_name = ?",
        (name,),
    ).fetchone()
    obj_type = str(row[0])
    num_rows = row[1]
    domain, domain_card = _classify_domain(name)
    node: dict[str, Any] = {
        "id": name,
        "type": obj_type,
        "domain": domain,
        "usage_count": usage_count,
        "volume_tier": _volume_tier(obj_type, num_rows),
    }
    if domain_card:
        node["domain_card"] = domain_card
    if num_rows is not None:
        node["num_rows"] = num_rows
    if row[2]:
        node["description"] = row[2]
    node["columns"] = [
        f"{col}:{dtype}"
        for col, dtype in conn.execute(
            "SELECT column_name, data_type FROM columns WHERE table_name = ? ORDER BY position",
            (name,),
        )
    ]
    return node


def _logical_edges(conn: sqlite3.Connection, core: set[str]) -> list[dict[str, Any]]:
    """Emite joins canônicos não-FK validados contra `schema.db` (tabelas e colunas reais)."""
    cols_cache: dict[str, set[str]] = {}

    def _table_cols(table: str) -> set[str]:
        if table not in cols_cache:
            cols_cache[table] = {
                c
                for (c,) in conn.execute(
                    "SELECT column_name FROM columns WHERE table_name = ?",
                    (table,),
                )
            }
        return cols_cache[table]

    valid: list[dict[str, Any]] = []
    for src, scols, dst, dcols, name, note in CANONICAL_LOGICAL_EDGES:
        if len(scols) != len(dcols):
            print(
                f"AVISO: aresta canonica '{name}' ignorada: colunas de origem e destino com tamanhos diferentes.",
                file=sys.stderr,
            )
            continue
        if src not in core or dst not in core:
            continue
        if not all(c in _table_cols(src) for c in scols):
            continue
        if not all(c in _table_cols(dst) for c in dcols):
            continue
        valid.append(
            {
                "from": src,
                "from_columns": list(scols),
                "to": dst,
                "to_columns": list(dcols),
                "name": name,
                "note": note,
            }
        )
    return valid


def _edges(conn: sqlite3.Connection, core: set[str]) -> list[dict[str, Any]]:
    edges: list[dict[str, Any]] = []
    rows = conn.execute(
        "SELECT c.table_name, r.table_name, c.constraint_name FROM constraints c "
        "JOIN constraints r ON r.constraint_name = c.ref_constraint_name "
        "WHERE c.constraint_type = 'R' ORDER BY c.table_name, c.constraint_name"
    )
    for src, dst, fk in rows:
        if src in core and dst in core:
            cols = [
                c
                for (c,) in conn.execute(
                    "SELECT column_name FROM constraint_columns WHERE constraint_name = ? "
                    "AND table_name = ? ORDER BY position",
                    (fk, src),
                )
            ]
            edges.append({"from": src, "to": dst, "fk_name": fk, "columns": cols})
    return edges


def _totals(conn: sqlite3.Connection) -> dict[str, int]:
    def count(sql: str) -> int:
        return int(conn.execute(sql).fetchone()[0])

    return {
        "total_objects": count("SELECT COUNT(*) FROM objects"),
        "total_tables": count(
            "SELECT COUNT(*) FROM objects WHERE object_type = 'TABLE'"
        ),
        "total_columns": count("SELECT COUNT(*) FROM columns"),
        "total_constraints": count("SELECT COUNT(*) FROM constraints"),
        "total_indexes": count("SELECT COUNT(*) FROM indexes"),
    }


def _meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return str(row[0]) if row else None


def build(conn: sqlite3.Connection, refs: dict[str, set[str]]) -> dict[str, Any]:
    known = {name for (name,) in conn.execute("SELECT object_name FROM objects")}
    core = set().union(*refs.values()) & known if refs else set()
    unknown = {
        rel: sorted(names - known) for rel, names in refs.items() if names - known
    }
    usage_counts: dict[str, int] = {}
    for names in refs.values():
        for obj in names & known:
            usage_counts[obj] = usage_counts.get(obj, 0) + 1
    edges = _edges(conn, core)
    logical_edges = _logical_edges(conn, core)
    return {
        "schema": "SGTPRD",
        "generated_from": "docs/oracle-schema/schema.db (Tools/oracle/build_oracle_catalog.py) + .sql versionaveis do repo",
        "catalog_extracted_at": _meta(conn, "extracted_at"),
        "version": VERSION,
        "note": NOTE,
        "real_schema_totals": _totals(conn),
        "stats": {
            "sql_files_with_refs": len(refs),
            "core_objects": len(core),
            "fk_edges_among_core_objects": len(edges),
            "logical_edges_among_core_objects": len(logical_edges),
            "unknown_references": sum(len(v) for v in unknown.values()),
        },
        "referenced_by_file": {
            rel: sorted(names & known) for rel, names in sorted(refs.items())
        },
        "unknown_references": unknown,
        "nodes": [
            _node(conn, name, usage_counts.get(name, 0)) for name in sorted(core)
        ],
        "edges": edges,
        "logical_edges": logical_edges,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="Falha se o JSON estiver desatualizado"
    )
    parser.add_argument(
        "--include-untracked",
        action="store_true",
        help="Inclui .sql nao rastreados (git ls-files -co); so para regenerar local",
    )
    args = parser.parse_args(argv)
    if not SCHEMA_DB.is_file():
        print(
            f"schema.db ausente: rode Tools/oracle/build_oracle_catalog.py ({SCHEMA_DB})",
            file=sys.stderr,
        )
        return 2
    conn = sqlite3.connect(f"file:{SCHEMA_DB.as_posix()}?mode=ro", uri=True)
    try:
        graph = build(conn, references(repo_sql_files(args.include_untracked)))
    finally:
        conn.close()
    text = json.dumps(graph, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.is_file() else ""
        if current != text:
            print(
                "core-graph.json desatualizado: rode Tools/oracle/gerar_core_graph.py",
                file=sys.stderr,
            )
            return 1
        print("core-graph.json em dia.")
        return 0
    OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    stats = graph["stats"]
    print(
        f"core-graph.json gerado em {datetime.now():%H:%M:%S}: {stats['core_objects']} objetos, "
        f"{stats['fk_edges_among_core_objects']} FKs, {stats['logical_edges_among_core_objects']} logical_edges, "
        f"{stats['sql_files_with_refs']} arquivos, {stats['unknown_references']} referencias desconhecidas."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
