# {
#   "version": "2.0.0",
#   "description": "Renderizacao de cards PNG 2x (1140px, tema claro MPT-09) da OPC-08 para Filiais e Clientes"
# }
"""Camada de renderização de cards PNG 2x (1140px, LANCZOS) da OPC-08.

Adota o padrão visual claro sem zebra da ``MPT-09`` sobre ``lib/python/card_render.py``,
suportando dois tipos de card:
- ``FILIAL``: OBs Vendas Programadas · Filiais (carregamento noturno);
- ``CLIENTE``: OBs Clientes · Venda e Terceiros (horário comercial).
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
    LIGHT_BAR_FILL,
    LIGHT_BAR_TRACK,
    LIGHT_BG_CANVAS,
    LIGHT_BG_HEADER_BOX,
    LIGHT_BG_PHASE_ROW,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BG_TABLE_HEADER,
    LIGHT_BG_TOTAL_ROW,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
    LIGHT_BORDER_TOTAL,
    LIGHT_SEV_AMBER_TEXT,
    LIGHT_SEV_GREEN_TEXT,
    LIGHT_SEV_ORANGE_ACCENT,
    LIGHT_SEV_RED_ACCENT,
    LIGHT_SEV_RED_TEXT,
    LIGHT_TEXT_MUTED,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    LIGHT_TEXT_SECTION_TITLE,
    RGB,
    SCALE,
    TEXT_WHITE,
    TINT_AMBER_LIGHT,
    TINT_BLUE_LIGHT,
    TINT_GHOST_LIGHT,
    TINT_GREEN_LIGHT,
    TINT_ORANGE_LIGHT,
    TINT_PURPLE_LIGHT,
    TINT_RED_LIGHT,
    TINT_TEAL_LIGHT,
    WHATSAPP_MAX_ASPECT,
    CardBox,
    CardHeaderSpec,
    ColumnSpec,
    FontType,
    PillSpec,
    TintStyle,
    aligned_text_x,
    center_text_y,
    coerce_nonneg_float,
    coerce_nonneg_int,
    draw_light_footer,
    draw_light_rounded_header,
    draw_soft_pill,
    load_font,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)

# ── Dimensões lógicas 1x (renderização física em 2x + LANCZOS) ───────────────
CARD_W = 1140
PAD = 20
PAD_X = PAD
CONTENT_W = CARD_W - 2 * PAD
HEADER_H = 64
SUBBAR_H = 30
SECTION_GAP = 12
PLACAR_CARD_H = 54
PLACAR_GAP = 10
COL_HEADER_H = 28
SECTION_H = 30
PHASE_H = 26
ROW_H = 40
SUBROW_CQ_H = 24
TOTAL_ROW_H = 32
FOOTER_H = 34
MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS

# Indicadores semânticos de janela e severidade em fundo claro
IND_ATRASADO: RGB = LIGHT_SEV_RED_ACCENT
IND_D0: RGB = LIGHT_SEV_ORANGE_ACCENT
IND_D1: RGB = (68, 114, 196)

TEXT_URGENT_RED: RGB = LIGHT_SEV_RED_TEXT
TEXT_WARN_AMBER: RGB = LIGHT_SEV_AMBER_TEXT
TEXT_OK_GREEN: RGB = LIGHT_SEV_GREEN_TEXT

TINT_TEAL: TintStyle = TINT_TEAL_LIGHT

# Semântica estrita: Vermelho (ATRASADO) > Laranja (D0) > Azul (D-1)
SECAO_ESTILO: dict[str, tuple[str, RGB, RGB, RGB]] = {
    "ATRASADO": (
        "ATRASADO",
        IND_ATRASADO,
        LIGHT_BG_SECTION_TITLE,
        LIGHT_TEXT_SECTION_TITLE,
    ),
    "D0": (
        "Carrega hoje (D0)",
        IND_D0,
        LIGHT_BG_SECTION_TITLE,
        LIGHT_TEXT_SECTION_TITLE,
    ),
    "D-1": (
        "Carrega amanhã (D-1)",
        IND_D1,
        LIGHT_BG_SECTION_TITLE,
        LIGHT_TEXT_SECTION_TITLE,
    ),
}

TAG_SOFT_ESTILO: dict[str, TintStyle] = {
    "TRAVADA": TINT_RED_LIGHT,
    "FALTA EMBALAR": TINT_AMBER_LIGHT,
    "PRÉ-TIN": TINT_BLUE_LIGHT,
    "COMPL": TINT_PURPLE_LIGHT,
    "NC CQ": TINT_RED_LIGHT,
    "NOVA": TINT_GHOST_LIGHT,
    "AVANÇOU": TINT_GREEN_LIGHT,
    "TERC": TINT_TEAL,
}

# Tags renderizadas como texto mono limpo (sem caixa/pill) para reduzir ruído visual
_PLAIN_TAGS = frozenset({"NOVA", "AVANÇOU"})


def _build_column_specs(dest_label: str) -> tuple[ColumnSpec, ...]:
    return (
        ColumnSpec(key="NUMERO_OB", label="OB", x=30, width=58, align="left"),
        ColumnSpec(key="PLACA_KANBAN", label="Kanban", x=94, width=50, align="left"),
        ColumnSpec(key="PROGRAMACAO", label="Prog.", x=150, width=44, align="left"),
        ColumnSpec(key="FILIAL", label=dest_label, x=200, width=126, align="left"),
        ColumnSpec(key="EXPEDIREM", label="Entrega", x=332, width=46, align="center"),
        ColumnSpec(key="ALTERNATIVO", label="Alt.", x=384, width=46, align="left"),
        ColumnSpec(key="DESCRICAO", label="Descrição", x=436, width=216, align="left"),
        ColumnSpec(key="QT_PECAS", label="Pçs", x=658, width=40, align="right"),
        ColumnSpec(key="QT_KILOS", label="Kg", x=704, width=64, align="right"),
        ColumnSpec(
            key="TEMPO_PARADO_FMT", label="Parado", x=774, width=46, align="right"
        ),
        ColumnSpec(key="TAGS", label="Status", x=840, width=270, align="left"),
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
        "header": load_font(scale_px(18), bold=True),
        "header_sub": load_font(scale_px(12), bold=False),
        "header_kpi": load_font(scale_px(12), bold=True, mono=True),
        "kpi_title": load_font(scale_px(12), bold=True),
        "kpi_val": load_font(scale_px(14), bold=True, mono=True),
        "kpi_sub": load_font(scale_px(11.5), bold=False, mono=True),
        "cq_sub": load_font(scale_px(11.5), bold=False),
        "col_header": load_font(scale_px(11.5), bold=True),
        "section": load_font(scale_px(13), bold=True),
        "section_meta": load_font(scale_px(11.5), bold=False, mono=True),
        "phase": load_font(scale_px(12), bold=True),
        "phase_meta": load_font(scale_px(12), bold=True, mono=True),
        "ob": load_font(scale_px(13.5), bold=True, mono=True),
        "cell": load_font(scale_px(12.5), bold=False),
        "cell_bold": load_font(scale_px(12.5), bold=True),
        "num_cell": load_font(scale_px(12.5), bold=False, mono=True),
        "num_bold": load_font(scale_px(12.5), bold=True, mono=True),
        "kanban": load_font(scale_px(12.5), bold=True, mono=True),
        "tag": load_font(scale_px(11), bold=True, mono=True),
        "footer": load_font(scale_px(11), bold=False, mono=True),
    }


def _fmt_data_br(iso_or_yyyymmdd: str) -> str:
    txt = str(iso_or_yyyymmdd or "").strip().replace("-", "")
    if len(txt) == 8 and txt.isdigit():
        return f"{txt[6:8]}/{txt[4:6]}/{txt[0:4]}"
    return txt or "-"


def _fmt_data_curta(iso_or_yyyymmdd: str) -> str:
    """Formata data como DD/MM para exibição compacta em colunas e chips."""
    txt = str(iso_or_yyyymmdd or "").strip().replace("-", "")
    if len(txt) == 8 and txt.isdigit():
        return f"{txt[6:8]}/{txt[4:6]}"
    return txt or "-"


_safe_int_nonneg = coerce_nonneg_int
_safe_float_nonneg = coerce_nonneg_float


def _fmt_pecas(valor: Any) -> str:
    n = _safe_int_nonneg(valor)
    return str(n) if n > 0 else "-"


def _fmt_kg(valor: Any) -> str:
    kg = _safe_float_nonneg(valor)
    if kg <= 0:
        return "-"
    return f"{kg:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_kg_total(kg: float) -> str:
    return _fmt_kg(kg) if kg > 0 else "0,0"


def _fmt_kg_int(valor: Any) -> str:
    """Formata kg arredondado em pt-BR sem decimais para leitura rápida na legenda."""
    kg = _safe_float_nonneg(valor)
    return f"{round(kg):,}".replace(",", ".")


def _resumo_fases_pagina(page_rows: list[dict[str, Any]]) -> str:
    """Agrupa contagem de OBs por fase na página: `` `160-CDQ` (4) · `80-CLC` (7) ``."""
    contagem: dict[str, int] = {}
    for row in page_rows:
        cod = row.get("CODIGO_FASE")
        desc = sanitize_text(row.get("DESCRICAO_FASE"), default="")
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
    desc = sanitize_text(row.get("DESCRICAO_FASE"), default="") or "Sem fase"
    if cod is not None:
        return f"{cod} · {desc}"
    return desc


def _estilo_tag(tag: str) -> TintStyle:
    if tag in TAG_SOFT_ESTILO:
        return TAG_SOFT_ESTILO[tag]
    if "EXP" in tag:
        return TINT_RED_LIGHT
    if "PÓS-TIN" in tag or "TIN" in tag or "RMC" in tag:
        return TINT_ORANGE_LIGHT
    return TINT_GHOST_LIGHT


def _cor_progresso_kpi(janela: str, pct: int) -> RGB:
    """Cor semântica do percentual no placar claro sem falso alerta vermelho em D-1."""
    if pct >= 80:
        return TEXT_OK_GREEN
    if janela == "D-1":
        return IND_D1
    if janela == "D0":
        return TEXT_WARN_AMBER
    return IND_ATRASADO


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
        chave = (str(row.get("JANELA") or "D0"), row.get("CODIGO_FASE"))
        if (
            blocos
            and (
                str(blocos[-1][0].get("JANELA") or "D0"),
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
    kpi_info: tuple[int, str],
    fonts: dict[str, FontType],
) -> None:
    pct, frac_txt = kpi_info
    x1, y1, x2, _ = bounds
    fw = text_width(draw, frac_txt, fonts["kpi_sub"])
    draw.text(
        (x2 - scale_px(12) - fw, y1 + scale_px(31)),
        frac_txt,
        font=fonts["kpi_sub"],
        fill=LIGHT_TEXT_SECONDARY,
    )
    bar_x1 = x1 + scale_px(12)
    bar_x2 = int(x2 - scale_px(20) - fw)
    if bar_x2 > bar_x1 + scale_px(20):
        draw.rounded_rectangle(
            (bar_x1, y1 + scale_px(36), bar_x2, y1 + scale_px(44)),
            radius=scale_px(3),
            fill=LIGHT_BAR_TRACK,
        )
        clamped = max(0.0, min(1.0, pct / 100.0))
        if clamped > 0.0:
            fill_w = max(scale_px(3), int(round((bar_x2 - bar_x1) * clamped)))
            draw.rounded_rectangle(
                (
                    bar_x1,
                    y1 + scale_px(36),
                    min(bar_x2, bar_x1 + fill_w),
                    y1 + scale_px(44),
                ),
                radius=scale_px(3),
                fill=LIGHT_BAR_FILL,
            )


def _draw_placar_header(
    draw: ImageDraw.ImageDraw,
    bounds: tuple[int, int, int, int],
    p: dict[str, Any],
    fonts: dict[str, FontType],
) -> int:
    x1, y1, x2, y2 = bounds
    janela_p = str(p.get("janela", ""))
    is_atr = janela_p == "ATRASADO"
    accent_cor = SECAO_ESTILO.get(
        janela_p, ("", IND_D1, LIGHT_BG_SECTION_TITLE, LIGHT_TEXT_SECTION_TITLE)
    )[1]

    draw.rounded_rectangle(
        bounds,
        radius=scale_px(6),
        fill=LIGHT_BG_CANVAS,
        outline=IND_ATRASADO if is_atr else LIGHT_BORDER_PANEL,
        width=SCALE,
    )
    draw.rounded_rectangle(
        (x1, y1 + scale_px(6), x1 + scale_px(4), y2 - scale_px(6)),
        radius=scale_px(2),
        fill=accent_cor,
    )

    pct = _safe_int_nonneg(p.get("pct_prontas"))
    pw = text_width(draw, f"{pct}%", fonts["kpi_val"])
    draw.text(
        (x2 - scale_px(12) - pw, y1 + scale_px(8)),
        f"{pct}%",
        font=fonts["kpi_val"],
        fill=_cor_progresso_kpi(janela_p, pct),
    )

    lbl = truncate_text(
        draw,
        (
            f"{'ATR · ' if is_atr else ''}"
            f"{_fmt_data_curta(str(p.get('expedirem') or ''))} · "
            f"{sanitize_text(p.get('filial') or p.get('cliente'))}"
        ),
        fonts["kpi_title"],
        max(0, x2 - x1 - pw - scale_px(34)),
    )
    draw.text(
        (x1 + scale_px(12), y1 + scale_px(10)),
        lbl,
        font=fonts["kpi_title"],
        fill=TEXT_URGENT_RED if is_atr else LIGHT_TEXT_PRIMARY,
    )
    return pct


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
    pct = _draw_placar_header(draw, bounds, p, fonts)
    _draw_placar_barra(
        draw,
        bounds,
        (
            pct,
            f"{_safe_int_nonneg(p.get('prontas'))}/{_safe_int_nonneg(p.get('total'))}",
        ),
        fonts,
    )


def _draw_placar_bar(
    draw: ImageDraw.ImageDraw,
    placar: list[dict[str, Any]],
    placar_top: int,
    fonts: dict[str, FontType],
) -> None:
    cards_per_row = min(4, max(1, len(placar)))
    card_w = (CONTENT_W - (cards_per_row - 1) * PLACAR_GAP) / cards_per_row
    for idx, p in enumerate(placar):
        cx = PAD + (idx % 4) * (card_w + PLACAR_GAP)
        cy = placar_top + (idx // 4) * (PLACAR_CARD_H + PLACAR_GAP)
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


def _draw_table_column_header(
    draw: ImageDraw.ImageDraw,
    col_specs: tuple[ColumnSpec, ...],
    y_col_hdr: int,
    fonts: dict[str, FontType],
) -> int:
    x_px = scale_px(PAD)
    x_end_px = scale_px(CARD_W - PAD)
    y_px = scale_px(y_col_hdr)
    h_px = scale_px(COL_HEADER_H)
    draw.rectangle([(x_px, y_px), (x_end_px, y_px + h_px)], fill=LIGHT_BG_TABLE_HEADER)

    font = fonts["col_header"]
    for col in col_specs:
        label = truncate_text(draw, col.label, font, scale_px(col.width))
        if not label:
            continue
        tx = aligned_text_x(draw, label, font, col, scale=SCALE)
        ty = center_text_y(draw, label, font, y_px, h_px)
        draw.text((tx, ty), label, font=font, fill=TEXT_WHITE)
    return y_col_hdr + COL_HEADER_H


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
        f"{_fmt_kg_total(sum(_safe_float_nonneg(r.get('QT_KILOS')) for r in grupo_janela_rows))} kg"
    )
    mw = text_width(draw, sec_meta, fonts["section_meta"])
    draw.text(
        (
            scale_px(CARD_W - PAD - 10) - mw,
            center_text_y(draw, sec_meta, fonts["section_meta"], y_sec, h_sec),
        ),
        sec_meta,
        font=fonts["section_meta"],
        fill=meta_color,
    )
    return mw


def _draw_section_chrome(
    draw: ImageDraw.ImageDraw,
    cur_y: int,
    janela: str,
    sec_accent: RGB,
    sec_bg: RGB,
) -> tuple[int, int]:
    x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
    y_sec, h_sec = scale_px(cur_y), scale_px(SECTION_H)
    draw.rectangle((x_px, y_sec, x_end_px, y_sec + h_sec), fill=sec_bg)
    draw.rectangle(
        (x_px, y_sec, x_px + scale_px(6 if janela == "ATRASADO" else 5), y_sec + h_sec),
        fill=sec_accent,
    )
    draw.line(
        (x_px, y_sec + h_sec - 1, x_end_px, y_sec + h_sec - 1),
        fill=LIGHT_BORDER_GRID,
        width=1,
    )
    draw.ellipse(
        (
            x_px + scale_px(12),
            y_sec + h_sec // 2 - scale_px(4),
            x_px + scale_px(20),
            y_sec + h_sec // 2 + scale_px(4),
        ),
        fill=sec_accent,
    )
    return y_sec, h_sec


def _draw_section_bar(
    draw: ImageDraw.ImageDraw,
    sec_ctx: tuple[str, list[dict[str, Any]], dict[str, Any], int],
    fonts: dict[str, FontType],
) -> None:
    janela, grupo_janela_rows, contagem, cur_y = sec_ctx
    sec_title, sec_accent, sec_bg, sec_txt_color = SECAO_ESTILO.get(
        janela, (janela, IND_D1, LIGHT_BG_SECTION_TITLE, LIGHT_TEXT_SECTION_TITLE)
    )
    y_sec, h_sec = _draw_section_chrome(draw, cur_y, janela, sec_accent, sec_bg)
    mw = _draw_section_meta(
        draw,
        (janela, grupo_janela_rows, contagem),
        (
            y_sec,
            h_sec,
            TEXT_URGENT_RED if janela == "ATRASADO" else LIGHT_TEXT_SECONDARY,
        ),
        fonts,
    )
    titulo = truncate_text(
        draw,
        _section_title_text(janela, sec_title, grupo_janela_rows),
        fonts["section"],
        max(0, scale_px(CONTENT_W - 44) - mw),
    )
    if titulo:
        draw.text(
            (
                scale_px(PAD) + scale_px(26),
                center_text_y(draw, titulo, fonts["section"], y_sec, h_sec),
            ),
            titulo,
            font=fonts["section"],
            fill=sec_txt_color,
        )


def _draw_aligned_totais_cells(
    draw: ImageDraw.ImageDraw,
    totais: tuple[int, float],
    cols_num: tuple[ColumnSpec, ColumnSpec],
    y_info: tuple[int, int],
    font: FontType,
) -> None:
    y_box, h_box = y_info
    for texto, col_spec in zip(
        (str(totais[0]), _fmt_kg_total(totais[1])), cols_num, strict=True
    ):
        txt_fit = truncate_text(draw, texto, font, scale_px(col_spec.width))
        if txt_fit:
            draw.text(
                (
                    aligned_text_x(draw, txt_fit, font, col_spec, scale=SCALE),
                    center_text_y(draw, txt_fit, font, y_box, h_box),
                ),
                txt_fit,
                font=font,
                fill=LIGHT_TEXT_PRIMARY,
            )


def _draw_phase_chrome(
    draw: ImageDraw.ImageDraw, cur_y: int, janela: str
) -> tuple[int, int]:
    sec_accent = SECAO_ESTILO.get(
        janela, ("", IND_D1, LIGHT_BG_SECTION_TITLE, LIGHT_TEXT_SECTION_TITLE)
    )[1]
    x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
    y_ph, h_ph = scale_px(cur_y), scale_px(PHASE_H)
    draw.rectangle((x_px, y_ph, x_end_px, y_ph + h_ph), fill=LIGHT_BG_PHASE_ROW)
    draw.rectangle((x_px, y_ph, x_px + scale_px(4), y_ph + h_ph), fill=sec_accent)
    draw.line(
        (x_px, y_ph + h_ph - 1, x_end_px, y_ph + h_ph - 1),
        fill=LIGHT_BORDER_GRID,
        width=1,
    )
    return y_ph, h_ph


def _phase_subtotal_text(fase_rows: list[dict[str, Any]]) -> str:
    ph_pcs, ph_kg = _totais_pagina(fase_rows)
    is_parcial = any(r.get("_FASE_CONT") or r.get("_FASE_PARCIAL") for r in fase_rows)
    prefixo = "Subtotal (pág.):" if is_parcial else "Subtotal:"
    return (
        f"{prefixo} {len(fase_rows)} OB(s) · {ph_pcs} pçs · {_fmt_kg_total(ph_kg)} kg"
    )


def _draw_phase_label(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int, int, int],
    fase_lbl: str,
    font: FontType,
) -> int:
    text_x, y_ph, h_ph, max_w = pos
    fase_fit = truncate_text(draw, fase_lbl, font, max(0, max_w))
    if not fase_fit:
        return 0
    draw.text(
        (text_x, center_text_y(draw, fase_fit, font, y_ph, h_ph)),
        fase_fit,
        font=font,
        fill=LIGHT_TEXT_SECTION_TITLE,
    )
    return text_width(draw, fase_fit, font)


def _draw_phase_subtotal_pill(
    draw: ImageDraw.ImageDraw,
    box_ctx: tuple[int, int, int, int],
    sub_txt: str,
    font: FontType,
) -> None:
    pill_x, y_ph, h_ph, sub_w = box_ctx
    pill_h = scale_px(18)
    draw_soft_pill(
        draw,
        PillSpec(
            box=(pill_x, y_ph + (h_ph - pill_h) // 2, sub_w, pill_h),
            texto=sub_txt,
            style=((226, 232, 240), (148, 163, 184), (30, 41, 59)),
            radius=4,
        ),
        font,
    )


def _draw_phase_bar(
    draw: ImageDraw.ImageDraw,
    phase_ctx: tuple[str, list[dict[str, Any]], str, int, tuple[ColumnSpec, ...]],
    fonts: dict[str, FontType],
) -> None:
    fase_lbl, fase_rows, janela, cur_y, col_specs = phase_ctx
    y_ph, h_ph = _draw_phase_chrome(draw, cur_y, janela)
    sub_txt = _phase_subtotal_text(fase_rows)
    text_x = scale_px(col_specs[0].x)
    sub_w = text_width(draw, sub_txt, fonts["phase_meta"]) + scale_px(16)
    fase_w = _draw_phase_label(
        draw,
        (
            text_x,
            y_ph,
            h_ph,
            scale_px(CARD_W - PAD - 20) - text_x - sub_w - scale_px(12),
        ),
        fase_lbl,
        fonts["phase"],
    )
    _draw_phase_subtotal_pill(
        draw,
        (text_x + fase_w + scale_px(14), y_ph, h_ph, sub_w),
        sub_txt,
        fonts["phase_meta"],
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
    horas_num = row.get("HORAS_PARADO")

    if key == "TEMPO_PARADO_FMT":
        if is_atrasado or (isinstance(horas_num, (int, float)) and horas_num >= 24.0):
            return fonts["num_bold"], TEXT_URGENT_RED
        if isinstance(horas_num, (int, float)) and horas_num >= 8.0:
            return fonts["num_bold"], TEXT_WARN_AMBER
    elif key == "EXPEDIREM":
        return (
            (fonts["num_bold"], TEXT_URGENT_RED)
            if is_atrasado
            else (font_use, LIGHT_TEXT_SECONDARY)
        )
    elif key in ("ALTERNATIVO", "PROGRAMACAO"):
        return font_use, LIGHT_TEXT_SECONDARY
    return font_use, LIGHT_TEXT_PRIMARY


def _resolve_cell_text(row: dict[str, Any], key: str) -> str:
    if key == "QT_PECAS":
        return _fmt_pecas(row.get(key))
    if key == "QT_KILOS":
        return _fmt_kg(row.get(key))
    if key == "EXPEDIREM":
        return _fmt_data_curta(str(row.get(key) or ""))
    if key == "FILIAL":
        return sanitize_text(row.get("FILIAL") or row.get("CLIENTE"), default="") or "-"
    return sanitize_text(row.get(key), default="") or "-"


def _draw_row_cells(
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[dict[str, Any], bool, int, int, tuple[ColumnSpec, ...]],
    fonts: dict[str, FontType],
) -> None:
    row, is_atrasado, y_row, h_row, col_specs = row_ctx
    for col in col_specs[2:10]:
        font_use, cor_txt = _cell_style(col.key, row, is_atrasado, fonts)
        val = truncate_text(
            draw,
            _resolve_cell_text(row, col.key),
            font_use,
            scale_px(col.width - 4),
        )
        tx = aligned_text_x(draw, val, font_use, col, scale=SCALE)
        draw.text(
            (tx, center_text_y(draw, val, font_use, y_row, h_row)),
            val,
            font=font_use,
            fill=cor_txt,
        )


def _tag_metrics(
    draw: ImageDraw.ImageDraw, t_str: str, font: FontType
) -> tuple[bool, int, int]:
    if t_str in _PLAIN_TAGS:
        tw = int(text_width(draw, t_str, font))
        return True, tw, tw + scale_px(8)
    tw = int(text_width(draw, t_str, font)) + scale_px(8)
    return False, tw, tw + scale_px(3)


def _medir_tags_visiveis(
    draw: ImageDraw.ImageDraw,
    tags_limpas: list[str],
    tx_tag: int,
    max_tx: int,
    font_tag: FontType,
) -> tuple[list[tuple[str, bool, int, int]], str, int]:
    x_sim = tx_tag
    itens_medidos: list[tuple[str, bool, int, int]] = []
    for t_str in tags_limpas:
        is_plain, item_w, step_w = _tag_metrics(draw, t_str, font_tag)
        if x_sim + item_w > max_tx:
            break
        itens_medidos.append((t_str, is_plain, item_w, step_w))
        x_sim += step_w

    omitted = len(tags_limpas) - len(itens_medidos)
    plus_txt = ""
    plus_w = 0
    if omitted > 0:
        while True:
            plus_txt = f"+{omitted}"
            plus_w = int(text_width(draw, plus_txt, font_tag)) + scale_px(8)
            x_fim = tx_tag + sum(item[3] for item in itens_medidos)
            if x_fim + plus_w <= max_tx or not itens_medidos:
                break
            itens_medidos.pop()
            omitted = len(tags_limpas) - len(itens_medidos)
    return itens_medidos, plus_txt, plus_w


def _desenhar_item_tag(
    draw: ImageDraw.ImageDraw,
    tx_tag: int,
    row_y: tuple[int, int],
    font_tag: FontType,
    item: tuple[str, bool, int, int],
) -> int:
    y_row, h_row = row_y
    t_str, is_plain, item_w, step_w = item
    if is_plain:
        draw.text(
            (tx_tag, center_text_y(draw, t_str, font_tag, y_row, h_row)),
            t_str,
            font=font_tag,
            fill=TEXT_OK_GREEN if t_str == "AVANÇOU" else LIGHT_TEXT_SECONDARY,
        )
    else:
        draw_soft_pill(
            draw,
            PillSpec(
                box=(tx_tag, y_row + scale_px(9), item_w, scale_px(22)),
                texto=t_str,
                style=_estilo_tag(t_str),
                radius=4,
            ),
            font_tag,
        )
    return tx_tag + step_w


def _draw_row_tags(
    draw: ImageDraw.ImageDraw,
    tags: list[Any],
    col_tags: ColumnSpec,
    row_y: tuple[int, int],
    fonts: dict[str, FontType],
) -> None:
    tags_limpas = [t for tag in tags if (t := sanitize_text(tag, default=""))]
    if not tags_limpas:
        return
    tx_tag = scale_px(col_tags.x)
    max_tx = scale_px(col_tags.x + col_tags.width)
    font_tag = fonts["tag"]
    itens_medidos, plus_txt, plus_w = _medir_tags_visiveis(
        draw, tags_limpas, tx_tag, max_tx, font_tag
    )
    for item in itens_medidos:
        tx_tag = _desenhar_item_tag(draw, tx_tag, row_y, font_tag, item)

    if plus_txt and tx_tag + plus_w <= max_tx:
        draw_soft_pill(
            draw,
            PillSpec(
                box=(tx_tag, row_y[0] + scale_px(9), plus_w, scale_px(22)),
                texto=plus_txt,
                style=TINT_GHOST_LIGHT,
                radius=4,
            ),
            font_tag,
        )


def _draw_cq_subrow_chrome(
    draw: ImageDraw.ImageDraw,
    cur_y: int,
    sec_accent: RGB,
    col_specs: tuple[ColumnSpec, ...],
) -> tuple[int, int, int, int]:
    x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
    y_sub, h_sub = scale_px(cur_y), scale_px(SUBROW_CQ_H)
    draw.rectangle((x_px, y_sub, x_end_px, y_sub + h_sub), fill=LIGHT_BG_CANVAS)
    draw.rectangle((x_px, y_sub, x_px + scale_px(4), y_sub + h_sub), fill=sec_accent)
    draw.line(
        (x_px, y_sub + h_sub - 1, x_end_px, y_sub + h_sub - 1),
        fill=LIGHT_BORDER_GRID,
        width=1,
    )
    lx = scale_px(col_specs[0].x + 8)
    ly_mid = y_sub + h_sub // 2
    draw.line(
        [(lx, y_sub + scale_px(2)), (lx, ly_mid), (lx + scale_px(10), ly_mid)],
        fill=(148, 163, 184),
        width=1,
    )
    return x_end_px, y_sub, h_sub, lx + scale_px(14)


def _draw_cq_badge(
    draw: ImageDraw.ImageDraw,
    pos: tuple[int, int, int],
    is_nc: bool,
    font_tag: FontType,
) -> int:
    bx, y_sub, h_sub = pos
    badge_txt = "CQ · NC" if is_nc else "CQ · ATENÇÃO"
    bw = text_width(draw, badge_txt, font_tag) + scale_px(12)
    bh = scale_px(16)
    style = (
        ((185, 28, 28), (185, 28, 28), TEXT_WHITE)
        if is_nc
        else ((180, 83, 9), (180, 83, 9), TEXT_WHITE)
    )
    draw_soft_pill(
        draw,
        PillSpec(
            box=(bx, y_sub + (h_sub - bh) // 2, bw, bh),
            texto=badge_txt,
            style=style,
            radius=3,
        ),
        font_tag,
    )
    return bx + bw + scale_px(8)


def _draw_cq_subrow(
    draw: ImageDraw.ImageDraw,
    sub_ctx: tuple[str, int, RGB, tuple[ColumnSpec, ...]],
    fonts: dict[str, FontType],
) -> int:
    cq_detalhe, cur_y, sec_accent, col_specs = sub_ctx
    cq_detalhe = sanitize_text(cq_detalhe, default="")
    x_end_px, y_sub, h_sub, bx = _draw_cq_subrow_chrome(
        draw, cur_y, sec_accent, col_specs
    )
    is_nc = cq_detalhe.startswith("NC:")
    tx = _draw_cq_badge(draw, (bx, y_sub, h_sub), is_nc, fonts["tag"])
    sub_txt = truncate_text(
        draw,
        cq_detalhe,
        fonts["phase"],
        x_end_px - tx - scale_px(8),
    )
    draw.text(
        (tx, center_text_y(draw, sub_txt, fonts["phase"], y_sub, h_sub) - 1),
        sub_txt,
        font=fonts["phase"],
        fill=TEXT_URGENT_RED if is_nc else (120, 53, 15),
    )
    return cur_y + SUBROW_CQ_H


def _draw_ob_ident_e_kanban(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    is_atrasado: bool,
    pos_ctx: tuple[tuple[ColumnSpec, ...], tuple[int, int]],
    fonts: dict[str, FontType],
) -> None:
    col_specs, (y_row, h_row) = pos_ctx
    ob_txt = truncate_text(
        draw,
        sanitize_text(row.get("NUMERO_OB")),
        fonts["ob"],
        scale_px(col_specs[0].width),
    )
    if ob_txt:
        draw.text(
            (
                scale_px(col_specs[0].x),
                center_text_y(draw, ob_txt, fonts["ob"], y_row, h_row),
            ),
            ob_txt,
            font=fonts["ob"],
            fill=TEXT_URGENT_RED if is_atrasado else LIGHT_TEXT_PRIMARY,
        )
    kb_raw = sanitize_text(row.get("PLACA_KANBAN"), default="—")
    kb_val = "—" if kb_raw in {"-", "—", ""} else kb_raw
    kb_font = fonts["kanban"] if kb_val != "—" else fonts["num_cell"]
    kb_fit = truncate_text(draw, kb_val, kb_font, scale_px(col_specs[1].width))
    if kb_fit:
        draw.text(
            (
                scale_px(col_specs[1].x),
                center_text_y(draw, kb_fit, kb_font, y_row, h_row),
            ),
            kb_fit,
            font=kb_font,
            fill=LIGHT_TEXT_PRIMARY if kb_val != "—" else LIGHT_TEXT_MUTED,
        )


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[dict[str, Any], str, int, tuple[ColumnSpec, ...]],
    fonts: dict[str, FontType],
) -> int:
    row, janela, cur_y, col_specs = row_ctx
    is_atrasado = janela == "ATRASADO"
    sec_accent = SECAO_ESTILO.get(
        janela, ("", IND_D1, LIGHT_BG_SECTION_TITLE, LIGHT_TEXT_SECTION_TITLE)
    )[1]
    x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
    y_row, h_row = scale_px(cur_y), scale_px(ROW_H)

    cq_detalhe = sanitize_text(row.get("CQ_DETALHE"), default="")
    draw.rectangle((x_px, y_row, x_end_px, y_row + h_row), fill=LIGHT_BG_CANVAS)
    if not cq_detalhe:
        draw.line(
            (x_px, y_row + h_row - 1, x_end_px, y_row + h_row - 1),
            fill=LIGHT_BORDER_GRID,
            width=1,
        )
    draw.rectangle(
        (x_px, y_row, x_px + scale_px(5 if is_atrasado else 4), y_row + h_row),
        fill=sec_accent,
    )

    _draw_ob_ident_e_kanban(draw, row, is_atrasado, (col_specs, (y_row, h_row)), fonts)
    _draw_row_cells(draw, (row, is_atrasado, y_row, h_row, col_specs), fonts)
    raw_tags = row.get("TAGS")
    _draw_row_tags(
        draw,
        raw_tags if isinstance(raw_tags, list) else [],
        col_specs[10],
        (y_row, h_row),
        fonts,
    )
    cur_y += ROW_H
    return (
        _draw_cq_subrow(draw, (cq_detalhe, cur_y, sec_accent, col_specs), fonts)
        if cq_detalhe
        else cur_y
    )


def _draw_total_geral_row(
    draw: ImageDraw.ImageDraw,
    rows: list[dict[str, Any]],
    col_specs: tuple[ColumnSpec, ...],
    cur_y: int,
    fonts: dict[str, FontType],
) -> int:
    x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
    y_tot, h_tot = scale_px(cur_y), scale_px(TOTAL_ROW_H)
    draw.rectangle((x_px, y_tot, x_end_px, y_tot + h_tot), fill=LIGHT_BG_TOTAL_ROW)
    draw.line(
        (x_px, y_tot, x_end_px, y_tot),
        fill=LIGHT_BORDER_TOTAL,
        width=SCALE,
    )

    lbl_tot = f"Total Geral ({len(rows)} {'OB' if len(rows) == 1 else 'OBs'})"
    draw.text(
        (
            scale_px(col_specs[0].x),
            center_text_y(draw, lbl_tot, fonts["cell_bold"], y_tot, h_tot),
        ),
        lbl_tot,
        font=fonts["cell_bold"],
        fill=LIGHT_TEXT_PRIMARY,
    )
    _draw_aligned_totais_cells(
        draw,
        _totais_pagina(rows),
        (col_specs[7], col_specs[8]),
        (y_tot, h_tot),
        fonts["num_bold"],
    )
    return cur_y + TOTAL_ROW_H


def _totais_pagina(rows: list[dict[str, Any]]) -> tuple[int, float]:
    soma_pecas = sum(_safe_int_nonneg(row.get("QT_PECAS")) for row in rows)
    soma_kg = sum(_safe_float_nonneg(row.get("QT_KILOS")) for row in rows)
    return soma_pecas, soma_kg


def _compute_layout_y(
    rows: list[dict[str, Any]],
    placar: list[dict[str, Any]],
    arvore: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]],
) -> tuple[int, int, int, int]:
    placar_top = PAD + HEADER_H + SECTION_GAP
    placar_rows = ((len(placar) - 1) // 4 + 1) if placar else 0
    placar_h = (
        placar_rows * PLACAR_CARD_H + (placar_rows - 1) * PLACAR_GAP
        if placar_rows
        else 0
    )
    table_top_y = (
        placar_top + placar_h + SECTION_GAP
        if placar_rows
        else PAD + HEADER_H + SECTION_GAP
    )
    cq_subrows = sum(1 for r in rows if sanitize_text(r.get("CQ_DETALHE"), default=""))
    body_h = (
        (
            len(arvore) * SECTION_H
            + sum(len(f) for _, f in arvore) * PHASE_H
            + len(rows) * ROW_H
            + cq_subrows * SUBROW_CQ_H
        )
        if rows
        else ROW_H
    )
    table_bottom_y = table_top_y + COL_HEADER_H + body_h + TOTAL_ROW_H
    min_footer_y = math.ceil(CARD_W / WHATSAPP_MAX_ASPECT) - FOOTER_H
    footer_y = max(table_bottom_y + SECTION_GAP, min_footer_y)
    return placar_top, table_top_y, table_bottom_y, footer_y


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
        f"Total página: {soma_pecas} pçs · {_fmt_kg_total(soma_kg)} kg"
    )
    footer_right = (
        f"Card {page_info[0]}/{page_info[1]} · {agora_str}" if page_info else agora_str
    )
    return footer_left, footer_right


class _HeaderChrome(NamedTuple):
    title: str
    subtitle: str
    right_pill: str
    footer_left: str
    footer_right: str


def _build_opc_chrome(
    payload: dict[str, Any],
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
    tipo_card: str,
) -> _HeaderChrome:
    raw_contagem = payload.get("contagem_janelas")
    contagem: dict[str, Any] = raw_contagem if isinstance(raw_contagem, dict) else {}
    tot_exib = total_batch_obs if total_batch_obs is not None else len(rows)
    right_txt = (
        f"Pág. {page_info[0]}/{page_info[1]} · {len(rows)} de {tot_exib} OBs"
        if page_info
        else f"{tot_exib} {'OB em alerta' if tot_exib == 1 else 'OBs em alerta'}"
    )
    title, subtitle, escopo_footer = _chrome_texto_por_tipo(
        payload, contagem, normalizar_tipo_card(tipo_card)
    )
    footer_left, footer_right = _build_footer_texts(
        rows, tot_exib, escopo_footer, page_info
    )
    return _HeaderChrome(
        title=title,
        subtitle=subtitle,
        right_pill=right_txt,
        footer_left=footer_left,
        footer_right=footer_right,
    )


def _draw_card_body(
    draw: ImageDraw.ImageDraw,
    data: _CardRenderData,
    body_start_y: int,
    fonts: dict[str, FontType],
) -> None:
    cur_y = body_start_y
    if not data.rows:
        x_px, x_end_px = scale_px(PAD), scale_px(CARD_W - PAD)
        y_px, h_px = scale_px(cur_y), scale_px(ROW_H)
        draw.rectangle((x_px, y_px, x_end_px, y_px + h_px), fill=LIGHT_BG_CANVAS)
        draw.text(
            (
                scale_px(data.col_specs[0].x),
                center_text_y(draw, "Sem registros", fonts["cell"], y_px, h_px),
            ),
            "Sem registros",
            font=fonts["cell"],
            fill=LIGHT_TEXT_MUTED,
        )
        cur_y += ROW_H
    else:
        for janela, fases in data.arvore:
            _draw_section_bar(
                draw,
                (janela, [r for _, fr in fases for r in fr], data.contagem, cur_y),
                fonts,
            )
            cur_y += SECTION_H
            for fase_lbl, fase_rows in fases:
                _draw_phase_bar(
                    draw, (fase_lbl, fase_rows, janela, cur_y, data.col_specs), fonts
                )
                cur_y += PHASE_H
                for row in fase_rows:
                    cur_y = _draw_ob_row(
                        draw, (row, janela, cur_y, data.col_specs), fonts
                    )

    _draw_total_geral_row(draw, data.rows, data.col_specs, cur_y, fonts)


class _CardRenderData(NamedTuple):
    rows: list[dict[str, Any]]
    contagem: dict[str, Any]
    placar: list[dict[str, Any]]
    arvore: list[tuple[str, list[tuple[str, list[dict[str, Any]]]]]]
    col_specs: tuple[ColumnSpec, ...]


def _render_card_canvas(
    draw: ImageDraw.ImageDraw,
    data: _CardRenderData,
    layout: tuple[int, int, int, int],
    chrome: _HeaderChrome,
) -> None:
    placar_top, table_top_y, table_bottom_y, footer_y = layout
    total_h = footer_y + FOOTER_H
    fonts = _load_fonts()

    draw.rectangle(
        [(0, 0), (scale_px(CARD_W), scale_px(total_h))],
        fill=LIGHT_BG_CANVAS,
    )
    draw_light_rounded_header(
        draw,
        CardHeaderSpec(
            title=chrome.title,
            subtitle=chrome.subtitle,
            right_text=chrome.right_pill,
            accent=LIGHT_BG_HEADER_BOX,
        ),
        fonts,
        CardBox(width=CARD_W, height=HEADER_H, pad=PAD, y0=PAD),
    )
    if data.placar:
        _draw_placar_bar(draw, data.placar, placar_top, fonts)

    body_start_y = _draw_table_column_header(draw, data.col_specs, table_top_y, fonts)
    _draw_card_body(draw, data, body_start_y, fonts)
    draw.rectangle(
        [
            (scale_px(PAD), scale_px(table_top_y)),
            (scale_px(CARD_W - PAD), scale_px(table_bottom_y)),
        ],
        outline=LIGHT_BORDER_PANEL,
        width=SCALE,
    )
    draw_light_footer(
        draw,
        chrome.footer_left,
        chrome.footer_right,
        fonts["footer"],
        CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=footer_y),
    )


def _preparar_placar_e_contagem(
    payload: dict[str, Any], rows: list[dict[str, Any]], tipo_norm: str
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    placar_key = "placar_clientes" if tipo_norm == "CLIENTE" else "placar_filiais"
    raw_placar = (
        payload.get("placar") if "placar" in payload else payload.get(placar_key, [])
    )
    placar = _filtrar_placar_relevante(
        raw_placar if isinstance(raw_placar, list) else [], rows
    )
    raw_contagem = payload.get("contagem_janelas")
    contagem = raw_contagem if isinstance(raw_contagem, dict) else {}
    return placar, contagem


def build_card_image(
    payload: dict[str, Any],
    out_path: str = "card.png",
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
    tipo_card: str = "FILIAL",
) -> None:
    """Renderiza o card PNG 2x (1140px, LANCZOS, tema claro MPT-09) agrupado por Janela > Fase."""
    tipo_norm = normalizar_tipo_card(tipo_card)
    rows: list[dict[str, Any]] = payload.get("rows") or []
    placar, contagem = _preparar_placar_e_contagem(payload, rows, tipo_norm)
    arvore = _agrupar_janela_fase(rows)
    layout = _compute_layout_y(rows, placar, arvore)
    chrome = _build_opc_chrome(payload, rows, page_info, total_batch_obs, tipo_norm)
    data = _CardRenderData(
        rows=rows,
        contagem=contagem,
        placar=placar,
        arvore=arvore,
        col_specs=(
            COLUMN_SPECS_CLIENTE if tipo_norm == "CLIENTE" else COLUMN_SPECS_FILIAL
        ),
    )

    save_card_image_atomic(
        out_path,
        layout[3] + FOOTER_H,
        lambda draw: _render_card_canvas(draw, data, layout, chrome),
        width=CARD_W,
        scale=SCALE,
        bg_color=LIGHT_BG_CANVAS,
    )
