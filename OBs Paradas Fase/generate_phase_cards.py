import contextlib
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime
from typing import Any

from PIL import ImageDraw, ImageFont

# import-error e wrong-import-position: import de lib/python via sys.path.insert()
# dinamico abaixo, que o pylint nao resolve em tempo de analise estatica.
# {
#   "version": "2.0.0",
#   "description": "Le obs_result.json + config.json, gera images PNG 2x por fase e phase_cards.json"
# }
sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)
from automation_log import ensure_utf8_streams, make_logger
from card_pagination import write_atomic_text
from card_render import (
    LIGHT_BG_CANVAS,
    LIGHT_BG_FOOTER,
    LIGHT_BG_HEADER_BOX,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
    LIGHT_HEADER_ACCENT,
    LIGHT_SEV_AMBER_ACCENT,
    LIGHT_SEV_AMBER_TEXT,
    LIGHT_SEV_RED_ACCENT,
    LIGHT_SEV_RED_TEXT,
    LIGHT_TEXT_MUTED,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    LIGHT_TEXT_SECTION_TITLE,
    RGB,
    SCALE,
    TEXT_WHITE,
    WHATSAPP_MAX_ASPECT,
    CardBox,
    CardHeaderSpec,
    FontType,
    center_text_y,
    coerce_nonneg_float,
    coerce_nonneg_int,
    draw_urgency_triangle,
    load_font,
    load_validated_payload,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)
from obp_config import (
    FaseConfig,
    _codigo_fase_key,
    _filter_obs,
    _load_config,
    _load_contatos_from_env,
    _resolve_contato,
    fmt_dias,
    fmt_kg,
    get_fase_config,
    group_obs_by_phase,
    normalize_fase,
)

ensure_utf8_streams()

# Reexportados de propósito: acessados como atributos do módulo pelos testes.
__all__ = [
    "FaseConfig",
    "_codigo_fase_key",
    "_filter_obs",
    "_load_config",
    "_load_contatos_from_env",
    "_resolve_contato",
    "fmt_dias",
    "fmt_kg",
    "get_fase_config",
    "group_obs_by_phase",
    "normalize_fase",
]

_log = make_logger("OBP-CARDS")
_EXEC_ID: str | None = None


def log(message: str, level: str = "INFO") -> None:
    """Emite no envelope do schema (step `transform`) ou no rastro humano."""
    _log(message, level, _EXEC_ID, step="transform")


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RESULT_FILE = os.path.join(SCRIPT_DIR, "obs_result.json")
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")
IMAGES_DIR = os.path.join(SCRIPT_DIR, "images")
MANIFEST_FILE = os.path.join(SCRIPT_DIR, "phase_cards.json")
SEEN_STATE_FILE = os.path.join(SCRIPT_DIR, "obs_seen_state.json")
SEEN_STATE_TMP_FILE = os.path.join(SCRIPT_DIR, "obs_seen_state.json.tmp")

MAX_OBS_PER_PHASE = 15  # limite por fase para evitar cards altos demais no WhatsApp
MAX_CARD_HEIGHT = 4800

CARD_W = 800
PAD = 16
HEADER_H = 42
SUBBAR_H = 24
OB_ROW_H = 38
FOOTER_H = 28
DOT_RADIUS = 3.5
SEP_X = 214
PROD_X = SEP_X + 12
KANBAN_BADGE_W = 46
KANBAN_BADGE_H = 20

LIGHT_KANBAN_TEAL: RGB = (14, 116, 144)
LIGHT_KANBAN_BLUE_BG: RGB = (37, 99, 235)
LIGHT_KANBAN_BLUE_BORDER: RGB = (29, 78, 216)
LIGHT_KANBAN_BLUE_SHADOW: RGB = (30, 58, 138)
LIGHT_KANBAN_WHITE_BG: RGB = (255, 255, 255)
LIGHT_KANBAN_WHITE_BORDER: RGB = (71, 85, 105)
LIGHT_KANBAN_WHITE_SHADOW: RGB = (148, 163, 184)
LIGHT_KANBAN_WHITE_TEXT: RGB = (15, 23, 42)
LIGHT_GREEN_DOT: RGB = (22, 163, 74)
LIGHT_PERM_DOT: RGB = (148, 163, 184)
LIGHT_URGENT_BG: RGB = (254, 242, 242)
LIGHT_URGENT_BORDER: RGB = (254, 202, 202)
LIGHT_RED: RGB = LIGHT_SEV_RED_ACCENT
LIGHT_RED_TEXT: RGB = LIGHT_SEV_RED_TEXT
LIGHT_AMBER_BG: RGB = (255, 251, 235)
LIGHT_AMBER_BORDER: RGB = (253, 230, 138)
LIGHT_AMBER: RGB = LIGHT_SEV_AMBER_ACCENT
LIGHT_AMBER_TEXT: RGB = LIGHT_SEV_AMBER_TEXT

_SEVERITY_STYLE: dict[str, tuple[RGB, RGB | None, RGB, RGB, RGB]] = {
    # (row_bg, accent_bar, border, primary_text, secondary_text)
    "red": (
        LIGHT_URGENT_BG,
        LIGHT_RED,
        LIGHT_URGENT_BORDER,
        LIGHT_RED_TEXT,
        LIGHT_RED_TEXT,
    ),
    "amber": (
        LIGHT_AMBER_BG,
        LIGHT_AMBER,
        LIGHT_AMBER_BORDER,
        LIGHT_AMBER_TEXT,
        LIGHT_AMBER_TEXT,
    ),
    "none": (
        LIGHT_BG_CANVAS,
        None,
        LIGHT_BORDER_GRID,
        LIGHT_TEXT_PRIMARY,
        LIGHT_TEXT_SECONDARY,
    ),
}

FonteCard = ImageFont.FreeTypeFont | ImageFont.ImageFont
_load_font = load_font


def fmt_entrega(dt_entrega: Any) -> str:
    """Formata data de entrega curta (DD/MM) com fallback '—'."""
    if not dt_entrega:
        return "—"
    texto = str(dt_entrega).strip()
    if not texto:
        return "—"
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m")
    except ValueError:
        return "—"


def _ob_severidade(ob: dict[str, Any], threshold: float) -> str:
    """Retorna 'red' (>= 2x limite), 'amber' (>= 1.5x limite) ou 'none'."""
    dias = coerce_nonneg_float(ob.get("_dias_float"))
    thr_raw = ob.get("_threshold")
    thr = coerce_nonneg_float(thr_raw if thr_raw is not None else threshold)
    if dias >= thr * 2:
        return "red"
    if dias >= thr * 1.5:
        return "amber"
    return "none"


def _ob_display_data(
    ob: dict[str, Any], threshold: float
) -> tuple[float, str, str, str, str, str, str]:
    """Extrai (dias, severidade, kanban, alternativo, produto, cliente, entrega) de uma OB."""
    dias = coerce_nonneg_float(ob.get("_dias_float"))
    sev = _ob_severidade(ob, threshold)
    kanban = sanitize_text(ob.get("PLACA_KANBAN"), default="S/Kanban")
    if kanban == "SEM KANBAN":
        kanban = "S/Kanban"
    cliente = sanitize_text(ob.get("NOME_CLIENTE"))
    entrega = fmt_entrega(ob.get("DT_ENTREGA"))
    alternativo = sanitize_text(ob.get("ALTERNATIVO"), default="")
    produto = sanitize_text(ob.get("DS_ITEM")).upper()
    return (dias, sev, kanban, alternativo, produto, cliente, entrega)


def _load_seen_obs(path: str) -> set[str]:
    if not os.path.exists(path):
        return set()
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return set()
        itens = data.get("numero_obs", [])
        if not isinstance(itens, list):
            return set()
        return {str(n) for n in itens}
    except (OSError, json.JSONDecodeError, TypeError, AttributeError, ValueError):
        return set()


def _save_seen_obs(path: str, numero_obs: set[str]) -> None:
    write_atomic_text(
        path,
        json.dumps(
            {
                "numero_obs": sorted(numero_obs),
                "updated_at": datetime.now().isoformat(),
            },
            ensure_ascii=False,
            indent=2,
        ),
    )


def _load_compact_fonts() -> dict[str, FontType]:
    """Carrega mapa de fontes dimensionado para o layout compacto (38px/linha)."""
    return {
        "header": load_font(scale_px(15.5), bold=True),
        "header_sub": load_font(scale_px(11), bold=False),
        "header_kpi": load_font(scale_px(11), bold=True, mono=True),
        "ob": load_font(scale_px(12.5), bold=True, mono=True),
        "kanban": load_font(scale_px(11.5), bold=True, mono=True),
        "text_bold": load_font(scale_px(12), bold=True),
        "detalhe": load_font(scale_px(11), bold=False),
        "secundaria": load_font(scale_px(10.5), bold=False),
        "secundaria_mono": load_font(scale_px(11), bold=False, mono=True),
        "footer": load_font(scale_px(10.5), bold=False, mono=True),
    }


def _kanban_palette(kanban: str) -> tuple[RGB, RGB, RGB, RGB]:
    if kanban.strip().upper().startswith("A"):
        return (
            LIGHT_KANBAN_BLUE_BG,
            LIGHT_KANBAN_BLUE_BORDER,
            LIGHT_KANBAN_BLUE_SHADOW,
            TEXT_WHITE,
        )
    return (
        LIGHT_KANBAN_WHITE_BG,
        LIGHT_KANBAN_WHITE_BORDER,
        LIGHT_KANBAN_WHITE_SHADOW,
        LIGHT_KANBAN_WHITE_TEXT,
    )


def _draw_kanban_dash(
    draw: ImageDraw.ImageDraw,
    pos_ctx: tuple[int, int, int],
    font: FontType,
) -> None:
    cx, row_center_y, avail_w = pos_ctx
    dash_w = text_width(draw, "—", font)
    slot_w = min(scale_px(KANBAN_BADGE_W), avail_w)
    dash_x = cx + max(0, (slot_w - dash_w) // 2)
    dash_y = center_text_y(draw, "—", font, row_center_y - scale_px(10), scale_px(20))
    draw.text((dash_x, dash_y), "—", font=font, fill=LIGHT_TEXT_MUTED)


def _draw_kanban_badge(
    draw: ImageDraw.ImageDraw,
    kanban: str,
    box: tuple[int, int, int, int],
    kb_font: FontType,
) -> None:
    bx, by, badge_w, badge_h = box
    palette = _kanban_palette(kanban)
    radius = scale_px(4)
    shadow_off = max(1, scale_px(1.5))
    draw.rounded_rectangle(
        [(bx, by + shadow_off), (bx + badge_w, by + badge_h + shadow_off)],
        radius=radius,
        fill=palette[2],
    )
    draw.rounded_rectangle(
        [(bx, by), (bx + badge_w, by + badge_h)],
        radius=radius,
        fill=palette[0],
        outline=palette[1],
        width=max(1, scale_px(1.25)),
    )
    kb_fit = truncate_text(draw, kanban, kb_font, max(0, badge_w - scale_px(6)))
    if kb_fit:
        tx = bx + max(0, (badge_w - text_width(draw, kb_fit, kb_font)) // 2)
        ty = center_text_y(draw, kb_fit, kb_font, by, badge_h)
        draw.text((tx, ty), kb_fit, font=kb_font, fill=palette[3])


def _draw_kanban_relevo(
    draw: ImageDraw.ImageDraw,
    kanban: str,
    pos_ctx: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    """Desenha placa Kanban em relevo (A=azul tubular, B=branca ramado) ou traço antigo."""
    cx, row_center_y, avail_w = pos_ctx
    if avail_w < scale_px(16):
        return
    if kanban == "S/Kanban":
        _draw_kanban_dash(draw, pos_ctx, fonts["secundaria_mono"])
        return
    badge_h = scale_px(KANBAN_BADGE_H)
    _draw_kanban_badge(
        draw,
        kanban,
        (
            cx,
            row_center_y - badge_h // 2,
            min(scale_px(KANBAN_BADGE_W), avail_w),
            badge_h,
        ),
        fonts["kanban"],
    )


def _draw_ob_e_kanban(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    kanban: str,
    pos_ctx: tuple[int, int, int, int, str],
    fonts: dict[str, FontType],
) -> None:
    cx, line1_y, row_center_y, left_limit, sev = pos_ctx
    kb_reserve = 0 if kanban == "S/Kanban" else scale_px(KANBAN_BADGE_W + 7)
    ob_txt = truncate_text(
        draw,
        f"OB {sanitize_text(ob.get('NUMERO_OB'))}",
        fonts["ob"],
        max(0, left_limit - cx - kb_reserve),
    )
    if ob_txt:
        draw.text(
            (cx, line1_y),
            ob_txt,
            font=fonts["ob"],
            fill=_SEVERITY_STYLE[sev][3],
        )
        cx += text_width(draw, ob_txt, fonts["ob"]) + scale_px(7)

    _draw_kanban_relevo(
        draw, kanban, (cx, row_center_y, max(0, left_limit - cx)), fonts
    )


def _draw_ob_ident_and_dias(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    kanban: str,
    y_ctx: tuple[int, int, float, str, RGB],
    fonts: dict[str, FontType],
) -> None:
    line1_y, row_center_y, dias, sev, row_bg = y_ctx
    dot_r = scale_px(DOT_RADIUS)
    cx = scale_px(PAD)
    dias_txt = truncate_text(
        draw,
        f"{fmt_dias(dias)} d",
        fonts["ob"],
        max(
            0,
            scale_px(SEP_X - 8)
            - (cx + 2 * dot_r + scale_px(6 + (15 if sev != "none" else 0))),
        ),
    )
    dx = scale_px(SEP_X - 8) - text_width(draw, dias_txt, fonts["ob"])

    draw.ellipse(
        [(cx, row_center_y - dot_r), (cx + 2 * dot_r, row_center_y + dot_r)],
        fill=LIGHT_GREEN_DOT if bool(ob.get("_is_new")) else LIGHT_PERM_DOT,
    )
    _draw_ob_e_kanban(
        draw,
        ob,
        kanban,
        (
            cx + 2 * dot_r + scale_px(6),
            line1_y,
            row_center_y,
            (dx - scale_px(15) if sev != "none" else dx) - scale_px(6),
            sev,
        ),
        fonts,
    )

    if dias_txt:
        draw.text(
            (dx, line1_y),
            dias_txt,
            font=fonts["ob"],
            fill=_SEVERITY_STYLE[sev][4],
        )
    if sev in ("red", "amber"):
        draw_urgency_triangle(
            draw,
            (dx - scale_px(12), row_center_y),
            colors=(LIGHT_RED if sev == "red" else LIGHT_AMBER, row_bg),
            size=5.0,
        )


def _draw_volume_text(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    pos: tuple[int, int, int, str],
    font: FontType,
) -> int:
    right_edge, line1_y, max_w, sev = pos
    vol_txt = truncate_text(
        draw,
        f"{coerce_nonneg_int(ob.get('QT_PECAS'))} pçs · {fmt_kg(coerce_nonneg_float(ob.get('QT_KILOS_REAL')))} kg",
        font,
        max_w,
    )
    vol_w = text_width(draw, vol_txt, font)
    if vol_txt:
        draw.text(
            (right_edge - vol_w, line1_y),
            vol_txt,
            font=font,
            fill=_SEVERITY_STYLE[sev][3],
        )
    return vol_w


def _draw_ob_produto_e_vol(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    row_info: tuple[int, int, int, str, tuple[str, str, str]],
    fonts: dict[str, FontType],
) -> None:
    line1_y, line2_y, row_center_y, sev, textos = row_info
    right_edge = scale_px(CARD_W - PAD)
    draw.text(
        (
            scale_px(SEP_X),
            center_text_y(
                draw,
                "|",
                fonts["secundaria_mono"],
                row_center_y - scale_px(8),
                scale_px(16),
            ),
        ),
        "|",
        font=fonts["secundaria_mono"],
        fill=LIGHT_BORDER_PANEL,
    )

    prod_px = scale_px(PROD_X)
    vol_w = _draw_volume_text(
        draw,
        ob,
        (right_edge, line1_y, max(scale_px(110), (right_edge - prod_px) // 2), sev),
        fonts["ob"],
    )
    prod_fit = truncate_text(
        draw,
        f"{textos[0]} · {textos[1]}" if textos[0] else textos[1],
        fonts["text_bold"],
        max(0, right_edge - vol_w - scale_px(10) - prod_px),
    )
    if prod_fit:
        draw.text(
            (prod_px, line1_y),
            prod_fit,
            font=fonts["text_bold"],
            fill=LIGHT_TEXT_PRIMARY,
        )
    sub_fit = truncate_text(draw, textos[2], fonts["secundaria"], right_edge - prod_px)
    if sub_fit:
        draw.text(
            (prod_px, line2_y), sub_fit, font=fonts["secundaria"], fill=LIGHT_TEXT_MUTED
        )


def _draw_ob_row_bg(draw: ImageDraw.ImageDraw, y0: int, h_px: int, sev: str) -> RGB:
    row_bg, accent, border, _, _ = _SEVERITY_STYLE[sev]
    draw.rectangle([(0, y0), (scale_px(CARD_W), y0 + h_px)], fill=row_bg)
    if accent is not None:
        draw.rectangle([(0, y0), (scale_px(5), y0 + h_px)], fill=accent)
    draw.line(
        [(0, y0 + h_px - SCALE), (scale_px(CARD_W), y0 + h_px - SCALE)],
        fill=border,
        width=SCALE,
    )
    return row_bg


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    row_ctx: tuple[int, int, int, float],
    fonts: dict[str, FontType],
) -> None:
    _, cur_y, row_h, threshold = row_ctx
    y0, h_px = scale_px(cur_y), scale_px(row_h)
    dados = _ob_display_data(ob, threshold)
    sev = dados[1]
    row_bg = _draw_ob_row_bg(draw, y0, h_px, sev)

    row_center_y = y0 + h_px // 2
    _draw_ob_ident_and_dias(
        draw,
        ob,
        dados[2],
        (
            center_text_y(draw, "OB", fonts["ob"], y0, h_px),
            row_center_y,
            dados[0],
            sev,
            row_bg,
        ),
        fonts,
    )
    _draw_ob_produto_e_vol(
        draw,
        ob,
        (
            y0 + scale_px(5),
            y0 + scale_px(21),
            row_center_y,
            sev,
            (dados[3], dados[4], f"{dados[5]} · Entrega {dados[6]}"),
        ),
        fonts,
    )


def _build_phase_chrome(
    phase_display: str,
    obs_fase: list[dict[str, Any]],
    threshold: float,
) -> tuple[CardHeaderSpec, str, str, str]:
    n_obs = len(obs_fase)
    sevs = [_ob_severidade(o, threshold) for o in obs_fase]
    n_urgentes = sum(1 for s in sevs if s == "red")
    n_atencao = sum(1 for s in sevs if s == "amber")
    n_novas = sum(1 for o in obs_fase if o.get("_is_new"))
    obs_distintas = len({o.get("NUMERO_OB") for o in obs_fase})
    pcs_total = sum(coerce_nonneg_int(o.get("QT_PECAS")) for o in obs_fase)
    kg_total = sum(coerce_nonneg_float(o.get("QT_KILOS_REAL")) for o in obs_fase)

    sub_partes = [
        f"Limite ≥ {fmt_dias(threshold)} {'dia' if threshold == 1 else 'dias'}",
        f"{pcs_total} pçs · {fmt_kg(kg_total)} kg",
    ]
    if n_urgentes:
        sub_partes.append(f"{n_urgentes} urgente{'s' if n_urgentes != 1 else ''}")
    if n_atencao:
        sub_partes.append(f"{n_atencao} atenção")
    if n_novas:
        sub_partes.append(f"{n_novas} nova{'s' if n_novas != 1 else ''}")

    header_spec = CardHeaderSpec(
        title=phase_display,
        subtitle=" · ".join(sub_partes),
        right_text=f"{n_obs} {'OB parada' if n_obs == 1 else 'OBs paradas'}",
        accent=LIGHT_BG_HEADER_BOX,
    )
    footer_left = (
        f"{obs_distintas} {'OB' if obs_distintas == 1 else 'OBs'} · "
        f"{pcs_total} pçs · {fmt_kg(kg_total)} kg"
    )
    return (
        header_spec,
        "  ·  ".join(sub_partes),
        footer_left,
        datetime.now().strftime("%d/%m/%Y %H:%M"),
    )


def _draw_light_header(
    draw: ImageDraw.ImageDraw,
    spec: CardHeaderSpec,
    fonts: dict[str, FontType],
    box: CardBox,
) -> None:
    s = box.scale
    h_px, w_px, pad_px = (
        scale_px(box.height, s),
        scale_px(box.width, s),
        scale_px(box.pad, s),
    )
    draw.rectangle([(0, 0), (w_px, h_px)], fill=spec.accent)
    draw.line([(0, h_px - s), (w_px, h_px - s)], fill=LIGHT_HEADER_ACCENT, width=s)

    pill_font = fonts.get("header_kpi", fonts["header_sub"])
    pill_txt = truncate_text(
        draw, spec.right_text, pill_font, int((w_px - 2 * pad_px) * 0.45)
    )
    pill_x = w_px - pad_px
    if pill_txt:
        pw = text_width(draw, pill_txt, pill_font) + scale_px(20, s)
        ph = scale_px(24, s)
        pill_x = w_px - pad_px - pw
        py = (h_px - ph) // 2
        draw.rounded_rectangle(
            [(pill_x, py), (pill_x + pw, py + ph)],
            radius=scale_px(5, s),
            fill=LIGHT_HEADER_ACCENT,
        )
        draw.text(
            (
                pill_x + scale_px(10, s),
                center_text_y(draw, pill_txt, pill_font, py, ph),
            ),
            pill_txt,
            font=pill_font,
            fill=TEXT_WHITE,
        )

    title_fit = truncate_text(
        draw, spec.title, fonts["header"], max(0, pill_x - pad_px - scale_px(16, s))
    )
    if title_fit:
        draw.text(
            (pad_px, center_text_y(draw, title_fit, fonts["header"], 0, h_px)),
            title_fit,
            font=fonts["header"],
            fill=TEXT_WHITE,
        )


def _draw_light_subbar(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    box: CardBox,
) -> None:
    s = box.scale
    y_px, h_px, w_px, pad_px = (
        scale_px(box.y0, s),
        scale_px(box.height, s),
        scale_px(box.width, s),
        scale_px(box.pad, s),
    )
    draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=LIGHT_BG_SECTION_TITLE)
    draw.line(
        [(0, y_px + h_px - s), (w_px, y_px + h_px - s)],
        fill=LIGHT_BORDER_PANEL,
        width=s,
    )
    fit = truncate_text(draw, text, font, w_px - 2 * pad_px)
    if fit:
        draw.text(
            (pad_px, center_text_y(draw, fit, font, y_px, h_px)),
            fit,
            font=font,
            fill=LIGHT_TEXT_SECTION_TITLE,
        )


def _draw_footer_legend(
    draw: ImageDraw.ImageDraw,
    font: FontType,
    box: CardBox,
    cur_x: float,
) -> float:
    s = box.scale
    y_px, h_px = scale_px(box.y0, s), scale_px(box.height, s)
    dot_r = scale_px(3.5, s)
    dot_cy = y_px + h_px / 2.0
    gap_dot = scale_px(5, s)
    gap_item = scale_px(10, s)
    for idx, (dot_cor, rotulo) in enumerate(
        ((LIGHT_GREEN_DOT, "Nova"), (LIGHT_PERM_DOT, "Permanente ·"))
    ):
        draw.ellipse(
            [(cur_x, dot_cy - dot_r), (cur_x + 2 * dot_r, dot_cy + dot_r)],
            fill=dot_cor,
        )
        cur_x += 2 * dot_r + gap_dot
        draw.text(
            (cur_x, center_text_y(draw, rotulo, font, y_px, h_px)),
            rotulo,
            font=font,
            fill=LIGHT_TEXT_SECONDARY,
        )
        cur_x += text_width(draw, rotulo, font) + (gap_item if idx == 0 else gap_dot)
    return cur_x


def _draw_phase_footer(
    draw: ImageDraw.ImageDraw,
    summary_left: str,
    right_text: str,
    font: FontType,
    box: CardBox,
) -> None:
    """Desenha rodape claro com bolinhas coloridas reais para Nova (verde) e Permanente (cinza)."""
    s = box.scale
    y_px, h_px = scale_px(box.y0, s), scale_px(box.height, s)
    w_px, pad_px = scale_px(box.width, s), scale_px(box.pad, s)
    draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=LIGHT_BG_FOOTER)
    draw.line([(0, y_px), (w_px, y_px)], fill=LIGHT_BORDER_PANEL, width=s)

    right_fit = (
        truncate_text(draw, right_text, font, (w_px - 2 * pad_px) // 2)
        if right_text
        else ""
    )
    right_w = text_width(draw, right_fit, font) if right_fit else 0
    if right_fit:
        draw.text(
            (w_px - pad_px - right_w, center_text_y(draw, right_fit, font, y_px, h_px)),
            right_fit,
            font=font,
            fill=LIGHT_TEXT_MUTED,
        )
    limit_x = w_px - pad_px - (right_w + scale_px(16, s) if right_w else 0)

    cur_x = float(pad_px)
    draw.text(
        (cur_x, center_text_y(draw, "OBP-04 ·", font, y_px, h_px)),
        "OBP-04 ·",
        font=font,
        fill=LIGHT_TEXT_SECONDARY,
    )
    cur_x += text_width(draw, "OBP-04 ·", font) + scale_px(6, s)
    cur_x = _draw_footer_legend(draw, font, box, cur_x)

    summary_fit = truncate_text(draw, summary_left, font, max(0, int(limit_x - cur_x)))
    if summary_fit:
        draw.text(
            (cur_x, center_text_y(draw, summary_fit, font, y_px, h_px)),
            summary_fit,
            font=font,
            fill=LIGHT_TEXT_SECONDARY,
        )


def build_phase_image(
    phase_display: str,
    obs_fase: list[dict[str, Any]],
    threshold: float,
    out_path: str,
) -> None:
    """Renderiza o card PNG 2x (800px, tema claro compacto) de uma fase de OBs paradas."""
    row_h = OB_ROW_H
    min_h = math.ceil(CARD_W / WHATSAPP_MAX_ASPECT)
    img_h = max(HEADER_H + SUBBAR_H + FOOTER_H + max(1, len(obs_fase)) * row_h, min_h)
    fonts = _load_compact_fonts()
    chrome = _build_phase_chrome(phase_display, obs_fase, threshold)
    body_y = HEADER_H + SUBBAR_H

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [(0, 0), (scale_px(CARD_W), scale_px(img_h))], fill=LIGHT_BG_CANVAS
        )
        _draw_light_header(
            draw, chrome[0], fonts, CardBox(width=CARD_W, height=HEADER_H, pad=PAD)
        )
        _draw_light_subbar(
            draw,
            chrome[1],
            fonts["detalhe"],
            CardBox(width=CARD_W, height=SUBBAR_H, pad=PAD, y0=HEADER_H),
        )
        for i, ob in enumerate(obs_fase):
            _draw_ob_row(draw, ob, (i, body_y + i * row_h, row_h, threshold), fonts)
        _draw_phase_footer(
            draw,
            chrome[2],
            chrome[3],
            fonts["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=img_h - FOOTER_H),
        )

    save_card_image_atomic(
        out_path, img_h, _draw, width=CARD_W, scale=SCALE, bg_color=LIGHT_BG_CANVAS
    )


def _group_obs(
    filtradas: list[dict[str, Any]],
    max_obs: int,
    phase_order: list[int],
) -> list[tuple[int, list[dict[str, Any]]]]:
    grupos_ordenados = group_obs_by_phase(filtradas, phase_order)
    for _, obs_fase in grupos_ordenados:
        max_por_fase = max(
            1,
            min(
                max_obs,
                MAX_OBS_PER_PHASE,
                max(1, (MAX_CARD_HEIGHT - HEADER_H - SUBBAR_H - FOOTER_H) // OB_ROW_H),
            ),
        )
        del obs_fase[max_por_fase:]
    return grupos_ordenados


def _normalizar_phase_key(
    fase_norm: str, codigo_fase: int, usados: set[str] | None = None
) -> str:
    sem_acento = (
        unicodedata.normalize("NFKD", fase_norm)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    key = (
        re.sub(r"[^A-Z0-9]+", "_", sem_acento.upper()).strip("_")
        or f"FASE_{codigo_fase}"
    )
    if usados is not None:
        base_key = key
        if key in usados:
            key = f"{base_key}_{codigo_fase}"
        suffix = 2
        while key in usados:
            key = f"{base_key}_{codigo_fase}_{suffix}"
            suffix += 1
        usados.add(key)
    return key


def _safe_fase_nome(raw: Any) -> str:
    texto = "" if raw is None else str(raw).strip()
    return normalize_fase(texto or "Indefinida") or "Indefinida"


def _limpar_pngs_obsoletos(images_dir: str, manifest: list[dict[str, Any]]) -> None:
    if not os.path.isdir(images_dir):
        return
    esperados = {f"{item['phase_key']}.png" for item in manifest}
    for entry in os.listdir(images_dir):
        if entry.lower().endswith(".png") and entry not in esperados:
            with contextlib.suppress(OSError):
                os.remove(os.path.join(images_dir, entry))


def _build_phase_caption(
    fase_norm: str,
    obs_fase: list[dict[str, Any]],
    thr_val: float,
    cfg: FaseConfig | None,
) -> str:
    n = len(obs_fase)
    max_dias = max(coerce_nonneg_float(o.get("_dias_float")) for o in obs_fase)
    kg_sum = sum(coerce_nonneg_float(o.get("QT_KILOS_REAL")) for o in obs_fase)
    caption = (
        f"\U0001f538 *{fase_norm}* — {n} {'OB parada' if n == 1 else 'OBs paradas'}\n"
        f"Limite: ≥ {fmt_dias(thr_val)} {'dia' if thr_val == 1 else 'dias'}  |  "
        f"Máx: {fmt_dias(max_dias)} dias\n"
        f"\U0001f4ca {fmt_kg(kg_sum)} kg  ·  "
        f"{datetime.now().strftime('%d/%m/%Y às %H:%M')}"
    )
    resp = cfg.responsavel.strip() if cfg and cfg.responsavel else ""
    return f"{caption}\n\nResponsável: @{resp}" if resp else caption


def _build_card_entry(
    codigo_fase: int,
    obs_fase: list[dict[str, Any]],
    fases_monitoradas: dict[str, FaseConfig],
    phase_key: str,
    dirs: tuple[str, str],
) -> dict[str, Any]:
    images_dir, script_dir = dirs
    fase_norm = _safe_fase_nome(obs_fase[0].get("FASE_ATUAL"))
    thr_val = coerce_nonneg_float(obs_fase[0].get("_threshold"))
    image_path = os.path.join(images_dir, f"{phase_key}.png")
    build_phase_image(fase_norm, obs_fase, thr_val, image_path)

    caption = _build_phase_caption(
        fase_norm, obs_fase, thr_val, fases_monitoradas.get(str(codigo_fase))
    )
    rel_image = os.path.relpath(image_path, script_dir).replace("\\", "/")
    log(f"{fase_norm}: {len(obs_fase)} OBs → {rel_image}")
    return {
        "phase_key": phase_key,
        "phase_display": fase_norm,
        "image_path": rel_image,
        "caption": caption,
    }


def main() -> None:
    """Le obs_result.json, gera os cards PNG por fase e grava phase_cards.json."""
    global _EXEC_ID  # pylint: disable=global-statement
    _EXEC_ID = sys.argv[1] if len(sys.argv) > 1 else None

    if not os.path.exists(RESULT_FILE):
        log("obs_result.json nao encontrado. Execute extract_obs.py primeiro.", "ERROR")
        sys.exit(1)

    try:
        result = load_validated_payload(RESULT_FILE)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        log(f"Falha ao ler obs_result.json: {exc}", "ERROR")
        sys.exit(1)

    fases_monitoradas, max_obs, phase_filters, phase_order = _load_config(CONFIG_FILE)
    obs_all = result.get("rows", [])
    filtradas = _filter_obs(obs_all, fases_monitoradas, phase_filters)

    if not filtradas:
        with contextlib.suppress(OSError):
            if os.path.exists(MANIFEST_FILE):
                os.remove(MANIFEST_FILE)
        with contextlib.suppress(OSError):
            _save_seen_obs(SEEN_STATE_TMP_FILE, set())
        _limpar_pngs_obsoletos(IMAGES_DIR, [])
        log("Nenhuma OB excedeu o limite configurado — nenhum card gerado.")
        sys.exit(2)

    seen = _load_seen_obs(SEEN_STATE_FILE)
    for ob in filtradas:
        ob["_is_new"] = str(ob.get("NUMERO_OB")) not in seen

    grupos_ordenados = _group_obs(filtradas, max_obs, phase_order)

    try:
        os.makedirs(IMAGES_DIR, exist_ok=True)
        usados: set[str] = set()
        manifest = [
            _build_card_entry(
                codigo_fase,
                obs_fase,
                fases_monitoradas,
                _normalizar_phase_key(
                    _safe_fase_nome(obs_fase[0].get("FASE_ATUAL")),
                    codigo_fase,
                    usados,
                ),
                (IMAGES_DIR, SCRIPT_DIR),
            )
            for codigo_fase, obs_fase in grupos_ordenados
        ]

        write_atomic_text(
            MANIFEST_FILE, json.dumps(manifest, ensure_ascii=False, indent=2)
        )
        _limpar_pngs_obsoletos(IMAGES_DIR, manifest)
        obs_exibidas = {
            str(o.get("NUMERO_OB"))
            for _, obs_fase in grupos_ordenados
            for o in obs_fase
        }
        _save_seen_obs(SEEN_STATE_TMP_FILE, obs_exibidas)
    # Fronteira de processo: falha de render PIL ou I/O deve registrar log ERROR e sair 1.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log(f"Falha ao gerar cards ou manifesto de fases: {exc}", "ERROR")
        sys.exit(1)

    log(f"phase_cards.json gerado ({len(manifest)} fases).")
    sys.exit(0)


if __name__ == "__main__":
    main()
