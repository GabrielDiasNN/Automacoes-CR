# {
#   "version": "2.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Le msq_result.json e gera card(s) PNG 2x (bloco por OB com Pedido x Montado x Ajuste) e cards_manifest.json"
# }
"""Camada de apresentação da MSQ-10.

Layout B aprovado em 11/12/2026, alinhado ao sistema comum dos cards da Expedição
Tinturaria em 12/12/2026: cabeçalho vermelho com o verbo CORRIGIR, um bloco por OB
com selo do tipo de erro e selo "Nº AVISO" (que escurece com a repetição) e três
colunas — "Pedido na observação", "Montado" (o que confere em verde, o que diverge
em vermelho) e "Ajuste" (o que tirar e o que pôr) —, mais os números das peças erradas.
Até ``max_obs_por_card`` (``config.json``, padrão ``MAX_OBS_POR_CARD``) OBs por card; mais que isso vira lote paginado.
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from typing import Any

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)

# pylint: disable=wrong-import-position,import-error
import card_render as cr  # noqa: E402
from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from card_pagination import (  # noqa: E402
    DEFAULT_MAX_MESSAGE_CHARS,
    ArtifactTargets,
    PaginationConfig,
)
from card_render import (  # noqa: E402
    LIGHT_BG_CANVAS,
    LIGHT_BORDER_PANEL,
    LIGHT_SEV_AMBER_PILL,
    LIGHT_SEV_GREEN_TEXT,
    LIGHT_SEV_RED_ACCENT,
    LIGHT_SEV_RED_PILL,
    LIGHT_SEV_RED_TEXT,
    LIGHT_TEXT_MUTED,
    LIGHT_TEXT_PRIMARY,
    LIGHT_TEXT_SECONDARY,
    SCALE,
    CardBox,
    CardHeaderSpec,
    FontType,
    FormatMainConfig,
    PillSpec,
)
from PIL import ImageDraw  # noqa: E402

ensure_utf8_streams()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")
RESULT_FILE = os.path.join(SCRIPT_DIR, "msq_result.json")
MESSAGE_FILE = os.path.join(SCRIPT_DIR, "message.txt")
CARD_FILE = os.path.join(SCRIPT_DIR, "card.png")
CARDS_MANIFEST_FILE = os.path.join(SCRIPT_DIR, "cards_manifest.json")

log = make_logger("MSQ-FORMAT")

MAX_OBS_POR_CARD = 20
MAX_MESSAGE_CHARS = DEFAULT_MAX_MESSAGE_CHARS
CARD_W = 920
PAD = 20
HEADER_H = 64
SECTION_GAP = 12
FOOTER_H = 36
BLOCK_GAP = 10
BLOCK_PAD = 12
LINE_H = 20
LABEL_H = 18
ACCENT_W = 5
HEADER_ACCENT: cr.RGB = cr.NATUREZA_ERRO
SIGLA = "MSQ-10"
VERBO = "CORRIGIR"
TITULO = f"{VERBO} · Montagem 2ª qualidade"
SUFIXOS_TIRAR = (" (não pedida)", " (a mais)", " (peça de 2ª)")
ROTULOS_TIRAR_EXATOS = frozenset({"peça de 1ª qualidade", "peças de 1ª qualidade"})
AVISO_SOLIDO: cr.TintStyle = ((185, 28, 28), (153, 27, 27), (255, 255, 255))
ERROS_AMBAR = frozenset({"1ª em -S", "Observação ilegível"})


def _texto(valor: Any, padrao: str = "—") -> str:
    return cr.sanitize_text(valor, default=padrao)


fmt_artigo = cr.fmt_artigo


def fmt_pendente(valor: Any) -> str:
    """ISO → ``dd/mm HH:MM``; texto inválido volta como veio."""
    texto = _texto(valor, "")
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m %H:%M")
    except ValueError:
        return texto or "—"


def fmt_itens(itens: list[dict[str, Any]]) -> list[str]:
    """``[{qtd, rotulo}]`` → ``["3 FALHA ELASTANO", ...]``."""
    return [f"{int(i.get('qtd') or 0)} {_texto(i.get('rotulo'))}" for i in itens]


def fmt_pecas(pecas: list[Any]) -> str:
    """Números das peças erradas separados por vírgula."""
    return ", ".join(str(p) for p in pecas)


def fmt_operador(valor: Any) -> str:
    """Formata o nome do operador em caixa mista preservando preposições."""
    texto = _texto(valor, "")
    if not texto:
        return ""
    preposicoes = frozenset({"da", "de", "do", "das", "dos", "e"})
    partes = texto.lower().split()
    return " ".join(
        p if (idx > 0 and p in preposicoes) else p.capitalize()
        for idx, p in enumerate(partes)
    )


def _montado_presente(row: dict[str, Any]) -> list[dict[str, Any]]:
    """O que está de fato na OB: o "faltando" vai para a coluna Ajuste."""
    return [i for i in row.get("MONTADO") or [] if not i.get("falta")]


def linhas_ajuste(row: dict[str, Any]) -> list[str]:
    """O que corrigir: ``tirar`` o que sobra ou não pertence à OB, ``pôr`` o que falta."""
    tirar: list[str] = []
    por: list[str] = []
    for item in row.get("MONTADO") or []:
        qtd = int(item.get("qtd") or 0)
        rotulo = _texto(item.get("rotulo"))
        if item.get("falta"):
            por.append(f"pôr {qtd} {rotulo}")
            continue
        if item.get("confere"):
            continue
        if rotulo in ROTULOS_TIRAR_EXATOS:
            tirar.append(f"tirar {qtd} {rotulo}")
            continue
        for sufixo in SUFIXOS_TIRAR:
            if rotulo.endswith(sufixo):
                base = rotulo[: -len(sufixo)]
                if sufixo == " (peça de 2ª)" and base == "sem defeito registrado":
                    especie = "peça de 2ª" if qtd == 1 else "peças de 2ª"
                    tirar.append(f"tirar {qtd} {especie}")
                else:
                    tirar.append(f"tirar {qtd} {base}")
                break
    return tirar + por


def _linhas_bloco(row: dict[str, Any]) -> int:
    return max(
        len(row.get("PEDIDO") or []),
        len(_montado_presente(row)),
        len(linhas_ajuste(row)),
        1,
    )


def altura_bloco(row: dict[str, Any]) -> int:
    """Altura lógica (1x) do bloco de uma OB."""
    extras = 1 if (row.get("PECAS_ERRADAS") or row.get("OPERADOR")) else 0
    return (
        2 * BLOCK_PAD
        + LINE_H  # linha da OB
        + LINE_H  # programação · montada · pendente desde
        + LABEL_H  # rótulos das colunas
        + _linhas_bloco(row) * LINE_H
        + extras * LINE_H
    )


def estilo_aviso(aviso_n: int) -> cr.TintStyle:
    """Selo do aviso escurece com a repetição: 1º neutro, 2º vermelho claro, 3º+ sólido."""
    if aviso_n >= 3:
        return AVISO_SOLIDO
    if aviso_n == 2:
        return LIGHT_SEV_RED_PILL
    return cr.TINT_GHOST_LIGHT


def _estilo_erro(erro: str) -> cr.TintStyle:
    return LIGHT_SEV_AMBER_PILL if erro in ERROS_AMBAR else LIGHT_SEV_RED_PILL


def _desenhar_selos(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    direita: int,
    y: int,
    fonte: FontType,
) -> int:
    """Selos da direita para a esquerda (aviso por último, na ponta); devolve o x mais à esquerda."""
    aviso_n = int(row.get("AVISO_N") or 1)
    selos = [(e, _estilo_erro(e)) for e in row.get("ERROS") or []]
    selos.append((f"{aviso_n}º AVISO", estilo_aviso(aviso_n)))
    x = direita
    for texto, estilo in reversed(selos):
        largura = cr.text_width(draw, texto, fonte) + cr.scale_px(14)
        x -= largura
        cr.draw_soft_pill(
            draw,
            PillSpec(
                box=(x, y, largura, cr.scale_px(20)),
                texto=texto,
                style=estilo,
                radius=4,
            ),
            fonte,
        )
        x -= cr.scale_px(6)
    return x


def _desenhar_coluna(
    draw: ImageDraw.ImageDraw,
    titulo: str,
    linhas: list[tuple[str, cr.RGB]],
    origem: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    x, y, largura = origem
    draw.text((x, y), titulo, font=fontes["detalhe"], fill=LIGHT_TEXT_MUTED)
    y += cr.scale_px(LABEL_H)
    for texto, cor in linhas:
        ajustado = cr.truncate_text(draw, texto, fontes["text"], largura)
        if ajustado:
            draw.text((x, y), ajustado, font=fontes["text"], fill=cor)
        y += cr.scale_px(LINE_H)


def _linhas_pedido(row: dict[str, Any]) -> list[tuple[str, cr.RGB]]:
    pedido = [(t, LIGHT_TEXT_PRIMARY) for t in fmt_itens(row.get("PEDIDO") or [])]
    if pedido:
        return pedido
    if not row.get("PROGRAMACAO_S"):
        return [("— (programação sem -S)", LIGHT_TEXT_SECONDARY)]
    return [("— (sem itens legíveis)", LIGHT_SEV_RED_TEXT)]


def _linhas_montado(row: dict[str, Any]) -> list[tuple[str, cr.RGB]]:
    linhas: list[tuple[str, cr.RGB]] = []
    for item in _montado_presente(row):
        cor = LIGHT_SEV_GREEN_TEXT if item.get("confere") else LIGHT_SEV_RED_TEXT
        linhas.append(
            (f"{int(item.get('qtd') or 0)} {_texto(item.get('rotulo'))}", cor)
        )
    return linhas or [("—", LIGHT_TEXT_SECONDARY)]


def _linhas_ajuste(row: dict[str, Any]) -> list[tuple[str, cr.RGB]]:
    ajuste = linhas_ajuste(row)
    if ajuste:
        return [(t, LIGHT_TEXT_PRIMARY) for t in ajuste]
    erros = row.get("ERROS") or []
    if "Sem defeito registrado" in erros and "Observação ilegível" not in erros:
        return [("registrar defeito da peça", LIGHT_TEXT_SECONDARY)]
    return [("revisar observação", LIGHT_TEXT_SECONDARY)]


def _desenhar_moldura(draw: ImageDraw.ImageDraw, y_logico: int, altura: int) -> None:
    x0, x1 = cr.scale_px(PAD), cr.scale_px(CARD_W - PAD)
    y0, y1 = cr.scale_px(y_logico), cr.scale_px(y_logico + altura)
    draw.rounded_rectangle(
        [(x0, y0), (x1, y1)],
        radius=cr.scale_px(6),
        fill=LIGHT_BG_CANVAS,
        outline=LIGHT_BORDER_PANEL,
        width=SCALE,
    )
    draw.rectangle(
        [(x0, y0), (x0 + cr.scale_px(ACCENT_W), y1)], fill=LIGHT_SEV_RED_ACCENT
    )


def _desenhar_linha_ob(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    limites: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    """Linha 1: OB + pílula Art·Red (como OFST/ORB); selos de erro e aviso à direita.

    Linha 2: programação · montada · pendente desde.
    """
    esquerda, direita, y = limites
    limite_selos = _desenhar_selos(draw, row, direita, y, fontes["tag"])
    ob_txt = f"OB {_texto(row.get('NUMERO_OB'))}"
    draw.text((esquerda, y), ob_txt, font=fontes["ob"], fill=LIGHT_TEXT_PRIMARY)
    x_pill = esquerda + cr.text_width(draw, ob_txt, fontes["ob"]) + cr.scale_px(8)
    art_red = cr.truncate_text(
        draw,
        f"Art. {fmt_artigo(row.get('CODIGO_ARTIGO_CRU'))} · "
        f"Red. {_texto(row.get('CODIGO_REDUZIDO_CRU'))}",
        fontes["secundaria_mono"],
        max(0, limite_selos - x_pill - cr.scale_px(20)),
    )
    if art_red:
        cr.draw_soft_pill(
            draw,
            PillSpec(
                box=(
                    x_pill,
                    y + cr.scale_px(1),
                    cr.text_width(draw, art_red, fontes["secundaria_mono"])
                    + cr.scale_px(12),
                    cr.scale_px(19),
                ),
                texto=art_red,
                style=cr.TINT_BLUE_LIGHT,
                radius=4,
            ),
            fontes["secundaria_mono"],
        )
    partes = [f"prog. {_texto(row.get('PROGRAMACOES'))}"]
    if row.get("MONTADA_EM"):
        partes.append(f"montada {fmt_pendente(row.get('MONTADA_EM'))}")
    partes.append(f"pendente desde {fmt_pendente(row.get('PENDENTE_DESDE'))}")
    detalhe = cr.truncate_text(
        draw, " · ".join(partes), fontes["secundaria"], direita - esquerda
    )
    if detalhe:
        draw.text(
            (esquerda, y + cr.scale_px(LINE_H + 2)),
            detalhe,
            font=fontes["secundaria"],
            fill=LIGHT_TEXT_SECONDARY,
        )


def _desenhar_rodape_bloco(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    limites: tuple[int, int, int],
    fontes: dict[str, FontType],
) -> None:
    """Números das peças erradas (esquerda) e operador da montagem (direita)."""
    esquerda, direita, y = limites
    pecas = row.get("PECAS_ERRADAS") or []
    operador = fmt_operador(row.get("OPERADOR"))
    largura_op = 0
    if operador:
        op_txt = cr.truncate_text(
            draw,
            f"Montado por: {operador}",
            fontes["secundaria"],
            (direita - esquerda) // 2 if pecas else (direita - esquerda),
        )
        if op_txt:
            largura_op = cr.text_width(draw, op_txt, fontes["secundaria"])
            draw.text(
                (direita - largura_op, y),
                op_txt,
                font=fontes["secundaria"],
                fill=LIGHT_TEXT_SECONDARY,
            )
    if not pecas:
        return
    folga = cr.scale_px(16) if largura_op else 0
    texto = cr.truncate_text(
        draw,
        f"Peças erradas: {fmt_pecas(pecas)}",
        fontes["secundaria_mono"],
        max(0, direita - esquerda - largura_op - folga),
    )
    if texto:
        draw.text(
            (esquerda, y),
            texto,
            font=fontes["secundaria_mono"],
            fill=LIGHT_SEV_RED_TEXT,
        )


def _desenhar_bloco(
    draw: ImageDraw.ImageDraw,
    row: dict[str, Any],
    y_logico: int,
    fontes: dict[str, FontType],
) -> None:
    """Bloco de uma OB no layout B."""
    _desenhar_moldura(draw, y_logico, altura_bloco(row))
    esquerda = cr.scale_px(PAD + ACCENT_W + 12)
    direita = cr.scale_px(CARD_W - PAD - 12)
    y = cr.scale_px(y_logico + BLOCK_PAD)
    _desenhar_linha_ob(draw, row, (esquerda, direita, y), fontes)
    y += cr.scale_px(2 * LINE_H + 4)
    largura = direita - esquerda
    x_montado = esquerda + largura * 30 // 100
    x_ajuste = esquerda + largura * 64 // 100
    folga = cr.scale_px(12)
    _desenhar_coluna(
        draw,
        "Pedido na observação",
        _linhas_pedido(row),
        (esquerda, y, x_montado - esquerda - folga),
        fontes,
    )
    _desenhar_coluna(
        draw,
        "Montado",
        _linhas_montado(row),
        (x_montado, y, x_ajuste - x_montado - folga),
        fontes,
    )
    _desenhar_coluna(
        draw, "Ajuste", _linhas_ajuste(row), (x_ajuste, y, direita - x_ajuste), fontes
    )
    y += cr.scale_px(LABEL_H + _linhas_bloco(row) * LINE_H)
    _desenhar_rodape_bloco(draw, row, (esquerda, direita, y), fontes)


def _pecas_erradas(rows: list[dict[str, Any]]) -> int:
    return sum(len(r.get("PECAS_ERRADAS") or []) for r in rows)


def _totais(
    rows: list[dict[str, Any]], page_info: tuple[int, int] | None, total: int | None
) -> str:
    pecas = _pecas_erradas(rows)
    complemento = f"{pecas} {'pç errada' if pecas == 1 else 'pçs erradas'}"
    return cr.totais_cabecalho(len(rows), total, complemento, page_info is not None)


def _header(
    rows: list[dict[str, Any]], page_info: tuple[int, int] | None, total: int | None
) -> CardHeaderSpec:
    geral = total if total is not None else len(rows)
    return CardHeaderSpec(
        title=TITULO,
        subtitle=f"{SIGLA} · {cr.fmt_obs(geral)} com erro de montagem · o aviso repete até a OB ficar certa",
        right_text=_totais(rows, page_info, total),
        accent=HEADER_ACCENT,
    )


def _fontes() -> dict[str, FontType]:
    fontes = cr.load_card_fonts()
    fontes["tag"] = cr.load_font(cr.scale_px(10.5), bold=True, mono=True)
    return fontes


def altura_card(rows: list[dict[str, Any]]) -> int:
    """Altura lógica total, respeitando o aspecto mínimo do WhatsApp."""
    corpo = sum(altura_bloco(r) for r in rows) + BLOCK_GAP * max(len(rows) - 1, 0)
    natural = PAD + HEADER_H + SECTION_GAP + corpo + SECTION_GAP + FOOTER_H
    _, total = cr.whatsapp_safe_layout(CARD_W, natural, 0, 0)
    return total


def build_card_image(
    payload: dict[str, Any],
    out_path: str = CARD_FILE,
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
) -> None:
    """Gera o card PNG 2x da página de forma atômica."""
    rows: list[dict[str, Any]] = payload.get("rows", [])
    total_h = altura_card(rows)
    fontes = _fontes()
    header = _header(rows, page_info, total_batch_obs)
    rodape = cr.rodape_tecnico(SIGLA, page_info)

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        draw.rectangle(
            [(0, 0), (cr.scale_px(CARD_W), cr.scale_px(total_h))], fill=LIGHT_BG_CANVAS
        )
        cr.draw_light_rounded_header(
            draw,
            header,
            fontes,
            CardBox(width=CARD_W, height=HEADER_H, pad=PAD, y0=PAD),
        )
        y = PAD + HEADER_H + SECTION_GAP
        for row in rows:
            _desenhar_bloco(draw, row, y, fontes)
            y += altura_bloco(row) + BLOCK_GAP
        cr.draw_light_footer(
            draw,
            rodape[0],
            rodape[1],
            fontes["footer"],
            CardBox(width=CARD_W, height=FOOTER_H, pad=PAD, y0=total_h - FOOTER_H),
        )

    cr.save_card_image_atomic(
        out_path, total_h, _draw, width=CARD_W, scale=SCALE, bg_color=LIGHT_BG_CANVAS
    )


def linha_legenda(row: dict[str, Any]) -> str:
    """Uma linha curta por OB na legenda: número e horário da montagem.

    O detalhe (pedido x montado, peças, aviso) fica no card; a legenda serve
    para achar a OB na busca do WhatsApp (decisão do usuário em 11/12/2026).
    """
    ob = f"OB {_texto(row.get('NUMERO_OB'))}"
    if not row.get("MONTADA_EM"):
        return ob
    return f"{ob} · montada {fmt_pendente(row.get('MONTADA_EM'))}"


def build_message(
    payload: dict[str, Any],
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,  # noqa: ARG001
) -> str:
    """Legenda do card: título limpo (sem sigla/totais) e uma linha por OB."""
    del total_batch_obs  # mantido p/ contrato de paginação
    rows: list[dict[str, Any]] = payload.get("rows", [])
    titulo = f"{cr.EMOJI_ERRO} *{TITULO}*"
    if page_info:
        titulo += f" _(pág. {page_info[0]}/{page_info[1]})_"
    return "\n".join([titulo, ""] + [linha_legenda(r) for r in rows])


def ler_max_obs_por_card(config_path: str | os.PathLike[str] | None = None) -> int:
    """Lê ``max_obs_por_card`` de ``config.json`` (int >= 1), com fallback para ``MAX_OBS_POR_CARD``."""
    caminho = CONFIG_FILE if config_path is None else str(config_path)
    try:
        with open(caminho, encoding="utf-8-sig") as f:
            dados: Any = json.load(f)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        log(
            f"Falha ao ler {os.path.basename(caminho)} ({exc}); "
            f"usando padrão MAX_OBS_POR_CARD={MAX_OBS_POR_CARD}.",
            "WARN",
        )
        return MAX_OBS_POR_CARD

    if not isinstance(dados, dict):
        log(
            f"{os.path.basename(caminho)} deve ser um objeto JSON; "
            f"usando padrão MAX_OBS_POR_CARD={MAX_OBS_POR_CARD}.",
            "WARN",
        )
        return MAX_OBS_POR_CARD

    valor = dados.get("max_obs_por_card")
    if valor is None:
        return MAX_OBS_POR_CARD
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        log(
            f"max_obs_por_card inválido ({valor!r}); "
            f"usando padrão MAX_OBS_POR_CARD={MAX_OBS_POR_CARD}.",
            "WARN",
        )
        return MAX_OBS_POR_CARD
    return valor


def main() -> None:
    """Lê o resultado e grava card(s), legenda e manifesto."""
    per_page = ler_max_obs_por_card(CONFIG_FILE)
    cr.run_format_main(
        FormatMainConfig(
            result_file=RESULT_FILE,
            targets=ArtifactTargets(
                card_file=CARD_FILE,
                message_file=MESSAGE_FILE,
                manifest_file=cr.resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE),
            ),
            pagination=PaginationConfig(per_page=per_page, max_chars=MAX_MESSAGE_CHARS),
            render_caption=lambda p, pi, tot: build_message(
                p, page_info=pi, total_batch_obs=tot
            ),
            render_image=lambda p, out_png, pi, tot: build_card_image(
                p, out_png, page_info=pi, total_batch_obs=tot
            ),
            log_fn=log,
        )
    )


if __name__ == "__main__":
    main()
