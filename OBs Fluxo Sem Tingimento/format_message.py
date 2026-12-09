# {
#   "version": "3.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Le ofst_result.json e gera card(s) PNG 2x e cards_manifest.json"
# }
"""Camada de apresentacao do OFST-06.

Le ofst_result.json (ja validado pelo extrator), pagina as OBs em cards visuais
em PNG 2x (`card.png` quando 1 pagina ou `card_01.png`..`card_NN.png` em lote)
com legenda pesquisavel no WhatsApp e grava `cards_manifest.json`.
"""

import os
import sys
from datetime import datetime
from typing import Any

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)

import card_render as cr
from automation_log import ensure_utf8_streams, make_logger
from card_pagination import (
    DEFAULT_MAX_MESSAGE_CHARS,
    MAX_OBS_PER_PAGE,
    ArtifactTargets,
    PaginationConfig,
    write_atomic_text,
)
from card_render import (
    LIGHT_BG_CANVAS,
    LIGHT_BG_HEADER_BOX,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
    LIGHT_SEV_GREEN_TEXT,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    LIGHT_TEXT_SECTION_TITLE,
    MAX_CARD_ROWS,
    SCALE,
    SUMMARY_ROW_H,
    TINT_BLUE_LIGHT,
    TINT_GREEN_LIGHT,
    CardBox,
    CardHeaderSpec,
    FontType,
    FormatMainConfig,
    PillSpec,
)

__all__ = [
    "Image",
    "ImageDraw",
    "ImageFont",
    "MAX_MESSAGE_CHARS",
    "build_card_image",
    "build_message",
    "main",
]

ensure_utf8_streams()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RESULT_FILE = os.path.join(SCRIPT_DIR, "ofst_result.json")
MESSAGE_FILE = os.path.join(SCRIPT_DIR, "message.txt")
CARD_FILE = os.path.join(SCRIPT_DIR, "card.png")
CARDS_MANIFEST_FILE = os.path.join(SCRIPT_DIR, "cards_manifest.json")

log = make_logger("OFST-FORMAT")

CARD_W = 920
PAD = 20
HEADER_H = 64
SECTION_GAP = 12
OB_ROW_H = 68
FOOTER_H = 36
CHROME_H = PAD + HEADER_H + SECTION_GAP + SECTION_GAP + FOOTER_H
ROW_ACCENT_W = 5
GREEN_ACCENT: cr.RGB = (22, 163, 74)
COL_GAP = cr.COL_GAP
MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS

# Reexportacoes de retrocompatibilidade para callers e testes unitarios
_load_font = cr.load_font
_sanitize_text = cr.sanitize_text
_coerce_nonneg_int = cr.coerce_nonneg_int
_fmt_entrega = cr.fmt_entrega
_text_width = cr.text_width
_center_text_y = cr.center_text_y
_truncate_text = cr.truncate_text
_fit_prefixed_detail = cr.fit_prefixed_detail
_draw_summary_banner = cr.draw_summary_banner
_load_card_fonts = cr.load_card_fonts
_write_atomic_text = write_atomic_text
_load_validated_payload = cr.load_validated_payload


def _truncate_message(titulo: str, linhas: list[str]) -> str:
    return cr.truncate_message(titulo, linhas, max_chars=MAX_MESSAGE_CHARS)


def _resolve_manifest_path() -> str:
    return cr.resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE)


def _fmt_reduzido(row: dict[str, Any]) -> str:
    return _sanitize_text(row.get("CODIGO_REDUZIDO_CRU"))


def _fmt_numero_ob(row: dict[str, Any]) -> str:
    return _sanitize_text(row.get("NUMERO_OB"))


def _fmt_artigo(valor: Any) -> str:
    """Artigo cru e texto alfanumerico no Oracle ('0A231'); exibe sem truncar.

    Codigo composto apenas por digitos ASCII continua saindo sem os zeros a
    esquerda, como quando o campo ainda era coagido para int — a mudanca de
    tipo em `coerce_ob_row` nao deve alterar a mensagem que a Expedicao ja conhece.
    """
    texto = _sanitize_text(valor, default="")
    if not texto:
        return "—"
    if texto.isascii() and texto.isdigit():
        return str(int(texto))
    return texto


def _fmt_acao_pecas(row: dict[str, Any]) -> str:
    total = _coerce_nonneg_int(row.get("TOTAL_PECAS"))
    return f"{total} pçs → pronta p/ montagem"


def _bloco_ob(row: dict[str, Any]) -> str:
    artigo = _fmt_artigo(row.get("CODIGO_ARTIGO_CRU"))
    reduzido = _fmt_reduzido(row)
    numero_ob = _fmt_numero_ob(row)
    return (
        f"• *OB {numero_ob}* (Art. {artigo} · Red. {reduzido}) — {_fmt_acao_pecas(row)}"
    )


def _build_message_header(
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> str:
    if page_info is not None:
        page_idx, total_pages = page_info
        total_geral = total_batch_obs if total_batch_obs is not None else len(rows)
        ob_label = "OB pronta" if len(rows) == 1 else "OBs prontas"
        return (
            f"🎯 *Depósito 95 - OBs Fluxo Sem Tingimento* _(Página {page_idx}/{total_pages})_\n"
            f"_{len(rows)} {ob_label} nesta página · {total_geral} no total_"
        )

    titulo = "🎯 *Depósito 95 - OBs Fluxo Sem Tingimento*"
    if len(rows) > 1:
        titulo += f"\n_{len(rows)} OBs prontas para montagem_"
    return titulo


def build_message(
    payload: dict[str, Any],
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
    truncate: bool = True,
) -> str:
    """Monta a legenda enxuta enviada junto com o card PNG. Funcao pura."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    titulo = _build_message_header(rows, page_info, total_batch_obs)

    linhas = [_bloco_ob(row) for row in rows]
    corpo = "\n".join(linhas)
    mensagem = f"{titulo}\n\n{corpo}\n".replace('"', "'")
    if not truncate or len(mensagem) <= MAX_MESSAGE_CHARS:
        return mensagem
    return _truncate_message(titulo, linhas)


def _build_header_spec(
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
) -> CardHeaderSpec:
    total_obs = len(rows)
    total_pecas = sum(_coerce_nonneg_int(row.get("TOTAL_PECAS")) for row in rows)
    if page_info is not None:
        total_geral = total_batch_obs if total_batch_obs is not None else total_obs
        right_text = (
            f"Pág. {page_info[0]}/{page_info[1]} · {total_obs} de {total_geral} OBs"
        )
        right_sub = f"{total_pecas} pçs nesta página"
    else:
        right_text = (
            f"{total_obs} OB pronta" if total_obs == 1 else f"{total_obs} OBs prontas"
        )
        right_sub = f"{total_pecas} pçs no total"
    return CardHeaderSpec(
        title="Depósito 95 · OBs Fluxo Sem Tingimento",
        subtitle="Fluxo 204 sem tingimento · prontas para montagem",
        right_text=f"{right_text} · {right_sub}",
        accent=LIGHT_BG_HEADER_BOX,
        right_sub=right_sub,
    )


def _fmt_kg_prog(row: dict[str, Any]) -> str:
    raw = row.get("KILOS_PROGRAMADOS")
    kg = cr.coerce_nonneg_float(raw)
    if kg <= 0:
        return ""
    return f"{round(kg):,} kg prog.".replace(",", ".")


def _fmt_detalhe_direita(row: dict[str, Any]) -> str:
    partes: list[str] = []
    kg_txt = _fmt_kg_prog(row)
    if kg_txt:
        partes.append(kg_txt)
    saldo = _coerce_nonneg_int(row.get("QTD_PECAS_DISPONIVEIS"))
    if saldo > 0:
        partes.append(f"Saldo dep.: {saldo} pçs")
    return " · ".join(partes)


def _draw_ob_row_bg(
    draw: ImageDraw.ImageDraw,
    index: int,
    y0: int,
    h_px: int,
) -> None:
    x_left = cr.scale_px(PAD)
    x_right = cr.scale_px(CARD_W - PAD)
    draw.rectangle([(x_left, y0), (x_right, y0 + h_px)], fill=LIGHT_BG_CANVAS)
    draw.rectangle(
        [(x_left, y0), (x_left + cr.scale_px(ROW_ACCENT_W), y0 + h_px)],
        fill=GREEN_ACCENT,
    )
    if index > 0:
        draw.line(
            [(x_left, y0), (x_right, y0)],
            fill=LIGHT_BORDER_GRID,
            width=SCALE,
        )


def _draw_artigo_reduzido_pill(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    pos: tuple[int, int, int, int],
    font: FontType,
) -> None:
    cur_x, line1_y, max_x, pill_h = pos
    rem_w = max_x - cur_x
    if rem_w < cr.scale_px(48):
        return
    art_red = (
        f"Art. {_fmt_artigo(row.get('CODIGO_ARTIGO_CRU'))} · Red. {_fmt_reduzido(row)}"
    )
    cod_fit = _truncate_text(draw, art_red, font, rem_w - cr.scale_px(12))
    if not cod_fit:
        return
    cod_w = _text_width(draw, cod_fit, font) + cr.scale_px(12)
    cr.draw_soft_pill(
        draw,
        PillSpec(
            box=(cur_x, line1_y + cr.scale_px(1), cod_w, pill_h),
            texto=cod_fit,
            style=TINT_BLUE_LIGHT,
            radius=4,
        ),
        font,
    )


def _draw_ob_line1(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    bounds: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    line1_y, left_x, max_left_w = bounds
    ob_txt = _truncate_text(draw, f"OB {_fmt_numero_ob(row)}", fonts["ob"], max_left_w)
    if not ob_txt:
        return
    draw.text((left_x, line1_y), ob_txt, font=fonts["ob"], fill=LIGHT_TEXT_PRIMARY)
    cur_x = left_x + _text_width(draw, ob_txt, fonts["ob"]) + cr.scale_px(8)

    pill_txt = "PRONTA"
    pill_w = _text_width(draw, pill_txt, fonts["tag"]) + cr.scale_px(14)
    pill_h = cr.scale_px(19)
    if cur_x + pill_w <= left_x + max_left_w:
        cr.draw_soft_pill(
            draw,
            PillSpec(
                box=(cur_x, line1_y + cr.scale_px(1), pill_w, pill_h),
                texto=pill_txt,
                style=TINT_GREEN_LIGHT,
                radius=4,
            ),
            fonts["tag"],
        )
        cur_x += pill_w + cr.scale_px(8)

    _draw_artigo_reduzido_pill(
        draw,
        row,
        (cur_x, line1_y, left_x + max_left_w, pill_h),
        fonts["secundaria_mono"],
    )


def _draw_right_aligned_text(
    draw: ImageDraw.ImageDraw,
    texto: str,
    pos: tuple[int, int],
    font: FontType,
    fill: tuple[int, int, int],
) -> int | None:
    if not texto:
        return None
    fit = _truncate_text(draw, texto, font, cr.scale_px(290))
    if not fit:
        return None
    x_pos = pos[0] - _text_width(draw, fit, font)
    draw.text((x_pos, pos[1]), fit, font=font, fill=fill)
    return x_pos


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    row_ctx: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    y0, h_px = cr.scale_px(row_ctx[1]), cr.scale_px(row_ctx[2])
    _draw_ob_row_bg(draw, row_ctx[0], y0, h_px)

    line1_y = y0 + max(cr.scale_px(10), (h_px - cr.scale_px(44)) // 2)
    left_x = cr.scale_px(PAD + ROW_ACCENT_W + 12)
    right_edge = cr.scale_px(CARD_W - PAD - 14)

    acao_x = _draw_right_aligned_text(
        draw,
        _fmt_acao_pecas(row),
        (right_edge, line1_y + cr.scale_px(1)),
        fonts["acao"],
        LIGHT_SEV_GREEN_TEXT,
    )
    det_dir_x = _draw_right_aligned_text(
        draw,
        _fmt_detalhe_direita(row),
        (right_edge, line1_y + cr.scale_px(24)),
        fonts["footer"],
        LIGHT_TEXT_SECONDARY,
    )

    right_bound = min(
        (x for x in (acao_x, det_dir_x) if x is not None),
        default=right_edge,
    )
    max_left_w = max(0, right_bound - cr.scale_px(COL_GAP) - left_x)
    _draw_ob_line1(draw, row, (line1_y, left_x, max_left_w), fonts)

    det_fit = _truncate_text(
        draw,
        f"{_sanitize_text(row.get('NOME_CLIENTE'))}  ·  Entrega: {_fmt_entrega(row.get('DT_ENTREGA'))}",
        fonts["secundaria"],
        max_left_w,
    )
    if det_fit:
        draw.text(
            (left_x, line1_y + cr.scale_px(24)),
            det_fit,
            font=fonts["secundaria"],
            fill=LIGHT_TEXT_SECONDARY,
        )


def _build_footer_texts(
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
) -> tuple[str, str]:
    n_obs = len(rows)
    total_pecas = sum(_coerce_nonneg_int(row.get("TOTAL_PECAS")) for row in rows)
    left = f"OFST-06 · {n_obs} {'OB' if n_obs == 1 else 'OBs'} · {total_pecas} pçs p/ montagem"
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    right = f"Pág. {page_info[0]}/{page_info[1]} · {agora}" if page_info else agora
    return left, right


def _load_ofst_fonts() -> dict[str, FontType]:
    fonts = _load_card_fonts()
    fonts["tag"] = cr.load_font(cr.scale_px(10.5), bold=True, mono=True)
    return fonts


def build_card_image(
    payload: dict[str, Any],
    out_path: str = CARD_FILE,
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> None:
    """Gera o card PNG 2x consolidado das OBs notificadas no ciclo de forma atômica."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    visible_rows = rows[:MAX_CARD_ROWS]
    omitted = len(rows) - len(visible_rows)
    row_h, total_h = cr.whatsapp_safe_layout(
        CARD_W,
        CHROME_H + (SUMMARY_ROW_H if omitted > 0 else 0),
        len(visible_rows),
        OB_ROW_H,
    )
    fonts = _load_ofst_fonts()
    header_spec = _build_header_spec(rows, page_info, total_batch_obs)
    footer = _build_footer_texts(rows, page_info)
    panel_y0 = PAD + HEADER_H + SECTION_GAP

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [(0, 0), (cr.scale_px(CARD_W), cr.scale_px(total_h))],
            fill=LIGHT_BG_CANVAS,
        )
        cr.draw_light_rounded_header(
            draw,
            header_spec,
            fonts,
            CardBox(width=CARD_W, height=HEADER_H, pad=PAD, y0=PAD),
        )
        for index, row in enumerate(visible_rows):
            _draw_ob_row(draw, row, (index, panel_y0 + index * row_h, row_h), fonts)
        panel_y1 = panel_y0 + row_h * len(visible_rows)
        draw.rectangle(
            [
                (cr.scale_px(PAD), cr.scale_px(panel_y0)),
                (cr.scale_px(CARD_W - PAD), cr.scale_px(panel_y1)),
            ],
            outline=LIGHT_BORDER_PANEL,
            width=SCALE,
        )
        if omitted > 0:
            banner_y = cr.scale_px(panel_y1 + 6)
            aviso = (
                f"+ {omitted} OB(s) adicionais não exibidas neste card "
                "(consulte a legenda)"
            )
            draw.rectangle(
                [
                    (cr.scale_px(PAD), banner_y),
                    (cr.scale_px(CARD_W - PAD), banner_y + cr.scale_px(SUMMARY_ROW_H)),
                ],
                fill=LIGHT_BG_SECTION_TITLE,
                outline=LIGHT_BORDER_PANEL,
                width=SCALE,
            )
            draw.text(
                (
                    cr.scale_px(PAD + 12),
                    cr.center_text_y(
                        draw,
                        aviso,
                        fonts["detalhe"],
                        banner_y,
                        cr.scale_px(SUMMARY_ROW_H),
                    ),
                ),
                aviso,
                font=fonts["detalhe"],
                fill=LIGHT_TEXT_SECTION_TITLE,
            )
        cr.draw_light_footer(
            draw,
            footer[0],
            footer[1],
            fonts["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
        )

    cr.save_card_image_atomic(
        out_path, total_h, _draw, width=CARD_W, scale=SCALE, bg_color=LIGHT_BG_CANVAS
    )


def _render_caption_ofst(
    payload: dict[str, Any],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
) -> str:
    msg = build_message(
        payload, page_info=page_info, total_batch_obs=total_batch_obs, truncate=False
    )
    if len(payload.get("rows", [])) <= 1 and len(msg) > MAX_MESSAGE_CHARS:
        return build_message(
            payload, page_info=page_info, total_batch_obs=total_batch_obs, truncate=True
        )
    return msg


def main() -> None:
    """Lê o resultado validado e grava o(s) card(s) PNG, legenda e manifesto."""
    cr.run_format_main(
        FormatMainConfig(
            result_file=RESULT_FILE,
            targets=ArtifactTargets(
                card_file=CARD_FILE,
                message_file=MESSAGE_FILE,
                manifest_file=_resolve_manifest_path(),
            ),
            pagination=PaginationConfig(
                per_page=MAX_OBS_PER_PAGE,
                max_chars=MAX_MESSAGE_CHARS,
            ),
            render_caption=_render_caption_ofst,
            render_image=lambda p, out_png, pi, tot: build_card_image(
                p, out_png, page_info=pi, total_batch_obs=tot
            ),
            log_fn=log,
        )
    )


if __name__ == "__main__":
    main()
