# {
#   "version": "3.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Le orb_result.json e gera card(s) PNG 2x e cards_manifest.json"
# }
"""Camada de apresentacao do ORB-07.

Le orb_result.json (ja validado pelo extrator), pagina as OBs em cards visuais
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
    FOOTER_H,
    HEADER_H,
    MAX_CARD_ROWS,
    OB_ROW_H,
    PAD,
    SCALE,
    SOLID_CYAN,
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
RESULT_FILE = os.path.join(SCRIPT_DIR, "orb_result.json")
MESSAGE_FILE = os.path.join(SCRIPT_DIR, "message.txt")
CARD_FILE = os.path.join(SCRIPT_DIR, "card.png")
CARDS_MANIFEST_FILE = os.path.join(SCRIPT_DIR, "cards_manifest.json")

log = make_logger("ORB-FORMAT")

CARD_W = 820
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


def _fmt_codigo(valor: Any, largura: int) -> str:
    """Exibe códigos numéricos com largura mínima, sem truncar valores.

    O Oracle pode devolver artigo como NUMBER (perdendo zeros à esquerda) e
    cor como texto preenchido. Converter apenas dígitos ASCII garante o padrão
    de comunicação (artigo com 3 dígitos), preservando alfanuméricos como 0A231.
    """
    texto = _sanitize_text(valor, default="")
    if not texto:
        return "—"
    if texto.isascii() and texto.isdigit():
        return f"{int(texto):0{largura}d}"
    return texto


def _fmt_restricoes(row: dict[str, Any]) -> tuple[str, str]:
    """Retorna (rótulo, valor) das finalidades presentes no saldo distinto."""
    itens = row.get("RESTRICOES_DISPONIVEIS") or []
    restricoes: list[str] = []
    if isinstance(itens, list):
        for item in itens:
            if not isinstance(item, dict):
                continue
            codigo = item.get("codigo")
            descricao = _sanitize_text(item.get("descricao"), default="")
            if codigo is None or not descricao:
                continue
            restricoes.append(f"{_fmt_codigo(codigo, 1)} — {descricao}")

    if not restricoes:
        return "Restrição da peça", "—"
    rotulo = "Restrição da peça" if len(restricoes) == 1 else "Restrições da peça"
    return rotulo, "; ".join(restricoes)


def _pecas_alocadas_e_faltantes(row: dict[str, Any]) -> tuple[int, int, int]:
    total = _coerce_nonneg_int(row.get("TOTAL_PECAS"))
    faltantes = _coerce_nonneg_int(row.get("QTD_PECAS_FALTANTES"))
    alocadas_raw = row.get("QTD_PECAS_ALOCADAS")
    if faltantes > 0 and alocadas_raw is not None:
        alocadas = _coerce_nonneg_int(alocadas_raw)
        return total, alocadas, faltantes
    return total, total, 0


def _is_parcial(row: dict[str, Any]) -> bool:
    _, _, faltantes = _pecas_alocadas_e_faltantes(row)
    return faltantes > 0


def _fmt_acao_pecas(row: dict[str, Any]) -> str:
    """Resume a ação de separação em uma linha direta para a Montagem."""
    total, alocadas, faltantes = _pecas_alocadas_e_faltantes(row)
    if faltantes > 0:
        return f"{total} pçs → usar {alocadas} restr. + {faltantes} s/ restr."
    return f"{total} pçs → usar {total} restr. (Completa)"


def _bloco_ob(row: dict[str, Any]) -> str:
    artigo = _fmt_codigo(row.get("CODIGO_ARTIGO_CRU"), 3)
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
    parciais = len([row for row in rows if _is_parcial(row)])
    completas = len(rows) - parciais
    if page_info is not None:
        page_idx, total_pages = page_info
        total_geral = total_batch_obs if total_batch_obs is not None else len(rows)
        ob_label = "OB" if len(rows) == 1 else "OBs"
        titulo = f"🎯 *Depósito 95 - OBs Restrição Branco* _(Página {page_idx}/{total_pages})_"
        if parciais:
            return (
                f"{titulo}\n_{len(rows)} {ob_label} nesta página "
                f"({completas} completa{'s' if completas != 1 else ''}, "
                f"{parciais} parcia{'is' if parciais != 1 else 'l'}) · "
                f"{total_geral} no total_"
            )
        return (
            f"{titulo}\n_{len(rows)} {ob_label} pronta{'s' if len(rows) != 1 else ''} "
            f"nesta página · {total_geral} no total_"
        )

    titulo = "🎯 *Depósito 95 - OBs Restrição Branco*"
    if len(rows) <= 1:
        return titulo
    if parciais:
        return (
            f"{titulo}\n_{len(rows)} OBs com peças restritas disponíveis "
            f"({completas} completa{'s' if completas != 1 else ''}, "
            f"{parciais} parcia{'is' if parciais != 1 else 'l'})_"
        )
    return f"{titulo}\n_{len(rows)} OBs prontas para montagem_"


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


def _totais_pecas(rows: list[dict[str, Any]]) -> tuple[int, int]:
    total_restr = 0
    total_sem_restr = 0
    for row in rows:
        _, alocadas, faltantes = _pecas_alocadas_e_faltantes(row)
        total_restr += alocadas
        total_sem_restr += faltantes
    return total_restr, total_sem_restr


def _build_header_spec(
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
    total_batch_obs: int | None,
) -> CardHeaderSpec:
    total_obs = len(rows)
    parciais = len([row for row in rows if _is_parcial(row)])
    completas = total_obs - parciais
    if parciais:
        subtitle = (
            f"Peças restritas disponíveis · {completas} completa{'s' if completas != 1 else ''}, "
            f"{parciais} parcia{'is' if parciais != 1 else 'l'}"
        )
    else:
        subtitle = "Peças restritas disponíveis · todas completas"

    if page_info is not None:
        total_geral = total_batch_obs if total_batch_obs is not None else total_obs
        right_text = (
            f"Pág. {page_info[0]}/{page_info[1]} · {total_obs} de {total_geral} OBs"
        )
    else:
        right_text = f"{total_obs} {'OB' if total_obs == 1 else 'OBs'}"

    total_restr, total_sem_restr = _totais_pecas(rows)
    right_sub = f"{total_restr} pçs restr."
    if total_sem_restr > 0:
        right_sub += f" + {total_sem_restr} s/ restr."

    return CardHeaderSpec(
        title="Depósito 95 · OBs Restrição Branco",
        subtitle=subtitle,
        right_text=right_text,
        accent=SOLID_CYAN,
        right_sub=right_sub,
    )


def _draw_ob_line1(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    y_and_bound: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    line1_y, left_x, max_left_w = y_and_bound
    ob_txt = _truncate_text(draw, f"OB {_fmt_numero_ob(row)}", fonts["ob"], max_left_w)
    if ob_txt:
        draw.text((left_x, line1_y), ob_txt, font=fonts["ob"], fill=cr.TEXT_MAIN)
        ob_w = _text_width(draw, ob_txt, fonts["ob"])
        art_red = f"Art. {_fmt_codigo(row.get('CODIGO_ARTIGO_CRU'), 3)} · Red. {_fmt_reduzido(row)}"
        cod_fit = _fit_prefixed_detail(
            draw, "  ·  ", art_red, fonts["secundaria_mono"], max_left_w - ob_w
        )
        if cod_fit:
            draw.text(
                (left_x + ob_w, line1_y + cr.scale_px(2)),
                cod_fit,
                font=fonts["secundaria_mono"],
                fill=cr.TEXT_SECONDARY,
            )


def _draw_ob_row_bg(
    draw: ImageDraw.ImageDraw,
    index: int,
    y0: int,
    h_px: int,
    status_color: tuple[int, int, int],
) -> None:
    draw.rectangle(
        [(0, y0), (cr.scale_px(CARD_W), y0 + h_px)],
        fill=cr.BG_CANVAS if index % 2 == 0 else cr.BG_SURFACE,
    )
    draw.rectangle(
        [(0, y0), (cr.scale_px(cr.ROW_ACCENT_W), y0 + h_px)], fill=status_color
    )
    draw.line(
        [(0, y0 + h_px - SCALE), (cr.scale_px(CARD_W), y0 + h_px - SCALE)],
        fill=cr.BORDER_SUBTLE,
        width=SCALE,
    )


def _draw_ob_cliente_restr(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    line2_bounds: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    line2_y, left_x, max_left_w = line2_bounds
    cli_txt = f"{_sanitize_text(row.get('NOME_CLIENTE'))} · Entr. {_fmt_entrega(row.get('DT_ENTREGA'))}"
    cli_fit = _truncate_text(draw, cli_txt, fonts["secundaria"], max_left_w)
    if cli_fit:
        draw.text(
            (left_x, line2_y), cli_fit, font=fonts["secundaria"], fill=cr.TEXT_DIM
        )
        cli_w = _text_width(draw, cli_fit, fonts["secundaria"])
        _, restricoes = _fmt_restricoes(row)
        restr_fitted = _fit_prefixed_detail(
            draw, "  ·  Restr. ", restricoes, fonts["secundaria"], max_left_w - cli_w
        )
        if restr_fitted:
            draw.text(
                (left_x + cli_w, line2_y),
                restr_fitted,
                font=fonts["secundaria"],
                fill=cr.TEXT_SECONDARY,
            )


def _draw_ob_row(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    row_ctx: tuple[int, int, int],
    fonts: dict[str, FontType],
) -> None:
    y0, h_px = cr.scale_px(row_ctx[1]), cr.scale_px(row_ctx[2])
    status_color = cr.SIGNAL_AMBER if _is_parcial(row) else cr.SIGNAL_GREEN
    _draw_ob_row_bg(draw, row_ctx[0], y0, h_px, status_color)

    line1_y = y0 + max(cr.scale_px(6), (h_px - cr.scale_px(38)) // 2)
    left_x, right_edge = cr.scale_px(PAD), cr.scale_px(CARD_W - PAD)
    acao_fit = _truncate_text(
        draw, _fmt_acao_pecas(row), fonts["acao"], cr.scale_px(292)
    )
    acao_x = right_edge - (
        _text_width(draw, acao_fit, fonts["acao"]) if acao_fit else 0
    )
    if acao_fit:
        draw.text(
            (acao_x, line1_y + cr.scale_px(1)),
            acao_fit,
            font=fonts["acao"],
            fill=status_color,
        )

    max_left_w = max(
        0, (acao_x - cr.scale_px(COL_GAP) if acao_fit else right_edge) - left_x
    )
    _draw_ob_line1(draw, row, (line1_y, left_x, max_left_w), fonts)
    _draw_ob_cliente_restr(
        draw, row, (line1_y + cr.scale_px(21), left_x, max_left_w), fonts
    )


def _build_footer_texts(
    rows: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
) -> tuple[str, str]:
    total_restr, total_sem_restr = _totais_pecas(rows)
    n_obs = len(rows)
    partes = [
        "ORB-07",
        f"{n_obs} {'OB' if n_obs == 1 else 'OBs'}",
        f"{total_restr} pçs c/ restrição",
    ]
    if total_sem_restr > 0:
        partes.append(f"{total_sem_restr} pçs s/ restrição")
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    return " · ".join(partes), (
        f"Pág. {page_info[0]}/{page_info[1]} · {agora}" if page_info else agora
    )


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


def _render_caption_orb(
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
            render_caption=_render_caption_orb,
            render_image=lambda p, out_png, pi, tot: build_card_image(
                p, out_png, page_info=pi, total_batch_obs=tot
            ),
            log_fn=log,
        )
    )


if __name__ == "__main__":
    main()
