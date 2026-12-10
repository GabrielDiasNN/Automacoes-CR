"""Testes unitários de `gerar_core_graph.py` e `oracle_catalog.py` (core-graph v2.2.0)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pytest
from tests.carregadores_modulos import (
    acessar_privado as _priv,
    carregar_tool_oracle as _carregar,
)

gcg = _carregar("gerar_core_graph")
oc = _carregar("oracle_catalog")

_classify_domain = _priv(gcg, "_classify_domain")
_volume_tier = _priv(gcg, "_volume_tier")
_logical_edges = _priv(gcg, "_logical_edges")
_build_adjacency = _priv(oc, "_build_adjacency")
_bfs_path = _priv(oc, "_bfs_path")

pytestmark = pytest.mark.unitario


def _mini_schema_db(path: Path) -> Any:
    conn = gcg.sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE objects (
            object_name TEXT PRIMARY KEY,
            object_type TEXT,
            status TEXT,
            num_rows INTEGER,
            comment TEXT
        );
        CREATE TABLE columns (
            table_name TEXT,
            column_name TEXT,
            data_type TEXT,
            data_length INTEGER,
            data_precision INTEGER,
            data_scale INTEGER,
            nullable INTEGER,
            is_virtual INTEGER,
            position INTEGER,
            comment TEXT
        );
        CREATE TABLE constraints (
            constraint_name TEXT,
            table_name TEXT,
            constraint_type TEXT,
            ref_constraint_name TEXT,
            ref_table TEXT
        );
        CREATE TABLE constraint_columns (
            constraint_name TEXT,
            table_name TEXT,
            column_name TEXT,
            position INTEGER
        );
        CREATE TABLE indexes (
            index_name TEXT,
            table_name TEXT,
            uniqueness TEXT
        );
        CREATE TABLE index_columns (
            index_name TEXT,
            column_name TEXT,
            position INTEGER
        );
        INSERT INTO meta VALUES ('owner', 'SGTPRD'), ('extracted_at', '2026-12-10T10:00:00');
        INSERT INTO objects VALUES
            ('OB', 'TABLE', 'VALID', 185060, 'Ordens de beneficiamento'),
            ('OB_FASES', 'TABLE', 'VALID', 1300000, 'Fases da OB'),
            ('MOVTO_RECEITA', 'TABLE', 'VALID', 1350000, 'Receitas'),
            ('FASES_FLUXO', 'TABLE', 'VALID', 38, 'Cadastro de fases');
        INSERT INTO columns VALUES
            ('OB', 'NUMERO_OB', 'NUMBER', 22, 10, 0, 0, 0, 1, NULL),
            ('OB', 'CODIGO_REDUZIDO', 'NUMBER', 22, 10, 0, 1, 0, 2, NULL),
            ('OB_FASES', 'NUMERO_OB', 'NUMBER', 22, 10, 0, 0, 0, 1, NULL),
            ('OB_FASES', 'NUMEROORDEMMOVIMENTO', 'NUMBER', 22, 10, 0, 1, 0, 2, NULL),
            ('OB_FASES', 'CODIGO_FASE', 'NUMBER', 22, 10, 0, 1, 0, 3, NULL),
            ('MOVTO_RECEITA', 'NUMEROORDEM', 'NUMBER', 22, 10, 0, 0, 0, 1, NULL),
            ('FASES_FLUXO', 'CODIGO_FASE', 'NUMBER', 22, 10, 0, 0, 0, 1, NULL);
        INSERT INTO constraints VALUES
            ('FK_OB_FASES_FASE', 'OB_FASES', 'R', 'PK_FASES', 'FASES_FLUXO');
        INSERT INTO constraint_columns VALUES
            ('FK_OB_FASES_FASE', 'OB_FASES', 'CODIGO_FASE', 1);
        """)
    conn.commit()
    return conn


def test_classify_domain_e_volume_tier() -> None:
    dom_ob, card_ob = _classify_domain("OB")
    assert dom_ob == "beneficiamento_ob"
    assert card_ob is not None and card_ob.endswith("beneficiamento-ob.md")

    dom_rom, card_rom = _classify_domain("ROMANEIO")
    assert dom_rom == "expedicao_faturamento"
    assert card_rom is not None and card_rom.endswith(
        "comercial-expedicao-faturamento.md"
    )

    dom_man, card_man = _classify_domain("MANUTENCAO")
    assert dom_man == "engenharia_manutencao"
    assert card_man is not None and card_man.endswith(
        "malharia-fiacao-manutencao-quimicos.md"
    )

    dom_enum, card_enum = _classify_domain("XX2_ENUMITEM")
    assert dom_enum == "outros"
    assert card_enum is not None and card_enum.endswith(
        "datas-enums-views-armadilhas.md"
    )

    assert _volume_tier("VIEW", None) == "view"
    assert _volume_tier("FUNCTION", None) == "func"
    assert _volume_tier("TABLE", 15_000_000) == "massiva"
    assert _volume_tier("TABLE", 2_000_000) == "grande"
    assert _volume_tier("TABLE", 185_000) == "media"
    assert _volume_tier("TABLE", 500) == "pequena"
    assert _volume_tier("TABLE", None) == "desconhecido"


def test_references_ignora_comentarios_e_index_ddl(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(gcg, "ROOT", tmp_path)
    sql = tmp_path / "proposta.sql"
    sql.write_text(
        """/* Bloco: SGTPRD.OBJ_COMENTADO_BLOCO */
-- CREATE OR REPLACE VIEW SGTPRD.VW_COMENTADA AS
CREATE UNIQUE INDEX SGTPRD.IDX_FAKE ON SGTPRD.OB (NUMERO_OB);
-- DROP INDEX SGTPRD.IDX_FAKE;
SELECT 1 FROM SGTPRD.OB_FASES;
""",
        encoding="utf-8",
    )
    refs = gcg.references(["proposta.sql"])
    assert refs == {"proposta.sql": {"OB", "OB_FASES"}}


def test_logical_edges_valida_colunas_no_schema(tmp_path: Path) -> None:
    db_path = tmp_path / "schema.db"
    conn = _mini_schema_db(db_path)
    try:
        edges = _logical_edges(conn, {"OB", "OB_FASES", "MOVTO_RECEITA"})
        names = {e["name"] for e in edges}
        assert "fase_para_ob" in names
        assert "fase_ob_para_receita" in names
        # Arestas cujas tabelas não estão em `core` não entram
        assert "ped_producao_ob_para_ob" not in names
    finally:
        conn.close()


def test_oracle_catalog_domains_table_path_neighbors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "schema.db"
    cg_path = tmp_path / "core-graph.json"
    conn = _mini_schema_db(db_path)
    try:
        graph = gcg.build(
            conn,
            {"q1.sql": {"OB", "OB_FASES", "MOVTO_RECEITA", "FASES_FLUXO"}},
        )
    finally:
        conn.close()
    cg_path.write_text(json.dumps(graph, ensure_ascii=False), encoding="utf-8")

    monkeypatch.setattr(oc, "CATALOG_PATH", db_path)
    monkeypatch.setattr(oc, "CORE_GRAPH_PATH", cg_path)

    # 1. domains
    assert oc.cmd_domains(argparse.Namespace()) == 0
    out_domains = capsys.readouterr().out
    assert "beneficiamento_ob" in out_domains
    assert "beneficiamento-ob.md" in out_domains

    # 2. table com cabeçalho enriquecido
    assert oc.cmd_table(argparse.Namespace(name="OB")) == 0
    out_table = capsys.readouterr().out
    assert "Contexto: domain=beneficiamento_ob | tier=media | usage=1" in out_table
    assert "Logical joins:" in out_table
    assert "OB_FASES" in out_table

    # 3. path OB -> MOVTO_RECEITA usando [logical]
    assert (
        oc.cmd_path(argparse.Namespace(de="OB", para="MOVTO_RECEITA", max_depth=6)) == 0
    )
    out_path = capsys.readouterr().out
    assert "Caminho (2 salto(s)):" in out_path
    assert "[logical] via fase_para_ob" in out_path
    assert "[logical] via fase_ob_para_receita" in out_path

    # 4. neighbors OB_FASES mistura [fk] e [logical]
    assert oc.cmd_neighbors(argparse.Namespace(table="OB_FASES", depth=1)) == 0
    out_nb = capsys.readouterr().out
    assert "[fk] via FK_OB_FASES_FASE" in out_nb
    assert "[logical] via fase_para_ob" in out_nb
    assert "[logical] via fase_ob_para_receita" in out_nb
