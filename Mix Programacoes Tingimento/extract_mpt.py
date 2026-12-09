"""Extrator Oracle da automação Mix Programações Tingimento (MPT-09).

Executa ``queries/mix_programacoes.sql`` (somente leitura) com binds ``:dt_inicio``
e ``:dt_fim`` para a semana ISO resolvida, deduplica/agrega via ``mpt.rules`` e grava
``mpt_result.json`` atomicamente (UTF-8 sem BOM).
"""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "lib" / "python"))
sys.path.insert(0, str(SCRIPT_DIR))

from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from mpt.rules import (  # noqa: E402
    MixSummary,
    WeekWindow,
    build_mix_summary,
    deduplicate_rows,
    resolve_iso_week_window,
)
from mpt.state import write_json_atomic  # noqa: E402
from oracle_extract import (  # noqa: E402
    OracleCredentials,
    classify_oracle_exit_code,
    fetch_all,
    init_thick_mode,
    resolve_oracle_credentials,
    serialize_rows,
)
from oracle_retry import CircuitBreakerError, make_oracle_retry  # noqa: E402

ensure_utf8_streams()

log = make_logger("MPT-EXTRACT")
_oracle_retry = make_oracle_retry()

SQL_FILE = SCRIPT_DIR / "queries" / "mix_programacoes.sql"
RESULT_FILE = SCRIPT_DIR / "mpt_result.json"
_COMPACT_ITEM_FIELDS: tuple[str, ...] = (
    "NRPEDIDO",
    "ITEMPEDIDO",
    "PEDIDOCLIENTE",
    "DATAEMISSAO",
    "FLUXO",
    "QTDEPADRAO",
    "PROCESSO",
    "TIPOPEDIDO",
    "ORIGEM_PROGRAMACAO",
)


@_oracle_retry
def _fetch(
    creds: OracleCredentials,
    sql: str,
    exec_id: str,
    params: dict[str, Any],
) -> tuple[list[str], list[Any]]:
    return fetch_all(
        creds,
        sql,
        exec_id,
        log,
        batch_size=2000,
        params=params,
        automacao="Mix Programacoes Tingimento",
    )


def _extrair_linhas_oracle(
    exec_id: str,
    window: WeekWindow,
) -> tuple[list[dict[str, Any]], int]:
    try:
        sql = SQL_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        log(f"Falha ao ler arquivo SQL ({SQL_FILE.name}): {exc}", "ERRO", exec_id)
        return [], 5
    creds = resolve_oracle_credentials(log, exec_id)
    if creds is None:
        return [], 5

    dt_inicio = datetime(
        window.start_date.year, window.start_date.month, window.start_date.day
    )
    dt_fim = datetime(
        window.end_exclusive_date.year,
        window.end_exclusive_date.month,
        window.end_exclusive_date.day,
    )
    try:
        init_thick_mode(creds, log, exec_id)
        cols, rows = _fetch(
            creds,
            sql,
            exec_id,
            {"dt_inicio": dt_inicio, "dt_fim": dt_fim},
        )
        return serialize_rows(cols, rows), 0
    except CircuitBreakerError as exc:
        log(f"Circuit breaker Oracle aberto: {exc}", "ERRO", exec_id)
        return [], 3
    except Exception as exc:  # pylint: disable=broad-except
        code = classify_oracle_exit_code(exc)
        log(f"Falha na extracao Oracle (exit={code}): {exc}", "ERRO", exec_id)
        return [], code


def _serialize_programacoes(
    items: Sequence[Any],
) -> list[dict[str, Any]]:
    return [
        {
            "programacao": item.programacao,
            "data_emissao": item.data_emissao.isoformat(),
            "data_emissao_str": item.data_emissao_str,
            "kg": item.kg,
            "origem": item.origem,
        }
        for item in items
    ]


def _serialize_compact_items(rows: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    unique_rows, _ = deduplicate_rows(rows)
    return [
        {field: row.get(field) for field in _COMPACT_ITEM_FIELDS} for row in unique_rows
    ]


def _serialize_summary(
    agora: datetime,
    summary: MixSummary,
    raw_count: int,
    compact_items: list[dict[str, Any]],
) -> dict[str, Any]:
    w = summary.window
    return {
        "schema_version": "1.2",
        "automation_id": "MPT-09",
        "generated_at": agora.isoformat(timespec="seconds"),
        "week": {
            "iso_year": w.iso_year,
            "iso_week": w.iso_week,
            "week_key": w.week_key,
            "start_date": w.start_date.isoformat(),
            "end_date": w.end_date.isoformat(),
            "end_exclusive_date": w.end_exclusive_date.isoformat(),
            "period_label": w.period_label,
        },
        "total_kg": summary.total_kg,
        "total_matriz_kg": summary.total_matriz_kg,
        "total_clientes_kg": summary.total_clientes_kg,
        "total_registros": summary.total_registros,
        "total_programacoes": summary.total_programacoes,
        "duplicated_items_dropped": summary.duplicated_items_dropped,
        "caption": summary.caption,
        "fluxos": [
            {"label": f.label, "kg": f.kg, "pct": f.pct} for f in summary.fluxos
        ],
        "processos": [
            {"label": p.label, "kg": p.kg, "pct": p.pct} for p in summary.processos
        ],
        "programacoes": _serialize_programacoes(summary.programacoes),
        "programacoes_matriz": _serialize_programacoes(summary.programacoes_matriz),
        "programacoes_clientes": _serialize_programacoes(summary.programacoes_clientes),
        "items": compact_items,
        "record_counts": {
            "read": raw_count,
            "validated": summary.total_registros,
            "rejected": summary.duplicated_items_dropped,
            "qualified": summary.total_programacoes,
            "notified": 0,
        },
    }


def executar_extracao(
    agora: datetime,
    exec_id: str,
    *,
    week_str: str | None = None,
) -> int:
    """Resolve a janela semanal ISO, extrai Oracle e grava ``mpt_result.json``."""
    try:
        window = resolve_iso_week_window(ref_date=agora, iso_week_str=week_str)
    except ValueError as exc:
        log(f"Semana ISO invalida: {exc}", "ERRO", exec_id)
        return 5

    log(
        "Iniciando extracao MPT-09 | "
        f"semana={window.week_key} | periodo={window.period_label} | "
        f"janela_sql={window.start_date.isoformat()}..{window.end_exclusive_date.isoformat()}",
        "INFO",
        exec_id,
    )

    raw_rows, err_code = _extrair_linhas_oracle(exec_id, window)
    if err_code:
        return err_code

    summary = build_mix_summary(raw_rows, window)
    compact_items = _serialize_compact_items(raw_rows)
    snapshot = _serialize_summary(agora, summary, len(raw_rows), compact_items)
    try:
        write_json_atomic(RESULT_FILE, snapshot)
    except OSError as exc:
        log(f"Falha ao gravar {RESULT_FILE.name}: {exc}", "ERRO", exec_id)
        return 5

    log(
        f"Extracao MPT-09 concluida: registros={summary.total_registros} | "
        f"duplicados_descartados={summary.duplicated_items_dropped} | "
        f"programacoes={summary.total_programacoes} | total_kg={summary.total_kg:.2f}",
        "INFO",
        exec_id,
    )
    return 0


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Extrator Oracle MPT-09")
    parser.add_argument(
        "exec_id", nargs="?", default="", help="Identificador de execucao"
    )
    parser.add_argument(
        "--week",
        default="",
        help="Semana ISO alvo no formato YYYY-WNN (ex.: 2026-W48)",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada CLI do extrator MPT-09."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    args = _parse_args(argv)
    exec_id = args.exec_id.strip() or os.environ.get("HUB_EXEC_ID", "manual")
    week_str = args.week.strip() or os.environ.get("MPT_WEEK", "").strip() or None
    return executar_extracao(datetime.now(), exec_id, week_str=week_str)


if __name__ == "__main__":
    sys.exit(main())
