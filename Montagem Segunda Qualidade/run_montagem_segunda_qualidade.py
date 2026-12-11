"""Runner Python da MSQ-10 (Montagem Segunda Qualidade), delegando ao motor comum.

Pre-flight, lock, rotação de log, extract (3x), transform (``format_message.py``),
dispatch WhatsApp (AUTO/BATCH) e commit do state ficam em
``lib/python/obs_cards_runner.py``, o mesmo motor da OFST-06, ORB-07 e OPC-08.

Uso: ``python run_montagem_segunda_qualidade.py [ExecId] [--dry-run]``.
Códigos: 0 enviado; 2 nenhuma OB com erro; 3 falha de extração; 4 falha de
orquestração/envio; 9 pre-flight; 21 reautenticação; 22 adiado.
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

AUTOMACAO: Final[str] = "Montagem Segunda Qualidade"
CHAVE_LOCK: Final[str] = "MSQ-10"
SLUG_LOG: Final[str] = "Msq"
SLUG_TRACE: Final[str] = "msq"
PREFIXO: Final[str] = "msq"
MSQ_DIR: Final[Path] = Path(__file__).resolve().parent
RAIZ: Final[Path] = MSQ_DIR.parent
CODIGOS_SEM_FALHA: Final[tuple[int, ...]] = ocr.CODIGOS_SEM_FALHA
RETENCAO_LOG_DIAS: Final[int] = ocr.RETENCAO_LOG_DIAS
SPEC: Final[ocr.ObsCardsSpec] = ocr.ObsCardsSpec(
    automacao=AUTOMACAO,
    chave_lock=CHAVE_LOCK,
    slug_log=SLUG_LOG,
    slug_trace=SLUG_TRACE,
    prefixo=PREFIXO,
    mensagens=ocr.MensagensSpec(
        extracao="Extracao Oracle + conferencia da montagem de 2a qualidade",
        nada_a_notificar="Nenhuma OB com erro de montagem de 2a qualidade — nada a notificar.",
        destino_whatsapp="Expedicao Tinturaria",
    ),
)


def executar(
    ctx: hr.HubRunContext,
    caminhos: ocr.Caminhos,
    *,
    dry_run: bool = False,
    aviso_env: str | None = None,
) -> int:
    """Roda o fluxo completo da MSQ-10 e devolve o exit code."""
    return ocr.executar(ctx, caminhos, SPEC, dry_run=dry_run, aviso_env=aviso_env)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada: ``[ExecId] [--dry-run]``. Devolve o exit code."""
    return ocr.rodar_cli(SPEC, MSQ_DIR, RAIZ, argv)


if __name__ == "__main__":
    sys.exit(main())
