"""Runner Python da automacao OBs Prioridade Carregamento (OPC-08), delegando ao motor comum.

Delega pre-flight, lock, rotacao de log, extract (3x), transform (``format_message.py``),
dispatch WhatsApp (AUTO/BATCH) e commit de estado para ``lib/python/obs_cards_runner.py``.

Uso: ``python run_obs_prioridade_carregamento.py [ExecId] [--dry-run]``.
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

AUTOMACAO: Final[str] = "OBs Prioridade Carregamento"
CHAVE_LOCK: Final[str] = "OPC-08"
SLUG_LOG: Final[str] = "Opc"
SLUG_TRACE: Final[str] = "opc"
PREFIXO: Final[str] = "opc"
OPC_DIR: Final[Path] = Path(__file__).resolve().parent
RAIZ: Final[Path] = OPC_DIR.parent
CODIGOS_SEM_FALHA: Final[tuple[int, ...]] = ocr.CODIGOS_SEM_FALHA
RETENCAO_LOG_DIAS: Final[int] = ocr.RETENCAO_LOG_DIAS
SPEC: Final[ocr.ObsCardsSpec] = ocr.ObsCardsSpec(
    automacao=AUTOMACAO,
    chave_lock=CHAVE_LOCK,
    slug_log=SLUG_LOG,
    slug_trace=SLUG_TRACE,
    prefixo=PREFIXO,
    mensagens=ocr.MensagensSpec(
        extracao="Extracao Oracle + regras de prioridade de carregamento (OPC-08)",
        nada_a_notificar="Nenhuma OB em alerta ou ciclo silenciado — nada a notificar.",
        destino_whatsapp="PCP - Tinturaria / Alerta OPC-08",
    ),
)


class Caminhos:  # pylint: disable=too-few-public-methods
    """Atalho de caminhos de OPC-08 sobre ``obs_cards_runner.Caminhos``."""

    @staticmethod
    def da_pasta(pasta: Path, raiz: Path = RAIZ) -> ocr.Caminhos:
        """Caminhos padrao de OPC-08 a partir da pasta da automacao e da raiz."""
        return ocr.Caminhos.da_pasta(pasta, raiz, prefixo=PREFIXO)


def executar(
    ctx: hr.HubRunContext,
    caminhos: ocr.Caminhos,
    *,
    dry_run: bool = False,
    aviso_env: str | None = None,
) -> int:
    """Roda o fluxo completo de OPC-08 e devolve o exit code."""
    return ocr.executar(ctx, caminhos, SPEC, dry_run=dry_run, aviso_env=aviso_env)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada: ``run_obs_prioridade_carregamento.py [ExecId] [--dry-run]``."""
    return ocr.rodar_cli(SPEC, OPC_DIR, RAIZ, argv)


if __name__ == "__main__":
    sys.exit(main())
