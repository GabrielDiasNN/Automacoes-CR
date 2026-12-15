"""Leitura da observação da OB e normalização de nomes de defeito (MSQ-10).

A observação das OBs de 2ª qualidade é texto livre digitado no SGT, no formato
``N-DEFEITO [- N-DEFEITO ...] ->DESTINO``. Variações vistas em produção
(11/12/2026): ``9--FALHA DE AGULHA``, texto livre depois dos itens
(``- ABRIR NA FALHA``), ``\\r\\n`` e espaços de preenchimento no fim de cada
linha da tabela ``OBSERVACAO`` (64 caracteres por linha).

Nenhum acesso a Oracle aqui: só texto.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache

STOPWORDS: frozenset[str] = frozenset({"DE", "DA", "DO", "DAS", "DOS", "E"})
LARGURA_LINHA_OBSERVACAO = 64

# Itens separados por " - ", "+", ";", "," ou " E " antes da quantidade
# (ex.: "2-FALHA ELASTANO + 1-FALHA AGULHA", visto na OB 196935 em 11/12/2026).
_SEPARADOR_ITENS = re.compile(
    r"\s+-+\s*(?=\d)|(?<!\d)\s+-+\s+|\s*[+;,]\s*(?=\d)|\s+\+\s+|\s+E\s+(?=\d)",
    re.IGNORECASE,
)
_ITEM = re.compile(r"^\s*(\d+)\s*-+\s*(.+?)\s*$")
_NAO_ALFANUM = re.compile(r"[^A-Z0-9]+")


@dataclass(frozen=True)
class ItemPedido:
    """Um item da observação: quantidade de peças com um defeito."""

    quantidade: int
    rotulo: str
    chave: str


def _normalizar_chave(texto: str) -> str:
    sem_acento = (
        unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    )
    palavras = _NAO_ALFANUM.sub(" ", sem_acento.upper()).split()
    return " ".join(p for p in palavras if p not in STOPWORDS)


@lru_cache(maxsize=32)
def _compilar_equivalencias_itens(
    itens: tuple[tuple[str, str], ...],
) -> dict[str, str]:
    return {
        _normalizar_chave(origem): _normalizar_chave(destino)
        for origem, destino in itens
    }


def compilar_equivalencias(equivalencias: Mapping[str, str]) -> dict[str, str]:
    """Pré-compila em nível de módulo o mapa normalizado de equivalências."""
    return _compilar_equivalencias_itens(tuple(sorted(equivalencias.items())))


def normalizar_defeito(
    texto: str, equivalencias: Mapping[str, str] | None = None
) -> str:
    """Chave de comparação de um nome de defeito.

    Maiúsculas, sem acento, só letras e dígitos, sem as palavras de ligação de
    ``STOPWORDS``. ``FALHA ELASTANO`` e ``Falha de Elastano`` dão a mesma chave.
    Se a chave estiver em ``equivalencias`` (também normalizadas), devolve a
    chave do nome cadastrado equivalente.
    """
    chave = _normalizar_chave(texto)
    if equivalencias:
        return compilar_equivalencias(equivalencias).get(chave, chave)
    return chave


def juntar_linhas_observacao(linhas: Sequence[str]) -> str:
    """Une as linhas da tabela ``OBSERVACAO`` (ordem de ``UN_TEMP``) em um texto.

    Linha com quebra explícita (``\\r``/``\\n``) termina ali: o resto é
    preenchimento. Linha cheia (64 caracteres) sem quebra continua na seguinte,
    sem separador, porque o SGT corta o texto no meio da palavra.
    """
    partes: list[str] = []
    for linha in linhas:
        quebra = re.search(r"[\r\n]", linha)
        if quebra is not None:
            partes.append(linha[: quebra.start()].rstrip() + " ")
        elif len(linha) >= LARGURA_LINHA_OBSERVACAO:
            partes.append(linha)
        else:
            partes.append(linha.rstrip() + " ")
    return re.sub(r"\s+", " ", "".join(partes)).strip()


def parse_observacao(
    texto: str, equivalencias: Mapping[str, str] | None = None
) -> list[ItemPedido]:
    """Itens ``N-DEFEITO`` da observação, somados por defeito, na ordem em que aparecem.

    O destino depois de ``->`` e trechos sem quantidade (``ABRIR NA FALHA``)
    são ignorados. Observação sem nenhum item devolve lista vazia.
    """
    corpo = texto.split("->", 1)[0]
    itens: dict[str, ItemPedido] = {}
    for trecho in _SEPARADOR_ITENS.split(corpo):
        casou = _ITEM.match(trecho)
        if casou is None:
            continue
        quantidade = int(casou.group(1))
        rotulo = re.sub(r"\s+", " ", casou.group(2)).strip(" -")
        chave = normalizar_defeito(rotulo, equivalencias)
        if quantidade <= 0 or not chave:
            continue
        anterior = itens.get(chave)
        if anterior is None:
            itens[chave] = ItemPedido(quantidade, rotulo, chave)
        else:
            itens[chave] = ItemPedido(
                anterior.quantidade + quantidade, anterior.rotulo, chave
            )
    return list(itens.values())
