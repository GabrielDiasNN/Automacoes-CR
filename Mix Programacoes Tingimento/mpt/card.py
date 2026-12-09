"""Renderização Pillow 2x (LANCZOS) dos cards PNG (light sem zebra e dark) da MPT-09."""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import math
import sys
import warnings
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

from PIL import ImageDraw

from .config import ThemeName
from .rules import MixSummary, ProgramacaoItem, format_kg, format_pct

_MPT_PKG_DIR = Path(__file__).resolve().parent
_AUTO_DIR = _MPT_PKG_DIR.parent
_LIB_PY_DIR = _AUTO_DIR.parent / "lib" / "python"
if str(_LIB_PY_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_PY_DIR))

from card_render import (  # noqa: E402
    BG_CANVAS,
    BG_FOOTER,
    BG_SURFACE,
    BG_SURFACE_UP,
    BORDER_STRONG,
    BORDER_SUBTLE,
    LIGHT_BAR_FILL,
    LIGHT_BAR_TRACK,
    LIGHT_BG_CANVAS,
    LIGHT_BG_FOOTER,
    LIGHT_BG_HEADER_BOX,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BG_TABLE_HEADER,
    LIGHT_BG_TOTAL_ROW,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
    LIGHT_BORDER_TOTAL,
    LIGHT_HEADER_ACCENT,
    LIGHT_PILL_BG,
    LIGHT_TEXT_HEADER_SUB,
    LIGHT_TEXT_MUTED,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    LIGHT_TEXT_SECTION_TITLE,
    RGB,
    SCALE,
    SIGNAL_BLUE,
    SIGNAL_GREEN,
    TEXT_DIM,
    TEXT_MAIN,
    TEXT_SECONDARY,
    TEXT_WHITE,
    TRACK_BG,
    WHATSAPP_MAX_ASPECT,
    FontType,
    center_text_y,
    load_font,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)

PAD = 20
PANEL_GAP = 16
SUBCOL_GAP = 12
LEFT_W = 560
SUBCOL_W_SINGLE = 380
SUBCOL_W_DOUBLE = 344

LEFT_HEADER_H = 64
SECTION_GAP = 14
SECTION_TITLE_H = 28
TABLE_HEADER_H = 28
MIX_ROW_H = 30
TOTAL_ROW_H = 32
PROG_ROW_H = 25
SUBTOTAL_ROW_H = 30
FOOTER_H = 34

_COL1_W = 250
_COL2_W = 144
_COL3_W = LEFT_W - _COL1_W - _COL2_W
_EMISSAO_COL_W = 100
_KG_COL_W = 130


@dataclass(frozen=True)
class ThemePalette:  # pylint: disable=too-many-instance-attributes
    """Paleta de cores para renderização de cards MPT-09."""

    name: ThemeName
    bg_canvas: RGB
    bg_panel: RGB
    bg_header_box: RGB
    header_accent: RGB
    bg_section_title: RGB
    text_section_title: RGB
    bg_table_header: RGB
    bg_row_even: RGB
    bg_row_odd: RGB
    bg_total_row: RGB
    border_panel: RGB
    border_grid: RGB
    border_total: RGB
    bar_track: RGB
    bar_fill: RGB
    text_primary: RGB
    text_secondary: RGB
    text_muted: RGB
    text_header: RGB
    pill_bg: RGB
    pill_text: RGB
    footer_bg: RGB


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_canvas=BG_CANVAS,
    bg_panel=BG_SURFACE,
    bg_header_box=(26, 46, 78),
    header_accent=SIGNAL_BLUE,
    bg_section_title=(23, 35, 54),
    text_section_title=TEXT_WHITE,
    bg_table_header=(32, 62, 114),
    bg_row_even=BG_SURFACE,
    bg_row_odd=BG_SURFACE_UP,
    bg_total_row=(30, 41, 56),
    border_panel=BORDER_SUBTLE,
    border_grid=(36, 45, 56),
    border_total=BORDER_STRONG,
    bar_track=TRACK_BG,
    bar_fill=SIGNAL_GREEN,
    text_primary=TEXT_MAIN,
    text_secondary=TEXT_SECONDARY,
    text_muted=TEXT_DIM,
    text_header=TEXT_WHITE,
    pill_bg=(17, 25, 40),
    pill_text=TEXT_WHITE,
    footer_bg=BG_FOOTER,
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_canvas=LIGHT_BG_CANVAS,
    bg_panel=LIGHT_BG_CANVAS,
    bg_header_box=LIGHT_BG_HEADER_BOX,
    header_accent=LIGHT_HEADER_ACCENT,
    bg_section_title=LIGHT_BG_SECTION_TITLE,
    text_section_title=LIGHT_TEXT_SECTION_TITLE,
    bg_table_header=LIGHT_BG_TABLE_HEADER,
    bg_row_even=LIGHT_BG_CANVAS,
    bg_row_odd=LIGHT_BG_CANVAS,
    bg_total_row=LIGHT_BG_TOTAL_ROW,
    border_panel=LIGHT_BORDER_PANEL,
    border_grid=LIGHT_BORDER_GRID,
    border_total=LIGHT_BORDER_TOTAL,
    bar_track=LIGHT_BAR_TRACK,
    bar_fill=LIGHT_BAR_FILL,
    text_primary=LIGHT_TEXT_PRIMARY,
    text_secondary=LIGHT_TEXT_SECONDARY,
    text_muted=LIGHT_TEXT_MUTED,
    text_header=TEXT_WHITE,
    pill_bg=LIGHT_PILL_BG,
    pill_text=TEXT_WHITE,
    footer_bg=LIGHT_BG_FOOTER,
)

_PALETTES: dict[ThemeName, ThemePalette] = {
    "dark": DARK_PALETTE,
    "light": LIGHT_PALETTE,
}


class _MixRowLike(Protocol):
    """Protocolo estrutural para linhas das tabelas de Fluxo e Processo."""

    @property
    def label(self) -> str:
        """Rótulo da linha."""

    @property
    def kg(self) -> float:
        """Quantidade em kg."""

    @property
    def pct(self) -> float:
        """Percentual relativo ao total (0..1)."""


@dataclass(frozen=True)
class _SectionSpec:
    title: str
    items: Sequence[ProgramacaoItem]
    subtotal_label: str
    subtotal_kg: float
    num_subcols: int


@dataclass(frozen=True)
class _LayoutMetrics:  # pylint: disable=too-many-instance-attributes
    card_w: int
    total_h: int
    right_x: int
    right_w: int
    matriz_subcols: int
    clientes_subcols: int


@dataclass(frozen=True)
class _RenderContext:
    draw: ImageDraw.ImageDraw
    palette: ThemePalette
    fonts: dict[str, FontType]


@dataclass(frozen=True)
class _CellStyle:
    font_key: str
    color: RGB
    align: str = "left"
    pad_px: int = 8


def get_palette(theme: str) -> ThemePalette:
    """Resolve e valida o tema visual ('dark' ou 'light')."""
    norm = str(theme or "light").strip().lower()
    if norm not in ("dark", "light"):
        raise ValueError(f"Tema inválido: {theme!r} (esperado 'dark' ou 'light')")
    key: ThemeName = "dark" if norm == "dark" else "light"
    return _PALETTES[key]


def _load_fonts(scale: int = SCALE) -> dict[str, FontType]:
    return {
        "title": load_font(scale_px(17.5, scale), bold=True),
        "subtitle": load_font(scale_px(12, scale), bold=False),
        "pill": load_font(scale_px(11.5, scale), bold=True, mono=True),
        "section": load_font(scale_px(12, scale), bold=True),
        "th": load_font(scale_px(11.5, scale), bold=True),
        "cell": load_font(scale_px(12, scale), bold=False),
        "cell_bold": load_font(scale_px(12, scale), bold=True),
        "num": load_font(scale_px(12, scale), bold=False, mono=True),
        "num_bold": load_font(scale_px(12, scale), bold=True, mono=True),
        "prog": load_font(scale_px(11, scale), bold=False, mono=True),
        "prog_bold": load_font(scale_px(11, scale), bold=True, mono=True),
        "footer": load_font(scale_px(11, scale), bold=False, mono=True),
    }


def _mix_table_height(n_rows: int, *, with_total: bool) -> int:
    effective_rows = max(n_rows, 1)
    return (
        TABLE_HEADER_H + effective_rows * MIX_ROW_H + (TOTAL_ROW_H if with_total else 0)
    )


def _prog_section_height(n_items: int, num_subcols: int) -> int:
    rows_per_col = max(1, math.ceil(max(n_items, 1) / num_subcols))
    return SECTION_TITLE_H + TABLE_HEADER_H + rows_per_col * PROG_ROW_H + SUBTOTAL_ROW_H


def _compute_layout(
    summary: MixSummary,
    max_programacoes_per_col: int,
) -> _LayoutMetrics:
    n_matriz = len(summary.programacoes_matriz)
    n_clientes = len(summary.programacoes_clientes)
    matriz_subcols = 2 if n_matriz > max_programacoes_per_col else 1
    clientes_subcols = 2 if n_clientes > max_programacoes_per_col else 1
    uses_double = matriz_subcols == 2 or clientes_subcols == 2
    right_w = (2 * SUBCOL_W_DOUBLE + SUBCOL_GAP) if uses_double else SUBCOL_W_SINGLE
    right_x = PAD + LEFT_W + PANEL_GAP
    card_w = right_x + right_w + PAD

    left_h = (
        LEFT_HEADER_H
        + SECTION_GAP
        + _mix_table_height(len(summary.fluxos), with_total=False)
        + SECTION_GAP
        + _mix_table_height(len(summary.processos), with_total=True)
    )
    right_h = _prog_section_height(n_matriz, matriz_subcols)
    if n_clientes > 0:
        right_h += SECTION_GAP + _prog_section_height(n_clientes, clientes_subcols)

    raw_h = PAD + max(left_h, right_h) + SECTION_GAP + FOOTER_H
    total_h = max(raw_h, math.ceil(card_w / WHATSAPP_MAX_ASPECT))
    if total_h / card_w > WHATSAPP_MAX_ASPECT:
        warnings.warn(
            f"Proporcao vertical do card MPT-09 ({total_h / card_w:.2f}) excede "
            f"WHATSAPP_MAX_ASPECT ({WHATSAPP_MAX_ASPECT:.2f}).",
            RuntimeWarning,
            stacklevel=2,
        )
    return _LayoutMetrics(
        card_w=card_w,
        total_h=total_h,
        right_x=right_x,
        right_w=right_w,
        matriz_subcols=matriz_subcols,
        clientes_subcols=clientes_subcols,
    )


def _draw_text_in_box(
    rc: _RenderContext,
    text: str,
    style: _CellStyle,
    box: tuple[int, int, int, int],
) -> None:
    x_px, y_px, w_px, h_px = box
    font = rc.fonts[style.font_key]
    pad_s = scale_px(style.pad_px)
    fit = truncate_text(rc.draw, text, font, max(0, w_px - 2 * pad_s))
    tw = text_width(rc.draw, fit, font)
    if style.align == "right":
        tx = x_px + w_px - pad_s - tw
    elif style.align == "center":
        tx = x_px + (w_px - tw) // 2
    else:
        tx = x_px + pad_s
    rc.draw.text(
        (tx, center_text_y(rc.draw, fit, font, y_px, h_px)),
        fit,
        font=font,
        fill=style.color,
    )


def _draw_left_header(
    rc: _RenderContext,
    summary: MixSummary,
    x0: int,
    y0: int,
) -> None:
    x_px, y_px = scale_px(x0), scale_px(y0)
    w_px, h_px = scale_px(LEFT_W), scale_px(LEFT_HEADER_H)

    rc.draw.rounded_rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + h_px)],
        radius=scale_px(6),
        fill=rc.palette.bg_header_box,
        outline=rc.palette.border_panel,
        width=SCALE,
    )
    rc.draw.rounded_rectangle(
        [(x_px, y_px), (x_px + scale_px(6), y_px + h_px)],
        radius=scale_px(3),
        fill=rc.palette.header_accent,
    )

    pill_txt = f"{summary.total_programacoes} prog."
    pill_w = text_width(rc.draw, pill_txt, rc.fonts["pill"]) + scale_px(20)
    pill_box = (
        x_px + w_px - scale_px(14) - pill_w,
        y_px + scale_px(10),
        pill_w,
        scale_px(26),
    )
    rc.draw.rounded_rectangle(
        [
            (pill_box[0], pill_box[1]),
            (pill_box[0] + pill_box[2], pill_box[1] + pill_box[3]),
        ],
        radius=scale_px(5),
        fill=rc.palette.pill_bg,
    )
    _draw_text_in_box(
        rc,
        pill_txt,
        _CellStyle("pill", rc.palette.pill_text, align="center", pad_px=0),
        pill_box,
    )

    title_fit = truncate_text(
        rc.draw,
        f"MIX PROGRAMAÇÕES DA SEMANA {summary.window.iso_week:02d}",
        rc.fonts["title"],
        pill_box[0] - x_px - scale_px(28),
    )
    rc.draw.text(
        (x_px + scale_px(16), y_px + scale_px(10)),
        title_fit,
        font=rc.fonts["title"],
        fill=rc.palette.text_header,
    )
    sub_color = (
        LIGHT_TEXT_HEADER_SUB
        if rc.palette.name == "light"
        else rc.palette.text_secondary
    )
    rc.draw.text(
        (x_px + scale_px(16), y_px + scale_px(37)),
        f"Período: {summary.window.period_label}",
        font=rc.fonts["subtitle"],
        fill=sub_color,
    )


def _draw_progress_bar_cell(
    rc: _RenderContext,
    pct: float,
    cell_box: tuple[int, int, int, int],
) -> None:
    cell_x_px, row_y_px, cell_w_px, row_h_px = cell_box
    _draw_text_in_box(
        rc,
        format_pct(pct),
        _CellStyle("num", rc.palette.text_primary, align="right", pad_px=10),
        cell_box,
    )

    bar_x1 = cell_x_px + scale_px(8)
    bar_x2 = cell_x_px + cell_w_px - scale_px(54)
    bar_h = scale_px(12)
    bar_y1 = row_y_px + (row_h_px - bar_h) // 2
    if bar_x2 <= bar_x1 + scale_px(8):
        return

    rc.draw.rounded_rectangle(
        [(bar_x1, bar_y1), (bar_x2, bar_y1 + bar_h)],
        radius=scale_px(3),
        fill=rc.palette.bar_track,
    )
    clamped = max(0.0, min(1.0, float(pct) if math.isfinite(pct) else 0.0))
    if clamped > 0.0:
        fill_w = max(scale_px(3), int(round((bar_x2 - bar_x1) * clamped)))
        rc.draw.rounded_rectangle(
            [(bar_x1, bar_y1), (min(bar_x2, bar_x1 + fill_w), bar_y1 + bar_h)],
            radius=scale_px(3),
            fill=rc.palette.bar_fill,
        )


def _mix_col_boxes(
    x_px: int, y_px: int, h_px: int
) -> tuple[tuple[int, int, int, int], ...]:
    c1_w, c2_w, c3_w = scale_px(_COL1_W), scale_px(_COL2_W), scale_px(_COL3_W)
    return (
        (x_px, y_px, c1_w, h_px),
        (x_px + c1_w, y_px, c2_w, h_px),
        (x_px + c1_w + c2_w, y_px, c3_w, h_px),
    )


def _draw_mix_table_header(
    rc: _RenderContext,
    col1_title: str,
    x_px: int,
    y_px: int,
) -> int:
    w_px, th_px = scale_px(LEFT_W), scale_px(TABLE_HEADER_H)
    rc.draw.rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + th_px)],
        fill=rc.palette.bg_table_header,
    )
    boxes = _mix_col_boxes(x_px, y_px, th_px)
    for title, box, align in (
        (col1_title, boxes[0], "left"),
        ("Quantidade", boxes[1], "right"),
        ("% Total", boxes[2], "center"),
    ):
        _draw_text_in_box(
            rc,
            title,
            _CellStyle("th", rc.palette.text_header, align=align, pad_px=10),
            box,
        )
    return y_px + th_px


def _draw_mix_table_rows(
    rc: _RenderContext,
    rows: Sequence[_MixRowLike],
    x_px: int,
    start_y_px: int,
) -> int:
    w_px, row_px = scale_px(LEFT_W), scale_px(MIX_ROW_H)
    cur_y = start_y_px
    if not rows:
        rc.draw.rectangle(
            [(x_px, cur_y), (x_px + w_px, cur_y + row_px)],
            fill=rc.palette.bg_row_even,
        )
        _draw_text_in_box(
            rc,
            "Sem registros",
            _CellStyle("cell", rc.palette.text_muted, pad_px=12),
            (x_px, cur_y, w_px, row_px),
        )
        return cur_y + row_px

    for idx, item in enumerate(rows):
        bg = rc.palette.bg_row_even if idx % 2 == 0 else rc.palette.bg_row_odd
        rc.draw.rectangle([(x_px, cur_y), (x_px + w_px, cur_y + row_px)], fill=bg)
        b1, b2, b3 = _mix_col_boxes(x_px, cur_y, row_px)
        _draw_text_in_box(
            rc, item.label, _CellStyle("cell", rc.palette.text_primary, pad_px=12), b1
        )
        _draw_text_in_box(
            rc,
            format_kg(item.kg),
            _CellStyle("num", rc.palette.text_primary, align="right", pad_px=10),
            b2,
        )
        _draw_progress_bar_cell(rc, item.pct, b3)
        rc.draw.line(
            [(x_px, cur_y + row_px - 1), (x_px + w_px, cur_y + row_px - 1)],
            fill=rc.palette.border_grid,
            width=1,
        )
        cur_y += row_px
    return cur_y


def _draw_mix_total_row(
    rc: _RenderContext,
    total_kg: float,
    x_px: int,
    y_px: int,
) -> None:
    w_px, tot_px = scale_px(LEFT_W), scale_px(TOTAL_ROW_H)
    rc.draw.rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + tot_px)],
        fill=rc.palette.bg_total_row,
    )
    rc.draw.line(
        [(x_px, y_px), (x_px + w_px, y_px)],
        fill=rc.palette.border_total,
        width=SCALE,
    )
    b1, b2, b3 = _mix_col_boxes(x_px, y_px, tot_px)
    _draw_text_in_box(
        rc, "Total", _CellStyle("cell_bold", rc.palette.text_primary, pad_px=12), b1
    )
    _draw_text_in_box(
        rc,
        format_kg(total_kg),
        _CellStyle("num_bold", rc.palette.text_primary, align="right", pad_px=10),
        b2,
    )
    _draw_text_in_box(
        rc,
        "100%" if total_kg > 0.0 else "0%",
        _CellStyle("num_bold", rc.palette.text_primary, align="right", pad_px=10),
        b3,
    )


def _draw_mix_table(
    rc: _RenderContext,
    *,
    col1_title: str,
    rows: Sequence[_MixRowLike],
    total_kg: float | None,
    y0: int,
) -> int:
    x_px, y_px = scale_px(PAD), scale_px(y0)
    cur_y = _draw_mix_table_header(rc, col1_title, x_px, y_px)
    cur_y = _draw_mix_table_rows(rc, rows, x_px, cur_y)
    if total_kg is not None:
        _draw_mix_total_row(rc, total_kg, x_px, cur_y)

    total_h_logical = _mix_table_height(len(rows), with_total=total_kg is not None)
    rc.draw.rectangle(
        [(x_px, y_px), (x_px + scale_px(LEFT_W), y_px + scale_px(total_h_logical))],
        outline=rc.palette.border_panel,
        width=SCALE,
    )
    return y0 + total_h_logical


def _prog_col_boxes(
    x_px: int, y_px: int, w_px: int, h_px: int
) -> tuple[tuple[int, int, int, int], ...]:
    dt_w, kg_w = scale_px(_EMISSAO_COL_W), scale_px(_KG_COL_W)
    prog_w = w_px - dt_w - kg_w
    return (
        (x_px, y_px, prog_w, h_px),
        (x_px + prog_w, y_px, dt_w, h_px),
        (x_px + prog_w + dt_w, y_px, kg_w, h_px),
    )


def _draw_subtable_row(
    rc: _RenderContext,
    item: ProgramacaoItem | None,
    row_box: tuple[int, int, int, int],
    *,
    is_odd: bool,
) -> None:
    x_px, y_px, w_px, row_px = row_box
    bg = rc.palette.bg_row_odd if is_odd else rc.palette.bg_row_even
    rc.draw.rectangle([(x_px, y_px), (x_px + w_px, y_px + row_px)], fill=bg)
    b_prog, b_dt, b_kg = _prog_col_boxes(x_px, y_px, w_px, row_px)

    if item is None:
        _draw_text_in_box(
            rc, "Sem registros", _CellStyle("prog", rc.palette.text_muted), b_prog
        )
        _draw_text_in_box(
            rc, "—", _CellStyle("prog", rc.palette.text_muted, align="right"), b_dt
        )
        _draw_text_in_box(
            rc, "—", _CellStyle("prog", rc.palette.text_muted, align="right"), b_kg
        )
    else:
        _draw_text_in_box(
            rc, item.programacao, _CellStyle("prog", rc.palette.text_primary), b_prog
        )
        _draw_text_in_box(
            rc,
            item.data_emissao_str,
            _CellStyle("prog", rc.palette.text_secondary, align="right"),
            b_dt,
        )
        _draw_text_in_box(
            rc,
            format_kg(item.kg),
            _CellStyle("prog", rc.palette.text_primary, align="right"),
            b_kg,
        )

    rc.draw.line(
        [(x_px, y_px + row_px - 1), (x_px + w_px, y_px + row_px - 1)],
        fill=rc.palette.border_grid,
        width=1,
    )


def _draw_programacoes_subtable(
    rc: _RenderContext,
    items: Sequence[ProgramacaoItem],
    box_px: tuple[int, int, int],
    *,
    is_placeholder: bool,
) -> int:
    x_px, y_px, w_px = box_px
    th_px = scale_px(TABLE_HEADER_H)
    rc.draw.rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + th_px)],
        fill=rc.palette.bg_table_header,
    )
    for label, col_box, align in zip(
        ("Programação", "Emissão", "Quantidade"),
        _prog_col_boxes(x_px, y_px, w_px, th_px),
        ("left", "right", "right"),
        strict=True,
    ):
        _draw_text_in_box(
            rc,
            label,
            _CellStyle("th", rc.palette.text_header, align=align),
            col_box,
        )

    cur_y = y_px + th_px
    entries: Sequence[ProgramacaoItem | None] = (
        items if items else ([None] if is_placeholder else [])
    )
    for idx, entry in enumerate(entries):
        _draw_subtable_row(
            rc,
            entry,
            (x_px, cur_y, w_px, scale_px(PROG_ROW_H)),
            is_odd=(idx % 2 == 1),
        )
        cur_y += scale_px(PROG_ROW_H)
    return cur_y


def _draw_section_subtotal(
    rc: _RenderContext,
    spec: _SectionSpec,
    x_px: int,
    end_y: int,
    w_px: int,
) -> int:
    sub_px = scale_px(SUBTOTAL_ROW_H)
    rc.draw.rectangle(
        [(x_px, end_y), (x_px + w_px, end_y + sub_px)],
        fill=rc.palette.bg_total_row,
    )
    rc.draw.line(
        [(x_px, end_y), (x_px + w_px, end_y)],
        fill=rc.palette.border_total,
        width=SCALE,
    )
    _draw_text_in_box(
        rc,
        spec.subtotal_label,
        _CellStyle("cell_bold", rc.palette.text_primary, pad_px=10),
        (x_px, end_y, w_px // 2, sub_px),
    )
    _draw_text_in_box(
        rc,
        format_kg(spec.subtotal_kg),
        _CellStyle("num_bold", rc.palette.text_primary, align="right", pad_px=10),
        (x_px + w_px // 2, end_y, w_px - w_px // 2, sub_px),
    )
    return end_y + sub_px


def _draw_section_body(
    rc: _RenderContext,
    spec: _SectionSpec,
    x_px: int,
    body_y: int,
    w_px: int,
) -> int:
    if spec.num_subcols == 1:
        return _draw_programacoes_subtable(
            rc, spec.items, (x_px, body_y, w_px), is_placeholder=True
        )
    gap_px = scale_px(SUBCOL_GAP)
    sub_w_px = (w_px - gap_px) // 2
    split_idx = max(1, math.ceil(max(len(spec.items), 1) / 2))
    y_left = _draw_programacoes_subtable(
        rc, spec.items[:split_idx], (x_px, body_y, sub_w_px), is_placeholder=True
    )
    y_right = _draw_programacoes_subtable(
        rc,
        spec.items[split_idx:],
        (x_px + sub_w_px + gap_px, body_y, w_px - sub_w_px - gap_px),
        is_placeholder=False,
    )
    end_y = max(y_left, y_right)
    if y_right < end_y:
        rc.draw.rectangle(
            [(x_px + sub_w_px + gap_px, y_right), (x_px + w_px, end_y)],
            fill=rc.palette.bg_panel,
        )
    rc.draw.line(
        [
            (x_px + sub_w_px + gap_px // 2, body_y),
            (x_px + sub_w_px + gap_px // 2, end_y),
        ],
        fill=rc.palette.border_panel,
        width=SCALE,
    )
    return end_y


def _draw_programacoes_section(
    rc: _RenderContext,
    spec: _SectionSpec,
    *,
    x0: int,
    y0: int,
    panel_w: int,
) -> int:
    x_px, y_px, w_px = scale_px(x0), scale_px(y0), scale_px(panel_w)
    title_h_px = scale_px(SECTION_TITLE_H)

    rc.draw.rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + title_h_px)],
        fill=rc.palette.bg_section_title,
    )
    _draw_text_in_box(
        rc,
        spec.title,
        _CellStyle("section", rc.palette.text_section_title, pad_px=10),
        (x_px, y_px, w_px - scale_px(100), title_h_px),
    )
    _draw_text_in_box(
        rc,
        f"{len(spec.items)} prog.",
        _CellStyle("prog_bold", rc.palette.text_secondary, align="right", pad_px=10),
        (x_px + w_px - scale_px(100), y_px, scale_px(100), title_h_px),
    )

    end_y = _draw_section_body(rc, spec, x_px, y_px + title_h_px, w_px)
    bottom_y = _draw_section_subtotal(rc, spec, x_px, end_y, w_px)
    rc.draw.rectangle(
        [(x_px, y_px), (x_px + w_px, bottom_y)],
        outline=rc.palette.border_panel,
        width=SCALE,
    )
    return y0 + _prog_section_height(len(spec.items), spec.num_subcols)


def _draw_footer(
    rc: _RenderContext,
    summary: MixSummary,
    metrics: _LayoutMetrics,
    generated_at: datetime,
) -> None:
    y_px = scale_px(metrics.total_h - FOOTER_H)
    h_px = scale_px(FOOTER_H)
    w_px = scale_px(metrics.card_w)
    pad_px = scale_px(PAD)

    rc.draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=rc.palette.footer_bg)
    rc.draw.line([(0, y_px), (w_px, y_px)], fill=rc.palette.border_panel, width=SCALE)

    right_txt = f"Gerado em {generated_at:%d/%m/%Y %H:%M}"
    right_w = text_width(rc.draw, right_txt, rc.fonts["footer"])
    _draw_text_in_box(
        rc,
        right_txt,
        _CellStyle("footer", rc.palette.text_muted, align="right"),
        (w_px - pad_px - right_w - scale_px(10), y_px, right_w + scale_px(20), h_px),
    )
    left_txt = (
        f"Mix Programações Tingimento · MPT-09 · Semana {summary.window.week_key}"
    )
    _draw_text_in_box(
        rc,
        left_txt,
        _CellStyle("footer", rc.palette.text_secondary),
        (pad_px - scale_px(10), y_px, w_px - 2 * pad_px - right_w, h_px),
    )


def _render_canvas(
    rc: _RenderContext,
    summary: MixSummary,
    metrics: _LayoutMetrics,
    ts: datetime,
) -> None:
    rc.draw.rectangle(
        [(0, 0), (scale_px(metrics.card_w), scale_px(metrics.total_h))],
        fill=rc.palette.bg_canvas,
    )
    _draw_left_header(rc, summary, PAD, PAD)
    y_fluxo_end = _draw_mix_table(
        rc,
        col1_title="Fluxo",
        rows=summary.fluxos,
        total_kg=None,
        y0=PAD + LEFT_HEADER_H + SECTION_GAP,
    )
    _draw_mix_table(
        rc,
        col1_title="Processo de Tingimento",
        rows=summary.processos,
        total_kg=summary.total_kg,
        y0=y_fluxo_end + SECTION_GAP,
    )

    y_right_end = _draw_programacoes_section(
        rc,
        _SectionSpec(
            title="Programações — Matriz",
            items=summary.programacoes_matriz,
            subtotal_label="Subtotal Matriz",
            subtotal_kg=summary.total_matriz_kg,
            num_subcols=metrics.matriz_subcols,
        ),
        x0=metrics.right_x,
        y0=PAD,
        panel_w=metrics.right_w,
    )
    if summary.programacoes_clientes:
        _draw_programacoes_section(
            rc,
            _SectionSpec(
                title="Programações — Clientes",
                items=summary.programacoes_clientes,
                subtotal_label="Subtotal Clientes",
                subtotal_kg=summary.total_clientes_kg,
                num_subcols=metrics.clientes_subcols,
            ),
            x0=metrics.right_x,
            y0=y_right_end + SECTION_GAP,
            panel_w=metrics.right_w,
        )

    _draw_footer(rc, summary, metrics, ts)


def build_card_image(
    summary: MixSummary,
    out_path: str | Path,
    *,
    theme: str = "light",
    max_programacoes_per_col: int = 20,
    generated_at: datetime | None = None,
) -> Path:
    """Renderiza o card PNG 2x (LANCZOS) para ``out_path`` no tema escolhido."""
    palette = get_palette(theme)
    metrics = _compute_layout(summary, max_programacoes_per_col)
    fonts = _load_fonts(SCALE)
    ts = generated_at or datetime.now()

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        _render_canvas(
            _RenderContext(draw=draw, palette=palette, fonts=fonts),
            summary,
            metrics,
            ts,
        )

    save_card_image_atomic(
        str(Path(out_path)),
        metrics.total_h,
        _draw,
        width=metrics.card_w,
        scale=SCALE,
    )
    return Path(out_path)
