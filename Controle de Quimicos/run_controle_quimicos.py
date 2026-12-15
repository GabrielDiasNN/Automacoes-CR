"""Runner Python da CQ-11 (Controle de Químicos), delegando ao motor comum.

Pre-flight, lock, rotação de log, extract (3x), transform (``format_message.py``),
dispatch WhatsApp (AUTO/BATCH) e commit do state ficam em
``lib/python/obs_cards_runner.py``.

Uso: ``python run_controle_quimicos.py [ExecId] [--dry-run]``.
Códigos: 0 enviado; 2 nenhum químico em alerta/crítico pendente; 3 falha de
extração; 4 falha de orquestração/envio; 9 pre-flight; 21 reautenticação; 22 adiado.
"""

# pylint: disable=import-error
from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Final

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)

import hub_runner as hr  # noqa: E402
import obs_cards_runner as ocr  # noqa: E402

AUTOMACAO: Final[str] = "Controle de Quimicos"
CHAVE_LOCK: Final[str] = "CQ-11"
SLUG_LOG: Final[str] = "ControleQuimicos"
SLUG_TRACE: Final[str] = "cq"
PREFIXO: Final[str] = "cq"
CQ_DIR: Final[Path] = Path(__file__).resolve().parent
RAIZ: Final[Path] = CQ_DIR.parent
CODIGOS_SEM_FALHA: Final[tuple[int, ...]] = ocr.CODIGOS_SEM_FALHA
RETENCAO_LOG_DIAS: Final[int] = ocr.RETENCAO_LOG_DIAS
SPEC: Final[ocr.ObsCardsSpec] = ocr.ObsCardsSpec(
    automacao=AUTOMACAO,
    chave_lock=CHAVE_LOCK,
    slug_log=SLUG_LOG,
    slug_trace=SLUG_TRACE,
    prefixo=PREFIXO,
    mensagens=ocr.MensagensSpec(
        extracao="Extracao Oracle + conferencia de ruptura de quimicos",
        nada_a_notificar="Nenhum quimico novo em alerta ou critico — nada a notificar.",
        destino_whatsapp="Julio Santos",
    ),
)


def executar(
    ctx: hr.HubRunContext,
    caminhos: ocr.Caminhos,
    *,
    dry_run: bool = False,
    aviso_env: str | None = None,
) -> int:
    """Roda o fluxo completo da CQ-11 e devolve o exit code."""
    return ocr.executar(ctx, caminhos, SPEC, dry_run=dry_run, aviso_env=aviso_env)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada: ``[ExecId] [--dry-run]``. Devolve o exit code."""
    return ocr.rodar_cli(SPEC, CQ_DIR, RAIZ, argv)


if __name__ == "__main__":
    sys.exit(main())
