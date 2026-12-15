"""Card PNG + legenda WhatsApp das consultas promovidas (tema claro único, 980 px).

Consenso de 12/12/2026 (grupo de alertas das automações):

- a cor do cabeçalho diz a natureza (🟥 erro, 🟧 prazo, 🟦 ação), o título
  começa pelo verbo e a pílula traz os mesmos totais da manchete da legenda;
- cada informação aparece num lugar só: coluna de valor constante vai para o
  subtítulo, a contagem fica na pílula, o selo de sombra fica no rodapé;
- de 1 a 3 itens o card vira ficha (rótulo sobre valor) em vez de tabela
  esticada; acima disso, tabela com severidade declarada na faixa lateral;
- a paginação divide os itens por igual, sem página órfã.

O conteúdo (tipos, severidade, ordenação, KPIs, legenda) vem de
``apresentacao``; aqui fica só a geometria e o desenho.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, Final

from card_pagination import cleanup_stale_page_images, write_atomic_text
from card_render import (
    LIGHT_BG_CANVAS,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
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
    TINT_AMBER_LIGHT,
    TINT_GHOST_LIGHT,
    TINT_RED_LIGHT,
    WHATSAPP_MAX_ASPECT,
    CardBox,
    CardHeaderSpec,
    ColumnSpec,
    FontType,
    PillSpec,
    TintStyle,
    aligned_text_x,
    center_text_y,
    draw_light_footer,
    draw_light_rounded_header,
    draw_soft_pill,
    load_card_fonts,
    load_font,
    rodape_tecnico,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_text,
)
from card_resumo import ResumoAlerta, fmt_quantidade, parse_numero
from PIL import Image, ImageDraw

from . import card_legado
from .apresentacao import (
    ColunaEfetiva,
    ContextoResumo,
    colunas_efetivas,
    colunas_severas,
    formatar_kpis,
    formatar_valor,
    montar_resumo,
    ordenar_itens,
    separar_constantes,
    severidade_linha,
)
from .config import ConfigExcecao, ConfigPromocao
from .esquema_card import TIPOS_NUMERICOS
from .regras import extrair_chave

CARD_W: Final[int] = 980
PAD: Final[int] = 20
HEADER_H: Final[int] = 64
GAP: Final[int] = 12
COL_HEADER_H: Final[int] = 28
ROW_H: Final[int] = 34
SUB_ITEM_H: Final[int] = 17
SUB_PAD: Final[int] = 6
FOOTER_H: Final[int] = 34
STRIPE_W: Final[int] = 4
CELL_X0: Final[int] = PAD + 14
CELL_X1: Final[int] = CARD_W - PAD - 12
COL_GAP: Final[int] = 12
MAX_CARD_COLS: Final[int] = 8
MIN_FLEX_W: Final[int] = 70
PILL_PAD: Final[int] = 16
MAX_FICHA: Final[int] = 3
FICHA_COLS: Final[int] = 4
FICHA_TITLE_H: Final[int] = 30
FICHA_LINE_H: Final[int] = 40
FICHA_LINE_MAX_H: Final[int] = 60
FICHA_PAD: Final[int] = 12
MAX_PAGE_H: Final[int] = 2200
MAX_ITENS_PAGINA: Final[int] = 15
MAX_DESTAQUE_CHARS: Final[int] = 110
MIN_H: Final[int] = math.ceil(CARD_W / WHATSAPP_MAX_ASPECT)

_SUBLINHA_RE: Final[re.Pattern[str]] = re.compile(
    r"^(\S+)\s*·\s*(.+?)\s*\(([\d.,]+)\s*([A-Za-z%]+)\)$"
)
_ESTILO_SEV: Final[dict[str, tuple[RGB, RGB, TintStyle]]] = {
    "vermelho": (LIGHT_SEV_RED_ACCENT, LIGHT_SEV_RED_TEXT, TINT_RED_LIGHT),
    "ambar": (LIGHT_SEV_AMBER_ACCENT, LIGHT_SEV_AMBER_TEXT, TINT_AMBER_LIGHT),
    "": (LIGHT_BORDER_PANEL, LIGHT_TEXT_PRIMARY, TINT_GHOST_LIGHT),
}
_ALINHAMENTO: Final[dict[str, str]] = {"data": "center", "hora": "center"}


@dataclass(frozen=True)
class PaginaCard:  # pylint: disable=too-many-instance-attributes
    """Tudo o que uma página do card precisa para ser desenhada."""

    exc: ConfigExcecao
    resumo: ResumoAlerta
    rows: list[dict[str, Any]]
    colunas: list[ColunaEfetiva]
    specs: tuple[ColumnSpec, ...]
    subtitulo: str
    rodape: tuple[str, str]
    ficha: bool


# ── Medidas ──────────────────────────────────────────────────────────────────


def _medidor() -> tuple[ImageDraw.ImageDraw, dict[str, FontType]]:
    return ImageDraw.Draw(Image.new("RGB", (1, 1))), _fontes()


@lru_cache(maxsize=1)
def _fontes() -> dict[str, FontType]:
    fontes = load_card_fonts(SCALE)
    fontes["ficha_titulo"] = load_font(scale_px(15.5, SCALE), bold=True)
    fontes["ficha_valor"] = load_font(scale_px(14, SCALE), bold=True)
    return fontes


def _largura_1x(draw: ImageDraw.ImageDraw, texto: str, fonte: FontType) -> int:
    return math.ceil(text_width(draw, texto, fonte) / SCALE)


def _sublinhas(exc: ConfigExcecao, row: Mapping[str, Any]) -> list[str]:
    """``└ 12345 · CORANTE X · 12,5 kg`` por contratipo (``sublinha_coluna``)."""
    bruto = (
        str(row.get(exc.sublinha_coluna) or "").strip() if exc.sublinha_coluna else ""
    )
    itens: list[str] = []
    for parte in (p.strip() for p in bruto.split(";")):
        if not parte:
            continue
        m = _SUBLINHA_RE.match(parte)
        if not m:
            itens.append(f"└ {parte}")
            continue
        txt = card_legado.normalizar_numero_sublinha(m.group(3))
        unidade = m.group(4).lower()
        num = parse_numero(txt)
        qtd = (
            fmt_quantidade(num, unidade)
            if num is not None
            else f"{m.group(3)} {unidade}"
        )
        itens.append(f"└ {m.group(1)} · {m.group(2).strip()} · {qtd}")
    return itens


def _altura_sub(exc: ConfigExcecao, row: Mapping[str, Any]) -> int:
    n = len(_sublinhas(exc, row))
    return n * SUB_ITEM_H + SUB_PAD if n else 0


def _necessidade(
    draw: ImageDraw.ImageDraw,
    fontes: dict[str, FontType],
    col: ColunaEfetiva,
    rows: Sequence[Mapping[str, Any]],
    coluna_unidade: str,
) -> int:
    fonte = fontes["ob"] if col.tipo == "id" else fontes["text"]
    extra = PILL_PAD if col.tipo == "status" else 0
    valores = [
        _largura_1x(
            draw, formatar_valor(col.tipo, r.get(col.col), r, coluna_unidade), fonte
        )
        + extra
        for r in rows
    ]
    return max([_largura_1x(draw, col.rotulo, fontes["col_header"]), *valores])


def _distribuir(necessidades: list[int], flex: list[float]) -> list[int]:
    """Larguras finais: sobra vai para as colunas flexíveis; falta sai delas primeiro."""
    disponivel = CELL_X1 - CELL_X0 - COL_GAP * (len(necessidades) - 1)
    saldo = disponivel - sum(necessidades)
    pesos = flex if any(flex) else [1.0] * len(necessidades)
    total_peso = sum(pesos)
    if saldo >= 0:
        return [
            n + int(saldo * p / total_peso)
            for n, p in zip(necessidades, pesos, strict=True)
        ]
    larguras = list(necessidades)
    encolhivel = sum(
        max(0, n - MIN_FLEX_W) for n, p in zip(necessidades, pesos, strict=True) if p
    )
    fator = min(1.0, -saldo / encolhivel) if encolhivel else 0.0
    larguras = [
        n - int(max(0, n - MIN_FLEX_W) * fator) if p else n
        for n, p in zip(necessidades, pesos, strict=True)
    ]
    excesso = sum(larguras) - disponivel
    if excesso > 0:
        escala = disponivel / sum(larguras)
        larguras = [max(24, int(w * escala)) for w in larguras]
    return larguras


def calcular_specs(
    exc: ConfigExcecao,
    colunas: Sequence[ColunaEfetiva],
    rows: Sequence[Mapping[str, Any]],
) -> tuple[ColumnSpec, ...]:
    """Colunas da tabela com x/largura em px lógicos (1x)."""
    draw, fontes = _medidor()
    cols = list(colunas)[:MAX_CARD_COLS]
    necessidades = [
        _necessidade(draw, fontes, c, rows, exc.coluna_unidade) for c in cols
    ]
    flex = [
        (c.peso or 1.0) if c.tipo in ("texto", "status") or c.peso else 0.0
        for c in cols
    ]
    larguras = _distribuir(necessidades, flex)
    specs: list[ColumnSpec] = []
    x = CELL_X0
    for col, largura in zip(cols, larguras, strict=True):
        align = (
            "right"
            if col.tipo in TIPOS_NUMERICOS
            else _ALINHAMENTO.get(col.tipo, "left")
        )
        specs.append(
            ColumnSpec(key=col.col, label=col.rotulo, x=x, width=largura, align=align)
        )
        x += largura + COL_GAP
    return tuple(specs)


# ── Geometria ────────────────────────────────────────────────────────────────


def _corpo_tabela_h(pagina: PaginaCard, row_h: int) -> int:
    return COL_HEADER_H + sum(row_h + _altura_sub(pagina.exc, r) for r in pagina.rows)


def _linhas_ficha(pagina: PaginaCard) -> int:
    return max(1, math.ceil(len(_campos_ficha(pagina)) / FICHA_COLS))


def _bloco_ficha_h(pagina: PaginaCard, row: Mapping[str, Any], linha_h: int) -> int:
    return (
        FICHA_PAD * 2
        + FICHA_TITLE_H
        + _linhas_ficha(pagina) * linha_h
        + _altura_sub(pagina.exc, row)
    )


def _geometria(pagina: PaginaCard) -> tuple[int, int]:
    """``(altura da linha ou da linha da ficha, altura total)`` com aspecto ≤ 2,94."""
    fixo = PAD + HEADER_H + GAP + GAP + FOOTER_H
    if pagina.ficha:
        blocos = sum(_bloco_ficha_h(pagina, r, FICHA_LINE_H) for r in pagina.rows)
        natural = fixo + blocos + GAP * (len(pagina.rows) - 1)
        linhas = _linhas_ficha(pagina) * len(pagina.rows)
        folga = max(0, MIN_H - natural)
        linha_h = min(FICHA_LINE_MAX_H, FICHA_LINE_H + folga // max(1, linhas))
        total = natural + (linha_h - FICHA_LINE_H) * linhas
        return linha_h, max(total, MIN_H)
    natural = fixo + _corpo_tabela_h(pagina, ROW_H)
    if natural >= MIN_H or not pagina.rows:
        return ROW_H, max(natural, MIN_H)
    row_h = ROW_H + math.ceil((MIN_H - natural) / len(pagina.rows))
    return row_h, fixo + _corpo_tabela_h(pagina, row_h)


# ── Desenho ──────────────────────────────────────────────────────────────────


def _pilula_status(
    draw: ImageDraw.ImageDraw,
    texto: str,
    caixa: tuple[ColumnSpec, int, int],
    estilo_fonte: tuple[TintStyle, FontType],
) -> None:
    spec, y_px, h_px = caixa
    estilo, fonte = estilo_fonte
    caber = truncate_text(draw, texto, fonte, scale_px(spec.width - PILL_PAD))
    w_px = min(
        scale_px(spec.width), text_width(draw, caber, fonte) + scale_px(PILL_PAD)
    )
    draw_soft_pill(
        draw,
        PillSpec(
            box=(
                scale_px(spec.x),
                y_px + (h_px - scale_px(22)) // 2,
                w_px,
                scale_px(22),
            ),
            texto=caber,
            style=estilo,
        ),
        fonte,
    )


def _fonte_e_cor(
    fontes: dict[str, FontType], tipo: str, nivel: str, texto: str
) -> tuple[FontType, RGB]:
    fonte = fontes["text_bold"] if nivel else fontes["text"]
    if tipo == "id":
        fonte = fontes["ob"]
    if nivel:
        return fonte, _ESTILO_SEV[nivel][1]
    return fonte, LIGHT_TEXT_PRIMARY if texto != "—" else LIGHT_TEXT_MUTED


def _texto_celula(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    alvo: tuple[Mapping[str, Any], ColumnSpec, ColunaEfetiva, int, int],
    fontes: dict[str, FontType],
) -> None:
    row, spec, col, y_px, h_px = alvo
    texto = formatar_valor(col.tipo, row.get(col.col), row, pagina.exc.coluna_unidade)
    if col.tipo == "status":
        estilo = _ESTILO_SEV[severidade_linha(pagina.exc, row)][2]
        _pilula_status(draw, texto, (spec, y_px, h_px), (estilo, fontes["detalhe"]))
        return
    nivel = colunas_severas(pagina.exc, row).get(col.col, "")
    fonte, cor = _fonte_e_cor(fontes, col.tipo, nivel, texto)
    caber = truncate_text(draw, texto, fonte, scale_px(spec.width))
    draw.text(
        (
            aligned_text_x(draw, caber, fonte, spec),
            center_text_y(draw, caber, fonte, y_px, h_px),
        ),
        caber,
        font=fonte,
        fill=cor,
    )


def _desenhar_sublinhas(
    draw: ImageDraw.ImageDraw,
    linhas: Sequence[str],
    pos: tuple[int, int, int],
    fonte: FontType,
) -> None:
    x0, y0, largura = pos
    for i, linha in enumerate(linhas):
        y_px = scale_px(y0 + i * SUB_ITEM_H)
        caber = truncate_text(draw, linha, fonte, scale_px(largura))
        draw.text(
            (
                scale_px(x0),
                center_text_y(draw, caber, fonte, y_px, scale_px(SUB_ITEM_H)),
            ),
            caber,
            font=fonte,
            fill=LIGHT_TEXT_SECONDARY,
        )


def _faixa_severidade(draw: ImageDraw.ImageDraw, nivel: str, y0: int, h: int) -> None:
    if nivel:
        draw.rectangle(
            [
                (scale_px(PAD), scale_px(y0)),
                (scale_px(PAD + STRIPE_W) - 1, scale_px(y0 + h) - 1),
            ],
            fill=_ESTILO_SEV[nivel][0],
        )


def _desenhar_linha(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    alvo: tuple[Mapping[str, Any], int, int],
    fontes: dict[str, FontType],
) -> int:
    row, y, row_h = alvo
    subs = _sublinhas(pagina.exc, row)
    altura = row_h + (len(subs) * SUB_ITEM_H + SUB_PAD if subs else 0)
    _faixa_severidade(draw, severidade_linha(pagina.exc, row), y, altura)
    for spec, col in zip(pagina.specs, pagina.colunas, strict=True):
        _texto_celula(
            draw, pagina, (row, spec, col, scale_px(y), scale_px(row_h)), fontes
        )
    if subs:
        _desenhar_sublinhas(
            draw,
            subs,
            (CELL_X0 + 12, y + row_h, CELL_X1 - CELL_X0 - 12),
            fontes["secundaria_mono"],
        )
    draw.line(
        [
            (scale_px(PAD), scale_px(y + altura)),
            (scale_px(CARD_W - PAD), scale_px(y + altura)),
        ],
        fill=LIGHT_BORDER_GRID,
        width=SCALE,
    )
    return y + altura


def _desenhar_tabela(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    top: int,
    row_h: int,
    fontes: dict[str, FontType],
) -> None:
    draw.rectangle(
        [
            (scale_px(PAD), scale_px(top)),
            (scale_px(CARD_W - PAD), scale_px(top + COL_HEADER_H)),
        ],
        fill=LIGHT_BG_SECTION_TITLE,
    )
    for spec in pagina.specs:
        rotulo = truncate_text(
            draw, spec.label, fontes["col_header"], scale_px(spec.width)
        )
        draw.text(
            (
                aligned_text_x(draw, rotulo, fontes["col_header"], spec),
                center_text_y(
                    draw,
                    rotulo,
                    fontes["col_header"],
                    scale_px(top),
                    scale_px(COL_HEADER_H),
                ),
            ),
            rotulo,
            font=fontes["col_header"],
            fill=LIGHT_TEXT_SECTION_TITLE,
        )
    y = top + COL_HEADER_H
    for row in pagina.rows:
        y = _desenhar_linha(draw, pagina, (row, y, row_h), fontes)
    draw.rectangle(
        [(scale_px(PAD), scale_px(top)), (scale_px(CARD_W - PAD), scale_px(y))],
        outline=LIGHT_BORDER_PANEL,
        width=SCALE,
    )


def _status_ficha_col(pagina: PaginaCard) -> ColunaEfetiva | None:
    return next((c for c in pagina.colunas if c.tipo == "status"), None)


def _campos_ficha(pagina: PaginaCard) -> list[ColunaEfetiva]:
    usados = {c.col for c in _titulo_ficha_cols(pagina)}
    status_topo = _status_ficha_col(pagina)
    if status_topo is not None:
        usados.add(status_topo.col)
    return [c for c in pagina.colunas if c.col not in usados]


def _titulo_ficha_cols(pagina: PaginaCard) -> list[ColunaEfetiva]:
    """Título do bloco: a 1ª coluna identificadora e a 1ª de texto, se houver."""
    escolhidas: list[ColunaEfetiva] = []
    for tipos in (("id",), ("texto",)):
        achada = next((c for c in pagina.colunas if c.tipo in tipos), None)
        if achada:
            escolhidas.append(achada)
    return escolhidas or pagina.colunas[:1]


def _desenhar_status_ficha(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    row: Mapping[str, Any],
    y: int,
    fontes: dict[str, FontType],
) -> None:
    col = _status_ficha_col(pagina)
    if col is None:
        return
    texto = formatar_valor(col.tipo, row.get(col.col), row, pagina.exc.coluna_unidade)
    caber = truncate_text(draw, texto, fontes["detalhe"], scale_px(360))
    w_px = text_width(draw, caber, fontes["detalhe"]) + scale_px(PILL_PAD)
    x_px = scale_px(CARD_W - PAD - FICHA_PAD) - w_px
    draw_soft_pill(
        draw,
        PillSpec(
            box=(x_px, scale_px(y + 4), w_px, scale_px(22)),
            texto=caber,
            style=_ESTILO_SEV[severidade_linha(pagina.exc, row)][2],
        ),
        fontes["detalhe"],
    )


def _desenhar_campo_ficha(
    draw: ImageDraw.ImageDraw,
    rotulo_valor: tuple[str, str, RGB],
    pos: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    rotulo, valor, cor = rotulo_valor
    x, y, vaga = pos
    draw.text(
        (scale_px(x), scale_px(y)),
        truncate_text(draw, rotulo, fontes["col_header"], scale_px(vaga - 10)),
        font=fontes["col_header"],
        fill=LIGHT_TEXT_MUTED,
    )
    draw.text(
        (scale_px(x), scale_px(y + 16)),
        truncate_text(draw, valor, fontes["ficha_valor"], scale_px(vaga - 10)),
        font=fontes["ficha_valor"],
        fill=cor,
    )


def _desenhar_campos_ficha(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    alvo: tuple[Mapping[str, Any], int, int],
    fontes: dict[str, FontType],
) -> None:
    row, y0, linha_h = alvo
    largura = (CARD_W - 2 * PAD - 2 * FICHA_PAD - 8) // FICHA_COLS
    severas = colunas_severas(pagina.exc, row)
    campos = _campos_ficha(pagina)
    for i, col in enumerate(campos):
        slot = i % FICHA_COLS
        # O último campo ocupa o resto da linha, para texto longo não truncar à toa.
        vaga = largura * (FICHA_COLS - slot if i == len(campos) - 1 else 1)
        nivel = severas.get(col.col, "")
        _desenhar_campo_ficha(
            draw,
            (
                col.rotulo,
                formatar_valor(
                    col.tipo, row.get(col.col), row, pagina.exc.coluna_unidade
                ),
                _ESTILO_SEV[nivel][1] if nivel else LIGHT_TEXT_PRIMARY,
            ),
            (
                PAD + FICHA_PAD + 8 + slot * largura,
                y0 + (i // FICHA_COLS) * linha_h + (linha_h - 36) // 2,
                vaga,
            ),
            fontes,
        )


def _desenhar_bloco_ficha(
    draw: ImageDraw.ImageDraw,
    pagina: PaginaCard,
    alvo: tuple[Mapping[str, Any], int, int],
    fontes: dict[str, FontType],
) -> int:
    row, y, linha_h = alvo
    altura = _bloco_ficha_h(pagina, row, linha_h)
    draw.rounded_rectangle(
        [(scale_px(PAD), scale_px(y)), (scale_px(CARD_W - PAD), scale_px(y + altura))],
        radius=scale_px(6),
        outline=LIGHT_BORDER_PANEL,
        width=SCALE,
    )
    _faixa_severidade(draw, severidade_linha(pagina.exc, row), y, altura)
    titulo = " · ".join(
        formatar_valor(c.tipo, row.get(c.col), row, pagina.exc.coluna_unidade)
        for c in _titulo_ficha_cols(pagina)
    )
    largura_titulo = (
        CARD_W - 2 * PAD - 420
        if _status_ficha_col(pagina) is not None
        else CARD_W - 2 * PAD - 2 * FICHA_PAD - 8
    )
    draw.text(
        (
            scale_px(PAD + FICHA_PAD + 8),
            center_text_y(
                draw,
                titulo,
                fontes["ficha_titulo"],
                scale_px(y + FICHA_PAD),
                scale_px(FICHA_TITLE_H),
            ),
        ),
        truncate_text(draw, titulo, fontes["ficha_titulo"], scale_px(largura_titulo)),
        font=fontes["ficha_titulo"],
        fill=LIGHT_TEXT_PRIMARY,
    )
    _desenhar_status_ficha(draw, pagina, row, y + FICHA_PAD, fontes)
    corpo_y = y + FICHA_PAD + FICHA_TITLE_H
    _desenhar_campos_ficha(draw, pagina, (row, corpo_y, linha_h), fontes)
    subs = _sublinhas(pagina.exc, row)
    if subs:
        _desenhar_sublinhas(
            draw,
            subs,
            (
                PAD + FICHA_PAD + 8,
                corpo_y + _linhas_ficha(pagina) * linha_h,
                CARD_W - 2 * PAD - 2 * FICHA_PAD - 8,
            ),
            fontes["secundaria_mono"],
        )
    return y + altura + GAP


def _desenhar_pagina(
    draw: ImageDraw.ImageDraw, pagina: PaginaCard, geom: tuple[int, int]
) -> None:
    linha_h, total_h = geom
    fontes = _fontes()
    draw.rectangle(
        [(0, 0), (scale_px(CARD_W), scale_px(total_h))], fill=LIGHT_BG_CANVAS
    )
    draw_light_rounded_header(
        draw,
        CardHeaderSpec(
            title=pagina.resumo.titulo_card(),
            subtitle=pagina.subtitulo,
            right_text=pagina.resumo.totais,
            accent=pagina.resumo.cor,
        ),
        fontes,
        CardBox(width=CARD_W, height=HEADER_H, pad=PAD, y0=PAD),
    )
    top = PAD + HEADER_H + GAP
    if pagina.ficha:
        for row in pagina.rows:
            top = _desenhar_bloco_ficha(draw, pagina, (row, top, linha_h), fontes)
    else:
        _desenhar_tabela(draw, pagina, top, linha_h, fontes)
    draw_light_footer(
        draw,
        pagina.rodape[0],
        pagina.rodape[1],
        fontes["footer"],
        CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
    )


# ── Montagem das páginas ─────────────────────────────────────────────────────


def _rodape(cfg: ConfigPromocao, page_info: tuple[int, int] | None) -> tuple[str, str]:
    esquerda, direita = rodape_tecnico(cfg.sigla or cfg.slug, page_info)
    exc = cfg.excecao
    if cfg.modo == "sombra":
        destino = f" → {exc.setor_destino}" if exc and exc.setor_destino else ""
        esquerda = f"{esquerda} · sombra{destino}"
    return esquerda, direita


def montar_pagina(
    cfg: ConfigPromocao,
    todos: Sequence[Mapping[str, Any]],
    pagina_rows: Sequence[Mapping[str, Any]],
    page_info: tuple[int, int] | None,
    novas: int | None = None,
) -> PaginaCard:
    """Conteúdo de uma página: resumo, colunas da tabela, subtítulo e rodapé."""
    exc = cfg.excecao
    if exc is None:
        raise ValueError(f"Consulta '{cfg.slug}' sem bloco 'excecao'.")
    resumo = montar_resumo(cfg, ContextoResumo(todos, pagina_rows, page_info, novas))
    resumo = _resumo_truncado(resumo)
    colunas, constantes = separar_constantes(
        colunas_efetivas(exc, todos), todos, exc.coluna_unidade
    )
    kpis = [k.texto for k in formatar_kpis(cfg, todos) if not k.manchete]
    rows = [dict(r) for r in pagina_rows]
    return PaginaCard(
        exc=exc,
        resumo=resumo,
        rows=rows,
        colunas=colunas[:MAX_CARD_COLS],
        specs=calcular_specs(exc, colunas, rows),
        subtitulo=" · ".join([*kpis, *constantes]),
        rodape=_rodape(cfg, page_info),
        ficha=len(todos) <= MAX_FICHA,
    )


def _resumo_truncado(resumo: ResumoAlerta) -> ResumoAlerta:
    destaques = tuple(
        (
            d
            if len(d) <= MAX_DESTAQUE_CHARS
            else d[: MAX_DESTAQUE_CHARS - 1].rstrip() + "…"
        )
        for d in resumo.destaques
    )
    return replace(resumo, destaques=destaques)


def paginar(
    exc: ConfigExcecao, rows: Sequence[Mapping[str, Any]]
) -> list[list[dict[str, Any]]]:
    """Divide por igual (diferença máxima de 1 item); cresce o nº de páginas se passar de 2.200 px."""
    itens = [dict(r) for r in rows]
    if not itens:
        return []
    por_pagina = exc.itens_por_pagina or MAX_ITENS_PAGINA
    n_pag = math.ceil(len(itens) / por_pagina)
    while True:
        base, resto = divmod(len(itens), n_pag)
        paginas: list[list[dict[str, Any]]] = []
        inicio = 0
        for i in range(n_pag):
            fim = inicio + base + (1 if i < resto else 0)
            paginas.append(itens[inicio:fim])
            inicio = fim
        alturas = [
            PAD
            + HEADER_H
            + 2 * GAP
            + FOOTER_H
            + COL_HEADER_H
            + sum(ROW_H + _altura_sub(exc, r) for r in p)
            for p in paginas
        ]
        if max(alturas) <= MAX_PAGE_H or n_pag >= len(itens):
            return paginas
        n_pag += 1


def _chaves(rows: Sequence[Mapping[str, Any]], chave: tuple[str, ...]) -> list[str]:
    ids: list[str] = []
    for row in rows:
        valor = extrair_chave(row, chave)
        if not valor.replace("|", "").strip():
            raise ValueError(
                f"Linha sem chave valida para {chave} ao gerar cards_manifest.json."
            )
        ids.append(valor)
    return ids


def renderizar_pagina(pagina: PaginaCard, destino: Path) -> None:
    """Grava o PNG 2x da página de forma atômica."""
    geom = _geometria(pagina)
    save_card_image_atomic(
        str(destino),
        geom[1],
        lambda draw: _desenhar_pagina(draw, pagina, geom),
        width=CARD_W,
        scale=SCALE,
        bg_color=LIGHT_BG_CANVAS,
    )


def _limpar_legados(pasta_trabalho: Path) -> None:
    for legado in ("card.png", "message.txt"):
        with contextlib.suppress(FileNotFoundError):
            (pasta_trabalho / legado).unlink()


def _emitir_paginas(
    cfg: ConfigPromocao,
    ordenados: list[dict[str, Any]],
    pasta_trabalho: Path,
    novas: int | None,
) -> list[dict[str, Any]]:
    paginas = paginar(cfg.excecao, ordenados) if cfg.excecao else []
    total = len(paginas)
    if total > 1:
        _limpar_legados(pasta_trabalho)
    manifest: list[dict[str, Any]] = []
    for idx, rows in enumerate(paginas, start=1):
        page_info = (idx, total) if total > 1 else None
        pagina = montar_pagina(cfg, ordenados, rows, page_info, novas)
        img = pasta_trabalho / ("card.png" if total == 1 else f"card_{idx:02d}.png")
        renderizar_pagina(pagina, img)
        if total == 1:
            write_atomic_text(
                str(pasta_trabalho / "message.txt"), pagina.resumo.legenda()
            )
        manifest.append(
            {
                "phase_key": f"{cfg.slug}_p{idx:02d}",
                "image_path": os.path.basename(str(img)),
                "caption": pagina.resumo.legenda(),
                "ob_ids": _chaves(rows, cfg.chave),
            }
        )
    return manifest


def gerar_artefatos_whatsapp(
    cfg: ConfigPromocao,
    pendentes: Sequence[Mapping[str, Any]],
    pasta_trabalho: Path,
    kpis: Mapping[str, Any] | None = None,  # pylint: disable=unused-argument
    *,
    novas: int | None = None,
) -> tuple[Path, Path | None, Path]:
    """Gera PNG(s) 2x, ``message.txt`` (página única) e ``cards_manifest.json`` na pasta.

    ``kpis`` fica por compatibilidade: os números do card agora vêm de
    ``excecao.kpis_card`` calculados sobre os próprios ``pendentes``.
    """
    if not pendentes:
        raise ValueError("gerar_artefatos_whatsapp exige ao menos uma linha pendente.")
    if cfg.excecao is None:
        raise ValueError(f"Consulta '{cfg.slug}' sem bloco 'excecao'.")
    if cfg.excecao.layout == "legado":
        return card_legado.gerar_artefatos_whatsapp(
            cfg, pendentes, pasta_trabalho, kpis=kpis
        )
    _chaves(pendentes, cfg.chave)
    cleanup_stale_page_images(str(pasta_trabalho))
    manifest = _emitir_paginas(
        cfg, ordenar_itens(cfg.excecao, pendentes), pasta_trabalho, novas
    )
    manifest_path = pasta_trabalho / "cards_manifest.json"
    write_atomic_text(
        str(manifest_path), json.dumps(manifest, ensure_ascii=False, indent=2)
    )
    unica = len(manifest) == 1
    return (
        pasta_trabalho / ("card.png" if unica else "card_01.png"),
        (pasta_trabalho / "message.txt") if unica else None,
        manifest_path,
    )
