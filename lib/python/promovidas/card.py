"""Renderizacao de cards PNG 2x em tabela industrial e manifesto paginado para WhatsApp."""

from __future__ import annotations

import contextlib
import json
import math
import os
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from card_pagination import (
    DEFAULT_MAX_MESSAGE_CHARS,
    MAX_OBS_PER_PAGE,
    cleanup_stale_page_images,
    paginate_rows,
    write_atomic_text,
)
from card_render import (
    BG_CANVAS,
    BG_SURFACE,
    BORDER_SUBTLE,
    COL_HEADER_H,
    FOOTER_H,
    HEADER_H,
    PAD,
    RGB,
    ROW_ACCENT_W,
    SCALE,
    SIGNAL_AMBER,
    SIGNAL_RED,
    SIGNAL_RED_BRIGHT,
    SIGNAL_YELLOW_LIGHT,
    SOLID_AMBER,
    SOLID_CYAN,
    SUBBAR_H,
    TEXT_MAIN,
    TEXT_SECONDARY,
    TINT_AMBER,
    TINT_RED,
    CardBox,
    CardHeaderSpec,
    ColumnSpec,
    FontType,
    aligned_text_x,
    center_text_y,
    draw_column_header,
    draw_instrument_footer,
    draw_instrument_header,
    draw_subbar,
    load_card_fonts,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    truncate_message,
    truncate_text,
    whatsapp_safe_layout,
)
from PIL import ImageDraw

from .config import ConfigPromocao
from .regras import extrair_chave

CARD_W = 860
ROW_H = 42
TABLE_COL_GAP = 12
MAX_CARD_COLS = 7

_ROTULOS_COLUNAS: dict[str, str] = {
    "NUMERO_OB": "OB",
    "MQ": "Máq.",
    "NOME_MAQUINA": "Máquina",
    "QT_UPS_FILA": "UPs fila",
    "QT_ATRASADAS": "Atras.",
    "KG_FILA": "Kg fila",
    "HORAS_FILA": "Horas",
    "SITUACAO_RECEITA": "Situação",
    "DIAS_DESDE_EMISSAO": "Dias",
    "KG_PROGRAMADO": "Kg prog.",
    "PECAS_COM_RESTRICAO": "Pçs restr.",
    "FASE_ATUAL": "Fase",
    "HORARIO_CONFIRMADO": "Confirmado",
    "DEPOSITO": "Dep.",
    "REDUZIDO": "Reduzido",
    "CD_REDUZIDO": "Reduzido",
    "DESCRICAO": "Descrição",
    "QUANTIDADE": "Quantidade",
    "RESERVA_RECEITAS": "Reserva",
    "SITUACAO_ALERTA": "Alerta",
    "DIAS_COBERTURA": "Cobertura (d)",
    "QTD_SUGERIDA_COMPRA_KG": "Compra (kg)",
    "CODIGO_FASE": "Fase",
    "AUTONOMIA_HORAS": "Autonomia (h)",
    "TOTAL_KG": "Total (kg)",
    "QTD_OBS": "OBs",
    "DIAS_ATE_EXPEDICAO": "Dias exp.",
    "KG_OB": "Kg",
    "CDPEDIDO": "Pedido",
    "PEDIDOCLIENTE": "Ped. cliente",
    "NOME_FANTASIA": "Cliente",
    "CDITEMPEDIDO": "Item",
    "DSPRODUTO": "Produto",
    "VLDIGITACAO": "Vl. dig.",
    "VLPADRAO": "Vl. padrão",
    "CODIGO_GRUPO": "Grupo",
    "NOME_LOJA": "Loja",
    "DIAS_ATE_ENTREGA": "Dias entr.",
    "STATUS_CONTROLE_ACAO": "Status / ação",
    "OPERADOR": "Operador",
    "ARTIGO": "Artigo",
    "CLIENTE": "Cliente",
    "RAMA": "Rama",
    "COR": "Cor",
    "NF": "NF",
    "PEDIDO": "Pedido",
    "CLASSIFICACAO_RISCO": "Risco",
    "REGRAS_VIOLADAS": "Regras violadas",
    "ESTOQUE_DISPONIVEL_KG": "Disp. (kg)",
    "PREVISTO_CONFIRMADO_KG": "Prev. (kg)",
    "CONSUMO_MEDIO_DIA_KG": "Cons./dia",
    "ST_FASE": "St. fase",
    "LOCALIZACAO_FISICA_WIP": "Localização WIP",
    "RITMO_REFERENCIA_KG_H": "Ritmo (kg/h)",
}

_COLUNAS_MOEDA = frozenset({"VLDIGITACAO", "VLPADRAO"})
_COLUNAS_ID = frozenset(
    {
        "NUMERO_OB",
        "NF",
        "REDUZIDO",
        "CD_REDUZIDO",
        "CDPEDIDO",
        "PEDIDOCLIENTE",
        "CDITEMPEDIDO",
        "ARTIGO",
        "MQ",
        "DEPOSITO",
        "PEDIDO",
        "COR",
        "RAMA",
    }
)
_COLUNAS_TEXTO_LONGO = frozenset(
    {
        "DESCRICAO",
        "DSPRODUTO",
        "NOME_MAQUINA",
        "NOME_FANTASIA",
        "CLIENTE",
        "STATUS_CONTROLE_ACAO",
        "OPERADOR",
        "NOME_LOJA",
        "FASE_ATUAL",
        "REGRAS_VIOLADAS",
        "CLASSIFICACAO_RISCO",
        "LOCALIZACAO_FISICA_WIP",
    }
)
_COLUNAS_STATUS = frozenset({"SITUACAO_RECEITA", "SITUACAO_ALERTA", "RISCO"})
_COLUNAS_COMPACTAS = frozenset(
    {
        "RAMA",
        "MQ",
        "DEPOSITO",
        "CODIGO_FASE",
        "CDITEMPEDIDO",
        "COR",
        "ARTIGO",
        "QTD_OBS",
    }
)
_COLUNAS_NUMERICAS = frozenset(
    {
        "QT_UPS_FILA",
        "QT_ATRASADAS",
        "KG_FILA",
        "HORAS_FILA",
        "DIAS_DESDE_EMISSAO",
        "KG_PROGRAMADO",
        "PECAS_COM_RESTRICAO",
        "QUANTIDADE",
        "RESERVA_RECEITAS",
        "DIAS_COBERTURA",
        "QTD_SUGERIDA_COMPRA_KG",
        "AUTONOMIA_HORAS",
        "TOTAL_KG",
        "QTD_OBS",
        "DIAS_ATE_EXPEDICAO",
        "KG_OB",
        "VLDIGITACAO",
        "VLPADRAO",
        "DIAS_ATE_ENTREGA",
        "ESTOQUE_DISPONIVEL_KG",
        "PREVISTO_CONFIRMADO_KG",
        "CONSUMO_MEDIO_DIA_KG",
        "RITMO_REFERENCIA_KG_H",
    }
)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?")


def _resolver_cor_accent(cfg: ConfigPromocao) -> RGB:
    cor_hex = cfg.excecao.cor_header if cfg.excecao else None
    if cor_hex and re.fullmatch(r"#[0-9A-Fa-f]{6}", cor_hex):
        return (int(cor_hex[1:3], 16), int(cor_hex[3:5], 16), int(cor_hex[5:7], 16))
    return SOLID_AMBER if cfg.modo == "sombra" else SOLID_CYAN


def _eh_nao_finito(raw: Any) -> bool:
    if isinstance(raw, float) and not math.isfinite(raw):
        return True
    if isinstance(raw, Decimal) and not raw.is_finite():
        return True
    return isinstance(raw, str) and raw.strip().lower() in {
        "nan",
        "inf",
        "+inf",
        "-inf",
        "infinity",
        "+infinity",
        "-infinity",
    }


def _valor_card(cfg: ConfigPromocao, row: Mapping[str, Any], col: str) -> str:
    """Formata valor textual bruto para a legenda do WhatsApp (contrato preservado)."""
    raw = row.get(col)
    texto = "—" if _eh_nao_finito(raw) else sanitize_text(raw)
    exc = cfg.excecao
    if exc and col in exc.colunas_unidade and texto != "—":
        um = sanitize_text(row.get(exc.coluna_unidade))
        if um and um != "—":
            return f"{texto} {um.lower()}"
    return texto


def _colunas_card(
    cfg: ConfigPromocao, rows: Sequence[Mapping[str, Any]] = ()
) -> tuple[str, ...]:
    if cfg.excecao and cfg.excecao.colunas_card:
        return cfg.excecao.colunas_card
    if cfg.painel.colunas:
        return cfg.painel.colunas
    if rows:
        return tuple(str(k) for k in rows[0])
    return ()


def _formatar_linha_legenda(
    cfg: ConfigPromocao, row: Mapping[str, Any], colunas: Sequence[str]
) -> str:
    partes = [f"{col}: {_valor_card(cfg, row, col)}" for col in colunas[:MAX_CARD_COLS]]
    return "• " + " | ".join(partes)


def _partes_legenda(
    cfg: ConfigPromocao,
    rows: Sequence[Mapping[str, Any]],
    page_info: tuple[int, int] | None,
    total_geral: int,
) -> tuple[str, list[str]]:
    pag = f" (Pág. {page_info[0]}/{page_info[1]})" if page_info else ""
    titulo = (
        f"*{cfg.excecao.titulo_alerta if cfg.excecao else cfg.painel.titulo}*"
        f"{pag} — {total_geral} item(ns)"
    )
    cols = _colunas_card(cfg, rows)
    linhas = [_formatar_linha_legenda(cfg, r, cols) for r in rows]
    return titulo, linhas


def _montar_legenda_bruta(
    cfg: ConfigPromocao,
    rows: Sequence[Mapping[str, Any]],
    page_info: tuple[int, int] | None,
    total_geral: int,
) -> str:
    titulo, linhas = _partes_legenda(cfg, rows, page_info, total_geral)
    texto = f"{titulo}\n\n" + "\n".join(linhas) + "\n" if linhas else f"{titulo}\n"
    return texto.replace('"', "'")


def _montar_legenda(
    cfg: ConfigPromocao,
    rows: Sequence[Mapping[str, Any]],
    page_info: tuple[int, int] | None,
    total_geral: int,
) -> str:
    titulo, linhas = _partes_legenda(cfg, rows, page_info, total_geral)
    return truncate_message(titulo, linhas, max_chars=DEFAULT_MAX_MESSAGE_CHARS)


def _formatar_rotulo_coluna(col: str) -> str:
    if col in _ROTULOS_COLUNAS:
        return _ROTULOS_COLUNAS[col]
    return col.replace("_", " ").strip().capitalize()


def _is_coluna_id(col: str) -> bool:
    return col in _COLUNAS_ID or col.startswith("CODIGO_") or col.startswith("CD_")


def _is_coluna_numerica(col: str, rows: Sequence[Mapping[str, Any]]) -> bool:
    if _is_coluna_id(col):
        return False
    if col in _COLUNAS_NUMERICAS:
        return True
    amostras = [r.get(col) for r in rows[:10] if r.get(col) is not None]
    if not amostras:
        return False
    return all(_extrair_numero(v) is not None for v in amostras)


def _formatar_numero_pt(num: float, *, casas: int = 2, fixo: bool = False) -> str:
    if not fixo and num.is_integer():
        return f"{int(num):,}".replace(",", ".")
    return f"{num:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _formatar_data_iso(raw: str) -> str | None:
    if not _ISO_DATE_RE.match(raw.strip()):
        return None
    try:
        dt = datetime.fromisoformat(raw.strip())
    except ValueError:
        return None
    if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
        return dt.strftime("%d/%m/%Y")
    return dt.strftime("%d/%m %H:%M")


def _extrair_numero(raw: Any) -> float | None:
    if isinstance(raw, (int, float, Decimal)) and not isinstance(raw, bool):
        try:
            val = float(raw)
        except (OverflowError, ValueError):
            return None
        return val if math.isfinite(val) else None
    if isinstance(raw, str) and re.fullmatch(r"-?\d+(?:\.\d+)?", raw.strip()):
        try:
            val = float(raw.strip())
        except (OverflowError, ValueError):
            return None
        return val if math.isfinite(val) else None
    return None


def _formatar_numero_com_unidade(
    cfg: ConfigPromocao, row: Mapping[str, Any], col: str, num: float
) -> str:
    if col in _COLUNAS_MOEDA:
        return f"R$ {_formatar_numero_pt(num, casas=2, fixo=True)}"
    texto = _formatar_numero_pt(num, casas=2)
    exc = cfg.excecao
    if exc and col in exc.colunas_unidade:
        um = sanitize_text(row.get(exc.coluna_unidade), default="")
        if um and um != "—":
            return f"{texto} {um.lower()}"
    return texto


def _formatar_valor_visual(
    cfg: ConfigPromocao, row: Mapping[str, Any], col: str
) -> str:
    raw = row.get(col)
    if raw is None or _eh_nao_finito(raw):
        return "—"
    if _is_coluna_id(col):
        return (
            str(int(raw))
            if isinstance(raw, float) and raw.is_integer()
            else sanitize_text(raw)
        )
    if isinstance(raw, str):
        data_fmt = _formatar_data_iso(raw)
        if data_fmt is not None:
            return data_fmt
    num = _extrair_numero(raw)
    if num is not None:
        return _formatar_numero_com_unidade(cfg, row, col, num)
    return _valor_card(cfg, row, col)


def _peso_e_alinhamento(
    col: str, rows: Sequence[Mapping[str, Any]]
) -> tuple[float, str]:
    if col in _COLUNAS_TEXTO_LONGO:
        return (2.4, "left")
    if col in _COLUNAS_STATUS:
        return (1.6, "left")
    if col in _COLUNAS_COMPACTAS:
        return (0.72, "right" if _is_coluna_numerica(col, rows) else "left")
    if _is_coluna_numerica(col, rows):
        return (1.15, "right")
    return (1.0, "left")


def _calcular_colunas_tabela(
    cols: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
) -> tuple[ColumnSpec, ...]:
    visiveis = list(cols[:MAX_CARD_COLS])
    if not visiveis:
        return ()
    pesos = [_peso_e_alinhamento(c, rows) for c in visiveis]
    soma_pesos = sum(p[0] for p in pesos) or 1.0
    avail_w = CARD_W - 2 * PAD - TABLE_COL_GAP * max(0, len(visiveis) - 1)

    specs: list[ColumnSpec] = []
    cur_x = PAD
    for idx, (col, (peso, align)) in enumerate(zip(visiveis, pesos, strict=True)):
        col_w = (
            max(48, (CARD_W - PAD) - cur_x)
            if idx == len(visiveis) - 1
            else max(48, int(round(avail_w * (peso / soma_pesos))))
        )
        specs.append(
            ColumnSpec(
                key=col,
                label=_formatar_rotulo_coluna(col),
                x=cur_x,
                width=col_w,
                align=align,
            )
        )
        cur_x += col_w + TABLE_COL_GAP
    return tuple(specs)


_REGRAS_SEVERIDADE_NUMERICA: dict[
    str, tuple[Callable[[float], bool], Callable[[float], bool] | None]
] = {
    "DIAS_ATE_EXPEDICAO": (lambda n: n < 0, None),
    "DIAS_ATE_ENTREGA": (lambda n: n < 0, None),
    "AUTONOMIA_HORAS": (lambda n: n < 3.0, lambda n: n < 6.0),
    "DIAS_COBERTURA": (lambda n: n <= 0, lambda n: n < 7.0),
    "QT_ATRASADAS": (lambda n: n > 0, None),
    "PECAS_COM_RESTRICAO": (lambda n: n >= 10, lambda n: n > 0),
    "DIAS_DESDE_EMISSAO": (lambda n: n >= 5, lambda n: n >= 2),
    "VLDIGITACAO": (lambda n: n <= 0.01, None),
    "RESERVA_RECEITAS": (lambda n: n > 0, None),
}


def _classificar_severidade_celula(col: str, raw: Any, txt_upper: str) -> str:
    if any(
        chave in txt_upper
        for chave in (
            "CRITIC",
            "CRÍTIC",
            "BLOQUEAD",
            "SEM RECEITA",
            "VENCID",
            "ATRASAD",
        )
    ):
        return "red"
    regra_num = _REGRAS_SEVERIDADE_NUMERICA.get(col)
    if regra_num is not None:
        num = _extrair_numero(raw)
        if num is not None:
            eh_red, eh_amber = regra_num
            if eh_red(num):
                return "red"
            if eh_amber is not None and eh_amber(num):
                return "amber"
    if "ALERTA" in txt_upper or "ALTO RISCO" in txt_upper:
        return "amber"
    return "normal"


def _severidade_linha(
    row: Mapping[str, Any], cols: Sequence[ColumnSpec]
) -> tuple[str, dict[str, str]]:
    celulas: dict[str, str] = {}
    sev_linha = "normal"
    for col in cols:
        raw = row.get(col.key)
        sev = _classificar_severidade_celula(
            col.key, raw, sanitize_text(raw, default="").upper()
        )
        celulas[col.key] = sev
        if sev == "red":
            sev_linha = "red"
        elif sev == "amber" and sev_linha != "red":
            sev_linha = "amber"
    return sev_linha, celulas


def _estilo_celula(
    sev_col: str,
    col_idx: int,
    col: ColumnSpec,
    is_num_or_id: bool,
    fonts: dict[str, FontType],
) -> tuple[RGB, FontType]:
    if sev_col == "red":
        return SIGNAL_RED_BRIGHT, fonts["acao"] if is_num_or_id else fonts["text_bold"]
    if sev_col == "amber":
        return SIGNAL_YELLOW_LIGHT, (
            fonts["acao"] if is_num_or_id else fonts["text_bold"]
        )
    if col_idx == 0:
        return TEXT_MAIN, fonts["ob"] if is_num_or_id else fonts["text_bold"]
    if is_num_or_id:
        return (TEXT_MAIN if col.align == "right" else TEXT_SECONDARY), fonts[
            "secundaria_mono"
        ]
    return TEXT_MAIN, fonts["text"]


def _desenhar_fundo_linha(
    draw: ImageDraw.ImageDraw,
    y0: int,
    h_px: int,
    idx: int,
    sev_linha: str,
) -> None:
    w_px = scale_px(CARD_W)
    if sev_linha == "red":
        row_bg, div_cor, accent = TINT_RED[0], TINT_RED[1], SIGNAL_RED
    elif sev_linha == "amber":
        row_bg, div_cor, accent = TINT_AMBER[0], TINT_AMBER[1], SIGNAL_AMBER
    else:
        row_bg = BG_CANVAS if idx % 2 == 0 else BG_SURFACE
        div_cor, accent = BORDER_SUBTLE, None

    draw.rectangle([(0, y0), (w_px, y0 + h_px)], fill=row_bg)
    if accent is not None:
        draw.rectangle([(0, y0), (scale_px(ROW_ACCENT_W), y0 + h_px)], fill=accent)
    draw.line(
        [(0, y0 + h_px - SCALE), (w_px, y0 + h_px - SCALE)], fill=div_cor, width=SCALE
    )


def _desenhar_celula(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    cel_ctx: tuple[Mapping[str, Any], int, ColumnSpec, str, tuple[int, int]],
    fonts: dict[str, FontType],
) -> None:
    row, col_idx, col, sev_col, (y0, h_px) = cel_ctx
    is_num_or_id = _is_coluna_id(col.key) or col.align == "right"
    cor, font = _estilo_celula(sev_col, col_idx, col, is_num_or_id, fonts)
    val_fit = truncate_text(
        draw, _formatar_valor_visual(cfg, row, col.key), font, scale_px(col.width)
    )
    if val_fit:
        draw.text(
            (
                aligned_text_x(draw, val_fit, font, col),
                center_text_y(draw, val_fit, font, y0, h_px),
            ),
            val_fit,
            font=font,
            fill=cor,
        )


def _desenhar_linha_tabela(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[Mapping[str, Any], int, Sequence[ColumnSpec], tuple[int, int]],
    fonts: dict[str, FontType],
) -> None:
    row, idx, cols, y_bounds = row_ctx
    y0, h_px = scale_px(y_bounds[0]), scale_px(y_bounds[1])
    sev_linha, sev_celulas = _severidade_linha(row, cols)
    _desenhar_fundo_linha(draw, y0, h_px, idx, sev_linha)

    for col_idx, col in enumerate(cols):
        _desenhar_celula(
            cfg,
            draw,
            (row, col_idx, col, sev_celulas.get(col.key, "normal"), (y0, h_px)),
            fonts,
        )


def _formatar_valor_kpi(chave: str, valor: float) -> str:
    txt = _formatar_numero_pt(valor, casas=2)
    if chave == "sum:TOTAL_KG" or chave.startswith(
        ("sum:KG_", "sum:PREVISTO_", "sum:QTD_SUGERIDA_")
    ):
        return f"{txt} kg"
    if chave == "min:AUTONOMIA_HORAS" or chave.startswith("sum:HORAS_"):
        return f"{txt} h"
    if chave.startswith(("min:DIAS_", "max:DIAS_")):
        return f"{txt} d"
    return txt


def _formatar_resumo_kpis(kpis: Mapping[str, Any] | None) -> str:
    if not kpis:
        return ""
    partes: list[str] = []
    for chave, raw in kpis.items():
        if chave == "count" or raw is None:
            continue
        num = _extrair_numero(raw)
        if num is None:
            continue
        partes.append(_formatar_valor_kpi(chave, num))
        if len(partes) >= 2:
            break
    return " · ".join(partes)


def _montar_chrome_pagina(
    cfg: ConfigPromocao,
    n_page: int,
    page_info: tuple[int, int] | None,
    total_geral: int,
    kpis: Mapping[str, Any] | None = None,
) -> tuple[CardHeaderSpec, str, str]:
    modo_lbl = "Modo sombra" if cfg.modo == "sombra" else "Produção"
    item_word = "item" if total_geral == 1 else "itens"
    right_txt = (
        f"Pág. {page_info[0]}/{page_info[1]} · {n_page} de {total_geral} {item_word}"
        if page_info
        else f"{total_geral} {item_word}"
    )
    base_sub = f"{total_geral} {item_word} no alerta"
    resumo_kpis = _formatar_resumo_kpis(kpis)
    right_sub = f"{base_sub} · {resumo_kpis}" if resumo_kpis else base_sub
    header_spec = CardHeaderSpec(
        title=cfg.excecao.titulo_alerta if cfg.excecao else cfg.painel.titulo,
        subtitle=f"{cfg.nome} · {modo_lbl}",
        right_text=right_txt,
        accent=_resolver_cor_accent(cfg),
        right_sub=right_sub,
    )
    footer_left = f"{cfg.slug} · Exibindo {n_page} de {total_geral}"
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    footer_right = (
        f"Pág. {page_info[0]}/{page_info[1]} · {agora}" if page_info else agora
    )
    return header_spec, footer_left, footer_right


def _render_pagina_png(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    cfg: ConfigPromocao,
    page_rows: Sequence[Mapping[str, Any]],
    out_png: Path,
    page_info: tuple[int, int] | None,
    total_geral: int,
    kpis: Mapping[str, Any] | None = None,
) -> None:
    fonts = load_card_fonts()
    cols = _calcular_colunas_tabela(
        _colunas_card(cfg, page_rows),
        page_rows,
    )
    body_y = HEADER_H + SUBBAR_H + (COL_HEADER_H if cols else 0)
    row_h, total_h = whatsapp_safe_layout(
        CARD_W, body_y + FOOTER_H, len(page_rows), ROW_H
    )
    chrome = _montar_chrome_pagina(
        cfg, len(page_rows), page_info, total_geral, kpis=kpis
    )

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw_instrument_header(
            draw, chrome[0], fonts, CardBox(width=CARD_W, height=HEADER_H, pad=PAD)
        )
        draw_subbar(
            draw,
            chrome[0].subtitle,
            fonts["detalhe"],
            CardBox(width=CARD_W, height=SUBBAR_H, pad=PAD, y0=HEADER_H),
            right_text=chrome[0].right_sub,
        )
        if cols:
            draw_column_header(
                draw,
                cols,
                fonts["col_header"],
                CardBox(
                    width=CARD_W, height=COL_HEADER_H, pad=PAD, y0=HEADER_H + SUBBAR_H
                ),
            )
        for idx, row in enumerate(page_rows):
            _desenhar_linha_tabela(
                cfg, draw, (row, idx, cols, (body_y + idx * row_h, row_h)), fonts
            )
        draw_instrument_footer(
            draw,
            chrome[1],
            chrome[2],
            fonts["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
        )

    save_card_image_atomic(str(out_png), total_h, _draw, width=CARD_W, scale=SCALE)


def _extrair_chaves_pagina(
    rows: Sequence[Mapping[str, Any]], chave: tuple[str, ...]
) -> list[str]:
    ob_ids: list[str] = []
    for row in rows:
        valor = extrair_chave(row, chave)
        if not valor.replace("|", "").strip():
            raise ValueError(
                f"Linha sem chave valida para {chave} ao gerar cards_manifest.json."
            )
        ob_ids.append(valor)
    return ob_ids


def gerar_artefatos_whatsapp(
    cfg: ConfigPromocao,
    pendentes: Sequence[Mapping[str, Any]],
    pasta_trabalho: Path,
    kpis: Mapping[str, Any] | None = None,
) -> tuple[Path, Path, Path]:
    """Gera PNG(s) 2x, ``message.txt`` (página única) e ``cards_manifest.json`` na pasta."""
    if not pendentes:
        raise ValueError("gerar_artefatos_whatsapp exige ao menos uma linha pendente.")
    _extrair_chaves_pagina(pendentes, cfg.chave)
    cleanup_stale_page_images(str(pasta_trabalho))
    total_geral = len(pendentes)
    paginas = paginate_rows(
        [dict(r) for r in pendentes],
        lambda rows_pag, page_info, total_obs: _montar_legenda_bruta(
            cfg,
            rows_pag,
            page_info,
            total_obs if total_obs is not None else total_geral,
        ),
        per_page=MAX_OBS_PER_PAGE,
        max_chars=DEFAULT_MAX_MESSAGE_CHARS,
    )
    total_pags = len(paginas)
    if total_pags > 1:
        for legado in ("card.png", "message.txt"):
            with contextlib.suppress(FileNotFoundError):
                (pasta_trabalho / legado).unlink()
    manifest: list[dict[str, Any]] = []
    for idx, page_rows in enumerate(paginas, start=1):
        page_info = (idx, total_pags) if total_pags > 1 else None
        img_path = pasta_trabalho / (
            "card.png" if total_pags == 1 else f"card_{idx:02d}.png"
        )
        _render_pagina_png(cfg, page_rows, img_path, page_info, total_geral, kpis=kpis)
        legenda = _montar_legenda(cfg, page_rows, page_info, total_geral)
        if total_pags == 1:
            write_atomic_text(str(pasta_trabalho / "message.txt"), legenda)
        manifest.append(
            {
                "phase_key": f"{cfg.slug}_p{idx:02d}",
                "image_path": os.path.basename(str(img_path)),
                "caption": legenda,
                "ob_ids": _extrair_chaves_pagina(page_rows, cfg.chave),
            }
        )

    manifest_path = pasta_trabalho / "cards_manifest.json"
    write_atomic_text(
        str(manifest_path),
        json.dumps(manifest, ensure_ascii=False, indent=2),
    )
    return (
        pasta_trabalho / ("card.png" if total_pags == 1 else "card_01.png"),
        pasta_trabalho / "message.txt",
        manifest_path,
    )
