# {
#   "version": "1.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Le msq_result.json e gera card(s) PNG 2x (layout B: bloco por OB) e cards_manifest.json"
# }
"""Camada de apresentação da MSQ-10.

Layout B aprovado em 11/12/2026: um bloco por OB com selo do tipo de erro,
"Pedido na observação" x "Montado" lado a lado (o que confere em verde, o que
diverge em vermelho), números das peças erradas e "pendente desde · Nº aviso".
Até ``MAX_OBS_POR_CARD`` OBs por card; mais que isso vira lote paginado.
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from typing import Any

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)

# pylint: disable=wrong-import-position,import-error
import card_render as cr  # noqa: E402
from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from card_pagination import (  # noqa: E402
    DEFAULT_MAX_MESSAGE_CHARS,
    ArtifactTargets,
    PaginationConfig,
)
from card_render import (  # noqa: E402
    LIGHT_BG_CANVAS,
    LIGHT_BORDER_PANEL,
    LIGHT_SEV_AMBER_PILL,
    LIGHT_SEV_GREEN_TEXT,
    LIGHT_SEV_RED_ACCENT,
    LIGHT_SEV_RED_PILL,
    LIGHT_SEV_RED_TEXT,
    LIGHT_TEXT_MUTED,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    SCALE,
    CardBox,
    CardHeaderSpec,
    FontType,
    FormatMainConfig,
    PillSpec,
)
from PIL import ImageDraw  # noqa: E402

ensure_utf8_streams()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RESULT_FILE = os.path.join(SCRIPT_DIR, "msq_result.json")
MESSAGE_FILE = os.path.join(SCRIPT_DIR, "message.txt")
CARD_FILE = os.path.join(SCRIPT_DIR, "card.png")
CARDS_MANIFEST_FILE = os.path.join(SCRIPT_DIR, "cards_manifest.json")

log = make_logger("MSQ-FORMAT")

MAX_OBS_POR_CARD = 20
MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS
CARD_W = 920
PAD = 20
HEADER_H = 64
SECTION_GAP = 12
FOOTER_H = 36
BLOCK_GAP = 10
BLOCK_PAD = 12
LINE_H = 20
LABEL_H = 18
ACCENT_W = 5
HEADER_ACCENT: cr.RGB = (185, 28, 28)
ERROS_AMBAR = frozenset({"1ª em -S", "Observação ilegível"})


def _texto(valor: Any, padrao: str = "—") -> str:
    return cr.sanitize_text(valor, default=padrao)


def fmt_artigo(valor: Any) -> str:
    """Artigo cru com 3 dígitos (``00047`` → ``047``), como nas demais automações."""
    texto = _texto(valor, "")
    if not texto:
        return "—"
    if texto.isascii() and texto.isdigit():
        return f"{int(texto):03d}"
    return texto


def fmt_pendente(valor: Any) -> str:
    """ISO → ``dd/mm HH:MM``; texto inválido volta como veio."""
    texto = _texto(valor, "")
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m %H:%M")
    except ValueError:
        return texto or "—"


def fmt_itens(itens: list[dict[str, Any]]) -> list[str]:
    """``[{qtd, rotulo}]`` → ``["3 FALHA ELASTANO", ...]``."""
    return [f"{int(i.get('qtd') or 0)} {_texto(i.get('rotulo'))}" for i in itens]


def fmt_pecas(pecas: list[Any]) -> str:
    """Números das peças erradas separados por vírgula."""
    return ", ".join(str(p) for p in pecas)


def _linhas_bloco(row: dict[str, Any]) -> int:
    return max(len(row.get("PEDIDO") or []), len(row.get("MONTADO") or []), 1)


def altura_bloco(row: dict[str, Any]) -> int:
    """Altura lógica (1x) do bloco de uma OB."""
    extras = 1 if row.get("PECAS_ERRADAS") else 0
    return (
        2 * BLOCK_PAD
        + LINE_H  # linha da OB
        + LABEL_H  # rótulos das colunas
        + _linhas_bloco(row) * LINE_H
        + extras * LINE_H
        + LINE_H  # pendente desde
    )


def _estilo_erro(erro: str) -> cr.TintStyle:
    return LIGHT_SEV_AMBER_PILL if erro in ERROS_AMBAR else LIGHT_SEV_RED_PILL


def _desenhar_selos(
    draw: ImageDraw.ImageDraw, erros: list[str], direita: int, y: int, fonte: FontType
) -> int:
    """Selos da direita para a esquerda; devolve o x mais à esquerda usado."""
    x = direita
    for erro in reversed(erros):
        largura = cr.text_width(draw, erro, fonte) + cr.scale_px(14)
        x -= largura
        cr.draw_soft_pill(
            draw,
            PillSpec(
                box=(x, y, largura, cr.scale_px(20)),
                texto=erro,
                style=_estilo_erro(erro),
                radius=4,
            ),
            fonte,
        )
        x -= cr.scale_px(6)
    return x


def _desenhar_coluna(
    draw: ImageDraw.ImageDraw,
    titulo: str,
    linhas: list[tuple[str, cr.RGB]],
    origem: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    x, y, largura = origem
    draw.text((x, y), titulo, font=fontes["detalhe"], fill=LIGHT_TEXT_MUTED)
    y += cr.scale_px(LABEL_H)
    for texto, cor in linhas:
        ajustado = cr.truncate_text(draw, texto, fontes["text"], largura)
        if ajustado:
            draw.text((x, y), ajustado, font=fontes["text"], fill=cor)
        y += cr.scale_px(LINE_H)


def _linhas_pedido(row: dict[str, Any]) -> list[tuple[str, cr.RGB]]:
    pedido = [(t, LIGHT_TEXT_PRIMARY) for t in fmt_itens(row.get("PEDIDO") or [])]
    if pedido:
        return pedido
    if not row.get("PROGRAMACAO_S"):
        return [("— (programação sem -S)", LIGHT_TEXT_SECONDARY)]
    return [("— (sem itens legíveis)", LIGHT_SEV_RED_TEXT)]


def _linhas_montado(row: dict[str, Any]) -> list[tuple[str, cr.RGB]]:
    linhas: list[tuple[str, cr.RGB]] = []
    for item in row.get("MONTADO") or []:
        cor = LIGHT_SEV_GREEN_TEXT if item.get("confere") else LIGHT_SEV_RED_TEXT
        sufixo = " (faltando)" if item.get("falta") else ""
        linhas.append(
            (f"{int(item.get('qtd') or 0)} {_texto(item.get('rotulo'))}{sufixo}", cor)
        )
    return linhas


def _desenhar_moldura(draw: ImageDraw.ImageDraw, y_logico: int, altura: int) -> None:
    x0, x1 = cr.scale_px(PAD), cr.scale_px(CARD_W - PAD)
    y0, y1 = cr.scale_px(y_logico), cr.scale_px(y_logico + altura)
    draw.rounded_rectangle(
        [(x0, y0), (x1, y1)],
        radius=cr.scale_px(6),
        fill=LIGHT_BG_CANVAS,
        outline=LIGHT_BORDER_PANEL,
        width=SCALE,
    )
    draw.rectangle(
        [(x0, y0), (x0 + cr.scale_px(ACCENT_W), y1)], fill=LIGHT_SEV_RED_ACCENT
    )


def _desenhar_linha_ob(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    limites: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    """Linha 1 do bloco: número da OB, programação/artigo e selos de erro."""
    esquerda, direita, y = limites
    limite_selos = _desenhar_selos(
        draw, list(row.get("ERROS") or []), direita, y, fontes["tag"]
    )
    ob_txt = f"OB {_texto(row.get('NUMERO_OB'))}"
    draw.text((esquerda, y), ob_txt, font=fontes["ob"], fill=LIGHT_TEXT_PRIMARY)
    x_det = esquerda + cr.text_width(draw, ob_txt, fontes["ob"]) + cr.scale_px(10)
    detalhe = cr.truncate_text(
        draw,
        f"prog. {_texto(row.get('PROGRAMACOES'))} · "
        f"art. {fmt_artigo(row.get('CODIGO_ARTIGO_CRU'))}"
        + (
            f" · montada {fmt_pendente(row.get('MONTADA_EM'))}"
            if row.get("MONTADA_EM")
            else ""
        ),
        fontes["secundaria"],
        max(0, limite_selos - x_det - cr.scale_px(8)),
    )
    if detalhe:
        draw.text(
            (x_det, y + cr.scale_px(2)),
            detalhe,
            font=fontes["secundaria"],
            fill=LIGHT_TEXT_SECONDARY,
        )


def _desenhar_rodape_bloco(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    limites: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    """Peças erradas (se houver) e "pendente desde · Nº aviso"."""
    esquerda, direita, y = limites
    pecas = row.get("PECAS_ERRADAS") or []
    if pecas:
        texto = cr.truncate_text(
            draw,
            f"Peças erradas: {fmt_pecas(pecas)}",
            fontes["secundaria_mono"],
            direita - esquerda,
        )
        if texto:
            draw.text(
                (esquerda, y),
                texto,
                font=fontes["secundaria_mono"],
                fill=LIGHT_SEV_RED_TEXT,
            )
        y += cr.scale_px(LINE_H)
    rodape = (
        f"Pendente desde {fmt_pendente(row.get('PENDENTE_DESDE'))} · "
        f"{int(row.get('AVISO_N') or 1)}º aviso"
    )
    draw.text((esquerda, y), rodape, font=fontes["detalhe"], fill=LIGHT_TEXT_MUTED)


def _desenhar_bloco(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    y_logico: int,
    fontes: dict[str, FontType],
) -> None:
    """Bloco de uma OB no layout B."""
    _desenhar_moldura(draw, y_logico, altura_bloco(row))
    esquerda = cr.scale_px(PAD + ACCENT_W + 12)
    direita = cr.scale_px(CARD_W - PAD - 12)
    y = cr.scale_px(y_logico + BLOCK_PAD)
    _desenhar_linha_ob(draw, row, (esquerda, direita, y), fontes)
    y += cr.scale_px(LINE_H + 4)
    meio = (esquerda + direita) // 2
    _desenhar_coluna(
        draw,
        "Pedido na observação",
        _linhas_pedido(row),
        (esquerda, y, meio - esquerda - cr.scale_px(12)),
        fontes,
    )
    _desenhar_coluna(
        draw, "Montado", _linhas_montado(row), (meio, y, direita - meio), fontes
    )
    y += cr.scale_px(LABEL_H + _linhas_bloco(row) * LINE_H)
    _desenhar_rodape_bloco(draw, row, (esquerda, direita, y), fontes)


def _header(
    rows: list[dict[str, Any]], page_info: tuple[int, int] | None, total: int | None
) -> CardHeaderSpec:
    n = len(rows)
    geral = total if total is not None else n
    titulo = "Montagem 2ª qualidade"
    sub = f"{geral} {'OB' if geral == 1 else 'OBs'} com erro de montagem"
    direita = (
        f"Pág. {page_info[0]}/{page_info[1]}"
        if page_info
        else f"{n} {'OB' if n == 1 else 'OBs'}"
    )
    pecas = sum(len(r.get("PECAS_ERRADAS") or []) for r in rows)
    return CardHeaderSpec(
        title=titulo,
        subtitle=sub,
        right_text=direita,
        accent=HEADER_ACCENT,
        right_sub=f"{pecas} {'peça errada' if pecas == 1 else 'peças erradas'}",
    )


def _fontes() -> dict[str, FontType]:
    fontes = cr.load_card_fonts()
    fontes["tag"] = cr.load_font(cr.scale_px(10.5), bold=True, mono=True)
    return fontes


def altura_card(rows: list[dict[str, Any]]) -> int:
    """Altura lógica total, respeitando o aspecto mínimo do WhatsApp."""
    corpo = sum(altura_bloco(r) for r in rows) + BLOCK_GAP * max(len(rows) - 1, 0)
    natural = PAD + HEADER_H + SECTION_GAP + corpo + SECTION_GAP + FOOTER_H
    _, total = cr.whatsapp_safe_layout(CARD_W, natural, 0, 0)
    return total


def build_card_image(
    payload: dict[str, Any],
    out_path: str = CARD_FILE,
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> None:
    """Gera o card PNG 2x da página de forma atômica."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    total_h = altura_card(rows)
    fontes = _fontes()
    header = _header(rows, page_info, total_batch_obs)
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [(0, 0), (cr.scale_px(CARD_W), cr.scale_px(total_h))], fill=LIGHT_BG_CANVAS
        )
        cr.draw_light_rounded_header(
            draw,
            header,
            fontes,
            CardBox(width=CARD_W, height=HEADER_H, pad=PAD, y0=PAD),
        )
        y = PAD + HEADER_H + SECTION_GAP
        for row in rows:
            _desenhar_bloco(draw, row, y, fontes)
            y += altura_bloco(row) + BLOCK_GAP
        cr.draw_light_footer(
            draw,
            "MSQ-10 · confira e corrija a montagem; o aviso repete até a OB ficar certa",
            agora,
            fontes["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
        )

    cr.save_card_image_atomic(
        out_path, total_h, _draw, width=CARD_W, scale=SCALE, bg_color=LIGHT_BG_CANVAS
    )


def linha_legenda(row: dict[str, Any]) -> str:
    """Uma linha curta por OB na legenda: número e horário da montagem.

    O detalhe (pedido x montado, peças, aviso) fica no card; a legenda serve
    para achar a OB na busca do WhatsApp (decisão do usuário em 11/12/2026).
    """
    ob = f"OB {_texto(row.get('NUMERO_OB'))}"
    if not row.get("MONTADA_EM"):
        return ob
    return f"{ob} · montada {fmt_pendente(row.get('MONTADA_EM'))}"


def build_message(
    payload: dict[str, Any],
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> str:
    """Legenda do card: título e uma linha por OB."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    total = total_batch_obs if total_batch_obs is not None else len(rows)
    titulo = (
        f"*Montagem 2ª qualidade* — {total} {'OB' if total == 1 else 'OBs'} com erro"
    )
    if page_info:
        titulo += f" (pág. {page_info[0]}/{page_info[1]})"
    return "\n".join([titulo, ""] + [linha_legenda(r) for r in rows])


def main() -> None:
    """Lê o resultado e grava card(s), legenda e manifesto."""
    cr.run_format_main(
        FormatMainConfig(
            result_file=RESULT_FILE,
            targets=ArtifactTargets(
                card_file=CARD_FILE,
                message_file=MESSAGE_FILE,
                manifest_file=cr.resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE),
            ),
            pagination=PaginationConfig(
                per_page=MAX_OBS_POR_CARD, max_chars=MAX_MESSAGE_CHARS
            ),
            render_caption=lambda p, pi, tot: build_message(
                p, page_info=pi, total_batch_obs=tot
            ),
            render_image=lambda p, out_png, pi, tot: build_card_image(
                p, out_png, page_info=pi, total_batch_obs=tot
            ),
            log_fn=log,
        )
    )


if __name__ == "__main__":
    main()
