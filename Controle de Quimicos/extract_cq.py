"""Extração Oracle e filtragem de ruptura de químicos para a CQ-11.

Reutiliza ``promovidas.extracao``, ``promovidas.regras`` e ``promovidas.estado``
para manter paridade com a lógica validada de ruptura/solicitação/contratipos.
"""

# pylint: disable=import-error
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Final

CQ_DIR: Final[Path] = Path(__file__).resolve().parent
RAIZ: Final[Path] = CQ_DIR.parent
sys.path.insert(0, str(RAIZ / "lib" / "python"))

import automation_log  # noqa: E402
import oracle_extract  # noqa: E402
from promovidas.config import carregar_config  # noqa: E402
from promovidas.estado import (  # noqa: E402
    gravar_estado,
    ler_estado,
    selecionar_pendentes,
)
from promovidas.extracao import executar_consulta_promovida  # noqa: E402
from promovidas.regras import filtrar_excecoes  # noqa: E402

EXIT_OK: Final[int] = 0
EXIT_NADA_A_NOTIFICAR: Final[int] = 2
EXIT_ERRO: Final[int] = 3

log = automation_log.make_logger("CQ-EXTRACT")


def main() -> int:
    """Executa consulta SQL, aplica filtro de renotificação e grava ``cq_result.json``."""
    automation_log.ensure_utf8_streams()
    exec_id = os.environ.get("HUB_EXEC_ID", "").strip() or "manual"
    cfg = carregar_config(CQ_DIR / "config.json")
    if cfg.excecao is None:
        log("Bloco 'excecao' ausente em config.json.", "ERRO", exec_id)
        return EXIT_ERRO

    sql_path = CQ_DIR / cfg.consulta
    try:
        rows = executar_consulta_promovida(
            RAIZ,
            sql_path,
            automacao=cfg.nome,
            exec_id=exec_id,
            log_fn=log,
        )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        log(f"Falha na extracao Oracle: {exc}", "ERRO", exec_id)
        return oracle_extract.classify_oracle_exit_code(exc)

    excecoes = filtrar_excecoes(rows, cfg.excecao.condicoes)
    estado_atual = ler_estado(CQ_DIR / "cq_state.json")
    pendentes, novo_estado = selecionar_pendentes(
        excecoes,
        cfg.chave,
        estado_atual,
        renotificar_apos_horas=cfg.excecao.renotificar_apos_horas,
    )
    gravar_estado(CQ_DIR / "cq_state.json.tmp", novo_estado, exec_id=exec_id)

    log(
        f"Extracao concluida: {len(rows)} linhas, {len(excecoes)} em alerta/critico, "
        f"{len(pendentes)} pendente(s) de notificacao.",
        "INFO",
        exec_id,
    )

    payload = {
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        "total_bruto": len(rows),
        "total_excecoes": len(excecoes),
        "record_counts": {
            "read": len(rows),
            "eligible": len(excecoes),
            "notified": len(pendentes),
        },
        "rows": pendentes,
    }
    tmp_result = CQ_DIR / "cq_result.json.tmp"
    tmp_result.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(tmp_result, CQ_DIR / "cq_result.json")
    return EXIT_OK if pendentes else EXIT_NADA_A_NOTIFICAR


if __name__ == "__main__":
    sys.exit(main())
