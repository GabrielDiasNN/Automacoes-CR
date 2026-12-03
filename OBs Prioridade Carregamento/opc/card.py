# {
#   "version": "1.0.0",
#   "description": "Renderizacao de cards PNG 2x (1140px) da OPC-08 para Filiais e Clientes"
# }
"""Camada de renderizacao de cards PNG 2x (1140px, LANCZOS) da OPC-08.

Suporta dois tipos de card no mesmo padrao Sala de Instrumentacao:
- ``FILIAL``: OBs Vendas Programadas · Filiais (carregamento noturno);
- ``CLIENTE``: OBs Clientes · Venda e Terceiros (horario comercial).
"""

# pylint: disable=import-error
from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, NamedTuple

from PIL import ImageDraw

_OPC_PKG_DIR = Path(__file__).resolve().parent
_AUTO_DIR = _OPC_PKG_DIR.parent
_LIB_PY_DIR = _AUTO_DIR.parent / "lib" / "python"
if str(_LIB_PY_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_PY_DIR))

from card_pagination import DEFAULT_MAX_MESSAGE_CHARS  # noqa: E402
from card_render import (  # noqa: E402
    BG_CANVAS,
    BG_SURFACE,
    BG_SURFACE_UP,
    BORDER_SUBTLE,
    RGB,
    SCALE,
    SIGNAL_AMBER,
    SIGNAL_BLUE,
    SIGNAL_BLUE_LIGHT,
    SIGNAL_CYAN,
    SIGNAL_GREEN,
    SIGNAL_ORANGE,
    SIGNAL_RED,
    SIGNAL_RED_BRIGHT,
    SIGNAL_YELLOW_LIGHT,
    SOLID_AMBER,
    TEXT_DIM,
    TEXT_MAIN,
    TEXT_SECONDARY,
    TEXT_WHITE,
    TINT_AMBER,
    TINT_BLUE,
    TINT_GHOST,
    TINT_GREEN,
    TINT_ORANGE,
    TINT_PURPLE,
    TINT_RED,
    TRACK_BG,
    WHATSAPP_MAX_ASPECT,
    CardBox,
    CardHeaderSpec,
    ColumnSpec,
    FontType,
    PillSpec,
    TintStyle,
    center_text_y,
    draw_column_header,
    draw_instrument_footer,
    draw_instrument_header,
    draw_soft_pill,
    draw_subbar,
    load_font,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)

# ── Dimensoes logicas 1x (renderizacao fisica em 2x + LANCZOS) ───────────────
CARD_W = 1140
PAD_X = 22
HEADER_H = 60
SUBBAR_H = 30
PLACAR_CARD_H = 54
PLACAR_GAP = 10
COL_HEADER_H = 28
SECTION_H = 32
PHASE_H = 28
ROW_H = 40
SUBROW_CQ_H = 24
FOOTER_H = 38
MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS

# ── Paleta Sala de Instrumentacao ────────────────────────────────────────────
BG_PLACAR_BAR = BG_CANVAS
BG_PLACAR_CARD = BG_SURFACE_UP
BG_PHASE = BG_SURFACE_UP
BG_PHASE_ATR = (52, 20, 26)
BG_ROW_EVEN = BG_CANVAS
BG_ROW_ODD = BG_SURFACE
BG_ROW_ATR = TINT_RED[0]

BORDER_PHASE = (54, 67, 82)
BORDER_ATR = TINT_RED[1]

TINT_TEAL: TintStyle = ((16, 46, 52), (45, 138, 148), (153, 246, 228))

# Semantica estrita: Vermelho (ATRASADO) > Laranja (D0) > Azul-aco (D-1)
SECAO_ESTILO: dict[str, tuple[str, RGB, RGB, RGB]] = {
    "ATRASADO": ("ATRASADO", SIGNAL_RED, TINT_RED[0], SIGNAL_RED_BRIGHT),
    "D0": ("Carrega hoje (D0)", SIGNAL_ORANGE, (36, 25, 20), (253, 186, 116)),
    "D-1": ("Carrega amanhã (D-1)", SIGNAL_BLUE, (20, 29, 44), SIGNAL_BLUE_LIGHT),
}

TAG_SOFT_ESTILO: dict[str, TintStyle] = {
    "TRAVADA": TINT_RED,
    "FALTA EMBALAR": TINT_AMBER,
    "PRÉ-TIN": TINT_BLUE,
    "COMPL": TINT_PURPLE,
    "NC CQ": TINT_RED,
    "NOVA": TINT_GHOST,
    "AVANÇOU": TINT_GREEN,
    "TERC": TINT_TEAL,
}

# Tags renderizadas como texto mono limpo (sem caixa/pill) para reduzir ruido visual
_PLAIN_TAGS = frozenset({"NOVA", "AVANÇOU"})


def _build_column_specs(dest_label: str) -> tuple[ColumnSpec, ...]:
    return (
        ColumnSpec(key="NUMERO_OB", label="OB", x=22, width=68, align="left"),
        ColumnSpec(key="PLACA_KANBAN", label="Kanban", x=96, width=60, align="left"),
        ColumnSpec(key="PROGRAMACAO", label="Prog.", x=162, width=56, align="left"),
        ColumnSpec(key="FILIAL", label=dest_label, x=224, width=134, align="left"),
        ColumnSpec(key="EXPEDIREM", label="Entrega", x=364, width=52, align="center"),
        ColumnSpec(key="ALTERNATIVO", label="Alt.", x=422, width=52, align="left"),
        ColumnSpec(key="DESCRICAO", label="Descrição", x=480, width=166, align="left"),
        ColumnSpec(key="QT_PECAS", label="Pçs", x=652, width=44, align="right"),
        ColumnSpec(key="QT_KILOS", label="Kg", x=702, width=66, align="right"),
        ColumnSpec(
            key="TEMPO_PARADO_FMT", label="Parado", x=774, width=54, align="right"
        ),
        ColumnSpec(key="TAGS", label="Status", x=840, width=278, align="left"),
    )


COLUMN_SPECS_FILIAL: tuple[ColumnSpec, ...] = _build_column_specs("Filial")
COLUMN_SPECS_CLIENTE: tuple[ColumnSpec, ...] = _build_column_specs("Cliente")
COLUMN_SPECS: tuple[ColumnSpec, ...] = COLUMN_SPECS_FILIAL

_NUMERIC_KEYS = frozenset(
    {
        "QT_PECAS",
        "QT_KILOS",
        "TEMPO_PARADO_FMT",
        "EXPEDIREM",
        "ALTERNATIVO",
        "PROGRAMACAO",
    }
)


def normalizar_tipo_card(tipo_card: str) -> str:
    """Valida e normaliza o tipo do card para ``FILIAL`` ou ``CLIENTE``."""
    norm = str(tipo_card or "FILIAL").strip().upper()
    if norm not in ("FILIAL", "CLIENTE"):
        raise ValueError(f"tipo_card invalido: {tipo_card!r}")
    return norm


def _load_fonts() -> dict[str, FontType]:
    return {
        "header": load_font(scale_px(19), bold=True),
        "header_sub": load_font(scale_px(12.5), bold=False),
        "header_kpi": load_font(scale_px(13.5), bold=True, mono=True),
        "kpi_title": load_font(scale_px(12), bold=True),
        "kpi_val": load_font(scale_px(14), bold=True, mono=True),
        "kpi_sub": load_font(scale_px(11.5), bold=False, mono=True),
        "cq_sub": load_font(scale_px(11.5), bold=False),
        "col_header": load_font(scale_px(11.5), bold=True),
        "section": load_font(scale_px(13.5), bold=True),
        "section_meta": load_font(scale_px(12), bold=False, mono=True),
        "phase": load_font(scale_px(12.5), bold=True),
        "phase_meta": load_font(scale_px(12), bold=True, mono=True),
        "ob": load_font(scale_px(14), bold=True, mono=True),
        "cell": load_font(scale_px(13), bold=False),
        "cell_bold": load_font(scale_px(13), bold=True),
        "num_cell": load_font(scale_px(13), bold=False, mono=True),
        "num_bold": load_font(scale_px(13), bold=True, mono=True),
        "kanban": load_font(scale_px(12.5), bold=True, mono=True),
        "tag": load_font(scale_px(11), bold=True, mono=True),
        "footer": load_font(scale_px(11.5), bold=False, mono=True),
    }


def _fmt_data_br(iso_or_yyyymmdd: str) -> str:
    txt = str(iso_or_yyyymmdd or "").strip().replace("-", "")
    if len(txt) == 8 and txt.isdigit():
        return f"{txt[6:8]}/{txt[4:6]}/{txt[0:4]}"
    return txt or "-"


def _fmt_data_curta(iso_or_yyyymmdd: str) -> str:
    """Formata data como DD/MM para exibicao compacta em colunas e chips."""
    txt = str(iso_or_yyyymmdd or "").strip().replace("-", "")
    if len(txt) == 8 and txt.isdigit():
        return f"{txt[6:8]}/{txt[4:6]}"
    return txt or "-"


def _safe_int_nonneg(valor: Any) -> int:
    if valor is None or isinstance(valor, bool):
        return 0
    try:
        num = float(valor)
    except (TypeError, ValueError, OverflowError):
        return 0
    if not math.isfinite(num) or num <= 0:
        return 0
    try:
        return int(num)
    except (ValueError, OverflowError):
        return 0


def _safe_float_nonneg(valor: Any) -> float:
    if valor is None or isinstance(valor, bool):
        return 0.0
    try:
        num = float(valor)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if not math.isfinite(num) or num <= 0:
        return 0.0
    return num


def _fmt_pecas(valor: Any) -> str:
    n = _safe_int_nonneg(valor)
    return str(n) if n > 0 else "-"


def _fmt_kg(valor: Any) -> str:
    kg = _safe_float_nonneg(valor)
    if kg <= 0:
        return "-"
    return f"{kg:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_kg_int(valor: Any) -> str:
    """Formata kg arredondado em pt-BR sem decimais para leitura rapida na legenda."""
    kg = _safe_float_nonneg(valor)
    return f"{round(kg):,}".replace(",", ".")


def _resumo_fases_pagina(page_rows: list[dict[str, Any]]) -> str:
    """Agrupa contagem de OBs por fase na pagina: `` `160-CDQ` (4) · `80-CLC` (7) ``."""
    contagem: dict[str, int] = {}
    for row in page_rows:
        cod = row.get("CODIGO_FASE")
        desc = sanitize_text(row.get("DESCRICAO_FASE")) or ""
        sigla = desc.split("-", 1)[0].strip() if desc else ""
        if cod is not None and sigla:
            chave = f"{cod}-{sigla}"
        elif cod is not None:
            chave = str(cod)
        else:
            chave = sigla or "Sem fase"
        contagem[chave] = contagem.get(chave, 0) + 1
    return " · ".join(f"`{fase}` ({qtd})" for fase, qtd in contagem.items())


def _fmt_fase_label(row: dict[str, Any]) -> str:
    cod = row.get("CODIGO_FASE")
    desc = sanitize_text(row.get("DESCRICAO_FASE")) or "Sem fase"
    if cod is not None:
        return f"{cod} · {desc}"
    return desc


def _estilo_tag(tag: str) -> TintStyle:
    if tag in TAG_SOFT_ESTILO:
        return TAG_SOFT_ESTILO[tag]
    if "EXP" in tag:
        return TINT_RED
    if "PÓS-TIN" in tag or "TIN" in tag or "RMC" in tag:
        return TINT_ORANGE
    return TINT_GHOST


def _cor_progresso_kpi(janela: str, pct: int) -> RGB:
    """Cor semantica da barra de progresso sem falso alerta vermelho em D-1."""
    if janela == "D-1":
        return SIGNAL_GREEN if pct >= 80 else SIGNAL_BLUE
    if janela == "D0":
        return SIGNAL_GREEN if pct >= 80 else SIGNAL_AMBER
    return SIGNAL_GREEN if pct >= 80 else SIGNAL_RED


def _filtrar_placar_relevante(
    placar: list[dict[str, Any]], rows: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    janelas_rows = {str(r.get("JANELA") or "") for r in (rows or [])}
    ocultar_d1 = (
        bool(rows)
        and "D-1" not in janelas_rows
        and bool(janelas_rows & {"ATRASADO", "D0"})
    )
    filtrados = [
        p
        for p in placar
        if not (
            str(p.get("janela", "")) == "ATRASADO"
            and _safe_int_nonneg(p.get("pendentes")) == 0
        )
        and not (ocultar_d1 and str(p.get("janela", "")) == "D-1")
    ]
    return filtrados[:8]


def _agrupar_janela_fase(
    rows: list[dict[str, Any]],
) -> list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]]:
    """Agrupa linhas em hierarquia Janela -> Fase mantendo a ordem de entrada."""
    janelas: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]] = []
    for row in rows:
        janela = str(row.get("JANELA") or "D0")
        fase_lbl = _fmt_fase_label(row)
        if row.get("_FASE_CONT"):
            fase_lbl = f"{fase_lbl} (cont.)"
        if not janelas or janelas[-1][0] != janela:
            janelas.append((janela, [(fase_lbl, [row])]))
            continue
        fases = janelas[-1][1]
        if not fases or fases[-1][0] != fase_lbl:
            fases.append((fase_lbl, [row]))
        else:
            fases[-1][1].append(row)
    return janelas


def paginate_by_phase_blocks(
    rows: list[dict[str, Any]],
    max_per_page: int = 20,
) -> list[list[dict[str, Any]]]:
    """Pagina OBs respeitando blocos (Janela, Fase) para evitar subtotais quebrados."""
    if max_per_page < 1:
        raise ValueError("max_per_page deve ser >= 1")
    if not rows:
        return []

    blocos: list[list[dict[str, Any]]] = []
    for row in rows:
        chave = (str(row.get("JANELA") or ""), row.get("CODIGO_FASE"))
        if (
            blocos
            and (
                str(blocos[-1][0].get("JANELA") or ""),
                blocos[-1][0].get("CODIGO_FASE"),
            )
            == chave
        ):
            blocos[-1].append(row)
        else:
            blocos.append([row])

    pages: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for bloco in blocos:
        if len(bloco) > max_per_page:
            if current:
                pages.append(current)
                current = []
            for start in range(0, len(bloco), max_per_page):
                tag = "_FASE_CONT" if start > 0 else "_FASE_PARCIAL"
                pages.append(
                    [{**r, tag: True} for r in bloco[start : start + max_per_page]]
                )
        elif current and len(current) + len(bloco) > max_per_page:
            pages.append(current)
            current = list(bloco)
        else:
            current.extend(bloco)

    if current:
        pages.append(current)
    return pages


def _draw_placar_barra(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[int, int, int, int],
    kpi_info: tuple[int, RGB, str],
    fonts: dict[str, FontType],
) -> None:
    pct, cor_bar, frac_txt = kpi_info
    x1, y1, x2, _ = bounds
    fw = text_width(draw, frac_txt, fonts["kpi_sub"])
    draw.text(
        (x2 - scale_px(12) - fw, y1 + scale_px(31)),
        frac_txt,
        font=fonts["kpi_sub"],
        fill=TEXT_SECONDARY,
    )
    bar_x1 = x1 + scale_px(12)
    bar_x2 = int(x2 - scale_px(20) - fw)
    if bar_x2 > bar_x1 + scale_px(20):
        draw.rounded_rectangle(
            (bar_x1, y1 + scale_px(36), bar_x2, y1 + scale_px(42)),
            radius=scale_px(3),
            fill=TRACK_BG,
        )
        fill_w = int((bar_x2 - bar_x1) * max(0.0, min(1.0, pct / 100.0)))
        if fill_w > scale_px(4):
            draw.rounded_rectangle(
                (bar_x1, y1 + scale_px(36), bar_x1 + fill_w, y1 + scale_px(42)),
                radius=scale_px(3),
                fill=cor_bar,
            )


def _draw_placar_header(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[int, int, int, int],
    p: dict[str, Any],
    fonts: dict[str, FontType],
) -> tuple[int, RGB]:
    x1, y1, x2, y2 = bounds
    janela_p = str(p.get("janela", ""))
    is_atr = janela_p == "ATRASADO"

    draw.rounded_rectangle(
        bounds,
        radius=scale_px(6),
        fill=TINT_RED[0] if is_atr else BG_PLACAR_CARD,
        outline=BORDER_ATR if is_atr else BORDER_SUBTLE,
        width=SCALE,
    )
    draw.rounded_rectangle(
        (x1, y1 + scale_px(7), x1 + scale_px(4), y2 - scale_px(7)),
        radius=scale_px(2),
        fill=SECAO_ESTILO.get(janela_p, ("", SIGNAL_BLUE, BG_SURFACE, TEXT_WHITE))[1],
    )

    pct = _safe_int_nonneg(p.get("pct_prontas"))
    cor_bar = _cor_progresso_kpi(janela_p, pct)
    pw = text_width(draw, f"{pct}%", fonts["kpi_val"])
    draw.text(
        (x2 - scale_px(12) - pw, y1 + scale_px(8)),
        f"{pct}%",
        font=fonts["kpi_val"],
        fill=cor_bar,
    )

    destino = sanitize_text(p.get("filial") or p.get("cliente"))
    lbl = truncate_text(
        draw,
        (
            f"{'ATR · ' if is_atr else ''}"
            f"{_fmt_data_curta(str(p.get('expedirem') or ''))} · "
            f"{destino}"
        ),
        fonts["kpi_title"],
        x2 - x1 - pw - scale_px(34),
    )
    draw.text(
        (x1 + scale_px(12), y1 + scale_px(10)),
        lbl,
        font=fonts["kpi_title"],
        fill=SIGNAL_RED_BRIGHT if is_atr else TEXT_MAIN,
    )
    return pct, cor_bar


def _draw_placar_card(
    draw: ImageDraw.ImageDraw,
    card_info: tuple[dict[str, Any], float, float, float],
    fonts: dict[str, FontType],
) -> None:
    p, cx, cy, card_w = card_info
    bounds = (
        scale_px(cx),
        scale_px(cy),
        scale_px(cx + card_w),
        scale_px(cy + PLACAR_CARD_H),
    )
    pct, cor_bar = _draw_placar_header(draw, bounds, p, fonts)
    _draw_placar_barra(
        draw,
        bounds,
        (
            pct,
            cor_bar,
            f"{_safe_int_nonneg(p.get('prontas'))}/{_safe_int_nonneg(p.get('total'))}",
        ),
        fonts,
    )


def _draw_placar_bar(
    draw: ImageDraw.ImageDraw,
    placar: list[dict[str, Any]],
    col_header_y: int,
    fonts: dict[str, FontType],
) -> None:
    placar_top = HEADER_H + SUBBAR_H
    draw.rectangle(
        (0, scale_px(placar_top), scale_px(CARD_W), scale_px(col_header_y)),
        fill=BG_PLACAR_BAR,
    )
    cards_per_row = min(4, max(1, len(placar)))
    avail_w = CARD_W - 2 * PAD_X
    card_w = (avail_w - (cards_per_row - 1) * PLACAR_GAP) / cards_per_row
    for idx, p in enumerate(placar):
        cx = PAD_X + (idx % 4) * (card_w + PLACAR_GAP)
        cy = placar_top + 10 + (idx // 4) * (PLACAR_CARD_H + PLACAR_GAP)
        _draw_placar_card(draw, (p, cx, cy, card_w), fonts)


def _datas_ordenadas_curtas(rows: list[dict[str, Any]]) -> list[str]:
    """Ordena datas EXPEDIREM cronologicamente (YYYYMMDD) antes de formatar DD/MM."""
    chaves: dict[str, str] = {}
    for row in rows:
        raw = str(row.get("EXPEDIREM") or "").strip()
        if not raw:
            continue
        norm = raw.replace("-", "").replace("/", "")
        ordem = norm if len(norm) == 8 and norm.isdigit() else f"99999999_{raw}"
        chaves.setdefault(ordem, _fmt_data_curta(raw))
    return list(dict.fromkeys(chaves[k] for k in sorted(chaves)))


def _section_title_text(
    janela: str, sec_title: str, grupo_janela_rows: list[dict[str, Any]]
) -> str:
    datas_sec = _datas_ordenadas_curtas(grupo_janela_rows)
    if janela == "ATRASADO" and datas_sec:
        return f"ATRASADO · entrega {', '.join(datas_sec)}"
    if janela == "D0" and datas_sec:
        return f"Carrega hoje · {datas_sec[0]}"
    if janela == "D-1" and datas_sec:
        return f"Carrega amanhã · {datas_sec[0]}"
    return sec_title


def _draw_section_meta(
    draw: ImageDraw.ImageDraw,
    sec_ctx: tuple[str, list[dict[str, Any]], dict[str, Any]],
    y_info: tuple[int, int, RGB],
    fonts: dict[str, FontType],
) -> int:
    janela, grupo_janela_rows, contagem = sec_ctx
    y_sec, h_sec, meta_color = y_info
    tot_global = _safe_int_nonneg(contagem.get(janela)) or len(grupo_janela_rows)
    sufixo = (
        f" (nesta pág. de {tot_global})" if len(grupo_janela_rows) < tot_global else ""
    )
    sec_meta = (
        f"{len(grupo_janela_rows)} OB(s){sufixo} · "
        f"{sum(_safe_int_nonneg(r.get('QT_PECAS')) for r in grupo_janela_rows)} pçs · "
        f"{_fmt_kg(sum(_safe_float_nonneg(r.get('QT_KILOS')) for r in grupo_janela_rows))} kg"
    )
    mw = text_width(draw, sec_meta, fonts["section_meta"])
    draw.text(
        (
            scale_px(CARD_W - PAD_X) - mw,
            center_text_y(draw, sec_meta, fonts["section_meta"], y_sec, h_sec),
        ),
        sec_meta,
        font=fonts["section_meta"],
        fill=meta_color,
    )
    return mw


def _draw_section_bar(
    draw: ImageDraw.ImageDraw,
    sec_ctx: tuple[str, list[dict[str, Any]], dict[str, Any], int],
    fonts: dict[str, FontType],
) -> None:
    janela, grupo_janela_rows, contagem, cur_y = sec_ctx
    sec_title, sec_accent, sec_bg, sec_txt_color = SECAO_ESTILO.get(
        janela, (janela, SIGNAL_BLUE, BG_SURFACE, TEXT_WHITE)
    )
    y_sec, h_sec = scale_px(cur_y), scale_px(SECTION_H)
    draw.rectangle((0, y_sec, scale_px(CARD_W), y_sec + h_sec), fill=sec_bg)
    draw.rectangle((0, y_sec, scale_px(6), y_sec + h_sec), fill=sec_accent)
    draw.line(
        (0, y_sec + h_sec - SCALE, scale_px(CARD_W), y_sec + h_sec - SCALE),
        fill=BORDER_ATR if janela == "ATRASADO" else BORDER_SUBTLE,
        width=SCALE,
    )
    draw.ellipse(
        (
            scale_px(PAD_X),
            y_sec + h_sec // 2 - scale_px(4),
            scale_px(PAD_X + 8),
            y_sec + h_sec // 2 + scale_px(4),
        ),
        fill=sec_accent,
    )

    mw = _draw_section_meta(
        draw,
        (janela, grupo_janela_rows, contagem),
        (y_sec, h_sec, sec_txt_color if janela == "ATRASADO" else TEXT_SECONDARY),
        fonts,
    )
    titulo = truncate_text(
        draw,
        _section_title_text(janela, sec_title, grupo_janela_rows),
        fonts["section"],
        max(0, scale_px(CARD_W - 2 * PAD_X - 24) - mw),
    )
    if titulo:
        draw.text(
            (
                scale_px(PAD_X + 16),
                center_text_y(draw, titulo, fonts["section"], y_sec, h_sec),
            ),
            titulo,
            font=fonts["section"],
            fill=sec_txt_color,
        )


def _draw_phase_totals(
    draw: ImageDraw.ImageDraw,
    fase_rows: list[dict[str, Any]],
    y_info: tuple[int, int, bool],
    fonts: dict[str, FontType],
) -> int:
    y_ph, h_ph, is_atrasado = y_info
    ph_pcs = sum(_safe_int_nonneg(r.get("QT_PECAS")) for r in fase_rows)
    ph_kg_txt = _fmt_kg(sum(_safe_float_nonneg(r.get("QT_KILOS")) for r in fase_rows))
    is_parcial = any(r.get("_FASE_CONT") or r.get("_FASE_PARCIAL") for r in fase_rows)
    ph_obs_txt = (
        f"{'Subtotal (pág.):' if is_parcial else 'Subtotal:'} {len(fase_rows)} OB(s)"
    )
    col_pcs = COLUMN_SPECS[7]
    col_kg = COLUMN_SPECS[8]
    subtotal_x = scale_px(col_pcs.x - 18) - text_width(
        draw, ph_obs_txt, fonts["phase_meta"]
    )

    draw.text(
        (
            subtotal_x,
            center_text_y(draw, ph_obs_txt, fonts["phase_meta"], y_ph, h_ph),
        ),
        ph_obs_txt,
        font=fonts["phase_meta"],
        fill=SIGNAL_YELLOW_LIGHT if is_atrasado else TEXT_SECONDARY,
    )
    draw.text(
        (
            scale_px(col_pcs.x + col_pcs.width)
            - text_width(draw, str(ph_pcs), fonts["phase_meta"]),
            center_text_y(draw, str(ph_pcs), fonts["phase_meta"], y_ph, h_ph),
        ),
        str(ph_pcs),
        font=fonts["phase_meta"],
        fill=TEXT_WHITE,
    )
    draw.text(
        (
            scale_px(col_kg.x + col_kg.width)
            - text_width(draw, ph_kg_txt, fonts["phase_meta"]),
            center_text_y(draw, ph_kg_txt, fonts["phase_meta"], y_ph, h_ph),
        ),
        ph_kg_txt,
        font=fonts["phase_meta"],
        fill=TEXT_WHITE,
    )
    return subtotal_x


def _draw_phase_bar(
    draw: ImageDraw.ImageDraw,
    phase_ctx: tuple[str, list[dict[str, Any]], str, int],
    fonts: dict[str, FontType],
) -> None:
    fase_lbl, fase_rows, janela, cur_y = phase_ctx
    is_atrasado = janela == "ATRASADO"
    sec_accent = SECAO_ESTILO.get(janela, ("", SIGNAL_BLUE, BG_SURFACE, TEXT_WHITE))[1]
    y_ph, h_ph = scale_px(cur_y), scale_px(PHASE_H)
    draw.rectangle(
        (0, y_ph, scale_px(CARD_W), y_ph + h_ph),
        fill=BG_PHASE_ATR if is_atrasado else BG_PHASE,
    )
    draw.rectangle(
        (0, y_ph, scale_px(6 if is_atrasado else 4), y_ph + h_ph), fill=sec_accent
    )
    draw.line(
        (0, y_ph + h_ph - SCALE, scale_px(CARD_W), y_ph + h_ph - SCALE),
        fill=BORDER_ATR if is_atrasado else BORDER_PHASE,
        width=SCALE,
    )
    subtotal_x = _draw_phase_totals(draw, fase_rows, (y_ph, h_ph, is_atrasado), fonts)
    max_fase_w = max(0, subtotal_x - scale_px(PAD_X + 16))
    fase_fit = truncate_text(draw, fase_lbl, fonts["phase"], max_fase_w)
    if fase_fit:
        draw.text(
            (
                scale_px(PAD_X + 4),
                center_text_y(draw, fase_fit, fonts["phase"], y_ph, h_ph),
            ),
            fase_fit,
            font=fonts["phase"],
            fill=TEXT_WHITE if is_atrasado else SIGNAL_CYAN,
        )


def _cell_style(
    key: str, row: dict[str, Any], is_atrasado: bool, fonts: dict[str, FontType]
) -> tuple[FontType, RGB]:
    is_num = key in _NUMERIC_KEYS
    font_use = (
        fonts["num_bold"]
        if (is_atrasado and is_num)
        else (
            fonts["num_cell"]
            if is_num
            else fonts["cell_bold"] if is_atrasado else fonts["cell"]
        )
    )
    cor_txt = TEXT_WHITE if is_atrasado else TEXT_MAIN
    horas_num = row.get("HORAS_PARADO")

    if key == "TEMPO_PARADO_FMT":
        if is_atrasado:
            return fonts["num_bold"], SIGNAL_YELLOW_LIGHT
        if isinstance(horas_num, (int, float)) and horas_num >= 24.0:
            return fonts["num_bold"], SIGNAL_RED_BRIGHT
        if isinstance(horas_num, (int, float)) and horas_num >= 8.0:
            return font_use, (253, 186, 116)
    elif key == "EXPEDIREM":
        return (
            (fonts["num_bold"], SIGNAL_YELLOW_LIGHT)
            if is_atrasado
            else (font_use, TEXT_SECONDARY)
        )
    elif key in ("ALTERNATIVO", "PROGRAMACAO") and not is_atrasado:
        return font_use, TEXT_SECONDARY
    return font_use, cor_txt


def _resolve_cell_text(row: dict[str, Any], key: str) -> str:
    if key == "QT_PECAS":
        return _fmt_pecas(row.get(key))
    if key == "QT_KILOS":
        return _fmt_kg(row.get(key))
    if key == "EXPEDIREM":
        return _fmt_data_curta(str(row.get(key) or ""))
    if key == "FILIAL":
        return sanitize_text(row.get("FILIAL") or row.get("CLIENTE")) or "-"
    return sanitize_text(row.get(key)) or "-"


def _cell_x(x: int, width: int, align: str, tw: int) -> float:
    if align == "right":
        return float(scale_px(x + width) - tw)
    if align == "center":
        return float(scale_px(x) + (scale_px(width) - tw) / 2.0)
    return float(scale_px(x))


def _draw_row_cells(
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[dict[str, Any], bool, int, int],
    fonts: dict[str, FontType],
) -> None:
    row, is_atrasado, y_row, h_row = row_ctx
    for col in COLUMN_SPECS[2:10]:
        font_use, cor_txt = _cell_style(col.key, row, is_atrasado, fonts)
        val = truncate_text(
            draw,
            _resolve_cell_text(row, col.key),
            font_use,
            scale_px(col.width - 4),
        )
        tx = _cell_x(col.x, col.width, col.align, text_width(draw, val, font_use))
        draw.text(
            (tx, center_text_y(draw, val, font_use, y_row, h_row)),
            val,
            font=font_use,
            fill=cor_txt,
        )


def _draw_row_tags(
    draw: ImageDraw.ImageDraw,
    tags: list[Any],
    row_y: tuple[int, int],
    fonts: dict[str, FontType],
) -> None:
    y_row, h_row = row_y
    col_tags = COLUMN_SPECS[10]
    tx_tag = scale_px(col_tags.x)
    max_tx = scale_px(col_tags.x + col_tags.width)
    for tag in tags:
        t_str = sanitize_text(tag, default="")
        if not t_str:
            continue
        if t_str in _PLAIN_TAGS:
            tw_plain = int(text_width(draw, t_str, fonts["tag"]))
            if tx_tag + tw_plain > max_tx:
                break
            draw.text(
                (tx_tag, center_text_y(draw, t_str, fonts["tag"], y_row, h_row)),
                t_str,
                font=fonts["tag"],
                fill=SIGNAL_GREEN if t_str == "AVANÇOU" else TEXT_DIM,
            )
            tx_tag += tw_plain + scale_px(8)
            continue

        tw_tag = int(text_width(draw, t_str, fonts["tag"])) + scale_px(8)
        if tx_tag + tw_tag > max_tx:
            break
        draw_soft_pill(
            draw,
            PillSpec(
                box=(tx_tag, y_row + scale_px(9), tw_tag, scale_px(22)),
                texto=t_str,
                style=_estilo_tag(t_str),
                radius=4,
            ),
            fonts["tag"],
        )
        tx_tag += tw_tag + scale_px(3)


def _draw_cq_subrow(
    draw: ImageDraw.ImageDraw,
    sub_ctx: tuple[str, int, RGB, RGB, RGB],
    fonts: dict[str, FontType],
) -> int:
    cq_detalhe, cur_y, bg, div_cor, sec_accent = sub_ctx
    y_sub, h_sub = scale_px(cur_y), scale_px(SUBROW_CQ_H)
    draw.rectangle((0, y_sub, scale_px(CARD_W), y_sub + h_sub), fill=bg)
    draw.rectangle(
        (0, y_sub, scale_px(6 if bg == BG_ROW_ATR else 4), y_sub + h_sub),
        fill=sec_accent,
    )
    draw.line(
        (0, y_sub + h_sub - SCALE, scale_px(CARD_W), y_sub + h_sub - SCALE),
        fill=div_cor,
        width=SCALE,
    )
    kanban_x = COLUMN_SPECS[1].x
    sub_txt = truncate_text(
        draw,
        f"CQ: {cq_detalhe}",
        fonts["cq_sub"],
        scale_px(CARD_W - kanban_x - PAD_X),
    )
    draw.text(
        (
            scale_px(kanban_x),
            center_text_y(draw, sub_txt, fonts["cq_sub"], y_sub, h_sub) - SCALE,
        ),
        sub_txt,
        font=fonts["cq_sub"],
        fill=SIGNAL_YELLOW_LIGHT if cq_detalhe.startswith("NC:") else SIGNAL_BLUE_LIGHT,
    )
    return cur_y + SUBROW_CQ_H


def _draw_ob_ident_e_kanban(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    is_atrasado: bool,
    y_info: tuple[int, int],
    fonts: dict[str, FontType],
) -> None:
    y_row, h_row = y_info
    col_ob = COLUMN_SPECS[0]
    col_kb = COLUMN_SPECS[1]
    ob_txt = truncate_text(
        draw,
        sanitize_text(row.get("NUMERO_OB")),
        fonts["ob"],
        scale_px(col_ob.width),
    )
    if ob_txt:
        draw.text(
            (
                scale_px(col_ob.x),
                center_text_y(draw, ob_txt, fonts["ob"], y_row, h_row),
            ),
            ob_txt,
            font=fonts["ob"],
            fill=TEXT_WHITE if is_atrasado else TEXT_MAIN,
        )
    kb_raw = sanitize_text(row.get("PLACA_KANBAN"), default="—")
    kb_val = "—" if kb_raw in {"-", "—", ""} else kb_raw
    kb_font = fonts["kanban"] if kb_val != "—" else fonts["num_cell"]
    kb_fit = truncate_text(draw, kb_val, kb_font, scale_px(col_kb.width))
    if kb_fit:
        draw.text(
            (
                scale_px(col_kb.x),
                center_text_y(draw, kb_fit, kb_font, y_row, h_row),
            ),
            kb_fit,
            font=kb_font,
            fill=(
                (TEXT_WHITE if is_atrasado else TEXT_MAIN)
                if kb_val != "—"
                else TEXT_DIM
            ),
        )


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[dict[str, Any], int, str, int],
    fonts: dict[str, FontType],
) -> int:
    row, idx, janela, cur_y = row_ctx
    is_atrasado = janela == "ATRASADO"
    sec_accent = SECAO_ESTILO.get(janela, ("", SIGNAL_BLUE, BG_SURFACE, TEXT_WHITE))[1]
    y_row, h_row = scale_px(cur_y), scale_px(ROW_H)
    bg = BG_ROW_ATR if is_atrasado else (BG_ROW_EVEN if idx % 2 == 0 else BG_ROW_ODD)
    div_cor = BORDER_ATR if is_atrasado else BORDER_SUBTLE

    cq_detalhe = str(row.get("CQ_DETALHE") or "").strip()
    draw.rectangle((0, y_row, scale_px(CARD_W), y_row + h_row), fill=bg)
    if not cq_detalhe:
        draw.line(
            (0, y_row + h_row - SCALE, scale_px(CARD_W), y_row + h_row - SCALE),
            fill=div_cor,
            width=SCALE,
        )
    draw.rectangle(
        (0, y_row, scale_px(6 if is_atrasado else 4), y_row + h_row), fill=sec_accent
    )

    _draw_ob_ident_e_kanban(draw, row, is_atrasado, (y_row, h_row), fonts)
    _draw_row_cells(draw, (row, is_atrasado, y_row, h_row), fonts)
    _draw_row_tags(draw, row.get("TAGS") or [], (y_row, h_row), fonts)
    cur_y += ROW_H
    return (
        _draw_cq_subrow(draw, (cq_detalhe, cur_y, bg, div_cor, sec_accent), fonts)
        if cq_detalhe
        else cur_y
    )


def _totais_pagina(rows: list[dict[str, Any]]) -> tuple[int, float]:
    soma_pecas = sum(_safe_int_nonneg(row.get("QT_PECAS")) for row in rows)
    soma_kg = sum(_safe_float_nonneg(row.get("QT_KILOS")) for row in rows)
    return soma_pecas, soma_kg


def _compute_layout_y(
    rows: list[dict[str, Any]],
    placar: list[dict[str, Any]],
    arvore: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]],
) -> tuple[int, int, int]:
    placar_rows = ((len(placar) - 1) // 4 + 1) if placar else 0
    placar_h = (
        placar_rows * PLACAR_CARD_H + (placar_rows - 1) * PLACAR_GAP + 20
        if placar_rows
        else 0
    )
    col_header_y = HEADER_H + SUBBAR_H + placar_h
    body_start_y = col_header_y + COL_HEADER_H
    cq_subrows = sum(1 for r in rows if str(r.get("CQ_DETALHE") or "").strip())
    body_h = (
        len(arvore) * SECTION_H
        + sum(len(f) for _, f in arvore) * PHASE_H
        + len(rows) * ROW_H
        + cq_subrows * SUBROW_CQ_H
    )
    min_footer_y = math.ceil(CARD_W / WHATSAPP_MAX_ASPECT) - FOOTER_H
    return col_header_y, body_start_y, max(body_start_y + body_h, min_footer_y)


def _resolver_opc_accent(contagem: dict[str, Any], rows: list[dict[str, Any]]) -> RGB:
    if _safe_int_nonneg(contagem.get("ATRASADO")) > 0 or any(
        str(r.get("JANELA") or "") == "ATRASADO" for r in rows
    ):
        return SIGNAL_RED
    if _safe_int_nonneg(contagem.get("D0")) > 0 or any(
        str(r.get("JANELA") or "") == "D0" for r in rows
    ):
        return SOLID_AMBER
    return SIGNAL_BLUE


def _chrome_texto_por_tipo(
    payload: dict[str, Any],
    contagem: dict[str, Any],
    tipo_norm: str,
) -> tuple[str, str, str]:
    qtd_atr = _safe_int_nonneg(contagem.get("ATRASADO"))
    qtd_d0 = _safe_int_nonneg(contagem.get("D0"))
    qtd_d1 = _safe_int_nonneg(contagem.get("D-1"))
    sufixo_contagem = (
        f"Atrasado: {qtd_atr} · Hoje (D0): {qtd_d0} · Amanhã (D-1): {qtd_d1}"
    )
    if tipo_norm == "CLIENTE":
        data_raw = str(
            payload.get("data_operacional_clientes")
            or payload.get("data_operacional")
            or ""
        )
        return (
            "OBs Clientes · Venda e Terceiros",
            f"Horário comercial · Data: {_fmt_data_br(data_raw)} · {sufixo_contagem}",
            "Clientes",
        )
    data_raw = str(payload.get("data_operacional") or "")
    return (
        "OBs Vendas Programadas · Filiais",
        f"Carregamento noturno · Dia op.: {_fmt_data_br(data_raw)} · {sufixo_contagem}",
        "Filiais",
    )


def _build_footer_texts(
    rows: list[dict[str, Any]],
    tot_exib: int,
    escopo_footer: str,
    page_info: tuple[int, int] | None,
) -> tuple[str, str]:
    soma_pecas, soma_kg = _totais_pagina(rows)
    agora_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    footer_left = (
        f"OPC-08 · {escopo_footer} · Exibindo {len(rows)} de {tot_exib} OBs · "
        f"Total página: {soma_pecas} pçs · {_fmt_kg(soma_kg)} kg"
    )
    footer_right = (
        f"Card {page_info[0]}/{page_info[1]} · {agora_str}" if page_info else agora_str
    )
    return footer_left, footer_right


def _build_opc_chrome(
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
    tipo_card: str,
) -> tuple[CardHeaderSpec, str, str]:
    contagem: dict[str, Any] = payload.get("contagem_janelas", {})
    tot_exib = total_batch_obs if total_batch_obs is not None else len(rows)
    right_txt = (
        f"Pág. {page_info[0]}/{page_info[1]} · {len(rows)} de {tot_exib} OBs"
        if page_info
        else f"{tot_exib} {'OB em alerta' if tot_exib == 1 else 'OBs em alerta'}"
    )
    title, subtitle, escopo_footer = _chrome_texto_por_tipo(
        payload, contagem, normalizar_tipo_card(tipo_card)
    )
    header_spec = CardHeaderSpec(
        title=title,
        subtitle=subtitle,
        right_text=right_txt,
        accent=_resolver_opc_accent(contagem, rows),
        right_sub=f"Exibindo {len(rows)} OB(s)",
    )
    footer_left, footer_right = _build_footer_texts(
        rows, tot_exib, escopo_footer, page_info
    )
    return header_spec, footer_left, footer_right


def _draw_card_body(
    draw: ImageDraw.ImageDraw,
    arvore: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]],
    contagem: dict[str, Any],
    body_start_y: int,
    fonts: dict[str, FontType],
) -> None:
    cur_y = body_start_y
    for janela, fases in arvore:
        _draw_section_bar(
            draw,
            (janela, [r for _, fr in fases for r in fr], contagem, cur_y),
            fonts,
        )
        cur_y += SECTION_H
        for fase_lbl, fase_rows in fases:
            _draw_phase_bar(draw, (fase_lbl, fase_rows, janela, cur_y), fonts)
            cur_y += PHASE_H
            for idx, row in enumerate(fase_rows):
                cur_y = _draw_ob_row(draw, (row, idx, janela, cur_y), fonts)


class _CardRenderData(NamedTuple):
    contagem: dict[str, Any]
    placar: list[dict[str, Any]]
    arvore: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]]
    col_specs: tuple[ColumnSpec, ...]


def _render_card_canvas(
    draw: ImageDraw.ImageDraw,
    data: _CardRenderData,
    layout: tuple[int, int, int],
    chrome: tuple[CardHeaderSpec, str, str],
) -> None:
    col_header_y, body_start_y, footer_y = layout
    header_spec, footer_left, footer_right = chrome
    fonts = _load_fonts()
    draw_instrument_header(
        draw, header_spec, fonts, CardBox(width=CARD_W, height=HEADER_H, pad=PAD_X)
    )
    draw_subbar(
        draw,
        header_spec.subtitle,
        fonts["header_sub"],
        CardBox(width=CARD_W, height=SUBBAR_H, pad=PAD_X, y0=HEADER_H),
        right_text=header_spec.right_sub,
    )
    if data.placar:
        _draw_placar_bar(draw, data.placar, col_header_y, fonts)
    draw_column_header(
        draw,
        data.col_specs,
        fonts["col_header"],
        CardBox(width=CARD_W, height=COL_HEADER_H, y0=col_header_y),
    )
    _draw_card_body(draw, data.arvore, data.contagem, body_start_y, fonts)
    draw_instrument_footer(
        draw,
        footer_left,
        footer_right,
        fonts["footer"],
        CardBox(width=CARD_W, height=FOOTER_H, pad=PAD_X, y0=footer_y),
    )


def build_card_image(
    payload: dict[str, Any],
    out_path: str = "card.png",
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
    tipo_card: str = "FILIAL",
) -> None:
    """Renderiza o card PNG 2x (1140px, LANCZOS) agrupado por Janela > Fase."""
    tipo_norm = normalizar_tipo_card(tipo_card)
    rows: list[dict[str, Any]] = payload.get("rows", [])
    placar_key = "placar_clientes" if tipo_norm == "CLIENTE" else "placar_filiais"
    placar = _filtrar_placar_relevante(
        payload.get("placar") or payload.get(placar_key, []), rows
    )
    arvore = _agrupar_janela_fase(rows)
    layout = _compute_layout_y(rows, placar, arvore)
    chrome = _build_opc_chrome(payload, rows, page_info, total_batch_obs, tipo_norm)
    data = _CardRenderData(
        contagem=payload.get("contagem_janelas", {}),
        placar=placar,
        arvore=arvore,
        col_specs=(
            COLUMN_SPECS_CLIENTE if tipo_norm == "CLIENTE" else COLUMN_SPECS_FILIAL
        ),
    )

    save_card_image_atomic(
        out_path,
        layout[2] + FOOTER_H,
        lambda draw: _render_card_canvas(draw, data, layout, chrome),
        width=CARD_W,
        scale=SCALE,
    )
