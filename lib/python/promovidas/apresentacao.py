"""O que o card e a legenda das consultas promovidas dizem (sem desenho).

Formata cada célula pelo tipo declarado da coluna, avalia a severidade
declarada, ordena os itens, separa as colunas de valor constante e monta o
``ResumoAlerta`` que alimenta o cabeçalho do card e a legenda.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final, cast

from card_render import fmt_pcs, sanitize_text
from card_resumo import (
    ResumoAlerta,
    fmt_data,
    fmt_dias,
    fmt_hora,
    fmt_horas,
    fmt_kg,
    fmt_moeda,
    fmt_numero,
    fmt_prazo_dias,
    fmt_quantidade,
    nota_sombra,
    parse_numero,
)

from .config import CondicaoFiltro, ConfigExcecao, ConfigPromocao
from .esquema_card import (
    PLACEHOLDER_RE,
    TIPOS_KPI,
    ColunaCard,
    TipoColuna,
    rotulo_padrao,
)
from .regras import avaliar_condicao, calcular_kpis

Severidade = str  # "vermelho" | "ambar" | ""

_PREFIXO_ORDEM_RE: Final[re.Pattern[str]] = re.compile(r"^\d+\s*[-.]\s*")
_HORA_RE: Final[re.Pattern[str]] = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_DATA_RE: Final[re.Pattern[str]] = re.compile(
    r"^\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}.*)?$"
)
_PESO_RANK: Final[dict[str, int]] = {"vermelho": 0, "ambar": 1, "": 2}


def inferir_tipo(col: ColunaCard, rows: Sequence[Mapping[str, Any]]) -> TipoColuna:
    """Tipo efetivo: o declarado, ou inferido do primeiro valor não vazio."""
    if col.tipo != "auto":
        return col.tipo
    for row in rows:
        valor = row.get(col.col)
        if valor is None or str(valor).strip() == "":
            continue
        if parse_numero(valor) is not None:
            return "numero"
        texto = str(valor).strip()
        if _HORA_RE.match(texto):
            return "hora"
        if _DATA_RE.match(texto):
            return "data"
        return "texto"
    return "texto"


def _fmt_id(valor: Any) -> str:
    if isinstance(valor, str):
        return sanitize_text(valor)
    if isinstance(valor, int) and not isinstance(valor, bool):
        return str(valor)
    if isinstance(valor, Decimal) and valor.is_finite():
        if valor == valor.to_integral_value():
            return str(int(valor))
        return fmt_numero(float(valor), 2)
    if isinstance(valor, float) and math.isfinite(valor):
        return str(int(valor)) if valor.is_integer() else fmt_numero(valor, 2)
    return sanitize_text(valor)


def _fmt_numerico(tipo: str, num: float, unidade: str) -> str:
    formatadores = {
        "kg": fmt_kg,
        "horas": fmt_horas,
        "dias": fmt_dias,
        "prazo_dias": fmt_prazo_dias,
        "moeda": fmt_moeda,
    }
    if tipo in formatadores:
        return formatadores[tipo](num)
    if tipo == "pecas":
        return fmt_pcs(int(round(num)))
    if tipo == "quantidade":
        return fmt_quantidade(num, unidade)
    return fmt_quantidade(num)


def formatar_valor(
    tipo: TipoColuna, valor: Any, row: Mapping[str, Any], coluna_unidade: str
) -> str:
    """Texto de uma célula pelo tipo da coluna; ``—`` para vazio."""
    if valor is None or str(valor).strip() == "":
        return "—"
    if tipo == "id":
        return _fmt_id(valor)
    if tipo == "data":
        return fmt_data(valor)
    if tipo == "hora":
        return fmt_hora(valor)
    num = parse_numero(valor)
    if num is not None and tipo not in ("texto", "status"):
        unidade = sanitize_text(row.get(coluna_unidade), default="").lower()
        return _fmt_numerico(tipo, num, unidade)
    texto = sanitize_text(valor)
    if tipo == "status":
        texto = _PREFIXO_ORDEM_RE.sub("", texto)
    return texto


@dataclass(frozen=True)
class ColunaEfetiva:
    """Coluna pronta para exibir: definição + tipo resolvido."""

    col: str
    rotulo: str
    tipo: TipoColuna
    peso: float | None


def colunas_efetivas(
    exc: ConfigExcecao, rows: Sequence[Mapping[str, Any]]
) -> list[ColunaEfetiva]:
    """Colunas declaradas com tipo resolvido; sem declaração, as do primeiro item."""
    declaradas = exc.colunas_card or tuple(
        ColunaCard(col=c, rotulo=rotulo_padrao(c)) for c in (rows[0] if rows else {})
    )
    return [
        ColunaEfetiva(c.col, c.rotulo, inferir_tipo(c, rows), c.peso)
        for c in declaradas
    ]


def severidade_linha(exc: ConfigExcecao, row: Mapping[str, Any]) -> Severidade:
    """``vermelho`` vence ``ambar``; sem regra que case, ``""``."""
    niveis = {
        regra.nivel
        for regra in exc.severidade
        if avaliar_condicao(
            row,
            CondicaoFiltro(coluna=regra.coluna, op=regra.op, valor=regra.valor),
        )
    }
    if "vermelho" in niveis:
        return "vermelho"
    return "ambar" if "ambar" in niveis else ""


def colunas_severas(exc: ConfigExcecao, row: Mapping[str, Any]) -> dict[str, str]:
    """Coluna → nível, para colorir a célula que disparou a regra."""
    marcadas: dict[str, str] = {}
    for regra in exc.severidade:
        cond = CondicaoFiltro(coluna=regra.coluna, op=regra.op, valor=regra.valor)
        if avaliar_condicao(row, cond) and marcadas.get(regra.coluna) != "vermelho":
            marcadas[regra.coluna] = regra.nivel
    return marcadas


class _TextoDesc:
    """Inverte a ordenação de texto em ``sort`` mantendo vazios no fim."""

    __slots__ = ("valor",)

    def __init__(self, valor: str) -> None:
        self.valor = valor

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, _TextoDesc):
            return NotImplemented
        return self.valor > other.valor

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _TextoDesc) and self.valor == other.valor


def _chave_ordem(valor: Any, desc: bool) -> tuple[int, float, Any]:
    num = parse_numero(valor)
    if num is not None:
        return (0, -num if desc else num, _TextoDesc("") if desc else "")
    texto = "" if valor is None else str(valor).strip()
    if not texto:
        return (2, 0.0, _TextoDesc("") if desc else "")
    m = _HORA_RE.match(texto)
    if m:
        hora, resto = texto.split(":", 1)
        texto = f"{int(hora):02d}:{resto}"
    return (1, 0.0, _TextoDesc(texto) if desc else texto)


def _chave_criterio(
    coluna: str, desc: bool
) -> Callable[[Mapping[str, Any]], tuple[int, float, Any]]:
    return lambda row: _chave_ordem(row.get(coluna), desc)


def ordenar_itens(
    exc: ConfigExcecao, rows: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """Severidade primeiro (vermelho, âmbar, neutro); depois ``ordenar_por``. Estável."""
    itens = [dict(r) for r in rows]
    for crit in reversed(exc.ordenar_por):
        itens.sort(key=_chave_criterio(crit.coluna, crit.desc))
    itens.sort(key=lambda r: _PESO_RANK[severidade_linha(exc, r)])
    return itens


_MIN_COLUNAS_TABELA: Final[int] = 2
_MAX_CONSTANTES_SUBTITULO: Final[int] = 3


def separar_constantes(
    colunas: Sequence[ColunaEfetiva],
    rows: Sequence[Mapping[str, Any]],
    coluna_unidade: str,
) -> tuple[list[ColunaEfetiva], list[str]]:
    """Coluna com o mesmo valor em todos os itens (≥ 2) sai da tabela para o subtítulo."""
    if len(rows) < 2 or len(colunas) <= _MIN_COLUNAS_TABELA:
        return list(colunas), []
    limite = min(len(colunas) - _MIN_COLUNAS_TABELA, _MAX_CONSTANTES_SUBTITULO)
    tabela: list[ColunaEfetiva] = []
    constantes: list[str] = []
    for col in colunas:
        if len(constantes) < limite and col.tipo != "id":
            valores = {
                formatar_valor(col.tipo, r.get(col.col), r, coluna_unidade)
                for r in rows
            }
            if len(valores) == 1:
                constantes.append(f"{col.rotulo}: {valores.pop()}")
                continue
        tabela.append(col)
    return tabela, constantes


@dataclass(frozen=True)
class KpiFormatado:
    texto: str
    manchete: bool


def formatar_kpis(
    cfg: ConfigPromocao, rows: Sequence[Mapping[str, Any]]
) -> list[KpiFormatado]:
    """KPIs do card, todos rotulados e sem corte (``Falta total 1.234 kg``).

    Só os declarados em ``excecao.kpis_card``: derivar de ``painel.kpis``
    somava unidades diferentes (o antigo ``143,50 un`` do atributo-4).
    """
    declarados = cfg.excecao.kpis_card if cfg.excecao else ()
    valores = calcular_kpis(rows, [k.agg for k in declarados])
    saida: list[KpiFormatado] = []
    for kpi in declarados:
        if kpi.tipo not in TIPOS_KPI:
            raise ValueError(f"KPI '{kpi.agg}' com tipo invalido ('{kpi.tipo}').")
        bruto = valores.get(kpi.agg)
        if bruto is None:
            continue
        valor = _fmt_numerico(kpi.tipo, float(bruto), "")
        rotulo = kpi.rotulo
        if "|" in rotulo:
            singular, plural = rotulo.split("|", 1)
            rotulo = singular if float(bruto) == 1 else plural
        if "{v}" in rotulo:
            texto = rotulo.replace("{v}", valor)
        else:
            texto = f"{rotulo} {valor}".strip() if rotulo else valor
        saida.append(KpiFormatado(texto=texto, manchete=kpi.manchete))
    return saida


def _renderizar_template(
    template: str,
    row: Mapping[str, Any],
    tipos: Mapping[str, TipoColuna],
    coluna_unidade: str,
) -> str:
    def _trocar(match: re.Match[str]) -> str:
        col = match.group(1)
        tipo = (
            cast(TipoColuna, match.group(2))
            if match.group(2)
            else tipos.get(col, "texto")
        )
        return formatar_valor(tipo, row.get(col), row, coluna_unidade)

    return PLACEHOLDER_RE.sub(_trocar, template).strip()


def destaque_item(
    exc: ConfigExcecao, row: Mapping[str, Any], colunas: Sequence[ColunaEfetiva]
) -> str:
    """Uma linha legível da legenda: molde declarado ou as 4 primeiras colunas."""
    tipos = {c.col: c.tipo for c in colunas}
    if exc.legenda_destaque:
        return _renderizar_template(
            exc.legenda_destaque, row, tipos, exc.coluna_unidade
        )
    partes = [
        formatar_valor(c.tipo, row.get(c.col), row, exc.coluna_unidade)
        for c in colunas[:4]
    ]
    return " · ".join(p for p in partes if p != "—")


def texto_novidades(novas: int | None, total: int) -> str:
    """``3 novas`` quando parte é nova; ``lembrete`` quando nada é novo."""
    if novas is None or novas >= total:
        return ""
    if novas <= 0:
        return "lembrete"
    return "1 nova" if novas == 1 else f"{novas} novas"


@dataclass(frozen=True)
class ContextoResumo:
    """Entradas do resumo de uma página."""

    todos: Sequence[Mapping[str, Any]]
    pagina: Sequence[Mapping[str, Any]]
    page_info: tuple[int, int] | None
    novas: int | None = None


def totais_alerta(cfg: ConfigPromocao, todos: Sequence[Mapping[str, Any]]) -> str:
    """``15 OBs · 3.443 kg``: contagem + KPIs marcados para a manchete."""
    exc = cfg.excecao
    singular, plural = exc.itens if exc else ("item", "itens")
    n = len(todos)
    partes = [f"{n} {singular if n == 1 else plural}"]
    partes.extend(k.texto for k in formatar_kpis(cfg, todos) if k.manchete)
    return " · ".join(partes)


def montar_resumo(cfg: ConfigPromocao, ctx: ContextoResumo) -> ResumoAlerta:
    """Resumo único da página: cabeçalho do card e legenda saem daqui."""
    exc = cfg.excecao
    if exc is None:
        raise ValueError(f"Consulta '{cfg.slug}' sem bloco 'excecao'.")
    colunas = colunas_efetivas(exc, ctx.todos)
    mostrar = list(ctx.pagina)[: exc.max_destaques]
    return ResumoAlerta(
        natureza=exc.natureza,
        verbo=exc.verbo,
        assunto=exc.assunto,
        totais=totais_alerta(cfg, ctx.todos),
        destaques=tuple(destaque_item(exc, r, colunas) for r in mostrar),
        restantes=len(ctx.pagina) - len(mostrar) if exc.max_destaques else 0,
        novidades=texto_novidades(ctx.novas, len(ctx.todos)),
        page_info=ctx.page_info,
        nota=nota_sombra(cfg.modo, exc.setor_destino),
    )
