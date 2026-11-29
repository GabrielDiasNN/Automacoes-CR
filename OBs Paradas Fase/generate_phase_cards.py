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
    BG_CANVAS,
    BG_SURFACE,
    BORDER_STRONG,
    BORDER_SUBTLE,
    CYAN_KANBAN,
    FOOTER_H,
    HEADER_H,
    OB_ROW_H,
    PAD,
    RGB,
    ROW_URGENT_BG,
    ROW_URGENT_BORDER,
    SCALE,
    SIGNAL_GREEN,
    SIGNAL_RED,
    SIGNAL_RED_BRIGHT,
    SOLID_AMBER,
    SUBBAR_H,
    TEXT_DIM,
    TEXT_MAIN,
    TEXT_SECONDARY,
    TEXT_WHITE,
    CardBox,
    CardHeaderSpec,
    FontType,
    center_text_y,
    coerce_nonneg_int,
    draw_instrument_footer,
    draw_instrument_header,
    draw_subbar,
    draw_urgency_triangle,
    load_card_fonts,
    load_font,
    load_validated_payload,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
    whatsapp_safe_layout,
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
DOT_RADIUS = 4
SEP_X = 276
PROD_X = SEP_X + 14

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


def _coerce_nonneg_float(valor: Any) -> float:
    if isinstance(valor, bool) or valor is None:
        return 0.0
    try:
        num = float(valor)
        return num if math.isfinite(num) and num >= 0 else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _ob_display_data(
    ob: dict[str, Any], threshold: float
) -> tuple[float, bool, str, str, str, str, str]:
    """Extrai (dias, urgente, kanban, alternativo, produto, cliente, entrega) de uma OB."""
    dias = float(ob.get("_dias_float", 0))
    thr = float(ob.get("_threshold", threshold))
    urgente = dias >= thr * 2
    kanban = sanitize_text(ob.get("PLACA_KANBAN"), default="S/Kanban")
    if kanban == "SEM KANBAN":
        kanban = "S/Kanban"
    cliente = sanitize_text(ob.get("NOME_CLIENTE"))
    entrega = fmt_entrega(ob.get("DT_ENTREGA"))
    alternativo = sanitize_text(ob.get("ALTERNATIVO"), default="")
    produto = sanitize_text(ob.get("DS_ITEM")).upper()
    return (dias, urgente, kanban, alternativo, produto, cliente, entrega)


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


def _draw_ob_e_kanban(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    kanban: str,
    pos_ctx: tuple[int, int, int, bool],
    fonts: dict[str, FontType],
) -> None:
    cx, line1_y, left_limit, urgente = pos_ctx
    ob_txt = truncate_text(
        draw,
        f"OB {sanitize_text(ob.get('NUMERO_OB'))}",
        fonts["ob"],
        max(0, left_limit - cx),
    )
    if ob_txt:
        draw.text(
            (cx, line1_y),
            ob_txt,
            font=fonts["ob"],
            fill=TEXT_WHITE if urgente else TEXT_MAIN,
        )
        cx += text_width(draw, ob_txt, fonts["ob"]) + scale_px(10)

    kb_txt = "—" if kanban == "S/Kanban" else kanban
    kb_fit = truncate_text(
        draw,
        kb_txt,
        fonts["secundaria_mono"],
        min(scale_px(64), max(0, left_limit - cx)),
    )
    if kb_fit:
        draw.text(
            (cx, line1_y + scale_px(1)),
            kb_fit,
            font=fonts["secundaria_mono"],
            fill=TEXT_DIM if kb_txt == "—" else CYAN_KANBAN,
        )


def _draw_ob_ident_and_dias(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    kanban: str,
    y_ctx: tuple[int, float, bool, RGB],
    fonts: dict[str, FontType],
) -> None:
    line1_y, dias, urgente, row_bg = y_ctx
    dot_r = scale_px(DOT_RADIUS)
    cx = scale_px(PAD)
    max_dias_w = max(
        0,
        scale_px(SEP_X - 12) - (cx + 2 * dot_r + scale_px(8 + (15 if urgente else 0))),
    )
    dias_txt = truncate_text(draw, f"{fmt_dias(dias)} d", fonts["ob"], max_dias_w)
    dx = scale_px(SEP_X - 12) - text_width(draw, dias_txt, fonts["ob"])
    left_limit = (dx - scale_px(15) if urgente else dx) - scale_px(8)

    draw.ellipse(
        [
            (cx, line1_y + scale_px(9) - dot_r),
            (cx + 2 * dot_r, line1_y + scale_px(9) + dot_r),
        ],
        fill=SIGNAL_GREEN if bool(ob.get("_is_new")) else BORDER_STRONG,
    )
    _draw_ob_e_kanban(
        draw,
        ob,
        kanban,
        (cx + 2 * dot_r + scale_px(8), line1_y, left_limit, urgente),
        fonts,
    )

    if dias_txt:
        draw.text(
            (dx, line1_y),
            dias_txt,
            font=fonts["ob"],
            fill=SIGNAL_RED_BRIGHT if urgente else TEXT_SECONDARY,
        )
    if urgente:
        draw_urgency_triangle(
            draw,
            (dx - scale_px(15), line1_y + scale_px(9)),
            colors=(SIGNAL_RED, row_bg),
            size=5.5,
        )


def _draw_ob_produto_e_vol(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    row_info: tuple[int, int, bool, tuple[str, str, str]],
    fonts: dict[str, FontType],
) -> None:
    line1_y, line2_y, urgente, textos = row_info
    right_edge = scale_px(CARD_W - PAD)
    draw.text(
        (scale_px(SEP_X), line1_y), "|", font=fonts["secundaria_mono"], fill=TEXT_DIM
    )

    vol_txt = truncate_text(
        draw,
        f"{coerce_nonneg_int(ob.get('QT_PECAS'))} pçs · {fmt_kg(_coerce_nonneg_float(ob.get('QT_KILOS_REAL')))} kg",
        fonts["ob"],
        max(scale_px(120), (right_edge - scale_px(SEP_X + 14)) // 2),
    )
    vol_w = text_width(draw, vol_txt, fonts["ob"])
    if vol_txt:
        draw.text(
            (right_edge - vol_w, line1_y),
            vol_txt,
            font=fonts["ob"],
            fill=TEXT_WHITE if urgente else TEXT_MAIN,
        )

    prod_px = scale_px(PROD_X)
    prod_fit = truncate_text(
        draw,
        f"{textos[0]} · {textos[1]}" if textos[0] else textos[1],
        fonts["text_bold"],
        max(0, right_edge - vol_w - scale_px(12) - prod_px),
    )
    if prod_fit:
        draw.text(
            (prod_px, line1_y),
            prod_fit,
            font=fonts["text_bold"],
            fill=TEXT_WHITE if urgente else TEXT_MAIN,
        )
    sub_fit = truncate_text(draw, textos[2], fonts["secundaria"], right_edge - prod_px)
    if sub_fit:
        draw.text((prod_px, line2_y), sub_fit, font=fonts["secundaria"], fill=TEXT_DIM)


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    ob: dict[str, Any],
    row_ctx: tuple[int, int, int, float],
    fonts: dict[str, FontType],
) -> None:
    idx, cur_y, row_h, threshold = row_ctx
    y0, h_px = scale_px(cur_y), scale_px(row_h)
    dados = _ob_display_data(ob, threshold)
    urgente = dados[1]
    row_bg = ROW_URGENT_BG if urgente else (BG_CANVAS if idx % 2 == 0 else BG_SURFACE)

    draw.rectangle([(0, y0), (scale_px(CARD_W), y0 + h_px)], fill=row_bg)
    if urgente:
        draw.rectangle([(0, y0), (scale_px(5), y0 + h_px)], fill=SIGNAL_RED)
    draw.line(
        [(0, y0 + h_px - SCALE), (scale_px(CARD_W), y0 + h_px - SCALE)],
        fill=ROW_URGENT_BORDER if urgente else BORDER_SUBTLE,
        width=SCALE,
    )

    line1_y = y0 + max(scale_px(6), (h_px - scale_px(38)) // 2)
    _draw_ob_ident_and_dias(
        draw, ob, dados[2], (line1_y, dados[0], urgente, row_bg), fonts
    )
    _draw_ob_produto_e_vol(
        draw,
        ob,
        (
            line1_y,
            line1_y + scale_px(21),
            urgente,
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
    n_urgentes = sum(
        1
        for o in obs_fase
        if float(o.get("_dias_float", 0)) >= float(o.get("_threshold", threshold)) * 2
    )
    n_novas = sum(1 for o in obs_fase if o.get("_is_new"))
    obs_distintas = len({o.get("NUMERO_OB") for o in obs_fase})
    pcs_total = sum(coerce_nonneg_int(o.get("QT_PECAS")) for o in obs_fase)
    kg_total = sum(_coerce_nonneg_float(o.get("QT_KILOS_REAL")) for o in obs_fase)

    sub_partes = [
        f"Limite ≥ {fmt_dias(threshold)} {'dia' if threshold == 1 else 'dias'}",
        f"{pcs_total} pçs · {fmt_kg(kg_total)} kg",
    ]
    if n_urgentes:
        sub_partes.append(f"{n_urgentes} urgente{'s' if n_urgentes != 1 else ''}")
    if n_novas:
        sub_partes.append(f"{n_novas} nova{'s' if n_novas != 1 else ''}")

    header_spec = CardHeaderSpec(
        title=phase_display,
        subtitle=" · ".join(sub_partes),
        right_text=f"{n_obs} {'OB parada' if n_obs == 1 else 'OBs paradas'}",
        accent=SOLID_AMBER,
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
        ((SIGNAL_GREEN, "Nova"), (BORDER_STRONG, "Permanente ·"))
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
            fill=TEXT_SECONDARY,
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
    """Desenha rodape com bolinhas coloridas reais para Nova (verde) e Permanente (cinza)."""
    draw_instrument_footer(draw, "", right_text, font, box)
    s = box.scale
    w_px, pad_px = scale_px(box.width, s), scale_px(box.pad, s)
    right_w = (
        text_width(
            draw, truncate_text(draw, right_text, font, (w_px - 2 * pad_px) // 2), font
        )
        if right_text
        else 0
    )
    limit_x = w_px - pad_px - (right_w + scale_px(16, s) if right_w else 0)

    cur_x = float(pad_px)
    draw.text(
        (
            cur_x,
            center_text_y(
                draw, "OBP-04 ·", font, scale_px(box.y0, s), scale_px(box.height, s)
            ),
        ),
        "OBP-04 ·",
        font=font,
        fill=TEXT_SECONDARY,
    )
    cur_x += text_width(draw, "OBP-04 ·", font) + scale_px(6, s)
    cur_x = _draw_footer_legend(draw, font, box, cur_x)

    summary_fit = truncate_text(draw, summary_left, font, max(0, int(limit_x - cur_x)))
    if summary_fit:
        draw.text(
            (
                cur_x,
                center_text_y(
                    draw,
                    summary_fit,
                    font,
                    scale_px(box.y0, s),
                    scale_px(box.height, s),
                ),
            ),
            summary_fit,
            font=font,
            fill=TEXT_SECONDARY,
        )


def build_phase_image(
    phase_display: str,
    obs_fase: list[dict[str, Any]],
    threshold: float,
    out_path: str,
) -> None:
    """Renderiza o card PNG 2x (800px, Opcao A + pill B) de uma fase de OBs paradas."""
    row_h, img_h = whatsapp_safe_layout(
        CARD_W, HEADER_H + SUBBAR_H + FOOTER_H, len(obs_fase), OB_ROW_H
    )
    fonts = load_card_fonts()
    chrome = _build_phase_chrome(phase_display, obs_fase, threshold)
    body_y = HEADER_H + SUBBAR_H

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw_instrument_header(
            draw, chrome[0], fonts, CardBox(width=CARD_W, height=HEADER_H, pad=PAD)
        )
        draw_subbar(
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

    save_card_image_atomic(out_path, img_h, _draw, width=CARD_W, scale=SCALE)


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
        if key in usados:
            key = f"{key}_{codigo_fase}"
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


def _build_card_entry(
    codigo_fase: int,
    obs_fase: list[dict[str, Any]],
    fases_monitoradas: dict[str, FaseConfig],
    phase_key: str,
    dirs: tuple[str, str],
) -> dict[str, Any]:
    images_dir, script_dir = dirs
    fase_norm = _safe_fase_nome(obs_fase[0].get("FASE_ATUAL"))
    thr_val = float(obs_fase[0]["_threshold"])
    n = len(obs_fase)
    image_path = os.path.join(images_dir, f"{phase_key}.png")
    build_phase_image(fase_norm, obs_fase, thr_val, image_path)

    caption = (
        f"\U0001f538 *{fase_norm}* — {n} {'OB parada' if n == 1 else 'OBs paradas'}\n"
        f"Limite: ≥ {fmt_dias(thr_val)} {'dia' if thr_val == 1 else 'dias'}  |  "
        f"Máx: {fmt_dias(max(o['_dias_float'] for o in obs_fase))} dias\n"
        f"\U0001f4ca {fmt_kg(sum(_coerce_nonneg_float(o.get('QT_KILOS_REAL')) for o in obs_fase))} kg  ·  "
        f"{datetime.now().strftime('%d/%m/%Y às %H:%M')}"
    )
    cfg = fases_monitoradas.get(str(codigo_fase))
    resp = cfg.responsavel.strip() if cfg and cfg.responsavel else ""
    if resp:
        caption += f"\n\nResponsável: @{resp}"

    rel_image = os.path.relpath(image_path, script_dir).replace("\\", "/")
    log(f"{fase_norm}: {n} OBs → {rel_image}")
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
        _limpar_pngs_obsoletos(IMAGES_DIR, [])
        log("Nenhuma OB excedeu o limite configurado — nenhum card gerado.")
        sys.exit(2)

    seen = _load_seen_obs(SEEN_STATE_FILE)
    for ob in filtradas:
        ob["_is_new"] = str(ob.get("NUMERO_OB")) not in seen

    grupos_ordenados = _group_obs(filtradas, max_obs, phase_order)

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

    write_atomic_text(MANIFEST_FILE, json.dumps(manifest, ensure_ascii=False, indent=2))
    _limpar_pngs_obsoletos(IMAGES_DIR, manifest)
    obs_exibidas = {
        str(o.get("NUMERO_OB")) for _, obs_fase in grupos_ordenados for o in obs_fase
    }
    _save_seen_obs(SEEN_STATE_TMP_FILE, obs_exibidas)

    log(f"phase_cards.json gerado ({len(manifest)} fases).")
    sys.exit(0)


if __name__ == "__main__":
    main()
