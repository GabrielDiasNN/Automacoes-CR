"""Regras de conferência da montagem de 2ª qualidade (MSQ-10).

Recebe as peças montadas de cada OB (já lidas do Oracle) e devolve só as OBs
com erro, com o que foi pedido, o que foi montado e as peças que não batem.

Regras (decididas com o usuário em 11/12/2026):
1. Peça de 2ª qualidade em OB cuja programação não termina em ``-S``.
2. Peça de 1ª qualidade em OB de programação ``-S``.
3. Em OB ``-S``, defeitos e quantidades montados iguais aos da observação.
   Peça de 2ª sem defeito registrado na revisão também é erro.
4. OB ``-S`` cuja observação não tem nenhum item ``N-DEFEITO`` legível.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from observacao import (
    ItemPedido,
    juntar_linhas_observacao,
    normalizar_defeito,
    parse_observacao,
)

# Separador das linhas de OBSERVACAO no LISTAGG do SQL (CHR(31)): o texto ja traz \r\n.
SEPARADOR_LINHAS_SQL = "\x1f"
QUALIDADE_PRIMEIRA = 1

ERRO_SEGUNDA_FORA_S = "2ª fora de -S"
ERRO_PRIMEIRA_EM_S = "1ª em -S"
ERRO_SEM_DEFEITO = "Sem defeito registrado"
ERRO_OBS_ILEGIVEL = "Observação ilegível"
ERRO_DEFEITO_DIVERGENTE = "Defeito divergente"


@dataclass(frozen=True)
class Peca:
    """Uma peça crua montada na OB."""

    id_peca: int
    qualidade: int
    defeito: str | None


@dataclass(frozen=True)
class OBMontada:  # pylint: disable=too-many-instance-attributes
    """OB montada com suas peças e dados de cabeçalho."""

    numero_ob: int
    programacoes: str
    programacao_s: bool
    artigo: str
    reduzido: int | None
    observacao: str
    pecas: tuple[Peca, ...]
    montada_em: str | None = None
    operador: str | None = None


@dataclass(frozen=True)
class LinhaMontado:
    """Linha da coluna "Montado": quantidade, rótulo e se bate com o pedido."""

    quantidade: int
    rotulo: str
    confere: bool
    falta: bool = False


@dataclass
class Divergencia:
    """OB com erro de montagem, pronta para o card."""

    ob: OBMontada
    erros: list[str] = field(default_factory=list)
    pedido: list[ItemPedido] = field(default_factory=list)
    montado: list[LinhaMontado] = field(default_factory=list)
    pecas_erradas: list[int] = field(default_factory=list)


def _rotulo_qtd(quantidade: int, singular: str, plural: str) -> str:
    return singular if quantidade == 1 else plural


def _conferir_fora_s(ob: OBMontada) -> Divergencia | None:
    """Regra 1: OB sem ``-S`` não pode ter peça de 2ª."""
    segundas = [p for p in ob.pecas if p.qualidade != QUALIDADE_PRIMEIRA]
    if not segundas:
        return None
    div = Divergencia(ob=ob, erros=[ERRO_SEGUNDA_FORA_S])
    por_defeito: dict[str, int] = {}
    for peca in segundas:
        rotulo = peca.defeito or "sem defeito registrado"
        por_defeito[rotulo] = por_defeito.get(rotulo, 0) + 1
    div.montado = [
        LinhaMontado(qtd, f"{rotulo} (peça de 2ª)", confere=False)
        for rotulo, qtd in por_defeito.items()
    ]
    div.pecas_erradas = sorted(p.id_peca for p in segundas)
    return div


def _agrupar_segundas(
    pecas: Iterable[Peca], equivalencias: Mapping[str, str]
) -> tuple[dict[str, list[Peca]], dict[str, str], list[Peca]]:
    """Peças de 2ª por chave de defeito, rótulo exibido por chave e as sem defeito."""
    grupos: dict[str, list[Peca]] = {}
    rotulos: dict[str, str] = {}
    sem_defeito: list[Peca] = []
    for peca in pecas:
        if not peca.defeito:
            sem_defeito.append(peca)
            continue
        chave = normalizar_defeito(peca.defeito, equivalencias)
        grupos.setdefault(chave, []).append(peca)
        rotulos.setdefault(chave, peca.defeito)
    return grupos, rotulos, sem_defeito


def _comparar_defeitos(
    div: Divergencia,
    grupos: dict[str, list[Peca]],
    rotulos: dict[str, str],
) -> bool:
    """Preenche a coluna "Montado" e devolve True se algum defeito/quantidade diverge."""
    pedidos = {item.chave: item for item in div.pedido}
    diverge = False
    for chave, pecas in grupos.items():
        ordenadas = sorted(pecas, key=lambda p: p.id_peca)
        esperado = pedidos[chave].quantidade if chave in pedidos else 0
        certas = min(len(ordenadas), esperado)
        if certas:
            div.montado.append(LinhaMontado(certas, rotulos[chave], confere=True))
        sobra = ordenadas[certas:]
        if sobra:
            diverge = True
            sufixo = "não pedida" if esperado == 0 else "a mais"
            div.montado.append(
                LinhaMontado(len(sobra), f"{rotulos[chave]} ({sufixo})", confere=False)
            )
            div.pecas_erradas.extend(p.id_peca for p in sobra)
    for chave, item in pedidos.items():
        falta = item.quantidade - len(grupos.get(chave, []))
        if falta > 0:
            diverge = True
            div.montado.append(
                LinhaMontado(falta, item.rotulo, confere=False, falta=True)
            )
    return diverge


def _conferir_s(ob: OBMontada, equivalencias: Mapping[str, str]) -> Divergencia | None:
    """Regras 2, 3 e 4 para OB de programação ``-S``."""
    div = Divergencia(ob=ob, pedido=parse_observacao(ob.observacao, equivalencias))
    primeiras = [p for p in ob.pecas if p.qualidade == QUALIDADE_PRIMEIRA]
    segundas = [p for p in ob.pecas if p.qualidade != QUALIDADE_PRIMEIRA]
    grupos, rotulos, sem_defeito = _agrupar_segundas(segundas, equivalencias)

    if not div.pedido:
        div.erros.append(ERRO_OBS_ILEGIVEL)
    elif _comparar_defeitos(div, grupos, rotulos):
        div.erros.append(ERRO_DEFEITO_DIVERGENTE)
    if not div.pedido:
        for chave, pecas in grupos.items():
            div.montado.append(LinhaMontado(len(pecas), rotulos[chave], confere=False))
    if sem_defeito:
        div.erros.append(ERRO_SEM_DEFEITO)
        div.montado.append(
            LinhaMontado(
                len(sem_defeito), "peça de 2ª sem defeito registrado", confere=False
            )
        )
        div.pecas_erradas.extend(p.id_peca for p in sem_defeito)
    if primeiras:
        div.erros.append(ERRO_PRIMEIRA_EM_S)
        div.montado.append(
            LinhaMontado(
                len(primeiras),
                _rotulo_qtd(
                    len(primeiras), "peça de 1ª qualidade", "peças de 1ª qualidade"
                ),
                confere=False,
            )
        )
        div.pecas_erradas.extend(p.id_peca for p in primeiras)
    if not div.erros:
        return None
    div.pecas_erradas = sorted(set(div.pecas_erradas))
    return div


def conferir(ob: OBMontada, equivalencias: Mapping[str, str]) -> Divergencia | None:
    """Confere uma OB montada. None quando está correta."""
    if ob.programacao_s:
        return _conferir_s(ob, equivalencias)
    return _conferir_fora_s(ob)


def _texto_ou_none(valor: object) -> str | None:
    texto = str(valor).strip() if valor is not None else ""
    return texto or None


def montar_obs(linhas: Iterable[Mapping[str, object]]) -> list[OBMontada]:
    """Agrupa as linhas por peça do SQL (uma por peça) em OBs."""
    cabecalhos: dict[int, Mapping[str, object]] = {}
    pecas: dict[int, list[Peca]] = {}
    for linha in linhas:
        numero = int(str(linha["NUMERO_OB"]))
        cabecalhos.setdefault(numero, linha)
        qualidade = linha.get("PADRAO_QUALIDADE_SIN")
        defeito = linha.get("DEFEITO")
        pecas.setdefault(numero, []).append(
            Peca(
                id_peca=int(str(linha["IDPECASPRODUTO"])),
                qualidade=(
                    int(str(qualidade)) if qualidade is not None else QUALIDADE_PRIMEIRA
                ),
                defeito=str(defeito).strip() or None if defeito is not None else None,
            )
        )
    resultado: list[OBMontada] = []
    for numero, cab in cabecalhos.items():
        reduzido = cab.get("CODIGO_REDUZIDO_CRU")
        observacao = cab.get("OBSERVACAO")
        resultado.append(
            OBMontada(
                numero_ob=numero,
                programacoes=str(cab.get("PROGRAMACOES") or "").strip(),
                programacao_s=str(cab.get("PROGRAMACAO_S")) == "1",
                artigo=str(cab.get("CODIGO_ARTIGO_CRU") or "").strip(),
                reduzido=int(str(reduzido)) if reduzido is not None else None,
                observacao=juntar_linhas_observacao(
                    str(observacao).split(SEPARADOR_LINHAS_SQL) if observacao else []
                ),
                pecas=tuple(pecas[numero]),
                montada_em=_texto_ou_none(cab.get("MONTADA_EM")),
                operador=_texto_ou_none(cab.get("OPERADOR")),
            )
        )
    return resultado
