# {
#   "version": "4.0.0",
#   "contract": "exit-0=cards-e-manifesto-gerados, exit-2=nada-a-enviar, exit-1=erro",
#   "description": "Entrypoint fino da OPC-08 orquestrando opc.card e opc.caption"
# }
"""Camada de apresentacao industrial (Sala de Instrumentacao) da OPC-08.

Le ``opc_result.json`` (blocos ``filiais`` e ``clientes`` ou formato legado)
e gera card(s) PNG 2x (1140px, LANCZOS), ``message.txt`` e ``cards_manifest.json``
via ``opc.card`` e ``opc.caption``.
"""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import contextlib
import json
import os
import sys
from pathlib import Path
from typing import Any, NamedTuple

from PIL import ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
if str(ROOT_DIR / "lib" / "python") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "lib" / "python"))
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from card_pagination import (  # noqa: E402
    cleanup_stale_page_images,
    extract_ob_id,
    write_atomic_text,
)
from card_render import (  # noqa: E402
    LIGHT_TEXT_MUTED,
    load_validated_payload,
    resolve_manifest_path,
)
from opc.caption import (  # noqa: E402
    _build_foco_line,
    _montar_linha_janela,
    _truncar_bloco_base,
    build_message,
)
from opc.card import (  # noqa: E402
    CARD_W,
    COLUMN_SPECS,
    COLUMN_SPECS_CLIENTE,
    COLUMN_SPECS_FILIAL,
    FOOTER_H,
    HEADER_H,
    MAX_MESSAGE_CHARS,
    SUBBAR_H,
    TAG_SOFT_ESTILO,
    TINT_TEAL,
    _filtrar_placar_relevante,
    _fmt_kg,
    _fmt_kg_int,
    _safe_int_nonneg,
    _section_title_text,
    _totais_pagina,
    build_card_image,
    paginate_by_phase_blocks,
)
from opc.config import OpcConfig  # noqa: E402

__all__ = [
    "CARD_FILE",
    "CARDS_MANIFEST_FILE",
    "CARD_W",
    "COLUMN_SPECS",
    "COLUMN_SPECS_CLIENTE",
    "COLUMN_SPECS_FILIAL",
    "CONFIG_FILE",
    "FOOTER_H",
    "HEADER_H",
    "MAX_MESSAGE_CHARS",
    "MESSAGE_FILE",
    "RESULT_FILE",
    "SUBBAR_H",
    "TAG_SOFT_ESTILO",
    "LIGHT_TEXT_MUTED",
    "TINT_TEAL",
    "ImageDraw",
    "_build_foco_line",
    "_filtrar_placar_relevante",
    "_fmt_kg",
    "_fmt_kg_int",
    "_montar_linha_janela",
    "_safe_int_nonneg",
    "_section_title_text",
    "_totais_pagina",
    "_truncar_bloco_base",
    "build_card_image",
    "build_message",
    "main",
    "paginate_by_phase_blocks",
]

ensure_utf8_streams()

CONFIG_FILE = SCRIPT_DIR / "config.json"
RESULT_FILE = str(SCRIPT_DIR / "opc_result.json")
MESSAGE_FILE = str(SCRIPT_DIR / "message.txt")
CARD_FILE = str(SCRIPT_DIR / "card.png")
CARDS_MANIFEST_FILE = str(SCRIPT_DIR / "cards_manifest.json")

log = make_logger("OPC-FORMAT")


class _PaginaBloco(NamedTuple):
    prefixo_key: str
    tipo_card: str
    base_bloco: dict[str, Any]
    bloco_rows: list[dict[str, Any]]
    page_rows: list[dict[str, Any]]
    bloco_page_idx: int
    total_bloco_pages: int


def _base_bloco_payload(
    payload: dict[str, Any], bloco: dict[str, Any], tipo_card: str
) -> dict[str, Any]:
    if tipo_card == "CLIENTE":
        data_op = (
            bloco.get("data_operacional")
            or payload.get("data_operacional_clientes")
            or payload.get("data_operacional")
            or ""
        )
        placar = (
            bloco.get("placar")
            if "placar" in bloco
            else payload.get("placar_clientes", [])
        )
    else:
        data_op = bloco.get("data_operacional") or payload.get("data_operacional") or ""
        placar = (
            bloco.get("placar")
            if "placar" in bloco
            else payload.get("placar_filiais", [])
        )
    contagem = (
        bloco.get("contagem_janelas")
        if "contagem_janelas" in bloco
        else payload.get("contagem_janelas", {})
    )
    return {
        "data_operacional": data_op,
        "contagem_janelas": contagem if isinstance(contagem, dict) else {},
        "placar": placar if isinstance(placar, list) else [],
    }


def _extrair_blocos_ativos(
    payload: dict[str, Any],
) -> list[tuple[str, str, dict[str, Any], list[dict[str, Any]]]]:
    """Retorna blocos ativos na ordem Filiais -> Clientes (ou legado)."""
    blocos_raw = payload.get("blocos")
    if isinstance(blocos_raw, dict):
        ativos: list[tuple[str, str, dict[str, Any], list[dict[str, Any]]]] = []
        for bloco_nome, tipo_card, prefixo_key in (
            ("filiais", "FILIAL", "filial"),
            ("clientes", "CLIENTE", "cliente"),
        ):
            bloco = blocos_raw.get(bloco_nome)
            if not isinstance(bloco, dict) or bloco.get("notificar") is not True:
                continue
            rows = bloco.get("rows")
            if not isinstance(rows, list) or not rows:
                continue
            if any(not isinstance(r, dict) for r in rows):
                raise ValueError(
                    f"Bloco '{bloco_nome}' contem linha invalida em 'rows'"
                )
            ativos.append(
                (
                    prefixo_key,
                    tipo_card,
                    _base_bloco_payload(payload, bloco, tipo_card),
                    rows,
                )
            )
        return ativos

    rows_legado = payload.get("rows")
    if isinstance(rows_legado, list) and rows_legado:
        return [
            (
                "filial",
                "FILIAL",
                _base_bloco_payload(payload, payload, "FILIAL"),
                rows_legado,
            )
        ]
    return []


def _paginar_blocos(
    blocos_ativos: list[tuple[str, str, dict[str, Any], list[dict[str, Any]]]],
    max_per_page: int,
) -> list[_PaginaBloco]:
    paginas_lote: list[_PaginaBloco] = []
    for prefixo_key, tipo_card, base_bloco, bloco_rows in blocos_ativos:
        pages = paginate_by_phase_blocks(bloco_rows, max_per_page=max_per_page)
        total_bloco = len(pages)
        for bloco_idx, page_rows in enumerate(pages, start=1):
            paginas_lote.append(
                _PaginaBloco(
                    prefixo_key=prefixo_key,
                    tipo_card=tipo_card,
                    base_bloco=base_bloco,
                    bloco_rows=bloco_rows,
                    page_rows=page_rows,
                    bloco_page_idx=bloco_idx,
                    total_bloco_pages=total_bloco,
                )
            )
    return paginas_lote


def _emitir_artefatos_paginados(
    paginas_lote: list[_PaginaBloco],
) -> int:
    out_dir = os.path.dirname(os.path.abspath(CARD_FILE))
    cleanup_stale_page_images(out_dir)
    total_pages = len(paginas_lote)
    if total_pages > 1:
        with contextlib.suppress(FileNotFoundError):
            os.remove(CARD_FILE)

    manifest: list[dict[str, Any]] = []
    for global_idx, item in enumerate(paginas_lote, start=1):
        bloco_page_info = (
            (item.bloco_page_idx, item.total_bloco_pages)
            if item.total_bloco_pages > 1
            else None
        )
        page_payload = {**item.base_bloco, "rows": item.page_rows}
        png_path = (
            CARD_FILE
            if total_pages == 1
            else os.path.join(out_dir, f"card_{global_idx:02d}.png")
        )
        total_bloco_obs = len(item.bloco_rows)
        caption = build_message(
            page_payload,
            page_info=bloco_page_info,
            total_batch_obs=total_bloco_obs,
            all_rows=item.bloco_rows,
            tipo_card=item.tipo_card,
        )
        build_card_image(
            page_payload,
            png_path,
            page_info=bloco_page_info,
            total_batch_obs=total_bloco_obs,
            tipo_card=item.tipo_card,
        )
        if global_idx == 1:
            write_atomic_text(MESSAGE_FILE, caption)
        manifest.append(
            {
                "page": global_idx,
                "total_pages": total_pages,
                "phase_key": f"{item.prefixo_key}_{item.bloco_page_idx:02d}",
                "image_path": os.path.basename(png_path),
                "caption": caption,
                "ob_ids": [extract_ob_id(r) for r in item.page_rows],
            }
        )

    manifest_path = resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE)
    write_atomic_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2))
    return total_pages


def main() -> int:
    """Le opc_result.json e grava card(s) PNG, legenda e cards_manifest.json."""
    exec_id = sys.argv[1] if len(sys.argv) > 1 else None
    try:
        cfg = OpcConfig.from_file(CONFIG_FILE)
        payload = load_validated_payload(RESULT_FILE)
        blocos_ativos = _extrair_blocos_ativos(payload)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, OverflowError) as exc:
        log(f"Falha ao ler configuracao/resultado: {exc}", "ERROR", exec_id)
        return 1

    if not blocos_ativos:
        out_dir = os.path.dirname(os.path.abspath(CARD_FILE))
        cleanup_stale_page_images(out_dir)
        manifest_path = resolve_manifest_path(CARD_FILE, CARDS_MANIFEST_FILE)
        for stale in (CARD_FILE, MESSAGE_FILE, manifest_path):
            with contextlib.suppress(FileNotFoundError):
                os.remove(stale)
        log("Nenhuma OB em opc_result.json; encerrando com exit 2.", "INFO", exec_id)
        return 2

    try:
        paginas_lote = _paginar_blocos(blocos_ativos, cfg.max_obs_por_card)
        total_pages = _emitir_artefatos_paginados(paginas_lote)
    # Residual: fronteira de processo; a falha de render/IO pode vir do PIL ou do sistema de arquivos.
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log(f"Falha ao gerar artefatos de mensagem/card: {exc}", "ERROR", exec_id)
        return 1

    total_obs = sum(len(rows) for _, _, _, rows in blocos_ativos)
    log(
        f"cards_manifest.json e {total_pages} card(s) gerados para {total_obs} OB(s) em {len(blocos_ativos)} bloco(s).",
        "INFO",
        exec_id,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
