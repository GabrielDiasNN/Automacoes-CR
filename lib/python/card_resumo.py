"""Resumo único de alerta (cabeçalho do card + legenda) e formatadores de valor.

Consenso de 12/12/2026 para o grupo de alertas: card e legenda saem do mesmo
``ResumoAlerta``, para que título, totais e números nunca divirjam entre a
imagem e o texto. Os formatadores daqui são a fonte única de número, prazo,
moeda e percentual nos cards das Consultas Promovidas, do MPT-09 e do OPC-08.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Final, Literal

from card_render import (
    EMOJI_ACAO,
    EMOJI_ERRO,
    EMOJI_PRAZO,
    NATUREZA_ACAO,
    NATUREZA_ERRO,
    NATUREZA_PRAZO,
    RGB,
    titulo_legenda,
)

Natureza = Literal["erro", "prazo", "acao"]
NATUREZAS: Final[frozenset[str]] = frozenset({"erro", "prazo", "acao"})

_COR_NATUREZA: Final[dict[str, RGB]] = {
    "erro": NATUREZA_ERRO,
    "prazo": NATUREZA_PRAZO,
    "acao": NATUREZA_ACAO,
}
_EMOJI_NATUREZA: Final[dict[str, str]] = {
    "erro": EMOJI_ERRO,
    "prazo": EMOJI_PRAZO,
    "acao": EMOJI_ACAO,
}
_NUM_TXT_RE: Final[re.Pattern[str]] = re.compile(r"^-?\d+(?:\.\d+)?$")
_HORA_RE: Final[re.Pattern[str]] = re.compile(r"^(\d{1,2}):(\d{2})(?::\d{2})?$")


def cor_natureza(natureza: str) -> RGB:
    """Cor do cabeçalho pela natureza (``erro`` vermelho, ``prazo`` laranja, ``acao`` azul)."""
    return _COR_NATUREZA.get(natureza, NATUREZA_ERRO)


def emoji_natureza(natureza: str) -> str:
    """Emoji da natureza, o mesmo que abre a legenda."""
    return _EMOJI_NATUREZA.get(natureza, EMOJI_ERRO)


def parse_numero(raw: Any) -> float | None:
    """Número finito a partir de int/float/Decimal ou texto ``-12.5``; senão ``None``."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float, Decimal)):
        try:
            val = float(raw)
        except (OverflowError, ValueError):
            return None
        return val if math.isfinite(val) else None
    if isinstance(raw, str) and _NUM_TXT_RE.match(raw.strip()):
        val = float(raw.strip())
        return val if math.isfinite(val) else None
    return None


def _arredondar(num: float, casas: int) -> Decimal:
    quantum = Decimal(1).scaleb(-casas)
    try:
        return Decimal(str(num)).quantize(quantum, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return Decimal(0)


def fmt_numero(num: float, casas: int = 0) -> str:
    """Número pt-BR com milhar e no máximo ``casas`` decimais, sem zeros à direita."""
    dec = _arredondar(num, casas)
    texto = f"{dec:,.{casas}f}" if casas else f"{dec:,.0f}"
    texto = texto.replace(",", "X").replace(".", ",").replace("X", ".")
    if casas and "," in texto:
        texto = texto.rstrip("0").rstrip(",")
    return "0" if texto in ("-0", "") else texto


def fmt_quantidade(num: float, unidade: str = "") -> str:
    """Quantidade com casas coerentes: inteiro a partir de 1.000, uma casa abaixo disso."""
    texto = fmt_numero(num, 0 if abs(num) >= 1000 else 1)
    return f"{texto} {unidade}" if unidade else texto


def fmt_kg(num: float) -> str:
    """``3.443 kg``, ``61 kg``, ``19,4 kg``."""
    return fmt_quantidade(num, "kg")


def fmt_horas(num: float) -> str:
    """``1,5 h``; a partir de 48 h acrescenta os dias (``357 h (~15 d)``)."""
    if abs(num) >= 48:
        return f"{fmt_numero(num)} h (~{fmt_numero(num / 24)} d)"
    return f"{fmt_numero(num, 1)} h"


def fmt_dias(num: float) -> str:
    """Dias inteiros: ``8 d``."""
    return f"{fmt_numero(num)} d"


def fmt_prazo_dias(num: float) -> str:
    """Dias até o prazo em palavras: ``31 d atraso``, ``hoje`` ou ``em 3 d``."""
    dias = int(_arredondar(num, 0))
    if dias < 0:
        return f"{-dias} d atraso"
    if dias == 0:
        return "hoje"
    return f"em {dias} d"


def fmt_moeda(num: float) -> str:
    """``R$ 1.234,50`` ou ``-R$ 1.234,50`` (sem ``-0,00``)."""
    dec = _arredondar(num, 2)
    if dec == 0:
        return "R$ 0,00"
    sinal = "-" if dec < 0 else ""
    texto = f"{abs(dec):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{sinal}R$ {texto}"


def fmt_pct(ratio: float) -> str:
    """Percentual inteiro; parcela positiva que arredondaria a zero vira ``<1%``."""
    if 0 < ratio < 0.005:
        return "<1%"
    return f"{int(_arredondar(ratio * 100, 0))}%"


def _parse_data(raw: Any) -> datetime | None:
    if isinstance(raw, datetime):
        return raw
    texto = str(raw or "").strip()
    if len(texto) == 8 and texto.isdigit():
        texto = f"{texto[:4]}-{texto[4:6]}-{texto[6:]}"
    try:
        return datetime.fromisoformat(texto) if texto else None
    except ValueError:
        return None


def fmt_data(raw: Any) -> str:
    """``dd/mm`` ou ``dd/mm hh:mm`` quando há hora; ``—`` se não for data."""
    dt = _parse_data(raw)
    if dt is None:
        return "—"
    if (dt.hour, dt.minute, dt.second) == (0, 0, 0):
        return dt.strftime("%d/%m")
    return dt.strftime("%d/%m %H:%M")


def fmt_hora(raw: Any) -> str:
    """``06:06`` a partir de ``06:06:00`` ou de data/hora ISO."""
    texto = str(raw or "").strip()
    m = _HORA_RE.match(texto)
    if m:
        return f"{int(m.group(1)):02d}:{m.group(2)}"
    dt = _parse_data(texto)
    return dt.strftime("%H:%M") if dt is not None else (texto or "—")


@dataclass(frozen=True)
class ResumoAlerta:  # pylint: disable=too-many-instance-attributes
    """O que o card e a legenda dizem, calculado uma vez por página.

    ``assunto`` é o objeto do alerta (``Ramas · OBs vencidas``); ``totais`` é a
    pílula do card e o fim da manchete (``15 OBs · 3.443 kg``); ``destaques``
    são as linhas da legenda já formatadas; ``restantes`` vira ``+N no card``.
    """

    natureza: str
    verbo: str
    assunto: str
    totais: str
    destaques: tuple[str, ...] = ()
    restantes: int = 0
    novidades: str = ""
    page_info: tuple[int, int] | None = None
    nota: str = ""

    @property
    def cor(self) -> RGB:
        return cor_natureza(self.natureza)

    @property
    def emoji(self) -> str:
        return emoji_natureza(self.natureza)

    def titulo_card(self) -> str:
        """Título do cabeçalho: ``VERBO · assunto``."""
        return f"{self.verbo} · {self.assunto}"

    def manchete(self) -> str:
        """1ª linha da legenda, no mesmo vocabulário do cabeçalho."""
        totais = f"{self.totais} · {self.novidades}" if self.novidades else self.totais
        return titulo_legenda(
            self.emoji, self.assunto, self.verbo, totais, self.page_info
        )

    def legenda(self) -> str:
        """Manchete + até N destaques + ``+N no card`` + nota opcional."""
        linhas = [self.manchete()]
        linhas.extend(f"• {d}" for d in self.destaques if d)
        if self.restantes > 0:
            linhas.append(f"_+{self.restantes} no card_")
        if self.nota:
            linhas.append(self.nota)
        return "\n".join(linhas) + "\n"


def nota_sombra(modo: str, setor_destino: str | None) -> str:
    """``_sombra → PCP_`` enquanto a automação valida no grupo piloto."""
    if modo != "sombra":
        return ""
    return f"_sombra → {setor_destino}_" if setor_destino else "_sombra_"
