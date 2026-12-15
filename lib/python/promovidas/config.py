"""Carregamento e validacao de `promocao.json`."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final, Literal, cast

from .esquema_card import (
    ColunaCard,
    KpiCard,
    Ordenacao,
    RegraSeveridade,
    parse_colunas_card,
    parse_kpis_card,
    parse_ordenacao,
    parse_severidade,
    parse_template,
    rotulo_padrao,
)

ModoOperacao = Literal["sombra", "producao"]
OperadorFiltro = Literal["eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte"]
NaturezaAlerta = Literal["erro", "prazo", "acao"]
LayoutCard = Literal["padrao", "legado"]
TemaCard = Literal["dark", "light"]

_MODOS_VALIDOS: Final[frozenset[str]] = frozenset({"sombra", "producao"})
_NATUREZAS_VALIDAS: Final[frozenset[str]] = frozenset({"erro", "prazo", "acao"})
_LAYOUTS_VALIDOS: Final[frozenset[str]] = frozenset({"padrao", "legado"})
_TEMAS_VALIDOS: Final[frozenset[str]] = frozenset({"dark", "light"})
_TEMA_PARA_LAYOUT: Final[dict[str, LayoutCard]] = {
    "dark": "padrao",
    "light": "legado",
}
_LAYOUT_PARA_TEMA: Final[dict[str, TemaCard]] = {
    "padrao": "dark",
    "legado": "light",
}
_SLUG_RE: Final[re.Pattern[str]] = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SIGLA_RE: Final[re.Pattern[str]] = re.compile(r"^[A-Z]{2,4}-\d{2}$")
_DESTINOS_VALIDOS: Final[frozenset[str]] = frozenset({"whatsapp", "dashboard"})
_OPS_VALIDOS: Final[frozenset[str]] = frozenset(
    {"eq", "ne", "in", "not_in", "lt", "lte", "gt", "gte"}
)


@dataclass(frozen=True)
class CondicaoFiltro:
    """Predicado unitario sobre uma coluna de resultado SQL."""

    coluna: str
    op: OperadorFiltro
    valor: Any


@dataclass(frozen=True)
class ConfigPainel:
    """Configuracao de exibicao no Dashboard (/pcp)."""

    titulo: str
    kpis: tuple[str, ...]
    colunas: tuple[str, ...]


@dataclass(frozen=True)
class ConfigExcecao:  # pylint: disable=too-many-instance-attributes
    """Regra de excecao para disparo de alerta WhatsApp.

    Desde 12/12/2026 o card é só claro, a cor vem da ``natureza`` e o
    significado de cada coluna vem de ``colunas_card`` tipadas (ver
    ``esquema_card``). Nomes de coluna soltos (strings) seguem aceitos.
    """

    condicoes: tuple[CondicaoFiltro, ...]
    renotificar_apos_horas: float
    colunas_card: tuple[ColunaCard, ...]
    titulo_alerta: str
    destino_whatsapp_env: str = "AUTOMACAO_ALERT_WHATSAPP"
    client_id_whatsapp: str = "hub-global"
    coluna_unidade: str = "UM"
    itens_por_pagina: int | None = None
    sublinha_coluna: str | None = None
    natureza: NaturezaAlerta = "erro"
    verbo: str = "ALERTA"
    assunto: str = ""
    itens: tuple[str, str] = ("item", "itens")
    severidade: tuple[RegraSeveridade, ...] = ()
    ordenar_por: tuple[Ordenacao, ...] = ()
    kpis_card: tuple[KpiCard, ...] = ()
    legenda_destaque: str | None = None
    max_destaques: int = 3
    setor_destino: str | None = None
    tema: TemaCard = "dark"
    cor_header: str | None = None
    legenda_curta: bool = False
    colunas_unidade: tuple[str, ...] = ()
    layout: LayoutCard = "padrao"

    def __post_init__(self) -> None:
        normalizadas = tuple(
            (
                c
                if isinstance(c, ColunaCard)
                else ColunaCard(col=str(c), rotulo=rotulo_padrao(str(c)))
            )
            for c in self.colunas_card
        )
        object.__setattr__(self, "colunas_card", normalizadas)
        if not self.assunto:
            object.__setattr__(self, "assunto", self.titulo_alerta)
        layout = cast(
            LayoutCard,
            _validar_opcao(self.layout, _LAYOUTS_VALIDOS, "excecao.layout"),
        )
        tema = cast(
            TemaCard,
            _validar_opcao(self.tema, _TEMAS_VALIDOS, "excecao.tema"),
        )
        if layout == "legado" and tema == "dark":
            tema = "light"
        elif layout == "padrao" and tema == "light":
            layout = "legado"
        object.__setattr__(self, "layout", layout)
        object.__setattr__(self, "tema", tema)
        if not isinstance(self.legenda_curta, bool):
            raise ValueError("'excecao.legenda_curta' invalido: esperado booleano.")


@dataclass(frozen=True)
class ConfigPromocao:  # pylint: disable=too-many-instance-attributes
    """Contrato completo de uma consulta promovida (`promocao.json`)."""

    slug: str
    nome: str
    consulta: str
    modo: ModoOperacao
    chave: tuple[str, ...]
    destinos: tuple[str, ...]
    painel: ConfigPainel
    excecao: ConfigExcecao | None
    sigla: str = ""


def _texto_obrigatorio(dados: dict[str, Any], campo: str, origem: Path) -> str:
    valor = str(dados.get(campo) or "").strip()
    if not valor:
        raise ValueError(f"Campo obrigatorio '{campo}' ausente em {origem}.")
    return valor


def _parse_condicoes(raw: Any, origem: Path) -> tuple[CondicaoFiltro, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError(f"'excecao.condicoes' deve ser uma lista em {origem}.")
    condicoes: list[CondicaoFiltro] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError(f"Condicao invalida em {origem}: esperado objeto.")
        coluna = str(item.get("coluna") or "").strip()
        op = str(item.get("op") or "").strip()
        if not coluna or op not in _OPS_VALIDOS:
            raise ValueError(
                f"Condicao invalida (coluna='{coluna}', op='{op}') em {origem}."
            )
        valor = item.get("valor")
        if op in {"lt", "lte", "gt", "gte"}:
            if (
                isinstance(valor, bool)
                or not isinstance(valor, (int, float))
                or not math.isfinite(float(valor))
            ):
                raise ValueError(
                    f"Condicao '{coluna}' ({op}) exige 'valor' numerico finito em {origem}."
                )
        elif op in {"in", "not_in"} and (not isinstance(valor, list) or not valor):
            raise ValueError(
                f"Condicao '{coluna}' ({op}) exige 'valor' lista nao vazia em {origem}."
            )
        condicoes.append(
            CondicaoFiltro(
                coluna=coluna,
                op=cast(OperadorFiltro, op),
                valor=valor,
            )
        )
    return tuple(condicoes)


def _parse_renotificar_horas(horas_raw: Any, origem: Path) -> float:
    if isinstance(horas_raw, bool) or horas_raw is None:
        raise ValueError(
            f"'renotificar_apos_horas' invalido em {origem}: esperado numero >= 0."
        )
    try:
        horas = float(horas_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"'renotificar_apos_horas' invalido em {origem}.") from exc
    if not math.isfinite(horas) or horas < 0:
        raise ValueError(
            f"'renotificar_apos_horas' invalido (negativo ou nao finito) em {origem}."
        )
    return horas


def _parse_itens_por_pagina(itens_pag_raw: Any, origem: Path) -> int | None:
    if itens_pag_raw is None:
        return None
    if (
        isinstance(itens_pag_raw, bool)
        or not isinstance(itens_pag_raw, int)
        or itens_pag_raw < 1
    ):
        raise ValueError(
            f"'excecao.itens_por_pagina' invalido em {origem}: esperado inteiro >= 1."
        )
    return itens_pag_raw


def _texto_opcional(raw: Any, campo: str, origem: Path) -> str | None:
    if raw is None:
        return None
    if not isinstance(raw, str):
        raise ValueError(f"'{campo}' invalido em {origem}: esperado string.")
    return raw.strip() or None


def _parse_natureza(raw: Any, origem: Path) -> NaturezaAlerta:
    norm = str(raw or "erro").strip().lower()
    if norm not in _NATUREZAS_VALIDAS:
        raise ValueError(
            f"'excecao.natureza' invalido ('{raw}') em {origem}: use erro, prazo ou acao."
        )
    return cast(NaturezaAlerta, norm)


def _parse_itens(raw: Any, origem: Path) -> tuple[str, str]:
    if raw is None:
        return ("item", "itens")
    if (
        not isinstance(raw, list)
        or len(raw) != 2
        or not all(isinstance(x, str) and x.strip() for x in raw)
    ):
        raise ValueError(
            f"'excecao.itens' invalido em {origem}: esperado [singular, plural]."
        )
    return (raw[0].strip(), raw[1].strip())


def _parse_max_destaques(raw: Any, origem: Path) -> int:
    if raw is None:
        return 3
    if isinstance(raw, bool) or not isinstance(raw, int) or not 0 <= raw <= 3:
        raise ValueError(
            f"'excecao.max_destaques' invalido em {origem}: esperado inteiro de 0 a 3."
        )
    return raw


def _destino_e_cliente(raw: dict[str, Any], bruto: dict[str, Any]) -> tuple[str, str]:
    destino_env = (
        str(raw.get("destino_whatsapp_env") or "").strip()
        or str(bruto.get("destino_whatsapp_env") or "").strip()
        or "AUTOMACAO_ALERT_WHATSAPP"
    )
    client_id = (
        str(raw.get("client_id_whatsapp") or "").strip()
        or str(bruto.get("client_id_whatsapp") or "").strip()
        or "hub-global"
    )
    return destino_env, client_id


def _parse_bool(raw: Any, campo: str, origem: Path, *, padrao: bool = False) -> bool:
    if raw is None:
        return padrao
    if not isinstance(raw, bool):
        raise ValueError(f"'{campo}' invalido em {origem}: esperado booleano.")
    return raw


def _validar_opcao(
    raw: Any, validos: frozenset[str], campo: str, origem: Path | None = None
) -> str:
    onde = f" em {origem}" if origem is not None else ""
    opcoes = ", ".join(sorted(validos))
    if not isinstance(raw, str):
        raise ValueError(f"'{campo}' invalido{onde}: esperado ({opcoes}).")
    norm = raw.strip().lower()
    if norm not in validos:
        raise ValueError(f"'{campo}' invalido ('{raw}'){onde}: esperado ({opcoes}).")
    return norm


def _parse_layout_e_tema(
    raw: dict[str, Any], origem: Path
) -> tuple[LayoutCard, TemaCard]:
    layout_raw = raw.get("layout")
    tema_raw = raw.get("tema")
    layout = (
        cast(
            LayoutCard,
            _validar_opcao(layout_raw, _LAYOUTS_VALIDOS, "excecao.layout", origem),
        )
        if layout_raw is not None
        else None
    )
    tema = (
        cast(
            TemaCard,
            _validar_opcao(tema_raw, _TEMAS_VALIDOS, "excecao.tema", origem),
        )
        if tema_raw is not None
        else None
    )
    if layout is not None and tema is not None:
        if _TEMA_PARA_LAYOUT[tema] != layout:
            raise ValueError(
                f"Conflito entre 'excecao.layout' ('{layout}') e "
                f"'excecao.tema' ('{tema}') em {origem}."
            )
        return layout, tema
    if layout is not None:
        return layout, _LAYOUT_PARA_TEMA[layout]
    if tema is not None:
        return _TEMA_PARA_LAYOUT[tema], tema
    return "padrao", "dark"


def _parse_excecao(
    bruto: dict[str, Any], titulo_padrao: str, origem: Path
) -> ConfigExcecao | None:
    raw = bruto.get("excecao")
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"Campo 'excecao' deve ser um objeto em {origem}.")
    destino_env, client_id = _destino_e_cliente(raw, bruto)
    titulo = str(raw.get("titulo_alerta") or "").strip() or titulo_padrao
    layout, tema = _parse_layout_e_tema(raw, origem)
    return ConfigExcecao(
        condicoes=_parse_condicoes(raw.get("condicoes"), origem),
        renotificar_apos_horas=_parse_renotificar_horas(
            raw.get("renotificar_apos_horas", 24.0), origem
        ),
        colunas_card=parse_colunas_card(raw.get("colunas_card"), origem),
        titulo_alerta=titulo,
        destino_whatsapp_env=destino_env,
        client_id_whatsapp=client_id,
        coluna_unidade=str(raw.get("coluna_unidade") or "").strip() or "UM",
        itens_por_pagina=_parse_itens_por_pagina(raw.get("itens_por_pagina"), origem),
        sublinha_coluna=_texto_opcional(
            raw.get("sublinha_coluna"), "excecao.sublinha_coluna", origem
        ),
        natureza=_parse_natureza(raw.get("natureza"), origem),
        verbo=_texto_opcional(raw.get("verbo"), "excecao.verbo", origem) or "ALERTA",
        assunto=_texto_opcional(raw.get("assunto"), "excecao.assunto", origem)
        or titulo,
        itens=_parse_itens(raw.get("itens"), origem),
        severidade=parse_severidade(raw.get("severidade"), origem),
        ordenar_por=parse_ordenacao(raw.get("ordenar_por"), origem),
        kpis_card=parse_kpis_card(raw.get("kpis_card"), origem),
        legenda_destaque=parse_template(
            raw.get("legenda_destaque"), "excecao.legenda_destaque", origem
        ),
        max_destaques=_parse_max_destaques(raw.get("max_destaques"), origem),
        setor_destino=_texto_opcional(
            raw.get("setor_destino"), "excecao.setor_destino", origem
        ),
        tema=tema,
        cor_header=_texto_opcional(raw.get("cor_header"), "excecao.cor_header", origem),
        legenda_curta=_parse_bool(
            raw.get("legenda_curta"), "excecao.legenda_curta", origem
        ),
        colunas_unidade=_parse_lista_strings(
            raw.get("colunas_unidade"), "excecao.colunas_unidade", origem, padrao=[]
        ),
        layout=layout,
    )


def _parse_lista_strings(
    raw: Any, campo: str, origem: Path, *, padrao: list[str]
) -> tuple[str, ...]:
    valores = padrao if raw is None else raw
    if not isinstance(valores, list) or not all(
        isinstance(item, str) and item.strip() for item in valores
    ):
        raise ValueError(f"'{campo}' deve ser uma lista de strings em {origem}.")
    return tuple(item.strip() for item in valores)


def _parse_painel(bruto: dict[str, Any], origem: Path) -> ConfigPainel:
    painel_raw = bruto.get("painel")
    if not isinstance(painel_raw, dict):
        raise ValueError(f"Campo 'painel' obrigatorio em {origem}.")
    titulo = _texto_obrigatorio(painel_raw, "titulo", origem)
    kpis = _parse_lista_strings(
        painel_raw.get("kpis"), "painel.kpis", origem, padrao=["count"]
    )
    colunas = _parse_lista_strings(
        painel_raw.get("colunas"), "painel.colunas", origem, padrao=[]
    )
    return ConfigPainel(titulo=titulo, kpis=kpis, colunas=colunas)


def carregar_config(caminho: Path) -> ConfigPromocao:
    """Le e valida ``promocao.json``, devolvendo ``ConfigPromocao``."""
    bruto: Any = json.loads(caminho.read_text(encoding="utf-8-sig"))
    if not isinstance(bruto, dict):
        raise ValueError(f"Raiz de {caminho} deve ser um objeto JSON.")

    slug = _texto_obrigatorio(bruto, "slug", caminho)
    if not _SLUG_RE.match(slug):
        raise ValueError(
            f"'slug' invalido ('{slug}') em {caminho}: use apenas minusculas, digitos e hifens."
        )
    nome = _texto_obrigatorio(bruto, "nome", caminho)
    consulta = _texto_obrigatorio(bruto, "consulta", caminho)
    consulta_path = Path(consulta)
    if (
        consulta_path.is_absolute()
        or bool(consulta_path.drive)
        or bool(consulta_path.root)
        or ".." in consulta_path.parts
    ):
        raise ValueError(
            f"'consulta' deve ser caminho relativo dentro da pasta em {caminho}."
        )
    try:
        (caminho.parent / consulta_path).resolve().relative_to(caminho.parent.resolve())
    except ValueError as exc:
        raise ValueError(
            f"'consulta' deve permanecer contido na pasta em {caminho}."
        ) from exc

    modo = str(bruto.get("modo") or "sombra").strip().lower()
    if modo not in _MODOS_VALIDOS:
        raise ValueError(f"'modo' invalido ('{modo}') em {caminho}.")

    chave_raw = bruto.get("chave")
    if (
        not isinstance(chave_raw, list)
        or not chave_raw
        or not all(isinstance(c, str) and c.strip() for c in chave_raw)
    ):
        raise ValueError(
            f"'chave' deve listar ao menos uma coluna string valida em {caminho}."
        )
    chave = tuple(c.strip() for c in chave_raw)

    destinos_raw = bruto.get("destinos")
    if destinos_raw is None:
        destinos_raw = ["dashboard"]
    if (
        not isinstance(destinos_raw, list)
        or not destinos_raw
        or not all(isinstance(d, str) and d.strip() for d in destinos_raw)
    ):
        raise ValueError(f"'destinos' invalido em {caminho}: {destinos_raw}.")
    destinos = tuple(d.strip().lower() for d in destinos_raw)
    if any(d not in _DESTINOS_VALIDOS for d in destinos):
        raise ValueError(f"'destinos' invalido em {caminho}: {destinos_raw}.")

    painel = _parse_painel(bruto, caminho)
    sigla = str(bruto.get("sigla") or "").strip().upper()
    if sigla and not _SIGLA_RE.match(sigla):
        raise ValueError(f"'sigla' invalida ('{sigla}') em {caminho}: use CP-01.")
    return ConfigPromocao(
        slug=slug,
        nome=nome,
        consulta=consulta,
        modo=cast(ModoOperacao, modo),
        chave=chave,
        destinos=destinos,
        painel=painel,
        excecao=_parse_excecao(bruto, painel.titulo, caminho),
        sigla=sigla,
    )
