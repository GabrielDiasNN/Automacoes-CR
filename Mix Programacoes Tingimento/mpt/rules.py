"""Regras puras de janela semanal ISO, deduplicação, agregação e formatação PT-BR da MPT-09."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

OrigemProgramacao = Literal["MATRIZ", "CLIENTES"]
_ISO_WEEK_RE = re.compile(r"^(\d{4})-W(\d{1,2})$", re.IGNORECASE)
_NAT_SPLIT_RE = re.compile(r"(\d+)")


@dataclass(frozen=True)
class WeekWindow:
    """Janela semanal ISO (segunda 00:00 até sábado 00:00 exclusivo)."""

    iso_year: int
    iso_week: int
    week_key: str
    start_date: date
    end_date: date
    end_exclusive_date: date
    period_label: str


@dataclass(frozen=True)
class FluxoRow:
    """Linha agregada por fluxo (TUBULAR / RAMADO / SEM FLUXO)."""

    label: str
    kg: float
    pct: float


@dataclass(frozen=True)
class ProcessoRow:
    """Linha agregada por processo de tingimento."""

    label: str
    kg: float
    pct: float


@dataclass(frozen=True)
class ProgramacaoItem:
    """Programação agregada por ``(origem, programacao)`` com menor data de emissão."""

    programacao: str
    data_emissao: date
    data_emissao_str: str
    kg: float
    origem: OrigemProgramacao


@dataclass(frozen=True)
class MixSummary:  # pylint: disable=too-many-instance-attributes
    """Resumo consolidado do Mix de Programações de Tingimento da semana."""

    window: WeekWindow
    total_kg: float
    total_registros: int
    total_programacoes: int
    fluxos: tuple[FluxoRow, ...]
    processos: tuple[ProcessoRow, ...]
    programacoes: tuple[ProgramacaoItem, ...]
    programacoes_matriz: tuple[ProgramacaoItem, ...]
    programacoes_clientes: tuple[ProgramacaoItem, ...]
    total_matriz_kg: float
    total_clientes_kg: float
    caption: str
    duplicated_items_dropped: int = 0


def resolve_iso_week_window(
    ref_date: date | datetime | None = None,
    iso_week_str: str | None = None,
) -> WeekWindow:
    """Resolve a janela segunda..sexta (exclusiva no sábado) da semana ISO.

    Quando ``iso_week_str`` é informado (ex.: ``'2026-W48'``), sobrepõe ``ref_date``.
    """
    if iso_week_str is not None and iso_week_str.strip():
        match = _ISO_WEEK_RE.match(iso_week_str.strip())
        if not match:
            raise ValueError(
                f"Formato de semana ISO inválido: {iso_week_str!r} (esperado YYYY-WNN)"
            )
        iso_year = int(match.group(1))
        iso_week = int(match.group(2))
        monday = date.fromisocalendar(iso_year, iso_week, 1)
    else:
        if isinstance(ref_date, datetime):
            base_date = ref_date.date()
        elif isinstance(ref_date, date):
            base_date = ref_date
        else:
            base_date = date.today()
        iso_year, iso_week, _ = base_date.isocalendar()
        monday = date.fromisocalendar(iso_year, iso_week, 1)

    friday = monday + timedelta(days=4)
    saturday = monday + timedelta(days=5)
    if monday.year == friday.year:
        period_label = f"{monday:%d/%m} a {friday:%d/%m/%Y}"
    else:
        period_label = f"{monday:%d/%m/%Y} a {friday:%d/%m/%Y}"

    return WeekWindow(
        iso_year=iso_year,
        iso_week=iso_week,
        week_key=f"{iso_year:04d}-W{iso_week:02d}",
        start_date=monday,
        end_date=friday,
        end_exclusive_date=saturday,
        period_label=period_label,
    )


def format_kg(valor: float) -> str:
    """Formata quantidade em quilogramas no padrão PT-BR (ex.: ``'343.504,00 kg'``)."""
    safe_val = float(valor) if math.isfinite(valor) else 0.0
    formatted = f"{safe_val:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{formatted} kg"


def format_pct(ratio: float) -> str:
    """Formata razão ``0..1`` em percentual inteiro PT-BR (ex.: ``'77%'``)."""
    safe_ratio = float(ratio) if math.isfinite(ratio) else 0.0
    return f"{round(safe_ratio * 100)}%"


def format_date_br(value: date | datetime | str | None) -> str:
    """Formata data como ``DD/MM/AAAA`` ou ``'—'`` se ausente/inválida."""
    parsed = _parse_date(value)
    if parsed is None:
        return "—"
    return parsed.strftime("%d/%m/%Y")


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip() if value is not None else ""
    if not text:
        return None
    try:
        if len(text) == 10 and text[2] == "/" and text[5] == "/":
            return datetime.strptime(text, "%d/%m/%Y").date()
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def safe_nonneg_float(value: Any) -> float:
    """Converte valor numérico para float não negativo finito (fallback 0.0)."""
    if value is None or isinstance(value, bool):
        return 0.0
    try:
        num = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(num) or num < 0.0:
        return 0.0
    return num


def _natural_key(text: str) -> tuple[tuple[int, int | str], ...]:
    parts = _NAT_SPLIT_RE.split(text.strip())
    key: list[tuple[int, int | str]] = []
    for part in parts:
        if not part:
            continue
        if part.isdigit():
            key.append((0, int(part)))
        else:
            key.append((1, part.casefold()))
    return tuple(key)


def _clean_label(value: Any, fallback: str) -> str:
    if value is None:
        return fallback
    cleaned = " ".join(str(value).split())
    return cleaned if cleaned else fallback


def resolve_programacao(row: Mapping[str, Any]) -> str:
    """Resolve identificador de programação (``PEDIDOCLIENTE`` ou fallback ``PED-<NRPEDIDO>``)."""
    ped_cliente = _clean_label(row.get("PEDIDOCLIENTE"), "")
    if ped_cliente:
        return ped_cliente
    nr_pedido = _clean_label(row.get("NRPEDIDO"), "")
    if nr_pedido:
        return f"PED-{nr_pedido}"
    return "SEM PROGRAMAÇÃO"


def resolve_origem(row: Mapping[str, Any]) -> OrigemProgramacao:
    """Classifica origem como ``'MATRIZ'`` (TIPOPEDIDO == 2 ou fallback) ou ``'CLIENTES'``."""
    raw_origem = str(row.get("ORIGEM_PROGRAMACAO") or "").strip().upper()
    if raw_origem == "MATRIZ":
        return "MATRIZ"
    if raw_origem == "CLIENTES":
        return "CLIENTES"
    tipo_raw = row.get("TIPOPEDIDO")
    if tipo_raw is not None and not isinstance(tipo_raw, bool):
        try:
            if isinstance(tipo_raw, int):
                return "MATRIZ" if tipo_raw == 2 else "CLIENTES"
            num = float(tipo_raw)
            if math.isfinite(num) and num.is_integer():
                return "MATRIZ" if int(num) == 2 else "CLIENTES"
        except (TypeError, ValueError, OverflowError):
            pass
    return "MATRIZ"


def _normalize_id_part(value: Any) -> str:
    """Normaliza parte de chave de item, convertendo float/Decimal inteiro sem '.0'."""
    if value is None or isinstance(value, bool):
        return ""
    if isinstance(value, (Decimal, float)):
        is_finite = (
            value.is_finite() if isinstance(value, Decimal) else math.isfinite(value)
        )
        if not is_finite:
            return ""
        is_int = (
            value == value.to_integral_value()
            if isinstance(value, Decimal)
            else value.is_integer()
        )
        return str(int(value)) if is_int else str(value).strip()
    return str(value).strip()


def item_key(row: Mapping[str, Any]) -> str | None:
    """Chave única ``'<NRPEDIDO>:<ITEMPEDIDO>'`` do item de pedido, ou ``None`` se ausente."""
    nr = _normalize_id_part(row.get("NRPEDIDO"))
    it = _normalize_id_part(row.get("ITEMPEDIDO"))
    if not nr or not it:
        return None
    return f"{nr}:{it}"


def deduplicate_rows(
    rows: Sequence[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    """Deduplica linhas por ``item_key`` mantendo a primeira ocorrência."""
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    dropped = 0
    for row in rows:
        key = item_key(row)
        if key is not None:
            if key in seen:
                dropped += 1
                continue
            seen.add(key)
        unique.append(dict(row))
    return unique, dropped


def _aggregate_rows(
    rows: Sequence[Mapping[str, Any]],
    default_date: date,
) -> tuple[
    float,
    dict[str, float],
    dict[str, float],
    dict[tuple[OrigemProgramacao, str], tuple[float, date]],
]:
    fluxo_totals: dict[str, float] = {}
    processo_totals: dict[str, float] = {}
    prog_totals: dict[tuple[OrigemProgramacao, str], tuple[float, date]] = {}
    total_kg = 0.0

    for row in rows:
        kg = safe_nonneg_float(row.get("QTDEPADRAO"))
        total_kg += kg
        fluxo = _clean_label(row.get("FLUXO"), "SEM FLUXO")
        fluxo_totals[fluxo] = fluxo_totals.get(fluxo, 0.0) + kg
        processo = _clean_label(row.get("PROCESSO"), "SEM CLASSIFICAÇÃO")
        processo_totals[processo] = processo_totals.get(processo, 0.0) + kg

        prog_key = (resolve_origem(row), resolve_programacao(row))
        dt_emissao = _parse_date(row.get("DATAEMISSAO")) or default_date
        if prog_key in prog_totals:
            prev_kg, prev_dt = prog_totals[prog_key]
            prog_totals[prog_key] = (prev_kg + kg, min(prev_dt, dt_emissao))
        else:
            prog_totals[prog_key] = (kg, dt_emissao)

    return total_kg, fluxo_totals, processo_totals, prog_totals


def build_mix_summary(
    rows: Sequence[Mapping[str, Any]],
    window: WeekWindow,
) -> MixSummary:
    """Deduplica por item e agrega as linhas extraídas em ``MixSummary`` determinístico."""
    unique_rows, dropped = deduplicate_rows(rows)
    total_kg, fluxo_totals, processo_totals, prog_totals = _aggregate_rows(
        unique_rows, window.start_date
    )

    fluxos = tuple(
        FluxoRow(
            label=label,
            kg=round(kg, 4),
            pct=(kg / total_kg) if total_kg > 0.0 else 0.0,
        )
        for label, kg in sorted(
            fluxo_totals.items(), key=lambda item: (-item[1], item[0].casefold())
        )
    )

    processos = tuple(
        ProcessoRow(
            label=label,
            kg=round(kg, 4),
            pct=(kg / total_kg) if total_kg > 0.0 else 0.0,
        )
        for label, kg in sorted(
            processo_totals.items(), key=lambda item: (-item[1], item[0].casefold())
        )
    )

    unsorted_progs = [
        ProgramacaoItem(
            programacao=prog,
            data_emissao=dt_emissao,
            data_emissao_str=dt_emissao.strftime("%d/%m/%Y"),
            kg=round(kg, 4),
            origem=origem,
        )
        for (origem, prog), (kg, dt_emissao) in prog_totals.items()
    ]
    programacoes = tuple(
        sorted(
            unsorted_progs,
            key=lambda item: (
                _natural_key(item.programacao),
                item.data_emissao,
                item.origem,
            ),
        )
    )
    programacoes_matriz = tuple(i for i in programacoes if i.origem == "MATRIZ")
    programacoes_clientes = tuple(i for i in programacoes if i.origem == "CLIENTES")

    return MixSummary(
        window=window,
        total_kg=round(total_kg, 4),
        total_registros=len(unique_rows),
        total_programacoes=len(programacoes),
        fluxos=fluxos,
        processos=processos,
        programacoes=programacoes,
        programacoes_matriz=programacoes_matriz,
        programacoes_clientes=programacoes_clientes,
        total_matriz_kg=round(sum(i.kg for i in programacoes_matriz), 4),
        total_clientes_kg=round(sum(i.kg for i in programacoes_clientes), 4),
        caption=f"*MIX SEMANA {window.iso_week:02d}*",
        duplicated_items_dropped=dropped,
    )


def compute_summary_hash(summary: MixSummary) -> str:
    """Calcula SHA-256 determinístico do conteúdo consolidado de ``MixSummary``."""
    canonical = {
        "total_kg": round(summary.total_kg, 4),
        "fluxos": [[f.label, round(f.kg, 4)] for f in summary.fluxos],
        "processos": [[p.label, round(p.kg, 4)] for p in summary.processos],
        "programacoes": [
            [p.origem, p.programacao, p.data_emissao.isoformat(), round(p.kg, 4)]
            for p in summary.programacoes
        ],
    }
    payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
