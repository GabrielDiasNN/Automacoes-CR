# {
#   "version": "1.0.0",
#   "contract": "exit-0=ha-obs-em-alerta, exit-2=nada-a-notificar, exit-1=erro, exit-3=erro-oracle, exit-5=erro-config-ou-deterministico, exit-6=worker-oracle-offline, exit-7=timeout-fila-oracle",
#   "description": "Extrai OBs de vendas programadas para filiais (OVP-08) e grava ovp_result.json"
# }
"""Extrator Oracle da automacao OBs Vendas Programadas (OVP-08).

Le a consulta SQL somente leitura em queries/obs_vendas_programadas.sql,
aplica as regras puras de rules.py (dia operacional com virada as 06:00,
janelas ATRASADO/D0/D-1, 150-EXP em ATRASADO/D0, D-1 com 10-MTG 0h,
20-RMC > 4h, 40-TIN > 24h, pos-tingimento > 12h e NC CQ 0h) e grava:
- ovp_result.json (snapshot estruturado pronto para cards e Dashboard /pcp);
- ovp_state.json.tmp (consolidado pelo runner somente apos ACK do WhatsApp).
"""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import contextlib
import json
import os
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "lib" / "python"))
sys.path.insert(0, str(SCRIPT_DIR))

from automation_log import ensure_utf8_streams, make_logger  # noqa: E402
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
from rules import (  # noqa: E402
    OvpConfig,
    calcular_data_operacional,
    deve_silenciar_d1_sem_mudanca,
    deve_silenciar_madrugada,
    janela_datas_consulta,
    processar_extracao,
)

ensure_utf8_streams()

log = make_logger("OVP-EXTRACT")
_oracle_retry = make_oracle_retry()

CONFIG_FILE = SCRIPT_DIR / "config.json"
SQL_FILE = SCRIPT_DIR / "queries" / "obs_vendas_programadas.sql"
RESULT_FILE = SCRIPT_DIR / "ovp_result.json"
STATE_FILE = SCRIPT_DIR / "ovp_state.json"
STATE_TMP_FILE = SCRIPT_DIR / "ovp_state.json.tmp"


@_oracle_retry
def _fetch(
    creds: OracleCredentials,
    sql: str,
    exec_id: str,
    params: dict[str, Any],
) -> tuple[list[str], list[Any]]:
    return fetch_all(creds, sql, exec_id, log, batch_size=1000, params=params)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    fd, tmp_name = tempfile.mkstemp(
        prefix=".tmp_", suffix=".json", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        os.replace(tmp_name, path)
    except Exception:
        with contextlib.suppress(OSError):
            os.remove(tmp_name)
        raise


def _read_prev_state(
    state_path: Path, exec_id: str = "manual"
) -> dict[str, dict[str, Any]]:
    if not state_path.exists():
        return {}
    try:
        raw = json.loads(state_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("estado JSON nao e objeto")
        notified = raw.get("notified")
        if isinstance(notified, dict):
            return notified
        obs = raw.get("obs", {})
        return obs if isinstance(obs, dict) else {}
    except (
        OSError,
        json.JSONDecodeError,
        ValueError,
        TypeError,
        AttributeError,
    ) as exc:
        log(
            f"Aviso: estado anterior invalido em {state_path.name} ({exc}); tratando como vazio.",
            "WARN",
            exec_id,
        )
        return {}


def _carregar_config_e_data(agora: datetime) -> tuple[OvpConfig, date, str]:
    cfg = OvpConfig.from_file(CONFIG_FILE)
    override_dt = os.environ.get("OVP_DATA_OP_OVERRIDE", "").strip()
    data_op = (
        datetime.strptime(override_dt, "%Y-%m-%d").date()
        if override_dt
        else calcular_data_operacional(agora, cfg.hora_virada_dia)
    )
    return cfg, data_op, override_dt


def _extrair_linhas_oracle(
    exec_id: str, dt_ini: str, dt_fim: str
) -> tuple[list[dict[str, Any]], int]:
    try:
        sql = SQL_FILE.read_text(encoding="utf-8")
    except OSError as exc:
        log(f"Falha ao ler arquivo SQL ({SQL_FILE.name}): {exc}", "ERRO", exec_id)
        return [], 5
    creds = resolve_oracle_credentials(log, exec_id)
    if creds is None:
        return [], 5
    try:
        init_thick_mode(creds, log, exec_id)
        cols, rows = _fetch(
            creds, sql, exec_id, {"dt_ini": int(dt_ini), "dt_fim": int(dt_fim)}
        )
        return serialize_rows(cols, rows), 0
    except CircuitBreakerError as exc:
        log(f"Circuit breaker Oracle aberto: {exc}", "ERRO", exec_id)
        return [], 3
    except Exception as exc:  # pylint: disable=broad-except
        code = classify_oracle_exit_code(exc)
        log(f"Falha na extracao Oracle (exit={code}): {exc}", "ERRO", exec_id)
        return [], code


def _montar_snapshot(
    agora: datetime,
    janela: tuple[str, str],
    raw_count: int,
    resultado: dict[str, Any],
    *,
    silenciado_madrugada: bool,
) -> dict[str, Any]:
    validadas = int(resultado.get("validadas", raw_count))
    total_alertas = int(resultado["total_alertas"])
    return {
        "schema_version": "1.0",
        "automation_id": "OVP-08",
        "generated_at": agora.isoformat(timespec="seconds"),
        "data_operacional": resultado["data_operacional"],
        "janela_consulta": {"dt_ini": janela[0], "dt_fim": janela[1]},
        "total_extraidas_oracle": raw_count,
        "total_alertas": total_alertas,
        "d1_suprimidas": int(resultado.get("d1_suprimidas", 0)),
        "contagem_janelas": resultado["contagem_janelas"],
        "placar_filiais": resultado["placar_filiais"],
        "record_counts": {
            "read": raw_count,
            "validated": validadas,
            "rejected": int(resultado.get("rejeitadas", 0)),
            "qualified": total_alertas,
            "notified": 0 if silenciado_madrugada else total_alertas,
            "skipped": max(validadas - total_alertas, 0),
            "suppressed": total_alertas if silenciado_madrugada else 0,
        },
        "rows": resultado["rows"],
    }


def _resolver_motivo_silencio(
    agora: datetime,
    resultado: dict[str, Any],
    prev_state: dict[str, dict[str, Any]],
    cfg: OvpConfig,
    override_dt: str,
) -> str:
    if resultado["total_alertas"] <= 0 or override_dt:
        return ""
    if deve_silenciar_madrugada(agora, resultado["contagem_janelas"], cfg):
        return "madrugada"
    if deve_silenciar_d1_sem_mudanca(resultado, prev_state, cfg):
        return "d1_sem_mudanca"
    return ""


def _registrar_resultado_extracao(
    agora: datetime,
    janela: tuple[str, str],
    raw_count: int,
    resultado: dict[str, Any],
    exec_ctx: tuple[str, str],
) -> int:
    exec_id, motivo_silencio = exec_ctx
    cont = resultado["contagem_janelas"]
    snapshot = _montar_snapshot(
        agora, janela, raw_count, resultado, silenciado_madrugada=bool(motivo_silencio)
    )
    _write_json_atomic(RESULT_FILE, snapshot)

    d1_sup = int(resultado.get("d1_suprimidas", 0))
    sup_msg = f" | d1_ocultadas={d1_sup}" if d1_sup else ""
    log(
        "Extracao concluida: "
        f"{raw_count} OBs na janela | "
        f"alertas={resultado['total_alertas']} "
        f"(ATRASADO={cont['ATRASADO']}, D0={cont['D0']}, D-1={cont['D-1']}){sup_msg}",
        "INFO",
        exec_id,
    )

    if motivo_silencio == "madrugada":
        log(
            "Madrugada (antes das 06:00) sem OBs em ATRASADO ou D0 (apenas D-1); "
            "encerrando silenciosamente com exit 2.",
            "INFO",
            exec_id,
        )
        return 2

    if motivo_silencio == "d1_sem_mudanca":
        log(
            "Apenas D-1 sem mudanca relevante (OB nova, troca de fase ou NC CQ); "
            "encerrando silenciosamente com exit 2.",
            "INFO",
            exec_id,
        )
        return 2

    _write_json_atomic(
        STATE_TMP_FILE,
        {
            "updated_at": agora.isoformat(timespec="seconds"),
            "data_operacional": resultado["data_operacional"],
            "notified": resultado["next_state"],
        },
    )
    if resultado["total_alertas"] == 0:
        log(
            "Nenhuma OB em alerta nesta janela; encerrando com exit 2.", "INFO", exec_id
        )
        return 2
    return 0


def main() -> int:
    load_dotenv(ROOT_DIR / ".env", override=False)
    exec_id = (
        sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HUB_EXEC_ID", "manual")
    )
    agora = datetime.now()
    try:
        cfg, data_op, override_dt = _carregar_config_e_data(agora)
        dt_ini, dt_fim = janela_datas_consulta(data_op, cfg)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, OverflowError) as exc:
        log(f"Falha ao carregar configuracao/data operacional: {exc}", "ERROR", exec_id)
        return 5

    log(
        f"Iniciando extracao OVP-08 | data_op={data_op.isoformat()} | janela_sql={dt_ini}..{dt_fim}",
        "INFO",
        exec_id,
    )

    raw_rows, err_code = _extrair_linhas_oracle(exec_id, dt_ini, dt_fim)
    if err_code:
        return err_code

    prev_state = _read_prev_state(STATE_FILE, exec_id)
    resultado = processar_extracao(raw_rows, data_op, cfg, estado_anterior=prev_state)
    motivo_silencio = _resolver_motivo_silencio(
        agora, resultado, prev_state, cfg, override_dt
    )
    return _registrar_resultado_extracao(
        agora,
        (dt_ini, dt_fim),
        len(raw_rows),
        resultado,
        (exec_id, motivo_silencio),
    )


if __name__ == "__main__":
    sys.exit(main())
