# {
#   "version": "3.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Le ovp_result.json e gera card(s) PNG 2x (1140px) alinhados a Sala de Instrumentacao"
# }
"""Camada de apresentacao industrial (Sala de Instrumentacao) da OVP-08.

Cards PNG em 1140px (supersampling 2x + LANCZOS) otimizados para leitura em
celular (WhatsApp), com:
- paginacao consciente de bloco (evita quebrar uma fase entre paginas);
- semantica de cores estrita: Vermelho (ATRASADO) > Laranja (D0) > Azul-aco (D-1);
- mini-cards de progresso por filial sem falso alerta vermelho em D-1;
- coluna Kanban sem caixa decorativa e tags filtradas por acionabilidade.
"""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import contextlib
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PIL import ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "lib" / "python"))
sys.path.insert(0, str(SCRIPT_DIR))

from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from card_pagination import (  # noqa: E402
    DEFAULT_MAX_MESSAGE_CHARS,
    cleanup_stale_page_images,
    extract_ob_id,
    write_atomic_text,
)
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
    load_validated_payload,
    resolve_manifest_path,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)
from rules import OvpConfig  # noqa: E402

ensure_utf8_streams()

CONFIG_FILE = SCRIPT_DIR / "config.json"
RESULT_FILE = str(SCRIPT_DIR / "ovp_result.json")
MESSAGE_FILE = str(SCRIPT_DIR / "message.txt")
CARD_FILE = str(SCRIPT_DIR / "card.png")
CARDS_MANIFEST_FILE = str(SCRIPT_DIR / "cards_manifest.json")

log = make_logger("OVP-FORMAT")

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
}

# Tags renderizadas como texto mono limpo (sem caixa/pill) para reduzir ruido visual
_PLAIN_TAGS = frozenset({"NOVA", "AVANÇOU"})

COLUMNS: tuple[tuple[str, str, int, int, str], ...] = (
    ("NUMERO_OB", "OB", 22, 68, "left"),
    ("PLACA_KANBAN", "Kanban", 96, 62, "left"),
    ("PROGRAMACAO", "Prog.", 164, 60, "left"),
    ("FILIAL", "Filial", 230, 132, "left"),
    ("EXPEDIREM", "Entrega", 368, 54, "center"),
    ("ALTERNATIVO", "Alt.", 428, 54, "left"),
    ("DESCRICAO", "Descrição", 488, 184, "left"),
    ("QT_PECAS", "Pçs", 678, 46, "right"),
    ("QT_KILOS", "Kg", 730, 72, "right"),
    ("TEMPO_PARADO_FMT", "Parado", 810, 64, "right"),
    ("TAGS", "Status", 892, 226, "left"),
)

COLUMN_SPECS: tuple[ColumnSpec, ...] = tuple(
    ColumnSpec(key=k, label=lbl, x=x, width=w, align=al) for k, lbl, x, w, al in COLUMNS
)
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

    lbl = truncate_text(
        draw,
        (
            f"{'ATR · ' if is_atr else ''}"
            f"{_fmt_data_curta(str(p.get('expedirem') or ''))} · "
            f"{sanitize_text(p.get('filial'))}"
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
    subtotal_x = scale_px(COLUMNS[7][2] - 18) - text_width(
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
            scale_px(COLUMNS[7][2] + COLUMNS[7][3])
            - text_width(draw, str(ph_pcs), fonts["phase_meta"]),
            center_text_y(draw, str(ph_pcs), fonts["phase_meta"], y_ph, h_ph),
        ),
        str(ph_pcs),
        font=fonts["phase_meta"],
        fill=TEXT_WHITE,
    )
    draw.text(
        (
            scale_px(COLUMNS[8][2] + COLUMNS[8][3])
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
    for key, _, x, width, align in COLUMNS[2:10]:
        font_use, cor_txt = _cell_style(key, row, is_atrasado, fonts)
        val = truncate_text(
            draw, _resolve_cell_text(row, key), font_use, scale_px(width - 4)
        )
        tx = _cell_x(x, width, align, text_width(draw, val, font_use))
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
    tx_tag = scale_px(COLUMNS[10][2])
    max_tx = scale_px(COLUMNS[10][2] + COLUMNS[10][3])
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
    sub_txt = truncate_text(
        draw,
        f"CQ: {cq_detalhe}",
        fonts["cq_sub"],
        scale_px(CARD_W - COLUMNS[1][2] - PAD_X),
    )
    draw.text(
        (
            scale_px(COLUMNS[1][2]),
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
    ob_txt = truncate_text(
        draw,
        sanitize_text(row.get("NUMERO_OB")),
        fonts["ob"],
        scale_px(COLUMNS[0][3]),
    )
    if ob_txt:
        draw.text(
            (
                scale_px(COLUMNS[0][2]),
                center_text_y(draw, ob_txt, fonts["ob"], y_row, h_row),
            ),
            ob_txt,
            font=fonts["ob"],
            fill=TEXT_WHITE if is_atrasado else TEXT_MAIN,
        )
    kb_raw = sanitize_text(row.get("PLACA_KANBAN"), default="—")
    kb_val = "—" if kb_raw in {"-", "—", ""} else kb_raw
    kb_font = fonts["kanban"] if kb_val != "—" else fonts["num_cell"]
    kb_fit = truncate_text(draw, kb_val, kb_font, scale_px(COLUMNS[1][3]))
    if kb_fit:
        draw.text(
            (
                scale_px(COLUMNS[1][2]),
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


def _resolver_ovp_accent(contagem: dict[str, Any], rows: list[dict[str, Any]]) -> RGB:
    if _safe_int_nonneg(contagem.get("ATRASADO")) > 0 or any(
        str(r.get("JANELA") or "") == "ATRASADO" for r in rows
    ):
        return SIGNAL_RED
    if _safe_int_nonneg(contagem.get("D0")) > 0 or any(
        str(r.get("JANELA") or "") == "D0" for r in rows
    ):
        return SOLID_AMBER
    return SIGNAL_BLUE


def _build_ovp_chrome(
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
) -> tuple[CardHeaderSpec, str, str]:
    contagem: dict[str, Any] = payload.get("contagem_janelas", {})
    tot_exib = total_batch_obs if total_batch_obs is not None else len(rows)
    right_txt = (
        f"Pág. {page_info[0]}/{page_info[1]} · {len(rows)} de {tot_exib} OBs"
        if page_info
        else f"{tot_exib} {'OB em alerta' if tot_exib == 1 else 'OBs em alerta'}"
    )
    header_spec = CardHeaderSpec(
        title="OBs Vendas Programadas · Prioridade por fase",
        subtitle=(
            f"Dia operacional: {_fmt_data_br(str(payload.get('data_operacional', '')))} · "
            f"Atrasado: {contagem.get('ATRASADO', 0)} · Hoje (D0): {contagem.get('D0', 0)} · Amanhã (D-1): {contagem.get('D-1', 0)}"
        ),
        right_text=right_txt,
        accent=_resolver_ovp_accent(contagem, rows),
        right_sub=f"Exibindo {len(rows)} OB(s)",
    )
    soma_pecas, soma_kg = _totais_pagina(rows)
    agora_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    footer_left = f"OVP-08 · Exibindo {len(rows)} de {tot_exib} OBs · Total página: {soma_pecas} pçs · {_fmt_kg(soma_kg)} kg"
    footer_right = (
        f"Card {page_info[0]}/{page_info[1]} · {agora_str}" if page_info else agora_str
    )
    return header_spec, footer_left, footer_right


def build_card_image(
    payload: dict[str, Any],
    out_path: str = CARD_FILE,
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> None:
    """Renderiza o card PNG 2x (1140px, LANCZOS) agrupado por Janela > Fase."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    placar = _filtrar_placar_relevante(payload.get("placar_filiais", []), rows)
    arvore = _agrupar_janela_fase(rows)
    fonts = _load_fonts()
    col_header_y, body_start_y, footer_y = _compute_layout_y(rows, placar, arvore)
    header_spec, footer_left, footer_right = _build_ovp_chrome(
        payload, rows, page_info, total_batch_obs
    )

    def _draw(draw: ImageDraw.ImageDraw) -> None:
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
        if placar:
            _draw_placar_bar(draw, placar, col_header_y, fonts)
        draw_column_header(
            draw,
            COLUMN_SPECS,
            fonts["col_header"],
            CardBox(width=CARD_W, height=COL_HEADER_H, y0=col_header_y),
        )

        cur_y = body_start_y
        contagem: dict[str, Any] = payload.get("contagem_janelas", {})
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

        draw_instrument_footer(
            draw,
            footer_left,
            footer_right,
            fonts["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD_X, y0=footer_y),
        )

    save_card_image_atomic(
        out_path, footer_y + FOOTER_H, _draw, width=CARD_W, scale=SCALE
    )


def _formatar_filiais_janela(
    janela: str,
    janela_rows: list[dict[str, Any]],
    placar_filiais: list[dict[str, Any]],
) -> str:
    """Lista ate 2 filiais no formato 'FILIAL (XX%)' agregando todas as datas da janela."""
    totais_por_filial: dict[tuple[str, str], list[int]] = {}
    for p in placar_filiais:
        chave = (str(p.get("janela") or ""), sanitize_text(p.get("filial")))
        acc = totais_por_filial.setdefault(chave, [0, 0])
        acc[0] += _safe_int_nonneg(p.get("prontas"))
        acc[1] += _safe_int_nonneg(p.get("total"))

    pct_por_filial = {
        chave: round((prontas / total) * 100) if total > 0 else 100
        for chave, (prontas, total) in totais_por_filial.items()
    }
    filiais_ordem: list[str] = []
    for row in janela_rows:
        fil = sanitize_text(row.get("FILIAL"))
        if fil and fil not in filiais_ordem:
            filiais_ordem.append(fil)

    partes: list[str] = []
    for fil in filiais_ordem[:2]:
        pct = pct_por_filial.get((janela, fil))
        partes.append(f"{fil} ({pct}%)" if pct is not None else fil)
    if len(filiais_ordem) > 2:
        partes.append(f"+{len(filiais_ordem) - 2}")
    return ", ".join(partes) if partes else "-"


def _montar_linha_janela(
    janela: str,
    janela_rows: list[dict[str, Any]],
    placar_filiais: list[dict[str, Any]],
) -> str:
    datas = _datas_ordenadas_curtas(janela_rows)
    data_txt = ", ".join(datas) if datas else "-"
    qtd = len(janela_rows)
    ob_word = "OB" if qtd == 1 else "OBs"
    kg_total = sum(_safe_float_nonneg(r.get("QT_KILOS")) for r in janela_rows)
    filiais_txt = _formatar_filiais_janela(janela, janela_rows, placar_filiais)

    prefixo_map = {
        "ATRASADO": f"🔴 *Atrasado ({data_txt}):*",
        "D0": f"🟠 *Hoje ({data_txt}):*",
        "D-1": f"🔵 *Amanhã ({data_txt}):*",
    }
    prefixo = prefixo_map.get(janela, f"*{janela} ({data_txt}):*")
    return f"{prefixo} {qtd} {ob_word} · {_fmt_kg_int(kg_total)} kg — {filiais_txt}"


def _formatar_amostra_obs(obs: list[str], limite: int = 5) -> str:
    amostra = list(obs[:limite])
    if len(obs) > limite:
        amostra.append(f"+{len(obs) - limite}")
    return ", ".join(amostra)


def _build_foco_line(source_rows: list[dict[str, Any]]) -> str | None:
    atr_obs = [
        f"`{extract_ob_id(r)}`"
        for r in source_rows
        if str(r.get("JANELA") or "") == "ATRASADO"
    ]
    nc_obs = [
        f"`{extract_ob_id(r)}`"
        for r in source_rows
        if str(r.get("CQ_DETALHE") or "").strip().startswith("NC:")
    ]
    foco: list[str] = []
    if atr_obs:
        foco.append(
            f"{len(atr_obs)} {'atrasada' if len(atr_obs) == 1 else 'atrasadas'} "
            f"({_formatar_amostra_obs(atr_obs)})"
        )
    if nc_obs:
        foco.append(f"{len(nc_obs)} NC CQ ({_formatar_amostra_obs(nc_obs)})")
    return f"⚠️ *Foco:* {' · '.join(foco)}" if foco else None


def _truncar_bloco_base(base: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(base) <= max_chars:
        return base
    selecionadas: list[str] = []
    for linha in base.splitlines():
        candidata = "\n".join([*selecionadas, linha])
        if len(candidata) <= max_chars:
            selecionadas.append(linha)
        else:
            break
    if selecionadas:
        return "\n".join(selecionadas)
    if max_chars <= 3:
        return base[:max_chars]
    return f"{base[: max_chars - 3].rstrip()}..."


def _montar_linha_obs(
    base: str, ob_ids: list[str], total_obs: int, max_chars: int
) -> str:
    prefixo = f"🔎 *OBs ({total_obs}):* "
    disponivel = max_chars - len(base) - 1
    if disponivel <= len(prefixo):
        return _truncar_bloco_base(base, max_chars)
    aceitas: list[str] = []
    usado = len(prefixo)
    for idx, ob_id in enumerate(ob_ids):
        custo = (2 if aceitas else 0) + len(ob_id)
        restantes = total_obs - idx - 1
        folga = len(f", ... (+{restantes})") if restantes > 0 else 0
        if usado + custo + folga > disponivel:
            break
        aceitas.append(ob_id)
        usado += custo
    if not aceitas:
        sufixo = f"{prefixo}... (+{total_obs})"
        return (
            f"{base}\n{sufixo}"
            if len(sufixo) <= disponivel
            else _truncar_bloco_base(base, max_chars)
        )
    omissao = f", ... (+{total_obs - len(aceitas)})" if len(aceitas) < total_obs else ""
    return f"{base}\n{prefixo}{', '.join(aceitas)}{omissao}"


def build_message(
    payload: dict[str, Any],
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
    all_rows: list[dict[str, Any]] | None = None,
) -> str:
    """Gera legenda executiva para o WhatsApp (sem referenciar complementos)."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    source_rows: list[dict[str, Any]] = all_rows if all_rows is not None else rows
    placar: list[dict[str, Any]] = payload.get("placar_filiais", [])
    _ = total_batch_obs

    sufixo_pag = f" ({page_info[0]}/{page_info[1]})" if page_info else ""
    linhas: list[str] = [
        f"*PRIORIDADE CARREGAMENTO{sufixo_pag}* · {_fmt_data_curta(str(payload.get('data_operacional', '')))}"
    ]

    if page_info is None or page_info[0] == 1:
        linhas.append("")
        for janela in ("ATRASADO", "D0", "D-1"):
            j_rows = [r for r in source_rows if str(r.get("JANELA") or "") == janela]
            if j_rows:
                linhas.append(_montar_linha_janela(janela, j_rows, placar))
        foco_line = _build_foco_line(source_rows)
        if foco_line:
            linhas.extend(["", foco_line])
    else:
        linha_fases = f"Fases: {_resumo_fases_pagina(rows)}"
        nc_pagina = sum(
            1 for r in rows if str(r.get("CQ_DETALHE") or "").strip().startswith("NC:")
        )
        if nc_pagina:
            linha_fases += f" | ⚠️ {nc_pagina} NC CQ"
        linhas.append(linha_fases)

    ob_ids = [extract_ob_id(r) for r in rows]
    return _montar_linha_obs("\n".join(linhas), ob_ids, len(rows), MAX_MESSAGE_CHARS)


def _emitir_artefatos_paginados(
    payload: dict[str, Any], rows: list[dict[str, Any]], max_per_page: int
) -> int:
    out_dir = os.path.dirname(os.path.abspath(CARD_FILE))
    cleanup_stale_page_images(out_dir)
    pages = paginate_by_phase_blocks(rows, max_per_page=max_per_page)
    total_obs, total_pages = len(rows), len(pages)
    if total_pages > 1:
        with contextlib.suppress(FileNotFoundError):
            os.remove(CARD_FILE)

    manifest: list[dict[str, Any]] = []
    for idx, page_rows in enumerate(pages, start=1):
        page_info = (idx, total_pages) if total_pages > 1 else None
        page_payload = {**payload, "rows": page_rows}
        png_path = (
            CARD_FILE
            if total_pages == 1
            else os.path.join(out_dir, f"card_{idx:02d}.png")
        )
        caption = build_message(
            page_payload, page_info=page_info, total_batch_obs=total_obs, all_rows=rows
        )
        build_card_image(
            page_payload, png_path, page_info=page_info, total_batch_obs=total_obs
        )
        if idx == 1:
            write_atomic_text(MESSAGE_FILE, caption)
        manifest.append(
            {
                "page": idx,
                "total_pages": total_pages,
                "phase_key": f"page_{idx:02d}",
                "image_path": os.path.basename(png_path),
                "caption": caption,
                "ob_ids": [extract_ob_id(r) for r in page_rows],
            }
        )

    manifest_path = resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE)
    write_atomic_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2))
    return total_pages


def main() -> int:
    """Le ovp_result.json e grava card(s) PNG com paginacao consciente de bloco."""
    exec_id = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        cfg = OvpConfig.from_file(CONFIG_FILE)
        payload = load_validated_payload(RESULT_FILE)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, OverflowError) as exc:
        log(f"Falha ao ler configuracao/resultado: {exc}", "ERROR", exec_id)
        return 1

    rows: list[dict[str, Any]] = payload.get("rows", [])
    if not rows:
        log("Nenhuma OB em ovp_result.json; encerrando com exit 2.", "INFO", exec_id)
        return 2

    try:
        total_pages = _emitir_artefatos_paginados(payload, rows, cfg.max_obs_por_card)
    # Residual: fronteira de processo; a falha de render/IO pode vir do PIL ou do sistema de arquivos.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log(f"Falha ao gerar artefatos de mensagem/card: {exc}", "ERROR", exec_id)
        return 1

    log(
        f"cards_manifest.json e {total_pages} card(s) paginados por bloco gerados para {len(rows)} OB(s).",
        "INFO",
        exec_id,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
