"""Esquema declarativo do card das consultas promovidas (`excecao` do `promocao.json`).

Consenso de 12/12/2026: o significado de cada coluna (rótulo, tipo de valor,
peso de largura), a severidade, a ordenação, os KPIs e o molde da legenda
ficam no JSON de cada consulta, e não em listas de nomes de coluna dentro do
motor genérico.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, cast

TipoColuna = Literal[
    "auto",
    "id",
    "texto",
    "status",
    "numero",
    "quantidade",
    "kg",
    "pecas",
    "horas",
    "dias",
    "prazo_dias",
    "moeda",
    "data",
    "hora",
]
NivelSeveridade = Literal["vermelho", "ambar"]
OperadorRegra = Literal["eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte"]

TIPOS_COLUNA: Final[frozenset[str]] = frozenset(
    {
        "auto",
        "id",
        "texto",
        "status",
        "numero",
        "quantidade",
        "kg",
        "pecas",
        "horas",
        "dias",
        "prazo_dias",
        "moeda",
        "data",
        "hora",
    }
)
TIPOS_NUMERICOS: Final[frozenset[str]] = frozenset(
    {"numero", "quantidade", "kg", "pecas", "horas", "dias", "prazo_dias", "moeda"}
)
TIPOS_KPI: Final[frozenset[str]] = frozenset(TIPOS_NUMERICOS - {"quantidade"})
_OPS: Final[frozenset[str]] = frozenset(
    {"eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte"}
)
_COL_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Z0-9_]+$")
PLACEHOLDER_RE: Final[re.Pattern[str]] = re.compile(r"\{([A-Z0-9_]+)(?:\|([^}]*))?\}")
_AGG_RE: Final[re.Pattern[str]] = re.compile(r"^(count|(sum|min|max):([A-Z0-9_]+))$")


@dataclass(frozen=True)
class ColunaCard:
    """Uma coluna do card: nome SQL, rótulo, tipo de valor e peso de largura."""

    col: str
    rotulo: str
    tipo: TipoColuna = "auto"
    peso: float | None = None


@dataclass(frozen=True)
class RegraSeveridade:
    """Linha fica ``vermelho``/``ambar`` quando ``coluna op valor`` é verdadeiro."""

    coluna: str
    op: OperadorRegra
    valor: Any
    nivel: NivelSeveridade


@dataclass(frozen=True)
class Ordenacao:
    """Critério de ordenação dos itens (antes da paginação e da legenda)."""

    coluna: str
    desc: bool = False


@dataclass(frozen=True)
class KpiCard:
    """KPI exibido no card: agregação (``count``, ``sum:COL``…), rótulo e tipo."""

    agg: str
    rotulo: str = ""
    tipo: TipoColuna = "numero"
    manchete: bool = False


def rotulo_padrao(col: str) -> str:
    """``DIAS_ATE_ENTREGA`` → ``Dias ate entrega`` (só quando o JSON não dá rótulo)."""
    return col.replace("_", " ").strip().capitalize()


def _texto(raw: Any) -> str:
    return str(raw or "").strip()


def _coluna_valida(col: str, campo: str, origem: Path) -> str:
    if not _COL_RE.match(col):
        raise ValueError(f"'{campo}' com coluna invalida ('{col}') em {origem}.")
    return col


def _tipo_valido(tipo: str, campo: str, origem: Path) -> TipoColuna:
    if tipo not in TIPOS_COLUNA:
        raise ValueError(f"'{campo}' com tipo invalido ('{tipo}') em {origem}.")
    return cast(TipoColuna, tipo)


def _tipo_kpi_valido(tipo: str, campo: str, origem: Path) -> TipoColuna:
    if tipo not in TIPOS_KPI:
        raise ValueError(f"'{campo}' com tipo invalido ('{tipo}') em {origem}.")
    return cast(TipoColuna, tipo)


def _parse_coluna(item: Any, origem: Path) -> ColunaCard:
    if isinstance(item, str):
        col = _coluna_valida(item.strip(), "excecao.colunas_card", origem)
        return ColunaCard(col=col, rotulo=rotulo_padrao(col))
    if not isinstance(item, dict):
        raise ValueError(f"'excecao.colunas_card' invalido em {origem}.")
    col = _coluna_valida(_texto(item.get("col")), "excecao.colunas_card", origem)
    peso_raw = item.get("peso")
    if peso_raw is not None and (
        isinstance(peso_raw, bool)
        or not isinstance(peso_raw, (int, float))
        or not 0 < float(peso_raw) <= 10
    ):
        raise ValueError(f"'peso' invalido na coluna '{col}' em {origem}.")
    return ColunaCard(
        col=col,
        rotulo=_texto(item.get("rotulo")) or rotulo_padrao(col),
        tipo=_tipo_valido(
            _texto(item.get("tipo")) or "auto", "excecao.colunas_card", origem
        ),
        peso=float(peso_raw) if peso_raw is not None else None,
    )


def parse_colunas_card(raw: Any, origem: Path) -> tuple[ColunaCard, ...]:
    """Aceita nomes (``"KG_OB"``) ou objetos (``{"col", "rotulo", "tipo", "peso"}``)."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"'excecao.colunas_card' deve ser lista em {origem}.")
    return tuple(_parse_coluna(item, origem) for item in raw)


def _valor_condicao(op: str, valor: Any, campo: str, origem: Path) -> Any:
    if op in {"lt", "lte", "gt", "gte"} and (
        isinstance(valor, bool)
        or not isinstance(valor, (int, float))
        or not math.isfinite(float(valor))
    ):
        raise ValueError(f"'{campo}' ({op}) exige valor numerico em {origem}.")
    if op in {"in", "not_in"} and (not isinstance(valor, list) or not valor):
        raise ValueError(f"'{campo}' ({op}) exige lista nao vazia em {origem}.")
    return valor


def parse_severidade(raw: Any, origem: Path) -> tuple[RegraSeveridade, ...]:
    """Regras ``{"coluna", "op", "valor", "nivel"}`` avaliadas na ordem (vermelho vence)."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"'excecao.severidade' deve ser lista em {origem}.")
    regras: list[RegraSeveridade] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"'excecao.severidade' invalido em {origem}.")
        op = _texto(item.get("op"))
        nivel = _texto(item.get("nivel"))
        if op not in _OPS or nivel not in ("vermelho", "ambar"):
            raise ValueError(f"'excecao.severidade' invalido (op/nivel) em {origem}.")
        regras.append(
            RegraSeveridade(
                coluna=_coluna_valida(
                    _texto(item.get("coluna")), "excecao.severidade", origem
                ),
                op=cast(OperadorRegra, op),
                valor=_valor_condicao(
                    op, item.get("valor"), "excecao.severidade", origem
                ),
                nivel=cast(NivelSeveridade, nivel),
            )
        )
    return tuple(regras)


def parse_ordenacao(raw: Any, origem: Path) -> tuple[Ordenacao, ...]:
    """``[{"coluna": "DIAS_ATE_EXPEDICAO", "desc": false}]``."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"'excecao.ordenar_por' deve ser lista em {origem}.")
    ordem: list[Ordenacao] = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("desc", False), bool):
            raise ValueError(f"'excecao.ordenar_por' invalido em {origem}.")
        ordem.append(
            Ordenacao(
                coluna=_coluna_valida(
                    _texto(item.get("coluna")), "excecao.ordenar_por", origem
                ),
                desc=bool(item.get("desc", False)),
            )
        )
    return tuple(ordem)


def parse_kpis_card(raw: Any, origem: Path) -> tuple[KpiCard, ...]:
    """``[{"agg": "sum:KG_OB", "rotulo": "", "tipo": "kg"}]`` (ordem = ordem no card)."""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"'excecao.kpis_card' deve ser lista em {origem}.")
    kpis: list[KpiCard] = []
    for item in raw:
        if (
            not isinstance(item, dict)
            or not _AGG_RE.match(_texto(item.get("agg")))
            or not isinstance(item.get("manchete", False), bool)
        ):
            raise ValueError(f"'excecao.kpis_card' invalido em {origem}.")
        kpis.append(
            KpiCard(
                agg=_texto(item.get("agg")),
                rotulo=_texto(item.get("rotulo")),
                tipo=_tipo_kpi_valido(
                    _texto(item.get("tipo")) or "numero", "excecao.kpis_card", origem
                ),
                manchete=bool(item.get("manchete", False)),
            )
        )
    return tuple(kpis)


def parse_template(raw: Any, campo: str, origem: Path) -> str | None:
    """Molde com ``{COLUNA}`` ou ``{COLUNA|tipo}``; tipo desconhecido reprova no load."""
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"'{campo}' deve ser texto nao vazio em {origem}.")
    for match in PLACEHOLDER_RE.finditer(raw):
        if match.group(2) is not None:
            _tipo_valido(match.group(2), campo, origem)
    return raw.strip()
