# {
#   "version": "2.0.0",
#   "description": "Fundacao compartilhada Sala de Instrumentacao 2x para renderizacao Pillow e I/O de cards"
# }
"""Fundacao compartilhada de renderizacao Pillow 2x e I/O para cards PNG e legendas."""

from __future__ import annotations

import contextlib
import json
import math
import os
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from card_pagination import (
    DEFAULT_MAX_MESSAGE_CHARS,
    ArtifactTargets,
    PaginationConfig,
    build_paginated_artifacts,
)
from PIL import Image, ImageDraw, ImageFont

RGB = tuple[int, int, int]
TintStyle = tuple[RGB, RGB, RGB]

PayloadCaptionFn = Callable[
    [dict[str, Any], tuple[int, int] | None, int | None],
    str,
]
PayloadImageFn = Callable[
    [dict[str, Any], str, tuple[int, int] | None, int | None],
    None,
]

# ── Paleta Sala de Instrumentação (espelho 1:1 de Dashboard/src/styles/tokens.css) ──
BG_CANVAS: RGB = (15, 19, 24)
BG_SURFACE: RGB = (21, 26, 33)
BG_SURFACE_UP: RGB = (27, 34, 43)
BG_FOOTER: RGB = (11, 14, 18)
BORDER_SUBTLE: RGB = (41, 51, 62)
BORDER_STRONG: RGB = (58, 71, 87)
TRACK_BG: RGB = (41, 51, 62)

TEXT_MAIN: RGB = (232, 237, 242)
TEXT_WHITE: RGB = (255, 255, 255)
TEXT_SECONDARY: RGB = (164, 176, 190)
TEXT_DIM: RGB = (124, 138, 156)
HEADER_TEXT: RGB = (15, 19, 24)

# Sinais semanticos e cabecalhos solidos
SIGNAL_CYAN: RGB = (56, 197, 201)
SIGNAL_AMBER: RGB = (232, 163, 23)
SIGNAL_ORANGE: RGB = (249, 115, 22)
SIGNAL_GREEN: RGB = (63, 185, 80)
SIGNAL_RED: RGB = (240, 82, 77)
SIGNAL_RED_BRIGHT: RGB = (252, 165, 165)
SIGNAL_YELLOW_LIGHT: RGB = (253, 224, 130)
SIGNAL_BLUE: RGB = (76, 141, 246)
SIGNAL_BLUE_LIGHT: RGB = (165, 204, 255)
SIGNAL_GREY: RGB = (124, 138, 156)

SOLID_AMBER: RGB = (245, 158, 11)
SOLID_GREEN: RGB = (34, 197, 94)
SOLID_CYAN: RGB = (56, 189, 248)
HEADER_PILL_BG: RGB = (17, 20, 26)
CYAN_KANBAN: RGB = (120, 196, 212)
ROW_URGENT_BG: RGB = (54, 24, 28)
ROW_URGENT_BORDER: RGB = (130, 46, 52)

# Tintados semanticos: (bg, border, text)
TINT_RED: TintStyle = ((44, 18, 22), (165, 44, 44), (252, 165, 165))
TINT_AMBER: TintStyle = ((42, 31, 14), (180, 122, 18), (253, 224, 130))
TINT_ORANGE: TintStyle = ((48, 26, 14), (204, 92, 20), (254, 215, 170))
TINT_GREEN: TintStyle = ((16, 40, 26), (44, 140, 68), (134, 239, 172))
TINT_BLUE: TintStyle = ((18, 32, 54), (62, 118, 210), (172, 208, 255))
TINT_CYAN: TintStyle = ((14, 38, 42), (44, 152, 158), (134, 232, 235))
TINT_PURPLE: TintStyle = ((38, 24, 62), (140, 108, 220), (221, 204, 255))
TINT_GHOST: TintStyle = ((24, 30, 39), (58, 71, 87), (164, 176, 190))

# Aliases de retrocompatibilidade
BG_COLOR: RGB = BG_CANVAS
FOOTER_BG: RGB = BG_FOOTER
DIVIDER_COLOR: RGB = BORDER_SUBTLE

# ── Paleta clara MPT-09 (sem zebra) ──
LIGHT_BG_CANVAS: RGB = (255, 255, 255)
LIGHT_BG_HEADER_BOX: RGB = (68, 114, 196)
LIGHT_HEADER_ACCENT: RGB = (47, 85, 151)
LIGHT_PILL_BG: RGB = (47, 85, 151)
LIGHT_TEXT_HEADER_SUB: RGB = (225, 234, 248)
LIGHT_BG_SECTION_TITLE: RGB = (239, 244, 252)
LIGHT_TEXT_SECTION_TITLE: RGB = (30, 58, 108)
LIGHT_BG_TABLE_HEADER: RGB = (68, 114, 196)
LIGHT_BG_PHASE_ROW: RGB = (246, 249, 254)
LIGHT_BG_TOTAL_ROW: RGB = (241, 245, 249)
LIGHT_BG_FOOTER: RGB = (244, 246, 250)
LIGHT_BORDER_PANEL: RGB = (180, 198, 231)
LIGHT_BORDER_GRID: RGB = (226, 232, 240)
LIGHT_BORDER_TOTAL: RGB = (68, 114, 196)
LIGHT_BAR_TRACK: RGB = (230, 236, 245)
LIGHT_BAR_FILL: RGB = (99, 190, 123)
LIGHT_TEXT_PRIMARY: RGB = (23, 33, 48)
LIGHT_TEXT_SECONDARY: RGB = (68, 84, 106)
LIGHT_TEXT_MUTED: RGB = (107, 114, 128)

# Tokens semanticos claros (severidade e pilulas em fundo branco)
LIGHT_SEV_RED_ACCENT: RGB = (220, 38, 38)
LIGHT_SEV_RED_TEXT: RGB = (185, 28, 28)
LIGHT_SEV_RED_PILL: TintStyle = ((254, 226, 226), (252, 165, 165), (153, 27, 27))
LIGHT_SEV_AMBER_ACCENT: RGB = (217, 119, 6)
LIGHT_SEV_AMBER_TEXT: RGB = (180, 83, 9)
LIGHT_SEV_AMBER_PILL: TintStyle = ((254, 243, 199), (252, 211, 77), (146, 64, 14))
LIGHT_SEV_ORANGE_ACCENT: RGB = (234, 88, 12)
LIGHT_SEV_GREEN_TEXT: RGB = (21, 128, 61)

TINT_RED_LIGHT: TintStyle = ((254, 226, 226), (220, 38, 38), (153, 27, 27))
TINT_AMBER_LIGHT: TintStyle = ((254, 243, 199), (217, 119, 6), (146, 64, 14))
TINT_ORANGE_LIGHT: TintStyle = ((255, 237, 213), (234, 88, 12), (154, 52, 18))
TINT_BLUE_LIGHT: TintStyle = ((219, 234, 254), (59, 130, 246), (30, 64, 175))
TINT_PURPLE_LIGHT: TintStyle = ((243, 232, 255), (147, 51, 234), (107, 33, 168))
TINT_GREEN_LIGHT: TintStyle = ((220, 252, 231), (22, 163, 74), (22, 101, 52))
TINT_GHOST_LIGHT: TintStyle = ((241, 245, 249), (148, 163, 184), (51, 65, 85))
TINT_TEAL_LIGHT: TintStyle = ((204, 251, 241), (13, 148, 136), (17, 94, 89))

# ── Dimensoes padrao (1x logico; renderizacao fisica em 2x + LANCZOS) ──
SCALE = 2
CARD_W = 800
PAD = 22
HEADER_H = 58
SUBBAR_H = 32
COL_HEADER_H = 26
OB_ROW_H = 52
SUMMARY_ROW_H = 34
FOOTER_H = 38
WHATSAPP_MAX_ASPECT = 2.94
ACCENT_BAR_W = 6
ROW_ACCENT_W = 4
DOT_RADIUS = 5
DOT_GAP = 10
COL_GAP = 16
MAX_CARD_ROWS = 85

FontType = ImageFont.FreeTypeFont | ImageFont.ImageFont


@dataclass(frozen=True)
class ColumnSpec:
    """Especificacao de coluna alinhada para cabecalho e celulas de tabela."""

    key: str
    label: str
    x: int
    width: int
    align: str = "left"


@dataclass(frozen=True)
class CardHeaderSpec:
    """Parametros visuais do cabecalho de instrumento."""

    title: str
    subtitle: str
    right_text: str
    accent: RGB
    right_sub: str = ""


@dataclass(frozen=True)
class CardBox:
    """Geometria logica de caixa/painel para helpers compartilhados de desenho."""

    width: int = CARD_W
    height: int = HEADER_H
    pad: int = PAD
    scale: int = SCALE
    y0: int = 0


@dataclass(frozen=True)
class FormatMainConfig:
    """Parametros de execucao da CLI compartilhada de cards e manifestos."""

    result_file: str
    targets: ArtifactTargets
    pagination: PaginationConfig
    render_caption: PayloadCaptionFn
    render_image: PayloadImageFn
    log_fn: Callable[[str, str, str], None]


def scale_px(val: int | float, scale: int = SCALE) -> int:
    """Converte medida logica 1x para pixels fisicos no fator de supersampling."""
    return int(round(val * scale))


def whatsapp_safe_layout(
    card_w: int,
    fixed_h: int,
    n_rows: int,
    base_row_h: int,
    *,
    max_aspect: float = WHATSAPP_MAX_ASPECT,
) -> tuple[int, int]:
    """Calcula ``(row_h, total_h)`` evitando corte lateral do WhatsApp (aspecto <= max_aspect)."""
    min_h = math.ceil(card_w / max_aspect)
    if n_rows <= 0:
        return base_row_h, max(min_h, fixed_h)
    nat_h = fixed_h + n_rows * base_row_h
    if nat_h >= min_h:
        return base_row_h, nat_h
    row_h = max(base_row_h, math.ceil((min_h - fixed_h) / n_rows))
    return row_h, fixed_h + n_rows * row_h


def load_font(size: int, bold: bool = False, *, mono: bool = False) -> FontType:
    """Carrega fonte TrueType (Segoe UI / Consolas) com fallback seguro.

    Quando ``bold=True``, nunca tenta arquivos de peso regular para garantir
    contraste de peso e preservar o contrato testado em unidade.
    """
    windir = os.environ.get("WINDIR", "C:/Windows")
    fonts_dir = os.path.join(windir, "Fonts")
    if mono:
        candidates = (
            [
                os.path.join(fonts_dir, "consolab.ttf"),
                "DejaVuSansMono-Bold.ttf",
                os.path.join(fonts_dir, "segoeuib.ttf"),
                os.path.join(fonts_dir, "arialbd.ttf"),
                "DejaVuSans-Bold.ttf",
            ]
            if bold
            else [
                os.path.join(fonts_dir, "consola.ttf"),
                "DejaVuSansMono.ttf",
                os.path.join(fonts_dir, "segoeui.ttf"),
                os.path.join(fonts_dir, "arial.ttf"),
                "DejaVuSans.ttf",
            ]
        )
    else:
        candidates = (
            [
                os.path.join(fonts_dir, "segoeuib.ttf"),
                os.path.join(fonts_dir, "arialbd.ttf"),
                "DejaVuSans-Bold.ttf",
            ]
            if bold
            else [
                os.path.join(fonts_dir, "segoeui.ttf"),
                os.path.join(fonts_dir, "arial.ttf"),
                os.path.join(fonts_dir, "Arial.ttf"),
                "DejaVuSans.ttf",
            ]
        )
    for path in candidates:
        try:
            font: ImageFont.FreeTypeFont = ImageFont.truetype(path, size)
            return font
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def sanitize_text(valor: Any, default: str = "—") -> str:
    """Normaliza campo textual para legenda e card, removendo quebras e aspas duplas."""
    if valor is None:
        return default
    texto = " ".join(str(valor).split()).replace('"', "'")
    return texto or default


def coerce_nonneg_int(valor: Any) -> int:
    """Converte valor numerico para inteiro nao negativo com fallback 0."""
    if isinstance(valor, bool) or valor is None:
        return 0
    if isinstance(valor, int):
        return max(valor, 0)
    texto = str(valor).strip()
    if texto.isascii() and texto.isdigit():
        return int(texto)
    try:
        num = float(texto)
        if not math.isfinite(num):
            return 0
        return max(int(num), 0)
    except (TypeError, ValueError, OverflowError):
        return 0


def coerce_nonneg_float(valor: Any) -> float:
    """Converte valor numerico para float finito nao negativo com fallback 0.0."""
    if isinstance(valor, bool) or valor is None:
        return 0.0
    try:
        num = float(valor)
        return num if math.isfinite(num) and num >= 0 else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0


def fmt_entrega(valor: Any) -> str:
    """DT_ENTREGA chega em isoformat (serialize_rows); exibe dd/mm/aaaa ou '—'."""
    if valor is None:
        return "—"
    texto = str(valor).strip()
    if not texto:
        return "—"
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m/%Y")
    except ValueError:
        return "—"


# --- Sistema comum dos cards do grupo Expedição Tinturaria (OFST-06, ORB-07, MSQ-10) ---
# Consenso de 12/12/2026: a cor do cabeçalho diz a natureza da mensagem (azul =
# oportunidade de montar, vermelho = erro a corrigir), o título começa pelo verbo
# da ação e os campos comuns saem destes formatadores, nunca de cópias locais.
NATUREZA_ACAO: RGB = LIGHT_BG_HEADER_BOX
NATUREZA_ERRO: RGB = (185, 28, 28)
EMOJI_ACAO = "🟦"
EMOJI_ERRO = "🟥"
# Grupo de alertas (consenso de 12/12/2026): terceira natureza, risco de prazo.
NATUREZA_PRAZO: RGB = (194, 65, 12)
EMOJI_PRAZO = "🟧"


def fmt_artigo(valor: Any) -> str:
    """Artigo cru: só dígitos ASCII ganham 3 casas (``00489`` → ``489``, ``47`` → ``047``).

    Alfanumérico (``0A231``) e dígitos não ASCII saem como vieram, sem truncar.
    """
    texto = sanitize_text(valor, default="")
    if not texto:
        return "—"
    if texto.isascii() and texto.isdigit():
        return f"{int(texto):03d}"
    return texto


def fmt_entrega_curta(valor: Any) -> str:
    """Data ISO → ``dd/mm`` (formato curto comum da linha de OB) ou '—'."""
    texto = "" if valor is None else str(valor).strip()
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m") if texto else "—"
    except ValueError:
        return "—"


def fmt_pcs(qtd: int) -> str:
    """Quantidade de peças com a unidade única dos cards (``1 pç`` / ``N pçs``)."""
    return f"{qtd} pç" if qtd == 1 else f"{qtd} pçs"


def fmt_obs(qtd: int) -> str:
    """``1 OB`` / ``N OBs``."""
    return f"{qtd} OB" if qtd == 1 else f"{qtd} OBs"


def totais_cabecalho(
    n_pagina: int, total_geral: int | None, complemento: str, paginado: bool
) -> str:
    """Pílula de totais na forma fixa ``N OBs · complemento`` (``4 de 12 OBs`` se paginado)."""
    geral = total_geral if total_geral is not None else n_pagina
    obs = f"{n_pagina} de {fmt_obs(geral)}" if paginado else fmt_obs(n_pagina)
    return f"{obs} · {complemento}" if complemento else obs


def rodape_tecnico(
    sigla: str, page_info: tuple[int, int] | None, agora: datetime | None = None
) -> tuple[str, str]:
    """Rodapé idêntico nos cards: sigla à esquerda, ``pág x/y · dd/mm/aaaa hh:mm`` à direita."""
    quando = (agora or datetime.now()).strftime("%d/%m/%Y %H:%M")
    direita = f"pág. {page_info[0]}/{page_info[1]} · {quando}" if page_info else quando
    return sigla, direita


def titulo_legenda(
    emoji: str, assunto: str, verbo: str, totais: str, page_info: tuple[int, int] | None
) -> str:
    """1ª linha da legenda, no mesmo vocabulário do cabeçalho do card."""
    titulo = f"{emoji} *{verbo}* · {assunto} · {totais}"
    if page_info:
        titulo += f" _(pág. {page_info[0]}/{page_info[1]})_"
    return titulo


def montar_legenda_enxuta(
    emoji: str,
    titulo: str,
    linhas: list[str],
    *,
    page_info: tuple[int, int] | None = None,
    max_chars: int | None = DEFAULT_MAX_MESSAGE_CHARS,
) -> str:
    """Legenda enxuta sem sigla/totais já exibidos no card PNG."""
    cabecalho = f"{emoji} *{titulo}*"
    if page_info:
        cabecalho += f" _(pág. {page_info[0]}/{page_info[1]})_"
    bloco = "\n".join(linhas)
    corpo = f"\n\n{bloco}" if bloco else ""
    resumo = f"{cabecalho}{corpo}\n".replace('"', "'")
    if max_chars is None or len(resumo) <= max_chars:
        return resumo
    return truncate_message(cabecalho, linhas, max_chars=max_chars)


def _clamp_single_line_message(resumo: str, max_chars: int) -> str:
    if len(resumo) <= max_chars:
        return resumo
    if max_chars <= 0:
        return ""
    if max_chars == 1:
        return "…"
    return resumo[: max_chars - 2].rstrip() + "…\n"


def truncate_message(
    titulo: str,
    linhas: list[str],
    *,
    max_chars: int = DEFAULT_MAX_MESSAGE_CHARS,
) -> str:
    """Limita legenda ao teto de caracteres sem quebrar linhas no meio."""
    if not linhas:
        return _clamp_single_line_message(f"{titulo}\n", max_chars).replace('"', "'")

    selecionadas: list[str] = []
    for idx, linha in enumerate(linhas):
        restantes = len(linhas) - idx - 1
        rodape = (
            f"\n… e mais {restantes} OB(s) (consulte os logs)" if restantes > 0 else ""
        )
        candidato = f"{titulo}\n\n" + "\n".join([*selecionadas, linha]) + f"{rodape}\n"
        if len(candidato) <= max_chars or not selecionadas:
            selecionadas.append(linha)
        else:
            break

    restantes = len(linhas) - len(selecionadas)
    rodape = f"\n… e mais {restantes} OB(s) (consulte os logs)" if restantes > 0 else ""
    resumo = f"{titulo}\n\n" + "\n".join(selecionadas) + f"{rodape}\n"
    if len(resumo) > max_chars:
        sufixo = f"…{rodape}\n"
        corte = max(0, max_chars - len(sufixo))
        if corte > len(titulo) + 2:
            corpo = f"{titulo}\n\n" + "\n".join(selecionadas)
            resumo = corpo[:corte].rstrip() + sufixo
        resumo = _clamp_single_line_message(resumo, max_chars)
    return resumo.replace('"', "'")


def text_width(draw: ImageDraw.ImageDraw, text: str, font: FontType) -> int:
    """Mede o avanco horizontal em pixels de um texto renderizado na fonte dada."""
    if not text:
        return 0
    if hasattr(draw, "textlength"):
        return int(math.ceil(draw.textlength(text, font=font)))
    bbox = draw.textbbox((0, 0), text, font=font)
    return int(bbox[2] - bbox[0])


def center_text_y(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    box_y: int,
    box_h: int,
) -> int:
    """Calcula a coordenada Y para centralizar texto verticalmente em uma faixa."""
    if not text:
        return box_y
    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    return int(box_y + (box_h - text_h) / 2 - bbox[1])


def truncate_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    max_width: int,
) -> str:
    """Trunca texto visual com reticencias para caber em ``max_width`` pixels."""
    if max_width <= 0 or not text or not text.strip():
        return ""
    if text_width(draw, text, font) <= max_width:
        return text
    lo, hi = 1, len(text) - 1
    best = ""
    while lo <= hi:
        mid = (lo + hi) // 2
        prefixo = text[:mid].rstrip()
        candidato = f"{prefixo}…"
        if text_width(draw, candidato, font) <= max_width:
            if prefixo:
                best = candidato
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def fit_prefixed_detail(
    draw: ImageDraw.ImageDraw,
    prefix: str,
    content: str,
    font: FontType,
    max_width: int,
) -> str:
    """Ajusta ``<prefix><content>`` sem deixar apenas prefixo + reticências."""
    if max_width <= 0 or not content:
        return ""
    completo = prefix + content
    if text_width(draw, completo, font) <= max_width:
        return completo
    fitted = truncate_text(draw, completo, font, max_width)
    if not fitted or len(fitted.removesuffix("…").rstrip()) <= len(prefix.rstrip()):
        return ""
    return fitted


def load_card_fonts(scale: int = SCALE) -> dict[str, FontType]:
    """Carrega o mapa padrao de fontes escaladas (Segoe UI + Consolas)."""
    return {
        "header": load_font(scale_px(19, scale), bold=True),
        "header_sub": load_font(scale_px(12.5, scale), bold=False),
        "header_kpi": load_font(scale_px(13.5, scale), bold=True, mono=True),
        "col_header": load_font(scale_px(11.5, scale), bold=True),
        "ob": load_font(scale_px(14, scale), bold=True, mono=True),
        "text": load_font(scale_px(13.5, scale), bold=False),
        "text_bold": load_font(scale_px(13.5, scale), bold=True),
        "detalhe": load_font(scale_px(12, scale), bold=False),
        "acao": load_font(scale_px(13, scale), bold=True, mono=True),
        "secundaria": load_font(scale_px(12, scale), bold=False),
        "secundaria_mono": load_font(scale_px(12, scale), bold=False, mono=True),
        "footer": load_font(scale_px(11.5, scale), bold=False, mono=True),
    }


def aligned_text_x(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    col: ColumnSpec,
    *,
    scale: int = SCALE,
) -> float:
    """Calcula coordenada X fisica respeitando alinhamento left/right/center."""
    if col.align == "right":
        return float(scale_px(col.x + col.width, scale) - text_width(draw, text, font))
    if col.align == "center":
        col_w_px = scale_px(col.width, scale)
        return float(
            scale_px(col.x, scale) + (col_w_px - text_width(draw, text, font)) / 2.0
        )
    return float(scale_px(col.x, scale))


def is_high_luminance(color: RGB, threshold: float = 140.0) -> bool:
    """Retorna True quando ``color`` possui luminancia relativa acima do limiar."""
    luminancia = 0.2126 * color[0] + 0.7152 * color[1] + 0.0722 * color[2]
    return luminancia > threshold


def contrast_text_colors(bg_color: RGB) -> tuple[RGB, RGB]:
    """Retorna ``(titulo_cor, subtitulo_cor)`` contrastantes sobre ``bg_color``."""
    if is_high_luminance(bg_color):
        return LIGHT_TEXT_PRIMARY, LIGHT_TEXT_SECONDARY
    return TEXT_WHITE, LIGHT_TEXT_HEADER_SUB


def _header_contrast_palette(accent: RGB) -> tuple[RGB, RGB, RGB, RGB | None]:
    if is_high_luminance(accent):
        return HEADER_PILL_BG, HEADER_PILL_BG, accent, None
    return TEXT_WHITE, (12, 15, 20), TEXT_WHITE, BORDER_STRONG


def _draw_header_pill(
    draw: ImageDraw.ImageDraw,
    spec: CardHeaderSpec,
    font: FontType,
    box: CardBox,
    palette: tuple[RGB, RGB, RGB | None],
) -> int:
    s = box.scale
    pad_pill = scale_px(24, s)
    pill_txt = truncate_text(
        draw,
        spec.right_text,
        font,
        max(0, int(scale_px(box.width - 2 * box.pad, s) * 0.48) - pad_pill),
    )
    if not pill_txt:
        return 0
    pill_bg, pill_fg, pill_border = palette
    pw = text_width(draw, pill_txt, font) + pad_pill
    ph = scale_px(30, s)
    px = scale_px(box.width - box.pad, s) - pw
    py = (scale_px(box.height, s) - ph) // 2
    draw.rounded_rectangle(
        [(px, py), (px + pw, py + ph)],
        radius=scale_px(6, s),
        fill=pill_bg,
        outline=pill_border,
        width=s if pill_border else 0,
    )
    draw.text(
        (px + scale_px(12, s), center_text_y(draw, pill_txt, font, py, ph)),
        pill_txt,
        font=font,
        fill=pill_fg,
    )
    return pw


def draw_instrument_header(
    draw: ImageDraw.ImageDraw,
    spec: CardHeaderSpec,
    fonts: dict[str, FontType],
    box: CardBox = CardBox(),
) -> None:
    """Desenha cabecalho solido colorido com pill escura completa a direita."""
    s = box.scale
    h_px = scale_px(box.height, s)
    draw.rectangle([(0, 0), (scale_px(box.width, s), h_px)], fill=spec.accent)
    draw.line(
        [(0, h_px - s), (scale_px(box.width, s), h_px - s)],
        fill=(
            max(0, spec.accent[0] - 45),
            max(0, spec.accent[1] - 45),
            max(0, spec.accent[2] - 45),
        ),
        width=s,
    )

    palette = _header_contrast_palette(spec.accent)
    pill_w = _draw_header_pill(
        draw,
        spec,
        fonts.get("header_kpi", fonts["header_sub"]),
        box,
        (palette[1], palette[2], palette[3]),
    )
    max_title_w = scale_px(box.width - 2 * box.pad, s) - (
        pill_w + scale_px(COL_GAP, s) if pill_w else 0
    )
    title_txt = truncate_text(draw, spec.title, fonts["header"], max_title_w)
    if title_txt:
        draw.text(
            (
                scale_px(box.pad, s),
                center_text_y(draw, title_txt, fonts["header"], 0, h_px),
            ),
            title_txt,
            font=fonts["header"],
            fill=palette[0],
        )


def draw_subbar(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: FontType,
    box: CardBox,
    *,
    right_text: str = "",
) -> None:
    """Desenha sub-faixa compacta de resumo e contexto operacional."""
    s = box.scale
    y_px, h_px, w_px = (
        scale_px(box.y0, s),
        scale_px(box.height, s),
        scale_px(box.width, s),
    )
    pad_px = scale_px(box.pad, s)
    draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=BG_SURFACE_UP)
    draw.line(
        [(0, y_px + h_px - s), (w_px, y_px + h_px - s)], fill=BORDER_SUBTLE, width=s
    )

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
            fill=TEXT_MAIN,
        )
    left_max_w = w_px - 2 * pad_px - (right_w + scale_px(COL_GAP, s) if right_w else 0)
    left_fit = truncate_text(draw, text, font, left_max_w)
    if left_fit:
        draw.text(
            (pad_px, center_text_y(draw, left_fit, font, y_px, h_px)),
            left_fit,
            font=font,
            fill=TEXT_SECONDARY,
        )


def draw_column_header(
    draw: ImageDraw.ImageDraw,
    columns: Sequence[ColumnSpec],
    font: FontType,
    box: CardBox,
) -> None:
    """Desenha faixa de cabecalho de colunas alinhada as coordenadas de ``ColumnSpec``."""
    s = box.scale
    y_px = scale_px(box.y0, s)
    h_px = scale_px(box.height, s)
    w_px = scale_px(box.width, s)
    draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=BG_SURFACE_UP)
    draw.line(
        [(0, y_px + h_px - s), (w_px, y_px + h_px - s)], fill=BORDER_SUBTLE, width=s
    )

    for col in columns:
        label = truncate_text(draw, col.label, font, scale_px(col.width, s))
        if not label:
            continue
        tx = aligned_text_x(draw, label, font, col, scale=s)
        ty = center_text_y(draw, label, font, y_px, h_px)
        draw.text((tx, ty), label, font=font, fill=TEXT_SECONDARY)


def draw_instrument_footer(
    draw: ImageDraw.ImageDraw,
    left_text: str,
    right_text: str,
    font: FontType,
    box: CardBox,
) -> None:
    """Desenha rodape com linha divisoria sutil, metricas a esquerda e data a direita."""
    s = box.scale
    y_px = scale_px(box.y0, s)
    h_px = scale_px(box.height, s)
    w_px = scale_px(box.width, s)
    pad_px = scale_px(box.pad, s)

    draw.rectangle([(0, y_px), (w_px, y_px + h_px)], fill=BG_FOOTER)
    draw.line([(0, y_px), (w_px, y_px)], fill=BORDER_SUBTLE, width=s)

    right_fit = (
        truncate_text(draw, right_text, font, (w_px - 2 * pad_px) // 2)
        if right_text
        else ""
    )
    right_w = text_width(draw, right_fit, font) if right_fit else 0
    if right_fit:
        rx = w_px - pad_px - right_w
        draw.text(
            (rx, center_text_y(draw, right_fit, font, y_px, h_px)),
            right_fit,
            font=font,
            fill=TEXT_DIM,
        )

    left_max_w = w_px - 2 * pad_px - (right_w + scale_px(COL_GAP, s) if right_w else 0)
    left_fit = truncate_text(draw, left_text, font, left_max_w)
    if left_fit:
        draw.text(
            (pad_px, center_text_y(draw, left_fit, font, y_px, h_px)),
            left_fit,
            font=font,
            fill=TEXT_SECONDARY,
        )


def darken_rgb(cor: RGB, factor: float = 0.72) -> RGB:
    """Escurece cor RGB preservando o par oficial MPT-09 (#4472C4 -> #2F5597)."""
    if cor == LIGHT_BG_HEADER_BOX and factor == 0.72:
        return LIGHT_HEADER_ACCENT
    return (
        max(0, int(round(cor[0] * factor))),
        max(0, int(round(cor[1] * factor))),
        max(0, int(round(cor[2] * factor))),
    )


def _draw_light_header_pill(
    draw: ImageDraw.ImageDraw,
    right_text: str,
    pill_font: FontType,
    layout_ctx: tuple[int, int, int, int],
    accent_scale: tuple[RGB, int],
) -> int:
    right_edge, y_px, h_px, max_w = layout_ctx
    header_accent, s = accent_scale
    pill_txt = (
        truncate_text(draw, right_text, pill_font, max(0, max_w - scale_px(22, s)))
        if right_text
        else ""
    )
    if not pill_txt:
        return right_edge
    pill_w = text_width(draw, pill_txt, pill_font) + scale_px(22, s)
    pill_x = right_edge - pill_w
    pill_y = y_px + (h_px - scale_px(28, s)) // 2
    draw.rounded_rectangle(
        [(pill_x, pill_y), (pill_x + pill_w, pill_y + scale_px(28, s))],
        radius=scale_px(5, s),
        fill=header_accent,
    )
    draw.text(
        (
            pill_x + (pill_w - text_width(draw, pill_txt, pill_font)) // 2,
            center_text_y(draw, pill_txt, pill_font, pill_y, scale_px(28, s)),
        ),
        pill_txt,
        font=pill_font,
        fill=contrast_text_colors(header_accent)[0],
    )
    return pill_x


def _draw_light_header_titles(
    draw: ImageDraw.ImageDraw,
    spec: CardHeaderSpec,
    fonts: dict[str, FontType],
    coords: tuple[int, int, int, int],
) -> None:
    x_px, y_px, max_title_w, s = coords
    title_fg, sub_fg = contrast_text_colors(spec.accent)
    title_fit = truncate_text(draw, spec.title, fonts["header"], max_title_w)
    if title_fit:
        draw.text(
            (x_px + scale_px(16, s), y_px + scale_px(10, s)),
            title_fit,
            font=fonts["header"],
            fill=title_fg,
        )
    sub_fit = (
        truncate_text(draw, spec.subtitle, fonts["header_sub"], max_title_w)
        if spec.subtitle
        else ""
    )
    if sub_fit:
        draw.text(
            (x_px + scale_px(16, s), y_px + scale_px(38, s)),
            sub_fit,
            font=fonts["header_sub"],
            fill=sub_fg,
        )


def draw_light_rounded_header(
    draw: ImageDraw.ImageDraw,
    spec: CardHeaderSpec,
    fonts: dict[str, FontType],
    box: CardBox = CardBox(height=64, pad=20, y0=20),
) -> None:
    """Desenha cabecalho arredondado claro (padrao MPT-09) com filete lateral e pill a direita."""
    s = box.scale
    x_px = scale_px(box.pad, s)
    y_px = scale_px(box.y0, s)
    w_px = scale_px(box.width - 2 * box.pad, s)
    h_px = scale_px(box.height, s)
    header_accent = darken_rgb(spec.accent)

    draw.rounded_rectangle(
        [(x_px, y_px), (x_px + w_px, y_px + h_px)],
        radius=scale_px(6, s),
        fill=spec.accent,
        outline=LIGHT_BORDER_PANEL,
        width=s,
    )
    draw.rounded_rectangle(
        [(x_px, y_px), (x_px + scale_px(6, s), y_px + h_px)],
        radius=scale_px(3, s),
        fill=header_accent,
    )

    pill_x = _draw_light_header_pill(
        draw,
        spec.right_text,
        fonts.get("header_kpi", fonts["header_sub"]),
        (x_px + w_px - scale_px(14, s), y_px, h_px, int(w_px * 0.42)),
        (header_accent, s),
    )
    max_title_w = max(0, pill_x - x_px - scale_px(28, s))
    _draw_light_header_titles(draw, spec, fonts, (x_px, y_px, max_title_w, s))


def draw_light_footer(
    draw: ImageDraw.ImageDraw,
    left_text: str,
    right_text: str,
    font: FontType,
    box: CardBox,
) -> None:
    """Desenha rodape claro (padrao MPT-09) com borda superior, texto a esquerda e a direita."""
    s = box.scale
    y_px = scale_px(box.y0, s)
    h_px = scale_px(box.height, s)
    w_px = scale_px(box.width, s)
    pad_px = scale_px(box.pad, s)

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

    left_max_w = w_px - 2 * pad_px - (right_w + scale_px(COL_GAP, s) if right_w else 0)
    left_fit = truncate_text(draw, left_text, font, left_max_w)
    if left_fit:
        draw.text(
            (pad_px, center_text_y(draw, left_fit, font, y_px, h_px)),
            left_fit,
            font=font,
            fill=LIGHT_TEXT_SECONDARY,
        )


@dataclass(frozen=True)
class PillSpec:
    """Parametros de renderizacao de pilula semantica."""

    box: tuple[int, int, int, int]
    texto: str
    style: TintStyle
    radius: int = 5
    scale: int = SCALE


def draw_soft_pill(
    draw: ImageDraw.ImageDraw,
    spec: PillSpec,
    font: FontType,
) -> None:
    """Desenha pilula semantica com contorno sutil em coordenadas fisicas."""
    x, y, w, h = spec.box
    fill, border, text_color = spec.style
    draw.rounded_rectangle(
        (x, y, x + w, y + h),
        radius=scale_px(spec.radius, spec.scale),
        fill=fill,
        outline=border,
        width=spec.scale,
    )
    tx = x + max(0.0, (w - text_width(draw, spec.texto, font)) / 2.0)
    ty = center_text_y(draw, spec.texto, font, y, h)
    draw.text((tx, ty), spec.texto, font=font, fill=text_color)


def draw_urgency_triangle(
    draw: ImageDraw.ImageDraw,
    center: tuple[float, float],
    colors: tuple[RGB, RGB] = (SIGNAL_RED, BG_CANVAS),
    size: float = 6.5,
    scale: int = SCALE,
) -> None:
    """Desenha triangulo de alerta vetorial nitido (sem depender de glifo Unicode)."""
    x, y_center = center
    fill, cutout = colors
    s = size * scale
    top = (x + s, y_center - s)
    left = (x, y_center + s * 0.82)
    right = (x + s * 2.0, y_center + s * 0.82)
    draw.polygon([top, left, right], fill=fill)
    bar_w = max(1.0, 1.0 * scale)
    draw.rectangle(
        [x + s - bar_w, y_center - s * 0.5, x + s + bar_w, y_center + s * 0.16],
        fill=cutout,
    )
    draw.ellipse(
        [x + s - bar_w, y_center + s * 0.34, x + s + bar_w, y_center + s * 0.58],
        fill=cutout,
    )


def draw_summary_banner(
    draw: ImageDraw.ImageDraw,
    omitted: int,
    font: FontType,
    box: CardBox,
) -> None:
    """Desenha faixa de resumo quando ha linhas omitidas pelo limite visual."""
    s = box.scale
    y_px = scale_px(box.y0, s)
    h_px = scale_px(SUMMARY_ROW_H, s)
    w_px = scale_px(box.width, s)
    pad_px = scale_px(box.pad, s)

    draw.line([(pad_px, y_px), (w_px - pad_px, y_px)], fill=BORDER_SUBTLE, width=s)
    aviso = truncate_text(
        draw,
        f"… e mais {omitted} OB(s) omitidas do card (limite visual de {MAX_CARD_ROWS} linhas)",
        font,
        w_px - 2 * pad_px,
    )
    if aviso:
        draw.text(
            (pad_px, center_text_y(draw, aviso, font, y_px, h_px)),
            aviso,
            font=font,
            fill=TEXT_DIM,
        )


def save_card_image_atomic(  # pylint: disable=too-many-arguments
    out_path: str,
    height: int,
    draw_fn: Callable[[ImageDraw.ImageDraw], None],
    *,
    width: int = CARD_W,
    scale: int = SCALE,
    bg_color: RGB = BG_CANVAS,
) -> None:
    """Renderiza imagem (em 2x + LANCZOS quando ``scale > 1``) e grava atomicamente."""
    out_dir = os.path.dirname(os.path.abspath(out_path)) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_", suffix=".png", dir=out_dir)
    os.close(fd)
    try:
        size_2x = (scale_px(width, scale), scale_px(height, scale))
        with Image.new("RGB", size_2x, bg_color) as canvas:
            draw: ImageDraw.ImageDraw = ImageDraw.Draw(canvas)
            draw_fn(draw)
            if scale > 1:
                with canvas.resize(
                    (width, height), Image.Resampling.LANCZOS
                ) as final_img:
                    final_img.save(tmp_path, "PNG", optimize=True)
            else:
                canvas.save(tmp_path, "PNG", optimize=True)
        os.replace(tmp_path, out_path)
    except Exception:
        if os.path.exists(tmp_path):
            with contextlib.suppress(OSError):
                os.remove(tmp_path)
        raise


def load_validated_payload(result_path: str) -> dict[str, Any]:
    """Carrega e valida o JSON de resultado da extracao."""
    with open(result_path, encoding="utf-8-sig") as f:
        payload: Any = json.load(f)
    if not isinstance(payload, dict):
        raise ValueError("Payload JSON deve ser um objeto")
    rows = payload.get("rows")
    if rows is None:
        return {**payload, "rows": []}
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        raise ValueError("Campo 'rows' deve ser uma lista de objetos")
    return payload


def resolve_manifest_path(card_file: str, cards_manifest_file: str) -> str:
    """Resolve o destino de ``cards_manifest.json`` acompanhando ``card_file`` em testes."""
    card_dir = os.path.dirname(os.path.abspath(card_file))
    default_manifest_dir = os.path.dirname(os.path.abspath(cards_manifest_file))
    if card_dir == default_manifest_dir:
        return cards_manifest_file
    return os.path.join(card_dir, "cards_manifest.json")


def run_format_main(
    config: FormatMainConfig,
    exec_id: str | None = None,
) -> None:
    """Fluxo padrao de CLI dos scripts ``format_message.py``."""
    resolved_exec_id = (
        exec_id
        if exec_id is not None
        else (sys.argv[1] if len(sys.argv) > 1 else "manual")
    )
    result_name = os.path.basename(config.result_file)

    if not os.path.exists(config.result_file):
        config.log_fn(f"{result_name} nao encontrado.", "ERROR", resolved_exec_id)
        sys.exit(1)

    try:
        payload = load_validated_payload(config.result_file)
    except (OSError, json.JSONDecodeError, ValueError) as e:
        config.log_fn(f"Falha ao ler {result_name}: {e}", "ERROR", resolved_exec_id)
        sys.exit(1)

    rows: list[dict[str, Any]] = payload.get("rows", [])
    if not rows:
        config.log_fn("Nenhuma OB a notificar.", "INFO", resolved_exec_id)
        sys.exit(2)

    def _caption(
        page_rows: list[dict[str, Any]],
        page_info: tuple[int, int] | None,
        total_obs: int | None,
    ) -> str:
        page_payload = {**payload, "rows": page_rows, "total": len(page_rows)}
        return config.render_caption(page_payload, page_info, total_obs)

    def _image(
        page_rows: list[dict[str, Any]],
        out_png: str,
        page_info: tuple[int, int] | None,
        total_obs: int | None,
    ) -> None:
        page_payload = {**payload, "rows": page_rows, "total": len(page_rows)}
        config.render_image(page_payload, out_png, page_info, total_obs)

    try:
        manifest = build_paginated_artifacts(
            rows,
            _caption,
            _image,
            config.targets,
            config.pagination,
        )
    # Residual: fronteira de processo; a falha de render pode vir do PIL ou dos callbacks de cada automacao (tipos variados).
    except Exception as e:  # pylint: disable=broad-exception-caught
        config.log_fn(
            f"Falha ao gerar artefatos de mensagem/card: {e}",
            "ERROR",
            resolved_exec_id,
        )
        sys.exit(1)

    if len(manifest) == 1:
        config.log_fn(
            f"message.txt, card.png e cards_manifest.json gerados com {len(rows)} OB(s).",
            "INFO",
            resolved_exec_id,
        )
    else:
        config.log_fn(
            f"cards_manifest.json e {len(manifest)} card(s) paginados gerados para {len(rows)} OB(s).",
            "INFO",
            resolved_exec_id,
        )
    sys.exit(0)
