"""Transformacao da CQ-11: gera card PNG e legenda usando o padrao legado."""

# pylint: disable=import-error
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Final

CQ_DIR: Final[Path] = Path(__file__).resolve().parent
RAIZ: Final[Path] = CQ_DIR.parent
sys.path.insert(0, str(RAIZ / "lib" / "python"))

from automation_log import ensure_utf8_streams  # noqa: E402
from promovidas.card_legado import gerar_artefatos_whatsapp  # noqa: E402
from promovidas.config import carregar_config  # noqa: E402


def main() -> int:
    """Lê ``cq_result.json`` e gera ``card.png``, ``message.txt`` e ``cards_manifest.json``."""
    ensure_utf8_streams()
    result_path = CQ_DIR / "cq_result.json"
    if not result_path.is_file():
        print(f"[ERRO] Arquivo de extracao ausente: {result_path}", file=sys.stderr)
        return 1

    payload = json.loads(result_path.read_text(encoding="utf-8"))
    rows = payload.get("rows") or []
    if not rows:
        print("[INFO] Nenhuma linha pendente em cq_result.json.")
        return 2

    cfg = carregar_config(CQ_DIR / "config.json")
    gerar_artefatos_whatsapp(cfg, rows, CQ_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
