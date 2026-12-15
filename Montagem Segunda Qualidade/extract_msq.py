# {
#   "version": "1.0.0",
#   "contract": "exit-0=ha-obs-com-erro, exit-2=nada-a-notificar, exit-1=erro",
#   "description": "Confere montagem de OBs com pecas de 2a qualidade e grava msq_result.json"
# }
"""Extrator da MSQ-10 (Montagem Segunda Qualidade).

Fluxo: OBs montadas na janela (``config.json`` → ``janela_dias``) que são de
programação ``-S`` ou têm peça de 2ª → conferência das regras em
``conferencia.py`` → ``msq_result.json`` com as OBs erradas.

Diferente da ORB-07, o state NÃO suprime reenvio: a OB errada volta no aviso a
cada ciclo até ser corrigida ou encerrada. ``msq_state.json`` guarda, por OB,
o primeiro aviso e quantos avisos já saíram, para o card mostrar "pendente
desde" e "Nº aviso". O ``.tmp`` só vira definitivo após envio confirmado
(``lib/python/obs_cards_runner.py``); OB que deixou de ter erro sai do state.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime
from typing import Any

sys.path.insert(
    0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "python")
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# pylint: disable=wrong-import-position,import-error
from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
from conferencia import Divergencia, conferir, montar_obs  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from oracle_extract import (  # noqa: E402
    OracleCredentials,
    classify_oracle_exit_code,
    fetch_all,
    init_thick_mode,
    resolve_oracle_credentials,
    serialize_rows,
)
from oracle_retry import CircuitBreakerError, make_oracle_retry  # noqa: E402

ensure_utf8_streams()

log = make_logger("MSQ-EXTRACT")
_oracle_retry = make_oracle_retry()

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(SCRIPT_DIR, "..", ".env")
SQL_FILE = os.path.join(SCRIPT_DIR, "queries", "montagem_segunda_qualidade.sql")
CONFIG_FILE = os.path.join(SCRIPT_DIR, "config.json")
RESULT_FILE = os.path.join(SCRIPT_DIR, "msq_result.json")
STATE_FILE = os.path.join(SCRIPT_DIR, "msq_state.json")
JANELA_PADRAO_DIAS = 30


@_oracle_retry
def _fetch(
    creds: OracleCredentials, sql: str, exec_id: str, params: dict[str, Any]
) -> tuple[list[str], list[Any]]:
    return fetch_all(creds, sql, exec_id, log, batch_size=1000, params=params)


def carregar_config(caminho: str = CONFIG_FILE) -> dict[str, Any]:
    """Lê ``config.json``. Ausente ou inválido levanta exceção (o chamador sai com 1)."""
    with open(caminho, encoding="utf-8") as f:
        dados: Any = json.load(f)
    if not isinstance(dados, dict):
        raise ValueError("config.json deve ser um objeto JSON")
    return dados


def ler_state(caminho: str = STATE_FILE) -> dict[str, dict[str, Any]]:
    """OBs já avisadas. Arquivo ausente ou ilegível = começa do zero (só perde o histórico)."""
    if not os.path.exists(caminho):
        return {}
    try:
        with open(caminho, encoding="utf-8") as f:
            dados: Any = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    notified = dados.get("notified") if isinstance(dados, dict) else None
    if not isinstance(notified, dict):
        return {}
    return {str(k): v for k, v in notified.items() if isinstance(v, dict)}


def proximo_state(
    divergencias: list[Divergencia],
    anterior: dict[str, dict[str, Any]],
    agora: datetime,
) -> dict[str, dict[str, Any]]:
    """State após este ciclo: só as OBs com erro agora, com o aviso contado."""
    novo: dict[str, dict[str, Any]] = {}
    for div in divergencias:
        chave = str(div.ob.numero_ob)
        antes = anterior.get(chave, {})
        avisos = antes.get("avisos")
        novo[chave] = {
            "primeiro_aviso": antes.get("primeiro_aviso") or agora.isoformat(),
            "avisos": (avisos if isinstance(avisos, int) and avisos > 0 else 0) + 1,
            "erros": list(div.erros),
        }
    return novo


def linha_resultado(div: Divergencia, estado: dict[str, Any]) -> dict[str, Any]:
    """Linha de ``msq_result.json`` consumida por ``format_message.py``."""
    ob = div.ob
    return {
        "NUMERO_OB": ob.numero_ob,
        "PROGRAMACOES": ob.programacoes,
        "PROGRAMACAO_S": ob.programacao_s,
        "CODIGO_ARTIGO_CRU": ob.artigo,
        "CODIGO_REDUZIDO_CRU": ob.reduzido,
        "OBSERVACAO": ob.observacao,
        "MONTADA_EM": ob.montada_em,
        "OPERADOR": ob.operador,
        "ERROS": list(div.erros),
        "PEDIDO": [{"qtd": i.quantidade, "rotulo": i.rotulo} for i in div.pedido],
        "MONTADO": [
            {
                "qtd": m.quantidade,
                "rotulo": m.rotulo,
                "confere": m.confere,
                "falta": m.falta,
            }
            for m in div.montado
        ],
        "PECAS_ERRADAS": list(div.pecas_erradas),
        "TOTAL_PECAS": len(ob.pecas),
        "PENDENTE_DESDE": estado["primeiro_aviso"],
        "AVISO_N": estado["avisos"],
    }


def _record_counts(total_obs: int, com_erro: int) -> dict[str, int]:
    """Contadores canônicos do padrão de logging (docs/logging-standard.md)."""
    return {
        "read": total_obs,
        "validated": total_obs,
        "rejected": 0,
        "qualified": com_erro,
        "notified": com_erro,
        "skipped": total_obs - com_erro,
        "suppressed": 0,
    }


def _gravar_json(caminho: str, dados: dict[str, Any]) -> None:
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def _gravar_state_tmp(notified: dict[str, dict[str, Any]], agora: datetime) -> None:
    _gravar_json(
        STATE_FILE + ".tmp", {"notified": notified, "updated_at": agora.isoformat()}
    )


def _serializar_linhas(colunas: list[str], linhas: list[Any]) -> list[dict[str, Any]]:
    """Serializa linhas Oracle preservando ``OBSERVACAO`` sem ``.strip()``."""
    registros = serialize_rows(colunas, linhas)
    if "OBSERVACAO" not in colunas:
        return registros
    idx_obs = colunas.index("OBSERVACAO")
    for registro, linha_bruta in zip(registros, linhas, strict=True):
        valor_obs = linha_bruta[idx_obs]
        if isinstance(valor_obs, str):
            registro["OBSERVACAO"] = valor_obs
    return registros


def _ler_janela_dias(config: dict[str, Any]) -> int:
    bruto = config.get("janela_dias")
    if bruto is None:
        return JANELA_PADRAO_DIAS
    if isinstance(bruto, bool) or not isinstance(bruto, int) or bruto < 0:
        raise ValueError(f"janela_dias inválido em config.json: {bruto!r}")
    return bruto


def _conferir_ciclo(
    creds: OracleCredentials, exec_id: str
) -> tuple[list[Divergencia], int, int]:
    """Consulta o Oracle e devolve (divergências, OBs conferidas, janela em dias)."""
    config = carregar_config()
    equivalencias = config.get("equivalencias_defeito") or {}
    dias = _ler_janela_dias(config)
    with open(SQL_FILE, encoding="utf-8") as f:
        sql = f.read()
    colunas, linhas = _fetch(creds, sql, exec_id, {"dias": dias})
    obs = montar_obs(_serializar_linhas(colunas, linhas))
    divergencias = [
        d for d in (conferir(ob, equivalencias) for ob in obs) if d is not None
    ]
    return divergencias, len(obs), dias


def _gravar_resultado(
    divergencias: list[Divergencia],
    notified: dict[str, dict[str, Any]],
    resumo: dict[str, int],
    agora: datetime,
) -> None:
    _gravar_json(
        RESULT_FILE,
        {
            "rows": [
                linha_resultado(d, notified[str(d.ob.numero_ob)]) for d in divergencias
            ],
            "total": len(divergencias),
            "resumo": resumo,
            "record_counts": _record_counts(
                resumo["obs_conferidas"], len(divergencias)
            ),
            "extracted_at": agora.isoformat(),
        },
    )


def extract() -> None:
    """Executa a conferência do ciclo e sai com 0 (há erro), 2 (nada) ou falha."""
    load_dotenv(ENV_FILE, override=False)
    exec_id = sys.argv[1] if len(sys.argv) > 1 else "manual"
    creds = resolve_oracle_credentials(log, exec_id)
    if creds is None:
        sys.exit(1)
    init_thick_mode(creds, log, exec_id)
    try:
        inicio = time.perf_counter()
        divergencias, conferidas, dias = _conferir_ciclo(creds, exec_id)
        agora = datetime.now()
        notified = proximo_state(divergencias, ler_state(), agora)
        _gravar_state_tmp(notified, agora)
        tempo_ms = int((time.perf_counter() - inicio) * 1000)
        for div in divergencias:
            log(
                f"OB #{div.ob.numero_ob} ({div.ob.programacoes}) -> "
                f"{'; '.join(div.erros)}",
                "INFO",
                exec_id,
            )
        _gravar_resultado(
            divergencias,
            notified,
            {
                "janela_dias": dias,
                "obs_conferidas": conferidas,
                "obs_com_erro": len(divergencias),
                "tempo_consulta_ms": tempo_ms,
            },
            agora,
        )
        log(
            f"Conferência concluída: {conferidas} OB(s) de 2ª/-S na janela de {dias} "
            f"dias, {len(divergencias)} com erro. Tempo: {tempo_ms}ms.",
            "INFO",
            exec_id,
        )
        sys.exit(0 if divergencias else 2)
    except CircuitBreakerError:
        log("Circuit Breaker aberto: falhas persistentes no Oracle.", "ERROR", exec_id)
        sys.exit(1)
    # Residual: fronteira de processo; OracleQueueError/TimeoutError passam por
    # classify_oracle_exit_code (5/6/7) e qualquer outra falha sai com 1 logada.
    except Exception as e:  # pylint: disable=broad-exception-caught
        log(f"Erro fatal na extracao: {e}", "ERROR", exec_id)
        sys.exit(classify_oracle_exit_code(e))


if __name__ == "__main__":
    extract()
