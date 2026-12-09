"""Persistência atômica de estado e idempotência por item/conteúdo da MPT-09."""

from __future__ import annotations

import json
import math
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

_MPT_PKG_DIR = Path(__file__).resolve().parent
_AUTO_DIR = _MPT_PKG_DIR.parent
_LIB_PY_DIR = _AUTO_DIR.parent / "lib" / "python"
if str(_LIB_PY_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_PY_DIR))

# pylint: disable=import-error,wrong-import-position,useless-import-alias
from hub_runner import write_json_atomic as write_json_atomic  # noqa: E402

from .rules import item_key, safe_nonneg_float  # noqa: E402

SCHEMA_VERSION = 1
MAX_RETENTION_WEEKS = 12
_WEEK_KEY_RE = re.compile(r"^(\d{4})-W(\d{1,2})$", re.IGNORECASE)


def _empty_state() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "targets": {}}


def load_state(
    path: Path,
    *,
    on_warn: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Lê ``mpt_state.json``; se ausente ou corrompido, devolve estado vazio seguro."""
    if not path.exists():
        return _empty_state()
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("mpt_state.json deve conter um objeto JSON na raiz")
        targets = raw.get("targets")
        if targets is None:
            targets = {}
        if not isinstance(targets, dict):
            raise ValueError("Campo 'targets' em mpt_state.json deve ser um objeto")
        clean_targets = {
            str(k): dict(v) for k, v in targets.items() if isinstance(v, dict)
        }
        return {"schema_version": SCHEMA_VERSION, "targets": clean_targets}
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
        if on_warn is not None:
            on_warn(
                f"Aviso: estado anterior inválido em {path.name} ({exc}); usando estado vazio."
            )
        return _empty_state()


def save_state_atomic(path: Path, state: dict[str, Any]) -> None:
    """Grava ``mpt_state.json`` atomicamente (UTF-8 sem BOM)."""
    write_json_atomic(path, state)


def _extract_sent_weeks(entry: Mapping[str, Any]) -> list[str]:
    raw_weeks = entry.get("sent_weeks")
    weeks: list[str] = []
    if isinstance(raw_weeks, Sequence) and not isinstance(raw_weeks, (str, bytes)):
        weeks = [str(w).strip() for w in raw_weeks if str(w or "").strip()]
    last_week = str(entry.get("last_sent_week") or "").strip()
    if not weeks and last_week:
        weeks = [last_week]
    return weeks


def should_skip_week(
    state: Mapping[str, Any],
    chat_id: str,
    week_key: str,
    *,
    force: bool = False,
) -> bool:
    """Retorna True se ``week_key`` já foi enviada para ``chat_id`` e ``force`` é False."""
    if force:
        return False
    norm_week = week_key.strip()
    if not norm_week:
        return False
    targets = state.get("targets")
    if not isinstance(targets, Mapping):
        return False
    entry = targets.get(chat_id)
    if not isinstance(entry, Mapping):
        return False
    sent_weeks = _extract_sent_weeks(entry)
    last_sent = str(entry.get("last_sent_week") or "").strip()
    return norm_week in sent_weeks or last_sent == norm_week


def get_quoted_message_id(state: Mapping[str, Any], chat_id: str) -> str | None:
    """Retorna o ``last_message_id`` salvo para ``chat_id`` (para quote no WhatsApp)."""
    targets = state.get("targets")
    if not isinstance(targets, Mapping):
        return None
    entry = targets.get(chat_id)
    if not isinstance(entry, Mapping):
        return None
    msg_id = str(entry.get("last_message_id") or "").strip()
    return msg_id or None


def is_duplicate_content(
    state: Mapping[str, Any],
    chat_id: str,
    content_hash: str,
    *,
    force: bool = False,
) -> bool:
    """Retorna True quando ``content_hash`` iguala o último hash enviado (salvo ``force``)."""
    if force or not content_hash:
        return False
    targets = state.get("targets")
    if not isinstance(targets, Mapping):
        return False
    entry = targets.get(chat_id)
    if not isinstance(entry, Mapping):
        return False
    last_hash = str(entry.get("last_content_hash") or "").strip()
    return bool(last_hash) and last_hash == content_hash


def filter_unsent_items(
    rows: Sequence[Mapping[str, Any]],
    state: Mapping[str, Any],
    chat_id: str,
    week_key: str,
) -> tuple[list[dict[str, Any]], int, float]:
    """Exclui itens já registrados em ``sent_items`` para ``chat_id`` em outra semana."""
    targets = state.get("targets")
    entry = targets.get(chat_id) if isinstance(targets, Mapping) else None
    sent_items = entry.get("sent_items") if isinstance(entry, Mapping) else None
    if not isinstance(sent_items, Mapping):
        return [dict(r) for r in rows], 0, 0.0

    kept: list[dict[str, Any]] = []
    filtered_count = 0
    filtered_kg = 0.0

    for row in rows:
        key = item_key(row)
        prev = sent_items.get(key) if key is not None else None
        prev_week = str(prev.get("week") or "") if isinstance(prev, Mapping) else ""
        if prev_week and prev_week != week_key:
            filtered_count += 1
            filtered_kg += safe_nonneg_float(row.get("QTDEPADRAO"))
            continue
        kept.append(dict(row))

    return kept, filtered_count, round(filtered_kg, 4)


def _week_sort_key(week_key: str) -> tuple[int, int]:
    match = _WEEK_KEY_RE.match(week_key.strip())
    if not match:
        return (0, 0)
    return (int(match.group(1)), int(match.group(2)))


def _merge_and_prune_sent_items(
    prev_sent: object,
    week_key: str,
    sent_items_week: Mapping[str, Mapping[str, Any]] | None,
) -> dict[str, dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    if isinstance(prev_sent, Mapping):
        for k, v in prev_sent.items():
            if isinstance(v, Mapping) and str(v.get("week") or "") != week_key:
                merged[str(k)] = dict(v)

    if sent_items_week is not None:
        for k, v in sent_items_week.items():
            merged[str(k)] = {
                "week": week_key,
                "kg": round(safe_nonneg_float(v.get("kg")), 4),
                "programacao": str(v.get("programacao") or ""),
            }

    distinct_weeks = {
        str(v.get("week") or "") for v in merged.values() if v.get("week")
    }
    if len(distinct_weeks) <= MAX_RETENTION_WEEKS:
        return merged

    kept_weeks = set(sorted(distinct_weeks, key=_week_sort_key)[-MAX_RETENTION_WEEKS:])
    return {k: v for k, v in merged.items() if str(v.get("week") or "") in kept_weeks}


def _merge_sent_weeks(prev_entry: Mapping[str, Any], week_key: str) -> list[str]:
    prev_weeks = _extract_sent_weeks(prev_entry)
    return sorted(
        {w for w in (*prev_weeks, week_key.strip()) if w},
        key=_week_sort_key,
    )[-MAX_RETENTION_WEEKS:]


def _resolve_prev_total_kg(raw_prev_kg: Any, total_kg: Any) -> float:
    fallback = safe_nonneg_float(total_kg)
    if raw_prev_kg is None or isinstance(raw_prev_kg, bool):
        return fallback
    coerced = safe_nonneg_float(raw_prev_kg)
    if coerced > 0.0:
        return coerced
    try:
        num = float(raw_prev_kg)
    except (TypeError, ValueError, OverflowError):
        return fallback
    return 0.0 if math.isfinite(num) and num == 0.0 else fallback


def _resolve_latest_metadata(
    prev_entry: Mapping[str, Any],
    *,
    week_key: str,
    message_id: str | None,
    total_kg: float,
    content_hash: str,
) -> tuple[str, str, str, float]:
    prev_week = str(prev_entry.get("last_sent_week") or "").strip()
    prev_msg_id = str(prev_entry.get("last_message_id") or "").strip()
    if prev_week and _week_sort_key(week_key) < _week_sort_key(prev_week):
        return (
            prev_week,
            prev_msg_id,
            str(prev_entry.get("last_content_hash") or ""),
            round(_resolve_prev_total_kg(prev_entry.get("last_total_kg"), total_kg), 2),
        )
    resolved_msg_id = (message_id or "").strip() or prev_msg_id
    return (
        week_key,
        resolved_msg_id,
        str(content_hash or ""),
        round(safe_nonneg_float(total_kg), 2),
    )


def record_sent(  # pylint: disable=too-many-arguments
    state: Mapping[str, Any],
    chat_id: str,
    *,
    week_key: str,
    message_id: str | None,
    total_kg: float,
    content_hash: str = "",
    sent_items_week: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Atualiza e devolve cópia do estado registrando envio, hash e itens (12 semanas)."""
    existing_targets = state.get("targets")
    targets: dict[str, dict[str, Any]] = (
        {str(k): dict(v) for k, v in existing_targets.items() if isinstance(v, Mapping)}
        if isinstance(existing_targets, Mapping)
        else {}
    )
    prev_entry = targets.get(chat_id, {})
    last_week, last_msg_id, last_hash, last_kg = _resolve_latest_metadata(
        prev_entry,
        week_key=week_key,
        message_id=message_id,
        total_kg=total_kg,
        content_hash=content_hash,
    )
    targets[chat_id] = {
        "last_message_id": last_msg_id,
        "last_sent_week": last_week,
        "last_sent_at": datetime.now().isoformat(timespec="seconds"),
        "last_total_kg": last_kg,
        "last_content_hash": last_hash,
        "sent_weeks": _merge_sent_weeks(prev_entry, week_key),
        "sent_items": _merge_and_prune_sent_items(
            prev_entry.get("sent_items"), week_key, sent_items_week
        ),
    }
    return {"schema_version": SCHEMA_VERSION, "targets": targets}
