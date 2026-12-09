# {
#   "version": "1.0.0",
#   "description": "Geracao de legendas WhatsApp da OPC-08 para Filiais e Clientes"
# }
"""Camada de legendas executivas WhatsApp da OPC-08 (Filiais e Clientes)."""

# pylint: disable=import-error
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_OPC_PKG_DIR = Path(__file__).resolve().parent
_LIB_PY_DIR = _OPC_PKG_DIR.parent.parent / "lib" / "python"
if str(_LIB_PY_DIR) not in sys.path:
    sys.path.insert(0, str(_LIB_PY_DIR))

from card_pagination import extract_ob_id  # noqa: E402
from card_render import sanitize_text  # noqa: E402

from .card import (  # noqa: E402
    MAX_MESSAGE_CHARS,
    _datas_ordenadas_curtas,
    _fmt_data_curta,
    _fmt_kg_int,
    _resumo_fases_pagina,
    _safe_float_nonneg,
    _safe_int_nonneg,
    normalizar_tipo_card,
)


def _formatar_filiais_janela(
    janela: str,
    janela_rows: list[dict[str, Any]],
    placar: list[dict[str, Any]],
) -> str:
    """Lista ate 2 destinos no formato 'NOME (XX%)' agregando todas as datas da janela."""
    totais_por_destino: dict[tuple[str, str], list[int]] = {}
    for p in placar:
        destino_p = sanitize_text(p.get("filial") or p.get("cliente"), default="")
        chave = (str(p.get("janela") or ""), destino_p)
        acc = totais_por_destino.setdefault(chave, [0, 0])
        acc[0] += _safe_int_nonneg(p.get("prontas"))
        acc[1] += _safe_int_nonneg(p.get("total"))

    pct_por_destino = {
        chave: round((prontas / total) * 100) if total > 0 else 100
        for chave, (prontas, total) in totais_por_destino.items()
    }
    destinos_ordem: list[str] = []
    for row in janela_rows:
        destino = sanitize_text(row.get("FILIAL") or row.get("CLIENTE"), default="")
        if destino and destino not in destinos_ordem:
            destinos_ordem.append(destino)

    partes: list[str] = []
    for destino in destinos_ordem[:2]:
        pct = pct_por_destino.get((janela, destino))
        partes.append(f"{destino} ({pct}%)" if pct is not None else destino)
    if len(destinos_ordem) > 2:
        partes.append(f"+{len(destinos_ordem) - 2}")
    return ", ".join(partes) if partes else "-"


def _montar_linha_janela(
    janela: str,
    janela_rows: list[dict[str, Any]],
    placar: list[dict[str, Any]],
) -> str:
    datas = _datas_ordenadas_curtas(janela_rows)
    data_txt = ", ".join(datas) if datas else "-"
    qtd = len(janela_rows)
    ob_word = "OB" if qtd == 1 else "OBs"
    kg_total = sum(_safe_float_nonneg(r.get("QT_KILOS")) for r in janela_rows)
    destinos_txt = _formatar_filiais_janela(janela, janela_rows, placar)

    prefixo_map = {
        "ATRASADO": f"🔴 *Atrasado ({data_txt}):*",
        "D0": f"🟠 *Hoje ({data_txt}):*",
        "D-1": f"🔵 *Amanhã ({data_txt}):*",
    }
    prefixo = prefixo_map.get(janela, f"*{janela} ({data_txt}):*")
    return f"{prefixo} {qtd} {ob_word} · {_fmt_kg_int(kg_total)} kg — {destinos_txt}"


def _formatar_amostra_obs(obs: list[str], limite: int = 5) -> str:
    amostra = list(obs[:limite])
    if len(obs) > limite:
        amostra.append(f"+{len(obs) - limite}")
    return ", ".join(amostra)


def _build_foco_line(source_rows: list[dict[str, Any]]) -> str | None:
    atr_obs = [
        f"`{extract_ob_id(r)}`"
        for r in source_rows
        if str(r.get("JANELA") or "") == "ATRASADO"
    ]
    nc_obs = [
        f"`{extract_ob_id(r)}`"
        for r in source_rows
        if str(r.get("CQ_DETALHE") or "").strip().startswith("NC:")
    ]
    foco: list[str] = []
    if atr_obs:
        foco.append(
            f"{len(atr_obs)} {'atrasada' if len(atr_obs) == 1 else 'atrasadas'} "
            f"({_formatar_amostra_obs(atr_obs)})"
        )
    if nc_obs:
        foco.append(f"{len(nc_obs)} NC CQ ({_formatar_amostra_obs(nc_obs)})")
    return f"⚠️ *Foco:* {' · '.join(foco)}" if foco else None


def _truncar_bloco_base(base: str, max_chars: int) -> str:
    if max_chars <= 0:
        return ""
    if len(base) <= max_chars:
        return base
    selecionadas: list[str] = []
    for linha in base.splitlines():
        candidata = "\n".join([*selecionadas, linha])
        if len(candidata) <= max_chars:
            selecionadas.append(linha)
        else:
            break
    if selecionadas:
        return "\n".join(selecionadas)
    if max_chars <= 3:
        return base[:max_chars]
    return f"{base[: max_chars - 3].rstrip()}..."


def _montar_linha_obs(
    base: str, ob_ids: list[str], total_obs: int, max_chars: int
) -> str:
    prefixo = f"🔎 *OBs ({total_obs}):* "
    disponivel = max_chars - len(base) - 1
    if disponivel <= len(prefixo):
        return _truncar_bloco_base(base, max_chars)
    aceitas: list[str] = []
    usado = len(prefixo)
    for idx, ob_id in enumerate(ob_ids):
        custo = (2 if aceitas else 0) + len(ob_id)
        restantes = total_obs - idx - 1
        folga = len(f", ... (+{restantes})") if restantes > 0 else 0
        if usado + custo + folga > disponivel:
            break
        aceitas.append(ob_id)
        usado += custo
    if not aceitas:
        sufixo = f"{prefixo}... (+{total_obs})"
        return (
            f"{base}\n{sufixo}"
            if len(sufixo) <= disponivel
            else _truncar_bloco_base(base, max_chars)
        )
    omissao = f", ... (+{total_obs - len(aceitas)})" if len(aceitas) < total_obs else ""
    return f"{base}\n{prefixo}{', '.join(aceitas)}{omissao}"


def _cabecalho_e_placar(
    payload: dict[str, Any],
    tipo_norm: str,
    page_info: tuple[int, int] | None,
) -> tuple[str, list[dict[str, Any]]]:
    sufixo_pag = f" ({page_info[0]}/{page_info[1]})" if page_info else ""
    if tipo_norm == "CLIENTE":
        raw_placar = (
            payload.get("placar")
            if "placar" in payload
            else payload.get("placar_clientes", [])
        )
        placar: list[dict[str, Any]] = (
            raw_placar if isinstance(raw_placar, list) else []
        )
        data_op = str(
            payload.get("data_operacional_clientes")
            or payload.get("data_operacional")
            or ""
        )
        cabecalho = (
            f"*CLIENTES · VENDA / TERCEIROS{sufixo_pag}* · {_fmt_data_curta(data_op)}"
        )
        return cabecalho, placar
    raw_placar = (
        payload.get("placar")
        if "placar" in payload
        else payload.get("placar_filiais", [])
    )
    placar = raw_placar if isinstance(raw_placar, list) else []
    data_op = str(payload.get("data_operacional") or "")
    cabecalho = (
        f"*VENDAS PROGRAMADAS · FILIAIS{sufixo_pag}* · {_fmt_data_curta(data_op)}"
    )
    return cabecalho, placar


def _montar_corpo_legenda(
    rows: list[dict[str, Any]],
    source_rows: list[dict[str, Any]],
    placar: list[dict[str, Any]],
    page_info: tuple[int, int] | None,
) -> list[str]:
    if page_info is None or page_info[0] == 1:
        linhas: list[str] = [""]
        for janela in ("ATRASADO", "D0", "D-1"):
            j_rows = [r for r in source_rows if str(r.get("JANELA") or "") == janela]
            if j_rows:
                linhas.append(_montar_linha_janela(janela, j_rows, placar))
        foco_line = _build_foco_line(source_rows)
        if foco_line:
            linhas.extend(["", foco_line])
        return linhas

    linha_fases = f"Fases: {_resumo_fases_pagina(rows)}"
    nc_pagina = sum(
        1 for r in rows if str(r.get("CQ_DETALHE") or "").strip().startswith("NC:")
    )
    if nc_pagina:
        linha_fases += f" | ⚠️ {nc_pagina} NC CQ"
    return [linha_fases]


def build_message(
    payload: dict[str, Any],
    *,
    page_info: tuple[int, int] | None = None,
    total_batch_obs: int | None = None,
    all_rows: list[dict[str, Any]] | None = None,
    tipo_card: str = "FILIAL",
) -> str:
    """Gera legenda executiva para o WhatsApp (Filiais ou Clientes)."""
    _ = total_batch_obs
    rows: list[dict[str, Any]] = payload.get("rows") or []
    source_rows: list[dict[str, Any]] = all_rows if all_rows is not None else rows
    cabecalho, placar = _cabecalho_e_placar(
        payload, normalizar_tipo_card(tipo_card), page_info
    )
    linhas = [cabecalho, *_montar_corpo_legenda(rows, source_rows, placar, page_info)]
    ob_ids = [extract_ob_id(r) for r in rows]
    return _montar_linha_obs("\n".join(linhas), ob_ids, len(rows), MAX_MESSAGE_CHARS)
