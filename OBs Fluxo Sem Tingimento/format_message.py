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
    CARD_W,
    FOOTER_H,
    HEADER_H,
    MAX_CARD_ROWS,
    OB_ROW_H,
    PAD,
    SCALE,
    SOLID_GREEN,
    SUBBAR_H,
    SUMMARY_ROW_H,
    CardBox,
    CardHeaderSpec,
    FontType,
    FormatMainConfig,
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
        right_text=right_text,
        accent=SOLID_GREEN,
        right_sub=right_sub,
    )


def _draw_ob_row_bg(
    draw: ImageDraw.ImageDraw,
    index: int,
    y0: int,
    h_px: int,
) -> None:
    w_px = cr.scale_px(CARD_W)
    draw.rectangle(
        [(0, y0), (w_px, y0 + h_px)],
        fill=cr.BG_CANVAS if index % 2 == 0 else cr.BG_SURFACE,
    )
    draw.rectangle(
        [(0, y0), (cr.scale_px(cr.ROW_ACCENT_W), y0 + h_px)], fill=cr.SIGNAL_GREEN
    )
    draw.line(
        [(0, y0 + h_px - SCALE), (w_px, y0 + h_px - SCALE)],
        fill=cr.BORDER_SUBTLE,
        width=SCALE,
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
    draw.text((left_x, line1_y), ob_txt, font=fonts["ob"], fill=cr.TEXT_MAIN)
    ob_w = _text_width(draw, ob_txt, fonts["ob"])
    cod_fit = _fit_prefixed_detail(
        draw,
        "  ·  ",
        f"Art. {_fmt_artigo(row.get('CODIGO_ARTIGO_CRU'))} · Red. {_fmt_reduzido(row)}",
        fonts["secundaria_mono"],
        max_left_w - ob_w,
    )
    if cod_fit:
        draw.text(
            (left_x + ob_w, line1_y + cr.scale_px(2)),
            cod_fit,
            font=fonts["secundaria_mono"],
            fill=cr.TEXT_SECONDARY,
        )


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    row_ctx: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    y0, h_px = cr.scale_px(row_ctx[1]), cr.scale_px(row_ctx[2])
    _draw_ob_row_bg(draw, row_ctx[0], y0, h_px)

    line1_y = y0 + max(cr.scale_px(6), (h_px - cr.scale_px(38)) // 2)
    left_x, right_edge = cr.scale_px(PAD), cr.scale_px(CARD_W - PAD)
    acao_fit = _truncate_text(
        draw, _fmt_acao_pecas(row), fonts["acao"], cr.scale_px(250)
    )
    acao_x = right_edge - (
        _text_width(draw, acao_fit, fonts["acao"]) if acao_fit else 0
    )
    if acao_fit:
        draw.text(
            (acao_x, line1_y + cr.scale_px(1)),
            acao_fit,
            font=fonts["acao"],
            fill=cr.SIGNAL_GREEN,
        )

    max_left_w = max(
        0, (acao_x - cr.scale_px(COL_GAP) if acao_fit else right_edge) - left_x
    )
    _draw_ob_line1(draw, row, (line1_y, left_x, max_left_w), fonts)

    det_fit = _truncate_text(
        draw,
        f"{_sanitize_text(row.get('NOME_CLIENTE'))}  ·  Entrega: {_fmt_entrega(row.get('DT_ENTREGA'))}",
        fonts["secundaria"],
        right_edge - left_x,
    )
    if det_fit:
        draw.text(
            (left_x, line1_y + cr.scale_px(21)),
            det_fit,
            font=fonts["secundaria"],
            fill=cr.TEXT_DIM,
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
        HEADER_H + SUBBAR_H + (SUMMARY_ROW_H if omitted > 0 else 0) + FOOTER_H,
        len(visible_rows),
        OB_ROW_H,
    )
    fonts = _load_card_fonts()
    header_spec = _build_header_spec(rows, page_info, total_batch_obs)
    footer = _build_footer_texts(rows, page_info)

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        cr.draw_instrument_header(
            draw, header_spec, fonts, CardBox(width=CARD_W, height=HEADER_H, pad=PAD)
        )
        cr.draw_subbar(
            draw,
            header_spec.subtitle,
            fonts["detalhe"],
            CardBox(width=CARD_W, height=SUBBAR_H, pad=PAD, y0=HEADER_H),
            right_text=header_spec.right_sub,
        )
        for index, row in enumerate(visible_rows):
            _draw_ob_row(
                draw, row, (index, HEADER_H + SUBBAR_H + index * row_h, row_h), fonts
            )
        if omitted > 0:
            _draw_summary_banner(
                draw,
                omitted,
                fonts["detalhe"],
                CardBox(
                    width=CARD_W,
                    pad=PAD,
                    y0=HEADER_H + SUBBAR_H + row_h * len(visible_rows),
                ),
            )
        cr.draw_instrument_footer(
            draw,
            footer[0],
            footer[1],
            fonts["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
        )

    cr.save_card_image_atomic(out_path, total_h, _draw, width=CARD_W, scale=SCALE)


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
