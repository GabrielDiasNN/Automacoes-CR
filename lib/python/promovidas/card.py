"""Renderizacao de cards PNG 2x em tabela industrial e manifesto paginado para WhatsApp."""

from __future__ import annotations

import contextlib
import json
import math
import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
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
    LIGHT_BG_CANVAS,
    LIGHT_BG_HEADER_BOX,
    LIGHT_BG_SECTION_TITLE,
    LIGHT_BORDER_GRID,
    LIGHT_BORDER_PANEL,
    LIGHT_SEV_AMBER_ACCENT,
    LIGHT_SEV_AMBER_PILL,
    LIGHT_SEV_AMBER_TEXT,
    LIGHT_SEV_RED_ACCENT,
    LIGHT_SEV_RED_PILL,
    LIGHT_SEV_RED_TEXT,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    LIGHT_TEXT_SECTION_TITLE,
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
    WHATSAPP_MAX_ASPECT,
    CardBox,
    CardHeaderSpec,
    ColumnSpec,
    FontType,
    PillSpec,
    aligned_text_x,
    center_text_y,
    contrast_text_colors,
    draw_column_header,
    draw_instrument_footer,
    draw_instrument_header,
    draw_light_footer,
    draw_light_rounded_header,
    draw_soft_pill,
    draw_subbar,
    load_card_fonts,
    sanitize_text,
    save_card_image_atomic,
    scale_px,
    text_width,
    truncate_message,
    truncate_text,
    whatsapp_safe_layout,
)
from PIL import ImageDraw

from .config import ConfigPromocao
from .regras import extrair_chave

CARD_W = 980
ROW_H = 42
LEGEND_H = 28
TABLE_COL_GAP = 12
MAX_CARD_COLS = 8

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
    "ESTOQUE_DISPONIVEL_KG": "Disponível (kg)",
    "PREVISTO_CONFIRMADO_KG": "Prev. (kg)",
    "ENTRADA_FUTURA_KG": "Entr. fut. (kg)",
    "ENTRADA_ATRASADA_KG": "Entr. atr. (kg)",
    "PRAZO_REPOSICAO_DIAS": "Prazo (d)",
    "CONSUMO_MEDIO_DIA_KG": "Cons./dia",
    "ST_FASE": "St. fase",
    "LOCALIZACAO_FISICA_WIP": "Localização WIP",
    "RITMO_REFERENCIA_KG_H": "Ritmo (kg/h)",
    "PROXIMO_TINGIMENTO": "Próx. ting.",
    "KG_OB_SEM_REC": "OBs (kg)",
    "KG_CARTEIRA_SEM_OB": "Cart. (kg)",
    "DEMANDA_OBS_KG": "Demanda (kg)",
    "FALTA_KG": "Falta (kg)",
    "HORARIO_FALTA": "Falta em",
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
        "ENTRADA_FUTURA_KG",
        "ENTRADA_ATRASADA_KG",
        "PRAZO_REPOSICAO_DIAS",
        "CONSUMO_MEDIO_DIA_KG",
        "RITMO_REFERENCIA_KG_H",
        "KG_OB_SEM_REC",
        "KG_CARTEIRA_SEM_OB",
        "DEMANDA_OBS_KG",
        "FALTA_KG",
    }
)
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?)?")
_SUBLINHA_CT_RE = re.compile(r"^(\S+)\s*·\s*(.+?)\s*\(([\d.,]+)\s*([A-Za-z%]+)\)$")
_MAX_SUBLINE_PAGE_H = 2200
_COMPACT_ROW_H = 34
_SUBLINE_ITEM_H = 18
_SUBLINE_PAD_T = 2
_SUBLINE_PAD_B = 4
_SUBLINE_BG: RGB = (22, 29, 38)
_CONECTOR_COR: RGB = (71, 85, 105)
_SUBLINE_CODE_COR: RGB = (203, 213, 225)

_LIGHT_PAD = 20
_LIGHT_PANEL_W = CARD_W - 2 * _LIGHT_PAD
_LIGHT_PANEL_PAD_X = 12
_LIGHT_HEADER_H = 64
_LIGHT_SECTION_GAP = 14
_LIGHT_SECTION_TITLE_H = 28
_LIGHT_TABLE_HEADER_H = 28
_LIGHT_FOOTER_H = 34

_LIGHT_SUBLINE_BG: RGB = (248, 250, 252)
_LIGHT_CONECTOR: RGB = (148, 163, 184)
_LIGHT_SUBLINE_CODE: RGB = (30, 41, 59)
_LIGHT_SUBLINE_DESC: RGB = (71, 85, 105)


@dataclass(frozen=True)
class _SublineStyle:
    bounds: tuple[int, int]
    bg: RGB
    accents: tuple[RGB, RGB]
    conector: RGB
    text_colors: tuple[RGB, RGB, RGB]


_DARK_SUBLINE_STYLE = _SublineStyle(
    bounds=(0, scale_px(CARD_W)),
    bg=_SUBLINE_BG,
    accents=(SIGNAL_RED, SIGNAL_AMBER),
    conector=_CONECTOR_COR,
    text_colors=(_SUBLINE_CODE_COR, TEXT_SECONDARY, TEXT_MAIN),
)

_LIGHT_SUBLINE_STYLE = _SublineStyle(
    bounds=(scale_px(_LIGHT_PAD), scale_px(_LIGHT_PANEL_W)),
    bg=_LIGHT_SUBLINE_BG,
    accents=(LIGHT_SEV_RED_ACCENT, LIGHT_SEV_AMBER_ACCENT),
    conector=_LIGHT_CONECTOR,
    text_colors=(_LIGHT_SUBLINE_CODE, _LIGHT_SUBLINE_DESC, _LIGHT_SUBLINE_CODE),
)


def _eh_tema_light(cfg: ConfigPromocao) -> bool:
    return bool(cfg.excecao and cfg.excecao.tema == "light")


def _resolver_cor_accent(cfg: ConfigPromocao) -> RGB:
    cor_hex = cfg.excecao.cor_header if cfg.excecao else None
    if cor_hex and re.fullmatch(r"#[0-9A-Fa-f]{6}", cor_hex):
        return (int(cor_hex[1:3], 16), int(cor_hex[3:5], 16), int(cor_hex[5:7], 16))
    if _eh_tema_light(cfg):
        return LIGHT_BG_HEADER_BOX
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
    if cfg.excecao and cfg.excecao.legenda_curta:
        linhas_curtas = (
            [p.strip() for p in cfg.excecao.legenda.splitlines() if p.strip()]
            if cfg.excecao.legenda
            else []
        )
        return titulo, linhas_curtas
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


def _formatar_rotulo_coluna(col: str, *, remover_unidade: bool = False) -> str:
    rotulo = (
        _ROTULOS_COLUNAS[col]
        if col in _ROTULOS_COLUNAS
        else col.replace("_", " ").strip().capitalize()
    )
    if remover_unidade:
        rotulo = re.sub(r"\s*\([^)]+\)$", "", rotulo)
    return rotulo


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


def _parse_data_iso(raw: str) -> datetime | None:
    txt = raw.strip()
    if not _ISO_DATE_RE.match(txt):
        return None
    try:
        return datetime.fromisoformat(txt)
    except ValueError:
        return None


def _formatar_dt_iso(dt: datetime) -> str:
    if dt.hour == 0 and dt.minute == 0 and dt.second == 0:
        return dt.strftime("%d/%m/%Y")
    return dt.strftime("%d/%m %H:%M")


def _formatar_data_iso(raw: str) -> str | None:
    dt = _parse_data_iso(raw)
    return _formatar_dt_iso(dt) if dt is not None else None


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


def _formatar_id_inteiro(raw: Any) -> str:
    if isinstance(raw, float) and raw.is_integer():
        return str(int(raw))
    if isinstance(raw, Decimal) and raw.is_finite() and raw == raw.to_integral_value():
        return str(int(raw))
    return sanitize_text(raw)


def _formatar_valor_visual(
    cfg: ConfigPromocao, row: Mapping[str, Any], col: str
) -> str:
    raw = row.get(col)
    if raw is None or _eh_nao_finito(raw):
        return "—"
    if _is_coluna_id(col):
        return _formatar_id_inteiro(raw)
    if isinstance(raw, str):
        data_fmt = _formatar_data_iso(raw)
        if data_fmt is not None:
            return data_fmt
    num = _extrair_numero(raw)
    if num is not None:
        return _formatar_numero_com_unidade(cfg, row, col, num)
    return _valor_card(cfg, row, col)


_PESO_ALINHAMENTO_FIXO: dict[str, tuple[float, str]] = {
    "HORARIO_FALTA": (1.1, "center"),
    "CD_REDUZIDO": (0.85, "left"),
}


def _peso_e_alinhamento(
    col: str, rows: Sequence[Mapping[str, Any]]
) -> tuple[float, str]:
    if col in _PESO_ALINHAMENTO_FIXO:
        return _PESO_ALINHAMENTO_FIXO[col]
    if col in _COLUNAS_TEXTO_LONGO:
        return (2.9, "left")
    if col in _COLUNAS_STATUS:
        return (1.15, "left")
    eh_num = _is_coluna_numerica(col, rows)
    if col in _COLUNAS_COMPACTAS:
        return (0.72, "right" if eh_num else "left")
    return (1.15, "right") if eh_num else (1.0, "left")


def _distribuir_larguras_colunas(
    pesos: list[tuple[float, str]], avail_w: int
) -> list[int]:
    n_cols = len(pesos)
    min_col_w = min(48, avail_w // n_cols)
    excedente = max(0, avail_w - min_col_w * n_cols)
    soma_pesos = sum(p[0] for p in pesos) or 1.0
    larguras = [
        min_col_w + int(excedente * (peso_align[0] / soma_pesos))
        for peso_align in pesos
    ]
    sobra = avail_w - sum(larguras)
    if sobra > 0:
        ordem_maior = sorted(range(n_cols), key=lambda i: pesos[i][0], reverse=True)
        for i in range(sobra):
            larguras[ordem_maior[i % n_cols]] += 1
    return larguras


def _calcular_colunas_tabela(
    cols: Sequence[str],
    rows: Sequence[Mapping[str, Any]],
    colunas_unidade: frozenset[str] = frozenset(),
    *,
    pad_x: int = PAD,
    total_w: int = CARD_W,
) -> tuple[ColumnSpec, ...]:
    visiveis = list(cols[:MAX_CARD_COLS])
    if not visiveis:
        return ()
    pesos = [_peso_e_alinhamento(c, rows) for c in visiveis]
    avail_w = max(0, total_w - 2 * pad_x - TABLE_COL_GAP * max(0, len(visiveis) - 1))
    larguras = _distribuir_larguras_colunas(pesos, avail_w)

    specs: list[ColumnSpec] = []
    cur_x = pad_x
    for col, peso_align, col_w in zip(visiveis, pesos, larguras, strict=True):
        specs.append(
            ColumnSpec(
                key=col,
                label=_formatar_rotulo_coluna(
                    col, remover_unidade=col in colunas_unidade
                ),
                x=cur_x,
                width=col_w,
                align=peso_align[1],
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


def _normalizar_numero_sublinha(raw: str) -> str:
    if "," in raw and "." in raw:
        if raw.rfind(",") > raw.rfind("."):
            return raw.replace(".", "").replace(",", ".")
        return raw.replace(",", "")
    if "," in raw:
        return raw.replace(",", ".")
    return raw


def _parse_sublinhas(
    cfg: ConfigPromocao, row: Mapping[str, Any]
) -> list[tuple[str, str, str]]:
    """Extrai itens de sublinha (codigo, descricao, valor_formatado) quando configurado."""
    col_sub = cfg.excecao.sublinha_coluna if cfg.excecao else None
    if not col_sub:
        return []
    raw = str(row.get(col_sub) or "").strip()
    if not raw:
        return []
    itens: list[tuple[str, str, str]] = []
    for parte in raw.split(";"):
        txt = parte.strip()
        if not txt:
            continue
        m = _SUBLINHA_CT_RE.match(txt)
        if m:
            cod = m.group(1)
            desc = m.group(2).strip()
            qtd_norm = _normalizar_numero_sublinha(m.group(3))
            unidade = m.group(4)
            num = _extrair_numero(qtd_norm)
            qtd_fmt = (
                f"{_formatar_numero_pt(num, casas=2, fixo=True)} {unidade}"
                if num is not None
                else f"{qtd_norm} {unidade}"
            )
            itens.append((cod, desc, qtd_fmt))
        else:
            itens.append(("", txt, ""))
    return itens


def _desenhar_conector_texto_sublinha(
    draw: ImageDraw.ImageDraw,
    col_spec: ColumnSpec,
    texto: str,
    geom_ctx: tuple[int, int],
    font_style: tuple[FontType, _SublineStyle],
) -> None:
    iy, sub_h_px = geom_ctx
    font_sub, style = font_style
    lx = scale_px(col_spec.x + 2)
    ly_mid = iy + sub_h_px // 2
    draw.line(
        [(lx, iy + scale_px(3)), (lx, ly_mid), (lx + scale_px(7), ly_mid)],
        fill=style.conector,
        width=1,
    )
    txt_fit = truncate_text(
        draw, texto, font_sub, scale_px(max(col_spec.width - 13, 20))
    )
    if txt_fit:
        draw.text(
            (lx + scale_px(11), center_text_y(draw, txt_fit, font_sub, iy, sub_h_px)),
            txt_fit,
            font=font_sub,
            fill=style.text_colors[0],
        )


def _desenhar_item_sublinha_3b(
    draw: ImageDraw.ImageDraw,
    item_ctx: tuple[tuple[str, str, str], int, int],
    cols_sub: tuple[ColumnSpec | None, ColumnSpec | None, ColumnSpec | None],
    font_sub: FontType,
    style: _SublineStyle,
) -> None:
    item, iy, sub_h_px = item_ctx
    if cols_sub[0] and cols_sub[1] is None:
        texto_fb = " · ".join(p for p in item if p)
        if texto_fb:
            _desenhar_conector_texto_sublinha(
                draw, cols_sub[0], texto_fb, (iy, sub_h_px), (font_sub, style)
            )
        return
    if cols_sub[0] and item[0]:
        _desenhar_conector_texto_sublinha(
            draw, cols_sub[0], item[0], (iy, sub_h_px), (font_sub, style)
        )
    if cols_sub[1] and item[1]:
        desc_fit = truncate_text(draw, item[1], font_sub, scale_px(cols_sub[1].width))
        draw.text(
            (
                scale_px(cols_sub[1].x),
                center_text_y(draw, desc_fit, font_sub, iy, sub_h_px),
            ),
            desc_fit,
            font=font_sub,
            fill=style.text_colors[1],
        )
    if cols_sub[2] and item[2]:
        kg_fit = truncate_text(draw, item[2], font_sub, scale_px(cols_sub[2].width))
        draw.text(
            (
                aligned_text_x(draw, kg_fit, font_sub, cols_sub[2]),
                center_text_y(draw, kg_fit, font_sub, iy, sub_h_px),
            ),
            kg_fit,
            font=font_sub,
            fill=style.text_colors[2],
        )


def _desenhar_sublinhas_3b(
    draw: ImageDraw.ImageDraw,
    sub_ctx: tuple[Sequence[ColumnSpec], Sequence[tuple[str, str, str]], int, str],
    fonts: dict[str, FontType],
    *,
    style: _SublineStyle = _DARK_SUBLINE_STYLE,
) -> None:
    """Desenha sub-linhas compactas no estilo 3B (conector em L e saldo alinhado a Disp.)."""
    cols, sub_itens, y_sub_ini, sev_linha = sub_ctx
    x_ini = style.bounds[0]
    sub_h_px = scale_px(_SUBLINE_ITEM_H)
    total_sub_px = scale_px(
        len(sub_itens) * _SUBLINE_ITEM_H + _SUBLINE_PAD_T + _SUBLINE_PAD_B
    )
    draw.rectangle(
        [(x_ini, y_sub_ini), (x_ini + style.bounds[1], y_sub_ini + total_sub_px)],
        fill=style.bg,
    )
    if sev_linha in ("red", "amber"):
        draw.rectangle(
            [
                (x_ini, y_sub_ini),
                (x_ini + scale_px(ROW_ACCENT_W), y_sub_ini + total_sub_px),
            ],
            fill=style.accents[0] if sev_linha == "red" else style.accents[1],
        )

    cols_sub = (
        cols[0] if cols else None,
        cols[1] if len(cols) > 1 else None,
        next(
            (c for c in cols if c.key == "ESTOQUE_DISPONIVEL_KG"),
            cols[3] if len(cols) > 3 else None,
        ),
    )
    for i, item in enumerate(sub_itens):
        _desenhar_item_sublinha_3b(
            draw,
            (item, y_sub_ini + scale_px(_SUBLINE_PAD_T) + i * sub_h_px, sub_h_px),
            cols_sub,
            fonts["footer"],
            style,
        )


def _desenhar_underline_disponivel(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    cel_info: tuple[Mapping[str, Any], ColumnSpec, int, RGB],
    fonts: dict[str, FontType],
) -> None:
    row, col, y_main_end, cor_conector = cel_info
    val_txt = _formatar_valor_visual(cfg, row, col.key)
    val_fit = truncate_text(
        draw, val_txt, fonts["secundaria_mono"], scale_px(col.width)
    )
    if val_fit:
        ux0 = aligned_text_x(draw, val_fit, fonts["secundaria_mono"], col)
        ux1 = scale_px(col.x + col.width)
        uy = y_main_end - scale_px(4)
        draw.line([(ux0, uy), (ux1, uy)], fill=cor_conector, width=1)


def _desenhar_celulas_tabela(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    loop_ctx: tuple[
        Mapping[str, Any], Sequence[ColumnSpec], dict[str, str], int, int, bool
    ],
    fonts: dict[str, FontType],
) -> None:
    row, cols, sev_celulas, y0, main_h_px, tem_sub = loop_ctx
    for col_idx, col in enumerate(cols):
        _desenhar_celula(
            cfg,
            draw,
            (row, col_idx, col, sev_celulas.get(col.key, "normal"), (y0, main_h_px)),
            fonts,
        )
        if tem_sub and col.key == "ESTOQUE_DISPONIVEL_KG":
            _desenhar_underline_disponivel(
                cfg, draw, (row, col, y0 + main_h_px, _CONECTOR_COR), fonts
            )


def _desenhar_linha_tabela(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[Mapping[str, Any], int, Sequence[ColumnSpec], tuple[int, int]],
    fonts: dict[str, FontType],
    *,
    sub_cfg: tuple[int | None, Sequence[tuple[str, str, str]]] = (None, ()),
) -> None:
    row, idx, cols, y_bounds = row_ctx
    y0 = scale_px(y_bounds[0])
    total_h_px = scale_px(y_bounds[1])
    main_h_px = scale_px(sub_cfg[0]) if sub_cfg[0] is not None else total_h_px
    sev_linha, sev_celulas = _severidade_linha(row, cols)
    _desenhar_fundo_linha(draw, y0, total_h_px, idx, sev_linha)
    _desenhar_celulas_tabela(
        cfg, draw, (row, cols, sev_celulas, y0, main_h_px, bool(sub_cfg[1])), fonts
    )
    if sub_cfg[1]:
        _desenhar_sublinhas_3b(
            draw, (cols, sub_cfg[1], y0 + main_h_px, sev_linha), fonts
        )
        div_cor = (
            TINT_RED[1]
            if sev_linha == "red"
            else TINT_AMBER[1] if sev_linha == "amber" else BORDER_SUBTLE
        )
        draw.line(
            [(0, y0 + total_h_px - SCALE), (scale_px(CARD_W), y0 + total_h_px - SCALE)],
            fill=div_cor,
            width=SCALE,
        )


_UNIDADES_KPI_EXATAS: dict[str, str] = {
    "TOTAL_KG": "kg",
    "AUTONOMIA_HORAS": "h",
    "QT_UPS_FILA": "UPs",
    "QT_ATRASADAS": "atras.",
    "PECAS_COM_RESTRICAO": "pçs",
    "QUANTIDADE": "un",
}


def _formatar_valor_kpi(chave: str, valor: float) -> str:
    txt = _formatar_numero_pt(valor, casas=2)
    col = chave.split(":", 1)[1] if ":" in chave else chave
    if col in _UNIDADES_KPI_EXATAS:
        return f"{txt} {_UNIDADES_KPI_EXATAS[col]}"
    if col.startswith(("KG_", "PREVISTO_", "QTD_SUGERIDA_", "FALTA_", "DEMANDA_")):
        return f"{txt} kg"
    if col.startswith("HORAS_"):
        return f"{txt} h"
    if col.startswith("DIAS_"):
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


def _resumo_subbar_alertas(rows: Sequence[Mapping[str, Any]]) -> str | None:
    """Resumo acionavel para tabelas com SITUACAO_ALERTA / FALTA_KG."""
    if not rows or not any("SITUACAO_ALERTA" in r for r in rows):
        return None
    crit = sum(
        1
        for r in rows
        if str(r.get("SITUACAO_ALERTA") or "").strip().upper() in {"CRITICO", "CRÍTICO"}
    )
    alerta = sum(
        1
        for r in rows
        if str(r.get("SITUACAO_ALERTA") or "").strip().upper() == "ALERTA"
    )
    partes: list[str] = []
    if crit:
        partes.append(f"{crit} crítico" if crit == 1 else f"{crit} críticos")
    if alerta:
        partes.append(f"{alerta} alerta" if alerta == 1 else f"{alerta} alertas")
    falta_total = sum(
        v
        for r in rows
        if (v := _extrair_numero(r.get("FALTA_KG"))) is not None and v > 0
    )
    if falta_total > 0:
        partes.append(f"Falta: {_formatar_numero_pt(falta_total, casas=1)} kg")
    horarios = sorted(
        (
            dt
            for r in rows
            if isinstance(r.get("HORARIO_FALTA"), str)
            and (dt := _parse_data_iso(r["HORARIO_FALTA"])) is not None
        ),
        key=lambda dt: dt.replace(tzinfo=None),
    )
    if horarios:
        partes.append(f"1ª falta: {_formatar_dt_iso(horarios[0])}")
    return " · ".join(partes) if partes else None


def _texto_subbar_chrome(
    total_geral: int,
    item_word: str,
    kpis: Mapping[str, Any] | None,
    summary_rows: Sequence[Mapping[str, Any]],
) -> str:
    resumo_alertas = _resumo_subbar_alertas(summary_rows)
    if resumo_alertas:
        return resumo_alertas
    base_sub = f"{total_geral} {item_word} no alerta"
    resumo_kpis = _formatar_resumo_kpis(kpis)
    return f"{base_sub} · {resumo_kpis}" if resumo_kpis else base_sub


def _titulo_e_subtitulo_chrome(cfg: ConfigPromocao) -> tuple[str, str]:
    modo_lbl = "Modo sombra" if cfg.modo == "sombra" else "Produção"
    title = cfg.excecao.titulo_alerta if cfg.excecao else cfg.painel.titulo
    subtitle = (
        modo_lbl
        if cfg.nome.strip().casefold() == title.strip().casefold()
        else f"{cfg.nome} · {modo_lbl}"
    )
    return title, subtitle


def _montar_chrome_pagina(
    cfg: ConfigPromocao,
    page_ctx: tuple[int, tuple[int, int] | None, int],
    *,
    kpis: Mapping[str, Any] | None = None,
    page_rows: Sequence[Mapping[str, Any]] = (),
    all_rows: Sequence[Mapping[str, Any]] | None = None,
) -> tuple[CardHeaderSpec, str, str]:
    n_page, page_info, total_geral = page_ctx
    item_word = "item" if total_geral == 1 else "itens"
    right_txt = (
        f"Pág. {page_info[0]}/{page_info[1]} · {n_page} de {total_geral} {item_word}"
        if page_info
        else f"{total_geral} {item_word}"
    )
    title, subtitle = _titulo_e_subtitulo_chrome(cfg)
    header_spec = CardHeaderSpec(
        title=title,
        subtitle=subtitle,
        right_text=right_txt,
        accent=_resolver_cor_accent(cfg),
        right_sub=_texto_subbar_chrome(
            total_geral,
            item_word,
            kpis,
            all_rows if all_rows is not None else page_rows,
        ),
    )
    agora = datetime.now().strftime("%d/%m/%Y %H:%M")
    footer_right = (
        f"Pág. {page_info[0]}/{page_info[1]} · {agora}" if page_info else agora
    )
    return header_spec, f"{cfg.slug} · Exibindo {n_page} de {total_geral}", footer_right


def _draw_light_panel_strip(
    draw: ImageDraw.ImageDraw,
    left_text: str,
    right_text: str,
    fonts: dict[str, FontType],
    panel_y: int,
) -> None:
    px, py = scale_px(_LIGHT_PAD), scale_px(panel_y)
    pw, sh = scale_px(_LIGHT_PANEL_W), scale_px(_LIGHT_SECTION_TITLE_H)
    pad_s = scale_px(_LIGHT_PANEL_PAD_X)
    draw.rectangle([(px, py), (px + pw, py + sh)], fill=LIGHT_BG_SECTION_TITLE)

    font_sec = fonts["col_header"]
    right_fit = (
        truncate_text(draw, right_text, font_sec, int(pw * 0.62)) if right_text else ""
    )
    right_w = text_width(draw, right_fit, font_sec) if right_fit else 0
    if right_fit:
        draw.text(
            (
                px + pw - pad_s - right_w,
                center_text_y(draw, right_fit, font_sec, py, sh),
            ),
            right_fit,
            font=font_sec,
            fill=LIGHT_TEXT_SECTION_TITLE,
        )
    left_max_w = pw - 2 * pad_s - (right_w + scale_px(TABLE_COL_GAP) if right_w else 0)
    left_fit = truncate_text(draw, left_text, font_sec, left_max_w)
    if left_fit:
        draw.text(
            (px + pad_s, center_text_y(draw, left_fit, font_sec, py, sh)),
            left_fit,
            font=font_sec,
            fill=LIGHT_TEXT_SECTION_TITLE,
        )


def _draw_light_table_header(
    draw: ImageDraw.ImageDraw,
    cols: Sequence[ColumnSpec],
    font: FontType,
    y_logic: int,
    header_color: RGB = LIGHT_BG_HEADER_BOX,
) -> None:
    px = scale_px(_LIGHT_PAD)
    py = scale_px(y_logic)
    pw = scale_px(_LIGHT_PANEL_W)
    th = scale_px(_LIGHT_TABLE_HEADER_H)
    header_fg, _ = contrast_text_colors(header_color)
    draw.rectangle([(px, py), (px + pw, py + th)], fill=header_color)
    for col in cols:
        label = truncate_text(draw, col.label, font, scale_px(col.width))
        if not label:
            continue
        draw.text(
            (
                aligned_text_x(draw, label, font, col),
                center_text_y(draw, label, font, py, th),
            ),
            label,
            font=font,
            fill=header_fg,
        )


def _severidade_celula_light(
    cfg: ConfigPromocao,
    row: Mapping[str, Any],
    col: ColumnSpec,
    sev_base: str,
    sev_linha: str,
) -> str:
    if col.key == "FALTA_KG":
        num = _extrair_numero(row.get("FALTA_KG"))
        if num is not None and num > 0:
            return sev_linha if sev_linha in ("red", "amber") else "red"
    if col.key == "HORARIO_FALTA" and _formatar_valor_visual(cfg, row, col.key) != "—":
        return sev_linha if sev_linha in ("red", "amber") else "amber"
    return sev_base


def _desenhar_pill_status_light(
    draw: ImageDraw.ImageDraw,
    col: ColumnSpec,
    val_raw: str,
    cel_box: tuple[str, int, int],
    pill_font: FontType,
) -> None:
    sev_col, y0, h_px = cel_box
    max_w = scale_px(col.width)
    val_fit = truncate_text(draw, val_raw, pill_font, max(0, max_w - scale_px(14)))
    if not val_fit:
        return
    pill_w = min(max_w, text_width(draw, val_fit, pill_font) + scale_px(14))
    pill_h = min(h_px - scale_px(8), scale_px(22))
    if col.align == "right":
        pill_x = scale_px(col.x + col.width) - pill_w
    elif col.align == "center":
        pill_x = scale_px(col.x) + (max_w - pill_w) // 2
    else:
        pill_x = scale_px(col.x)
    draw_soft_pill(
        draw,
        PillSpec(
            box=(pill_x, y0 + (h_px - pill_h) // 2, pill_w, pill_h),
            texto=val_fit,
            style=LIGHT_SEV_RED_PILL if sev_col == "red" else LIGHT_SEV_AMBER_PILL,
            radius=4,
        ),
        pill_font,
    )


def _estilo_celula_light(
    sev_col: str,
    col_idx: int,
    col: ColumnSpec,
    fonts: dict[str, FontType],
) -> tuple[RGB, FontType]:
    is_num_or_id = _is_coluna_id(col.key) or col.align == "right"
    if sev_col == "red":
        return LIGHT_SEV_RED_TEXT, (
            fonts["acao"] if is_num_or_id else fonts["text_bold"]
        )
    if sev_col == "amber":
        return LIGHT_SEV_AMBER_TEXT, (
            fonts["acao"] if is_num_or_id else fonts["text_bold"]
        )
    if col_idx == 0:
        return LIGHT_TEXT_PRIMARY, (fonts["ob"] if is_num_or_id else fonts["text_bold"])
    if is_num_or_id:
        return (
            LIGHT_TEXT_PRIMARY if col.align == "right" else LIGHT_TEXT_SECONDARY
        ), fonts["secundaria_mono"]
    return LIGHT_TEXT_PRIMARY, fonts["text"]


def _desenhar_celula_light(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    cel_ctx: tuple[Mapping[str, Any], int, ColumnSpec, str, str, tuple[int, int]],
    fonts: dict[str, FontType],
) -> None:
    row, col_idx, col, sev_base, sev_linha, y_span = cel_ctx
    sev_col = _severidade_celula_light(cfg, row, col, sev_base, sev_linha)
    val_raw = _formatar_valor_visual(cfg, row, col.key)

    if col.key in _COLUNAS_STATUS and sev_col in ("red", "amber"):
        _desenhar_pill_status_light(
            draw, col, val_raw, (sev_col, y_span[0], y_span[1]), fonts["col_header"]
        )
        return

    cor, font = _estilo_celula_light(sev_col, col_idx, col, fonts)
    val_fit = truncate_text(draw, val_raw, font, scale_px(col.width))
    if val_fit:
        draw.text(
            (
                aligned_text_x(draw, val_fit, font, col),
                center_text_y(draw, val_fit, font, y_span[0], y_span[1]),
            ),
            val_fit,
            font=font,
            fill=cor,
        )


def _desenhar_fundo_linha_light(
    draw: ImageDraw.ImageDraw,
    y0: int,
    total_h_px: int,
    main_h_px: int,
    sev_linha: str,
) -> None:
    px = scale_px(_LIGHT_PAD)
    pw = scale_px(_LIGHT_PANEL_W)
    draw.rectangle([(px, y0), (px + pw, y0 + total_h_px)], fill=LIGHT_BG_CANVAS)
    if sev_linha in ("red", "amber"):
        accent = LIGHT_SEV_RED_ACCENT if sev_linha == "red" else LIGHT_SEV_AMBER_ACCENT
        draw.rectangle(
            [(px, y0), (px + scale_px(ROW_ACCENT_W), y0 + main_h_px)], fill=accent
        )


def _desenhar_celulas_light(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    loop_ctx: tuple[
        Mapping[str, Any],
        Sequence[ColumnSpec],
        dict[str, str],
        str,
        tuple[int, int],
        bool,
    ],
    fonts: dict[str, FontType],
) -> None:
    row, cols, sev_celulas, sev_linha, (y0, main_h_px), tem_sub = loop_ctx
    for col_idx, col in enumerate(cols):
        _desenhar_celula_light(
            cfg,
            draw,
            (
                row,
                col_idx,
                col,
                sev_celulas.get(col.key, "normal"),
                sev_linha,
                (y0, main_h_px),
            ),
            fonts,
        )
        if tem_sub and col.key == "ESTOQUE_DISPONIVEL_KG":
            _desenhar_underline_disponivel(
                cfg, draw, (row, col, y0 + main_h_px, _LIGHT_CONECTOR), fonts
            )


def _desenhar_linha_tabela_light(
    cfg: ConfigPromocao,
    draw: ImageDraw.ImageDraw,
    row_ctx: tuple[Mapping[str, Any], Sequence[ColumnSpec], tuple[int, int]],
    fonts: dict[str, FontType],
    *,
    sub_cfg: tuple[int, Sequence[tuple[str, str, str]]],
) -> None:
    row, cols, y_bounds = row_ctx
    y0 = scale_px(y_bounds[0])
    total_h_px = scale_px(y_bounds[1])
    main_h_px = scale_px(sub_cfg[0])
    sev_linha, sev_celulas = _severidade_linha(row, cols)

    _desenhar_fundo_linha_light(draw, y0, total_h_px, main_h_px, sev_linha)
    _desenhar_celulas_light(
        cfg,
        draw,
        (row, cols, sev_celulas, sev_linha, (y0, main_h_px), bool(sub_cfg[1])),
        fonts,
    )
    if sub_cfg[1]:
        _desenhar_sublinhas_3b(
            draw,
            (cols, sub_cfg[1], y0 + main_h_px, sev_linha),
            fonts,
            style=_LIGHT_SUBLINE_STYLE,
        )
    draw.line(
        [
            (scale_px(_LIGHT_PAD), y0 + total_h_px - SCALE),
            (scale_px(_LIGHT_PAD + _LIGHT_PANEL_W), y0 + total_h_px - SCALE),
        ],
        fill=LIGHT_BORDER_GRID,
        width=SCALE,
    )


@dataclass(frozen=True)
class _GeometriaPagina:
    legend_h: int
    panel_y: int
    body_y: int
    main_h: int
    body_h: int
    total_h: int


@dataclass(frozen=True)
class _LayoutPagina:
    fonts: dict[str, FontType]
    cols: tuple[ColumnSpec, ...]
    legenda_txt: str
    geom: _GeometriaPagina
    sublinhas_por_row: list[list[tuple[str, str, str]]]
    alturas: list[int]
    chrome: tuple[CardHeaderSpec, str, str]


def _calcular_geometria_pagina(
    cfg: ConfigPromocao,
    page_rows: Sequence[Mapping[str, Any]],
    cols: tuple[ColumnSpec, ...],
    has_legenda: bool,
    *,
    light: bool,
) -> tuple[_GeometriaPagina, list[list[tuple[str, str, str]]], list[int]]:
    if light:
        legend_h = (_LIGHT_SECTION_GAP + LEGEND_H) if has_legenda else 0
        panel_y = _LIGHT_PAD + _LIGHT_HEADER_H + _LIGHT_SECTION_GAP
        body_y = (
            panel_y + _LIGHT_SECTION_TITLE_H + (_LIGHT_TABLE_HEADER_H if cols else 0)
        )
        fixed_h = body_y + legend_h + _LIGHT_SECTION_GAP + _LIGHT_FOOTER_H
    else:
        legend_h = LEGEND_H if has_legenda else 0
        panel_y = 0
        body_y = HEADER_H + SUBBAR_H + (COL_HEADER_H if cols else 0)
        fixed_h = body_y + legend_h + FOOTER_H

    sublinhas_por_row = [_parse_sublinhas(cfg, r) for r in page_rows]
    if cfg.excecao and cfg.excecao.sublinha_coluna:
        main_h = _COMPACT_ROW_H
        alturas = [
            main_h
            + (
                len(subs) * _SUBLINE_ITEM_H + _SUBLINE_PAD_T + _SUBLINE_PAD_B
                if subs
                else 0
            )
            for subs in sublinhas_por_row
        ]
        body_h = sum(alturas)
        total_h = max(fixed_h + body_h, math.ceil(CARD_W / WHATSAPP_MAX_ASPECT))
    else:
        main_h, total_h = whatsapp_safe_layout(CARD_W, fixed_h, len(page_rows), ROW_H)
        alturas = [main_h] * len(page_rows)
        body_h = sum(alturas)

    return (
        _GeometriaPagina(
            legend_h=legend_h,
            panel_y=panel_y,
            body_y=body_y,
            main_h=main_h,
            body_h=body_h,
            total_h=total_h,
        ),
        sublinhas_por_row,
        alturas,
    )


def _preparar_layout_pagina(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    cfg: ConfigPromocao,
    page_rows: Sequence[Mapping[str, Any]],
    page_info: tuple[int, int] | None,
    total_geral: int,
    kpis: Mapping[str, Any] | None,
    *,
    light: bool,
    all_rows: Sequence[Mapping[str, Any]] | None = None,
) -> _LayoutPagina:
    fonts = load_card_fonts()
    cols = _calcular_colunas_tabela(
        _colunas_card(cfg, page_rows),
        page_rows,
        colunas_unidade=(
            frozenset(cfg.excecao.colunas_unidade) if cfg.excecao else frozenset()
        ),
        pad_x=(_LIGHT_PAD + _LIGHT_PANEL_PAD_X) if light else PAD,
        total_w=CARD_W,
    )
    legenda_raw = (cfg.excecao.legenda or "").strip() if cfg.excecao else ""
    legenda_txt = " · ".join(p.strip() for p in legenda_raw.splitlines() if p.strip())
    geom, sublinhas_por_row, alturas = _calcular_geometria_pagina(
        cfg, page_rows, cols, bool(legenda_txt), light=light
    )
    chrome = _montar_chrome_pagina(
        cfg,
        (len(page_rows), page_info, total_geral),
        kpis=kpis,
        page_rows=page_rows,
        all_rows=all_rows,
    )
    return _LayoutPagina(
        fonts=fonts,
        cols=cols,
        legenda_txt=legenda_txt,
        geom=geom,
        sublinhas_por_row=sublinhas_por_row,
        alturas=alturas,
        chrome=chrome,
    )


def _render_pagina_png_light(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    cfg: ConfigPromocao,
    page_rows: Sequence[Mapping[str, Any]],
    out_png: Path,
    page_info: tuple[int, int] | None,
    total_geral: int,
    kpis: Mapping[str, Any] | None = None,
    *,
    all_rows: Sequence[Mapping[str, Any]] | None = None,
) -> None:
    layout = _preparar_layout_pagina(
        cfg, page_rows, page_info, total_geral, kpis, light=True, all_rows=all_rows
    )

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [(0, 0), (scale_px(CARD_W), scale_px(layout.geom.total_h))],
            fill=LIGHT_BG_CANVAS,
        )
        draw_light_rounded_header(
            draw,
            layout.chrome[0],
            layout.fonts,
            CardBox(
                width=CARD_W, height=_LIGHT_HEADER_H, pad=_LIGHT_PAD, y0=_LIGHT_PAD
            ),
        )
        _draw_light_panel_strip(
            draw,
            "Itens em alerta",
            layout.chrome[0].right_sub,
            layout.fonts,
            layout.geom.panel_y,
        )
        if layout.cols:
            _draw_light_table_header(
                draw,
                layout.cols,
                layout.fonts["col_header"],
                layout.geom.panel_y + _LIGHT_SECTION_TITLE_H,
                header_color=layout.chrome[0].accent,
            )
        cur_y = layout.geom.body_y
        for row, blk_h, subs in zip(
            page_rows, layout.alturas, layout.sublinhas_por_row, strict=True
        ):
            _desenhar_linha_tabela_light(
                cfg,
                draw,
                (row, layout.cols, (cur_y, blk_h)),
                layout.fonts,
                sub_cfg=(layout.geom.main_h, subs),
            )
            cur_y += blk_h

        draw.rectangle(
            [
                (scale_px(_LIGHT_PAD), scale_px(layout.geom.panel_y)),
                (scale_px(_LIGHT_PAD + _LIGHT_PANEL_W), scale_px(cur_y)),
            ],
            outline=LIGHT_BORDER_PANEL,
            width=SCALE,
        )

        if layout.legenda_txt:
            ly = scale_px(cur_y + _LIGHT_SECTION_GAP)
            lx = scale_px(_LIGHT_PAD)
            lw = scale_px(_LIGHT_PANEL_W)
            lh = scale_px(LEGEND_H)
            draw.rectangle(
                [(lx, ly), (lx + lw, ly + lh)],
                fill=LIGHT_BG_SECTION_TITLE,
                outline=LIGHT_BORDER_PANEL,
                width=SCALE,
            )
            leg_fit = truncate_text(
                draw,
                layout.legenda_txt,
                layout.fonts["footer"],
                lw - scale_px(2 * _LIGHT_PANEL_PAD_X),
            )
            if leg_fit:
                draw.text(
                    (
                        lx + scale_px(_LIGHT_PANEL_PAD_X),
                        center_text_y(draw, leg_fit, layout.fonts["footer"], ly, lh),
                    ),
                    leg_fit,
                    font=layout.fonts["footer"],
                    fill=LIGHT_TEXT_SECTION_TITLE,
                )

        draw_light_footer(
            draw,
            layout.chrome[1],
            layout.chrome[2],
            layout.fonts["footer"],
            CardBox(
                width=CARD_W,
                height=_LIGHT_FOOTER_H,
                pad=_LIGHT_PAD,
                y0=layout.geom.total_h - _LIGHT_FOOTER_H,
            ),
        )

    save_card_image_atomic(
        str(out_png),
        layout.geom.total_h,
        _draw,
        width=CARD_W,
        scale=SCALE,
        bg_color=LIGHT_BG_CANVAS,
    )


def _render_pagina_png(  # pylint: disable=too-many-arguments,too-many-positional-arguments
    cfg: ConfigPromocao,
    page_rows: Sequence[Mapping[str, Any]],
    out_png: Path,
    page_info: tuple[int, int] | None,
    total_geral: int,
    kpis: Mapping[str, Any] | None = None,
    *,
    all_rows: Sequence[Mapping[str, Any]] | None = None,
) -> None:
    if _eh_tema_light(cfg):
        _render_pagina_png_light(
            cfg,
            page_rows,
            out_png,
            page_info,
            total_geral,
            kpis=kpis,
            all_rows=all_rows,
        )
        return
    layout = _preparar_layout_pagina(
        cfg, page_rows, page_info, total_geral, kpis, light=False, all_rows=all_rows
    )

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw_instrument_header(
            draw,
            layout.chrome[0],
            layout.fonts,
            CardBox(width=CARD_W, height=HEADER_H, pad=PAD),
        )
        draw_subbar(
            draw,
            layout.chrome[0].subtitle,
            layout.fonts["detalhe"],
            CardBox(width=CARD_W, height=SUBBAR_H, pad=PAD, y0=HEADER_H),
            right_text=layout.chrome[0].right_sub,
        )
        if layout.cols:
            draw_column_header(
                draw,
                layout.cols,
                layout.fonts["col_header"],
                CardBox(
                    width=CARD_W, height=COL_HEADER_H, pad=PAD, y0=HEADER_H + SUBBAR_H
                ),
            )
        cur_y = layout.geom.body_y
        for idx, (row, blk_h, subs) in enumerate(
            zip(page_rows, layout.alturas, layout.sublinhas_por_row, strict=True)
        ):
            _desenhar_linha_tabela(
                cfg,
                draw,
                (row, idx, layout.cols, (cur_y, blk_h)),
                layout.fonts,
                sub_cfg=(layout.geom.main_h, subs),
            )
            cur_y += blk_h
        if layout.legenda_txt:
            draw_subbar(
                draw,
                layout.legenda_txt,
                layout.fonts["footer"],
                CardBox(
                    width=CARD_W,
                    height=LEGEND_H,
                    pad=PAD,
                    y0=layout.geom.total_h - FOOTER_H - LEGEND_H,
                ),
            )
        draw_instrument_footer(
            draw,
            layout.chrome[1],
            layout.chrome[2],
            layout.fonts["footer"],
            CardBox(
                width=CARD_W,
                height=FOOTER_H,
                pad=PAD,
                y0=layout.geom.total_h - FOOTER_H,
            ),
        )

    save_card_image_atomic(
        str(out_png), layout.geom.total_h, _draw, width=CARD_W, scale=SCALE
    )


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


def _limpar_legados_multipagina(pasta_trabalho: Path) -> None:
    for legado in ("card.png", "message.txt"):
        with contextlib.suppress(FileNotFoundError):
            (pasta_trabalho / legado).unlink()


def _dividir_pagina_por_altura(
    pagina: list[dict[str, Any]],
    alturas: Sequence[int],
    fixed_h: int,
    max_h: int,
) -> list[list[dict[str, Any]]]:
    partes: list[list[dict[str, Any]]] = []
    atual: list[dict[str, Any]] = []
    altura_atual = fixed_h
    for row, row_h in zip(pagina, alturas, strict=True):
        if atual and altura_atual + row_h > max_h:
            partes.append(atual)
            atual = [row]
            altura_atual = fixed_h + row_h
        else:
            atual.append(row)
            altura_atual += row_h
    if atual:
        partes.append(atual)
    return partes


def _paginar_por_altura_sublinhas(
    cfg: ConfigPromocao,
    paginas: list[list[dict[str, Any]]],
    *,
    max_h: int = _MAX_SUBLINE_PAGE_H,
) -> list[list[dict[str, Any]]]:
    if not (cfg.excecao and cfg.excecao.sublinha_coluna):
        return paginas
    light = _eh_tema_light(cfg)
    has_legenda = bool((cfg.excecao.legenda or "").strip())
    resultado: list[list[dict[str, Any]]] = []
    for pagina in paginas:
        col_specs = _calcular_colunas_tabela(
            _colunas_card(cfg, pagina),
            pagina,
            pad_x=(_LIGHT_PAD + _LIGHT_PANEL_PAD_X) if light else PAD,
            total_w=CARD_W,
        )
        geom, _, alturas = _calcular_geometria_pagina(
            cfg, pagina, col_specs, has_legenda, light=light
        )
        if geom.total_h <= max_h:
            resultado.append(pagina)
        else:
            resultado.extend(
                _dividir_pagina_por_altura(
                    pagina, alturas, geom.total_h - geom.body_h, max_h
                )
            )
    return resultado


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
    per_page = (
        cfg.excecao.itens_por_pagina
        if cfg.excecao and cfg.excecao.itens_por_pagina
        else MAX_OBS_PER_PAGE
    )
    paginas = paginate_rows(
        [dict(r) for r in pendentes],
        lambda rows_pag, page_info, total_obs: _montar_legenda_bruta(
            cfg,
            rows_pag,
            page_info,
            total_obs if total_obs is not None else total_geral,
        ),
        per_page=per_page,
        max_chars=DEFAULT_MAX_MESSAGE_CHARS,
    )
    paginas = _paginar_por_altura_sublinhas(cfg, paginas)
    total_pags = len(paginas)
    if total_pags > 1:
        _limpar_legados_multipagina(pasta_trabalho)
    manifest: list[dict[str, Any]] = []
    for idx, page_rows in enumerate(paginas, start=1):
        page_info = (idx, total_pags) if total_pags > 1 else None
        img_path = pasta_trabalho / (
            "card.png" if total_pags == 1 else f"card_{idx:02d}.png"
        )
        _render_pagina_png(
            cfg,
            page_rows,
            img_path,
            page_info,
            total_geral,
            kpis=kpis,
            all_rows=pendentes,
        )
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
