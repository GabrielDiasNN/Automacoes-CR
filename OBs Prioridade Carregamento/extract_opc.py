# {
#   "version": "2.0.0",
#   "contract": "exit-0=ha-obs-em-alerta, exit-2=nada-a-notificar, exit-1=erro, exit-3=erro-oracle, exit-5=erro-config-ou-deterministico, exit-6=worker-oracle-offline, exit-7=timeout-fila-oracle",  # pylint: disable=line-too-long
#   "description": "Extrai OBs de prioridade de carregamento (OPC-08) e grava opc_result.json"
# }
"""Extrator Oracle da automacao OBs Prioridade Carregamento (OPC-08).

Le a consulta SQL somente leitura em queries/obs_prioridade_carregamento.sql,
aplica as regras puras de opc/rules.py em dois blocos independentes (filiais
com virada as 06:00 e clientes externos com virada as 00:00) e grava:
- opc_result.json (schema_version 2.0 para cards e Dashboard /pcp);
- opc_state.json.tmp (consolidado pelo runner somente apos ACK do WhatsApp).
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
from opc.config import OpcConfig  # noqa: E402
from opc.rules import (  # noqa: E402
    TIPO_DESTINO_CLIENTE,
    TIPO_DESTINO_FILIAL,
    calcular_data_operacional,
    deve_silenciar_d1_sem_mudanca,
    deve_silenciar_madrugada,
    fatiar_estado_por_destino,
    janela_datas_consulta_unificada,
    processar_extracao,
)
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

log = make_logger("OPC-EXTRACT")
_oracle_retry = make_oracle_retry()

CONFIG_FILE = SCRIPT_DIR / "config.json"
SQL_FILE = SCRIPT_DIR / "queries" / "obs_prioridade_carregamento.sql"
RESULT_FILE = SCRIPT_DIR / "opc_result.json"
STATE_FILE = SCRIPT_DIR / "opc_state.json"
STATE_TMP_FILE = SCRIPT_DIR / "opc_state.json.tmp"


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


def _carregar_config_e_datas(agora: datetime) -> tuple[OpcConfig, date, date, str]:
    cfg = OpcConfig.from_file(CONFIG_FILE)
    override_dt = os.environ.get("OPC_DATA_OP_OVERRIDE", "").strip()
    if override_dt:
        dt_override = datetime.strptime(override_dt, "%Y-%m-%d").date()
        return cfg, dt_override, dt_override, override_dt
    data_op_filiais = calcular_data_operacional(agora, cfg.filiais.hora_virada_dia)
    data_op_clientes = calcular_data_operacional(agora, cfg.clientes.hora_virada_dia)
    return cfg, data_op_filiais, data_op_clientes, ""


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


def _avaliar_silencio_bloco(
    agora: datetime,
    bloco: dict[str, Any],
    prev_bloco: dict[str, dict[str, Any]],
    cfg: OpcConfig,
    override_dt: str,
) -> tuple[bool, str]:
    tipo_destino = str(bloco["tipo_destino"])
    if not bloco.get("habilitado", True) or int(bloco["total_alertas"]) <= 0:
        return False, ""
    if override_dt:
        return True, ""
    if deve_silenciar_madrugada(
        agora, bloco["contagem_janelas"], cfg, tipo_destino=tipo_destino
    ):
        return False, "madrugada"
    if deve_silenciar_d1_sem_mudanca(bloco, prev_bloco, cfg, tipo_destino=tipo_destino):
        return False, "d1_sem_mudanca"
    return True, ""


def _serializar_bloco_snapshot(
    bloco: dict[str, Any], notificar: bool, motivo_silencio: str
) -> dict[str, Any]:
    return {
        "tipo_destino": bloco["tipo_destino"],
        "habilitado": bloco["habilitado"],
        "notificar": notificar,
        "motivo_silencio": motivo_silencio,
        "data_operacional": bloco["data_operacional"],
        "total_alertas": bloco["total_alertas"],
        "validadas": bloco["validadas"],
        "rejeitadas": bloco["rejeitadas"],
        "d1_suprimidas": bloco["d1_suprimidas"],
        "contagem_janelas": bloco["contagem_janelas"],
        "placar": bloco["placar"],
        "rows": bloco["rows"],
    }


def _selecionar_rows_top(
    resultado: dict[str, Any], decisoes: dict[str, tuple[bool, str]]
) -> tuple[int, list[dict[str, Any]]]:
    bloco_f = resultado["blocos"]["filiais"]
    bloco_c = resultado["blocos"]["clientes"]
    notificar_f = decisoes["filiais"][0]
    notificar_c = decisoes["clientes"][0]
    notified = (int(bloco_f["total_alertas"]) if notificar_f else 0) + (
        int(bloco_c["total_alertas"]) if notificar_c else 0
    )
    if notificar_f or notificar_c:
        rows_top = (list(bloco_f["rows"]) if notificar_f else []) + (
            list(bloco_c["rows"]) if notificar_c else []
        )
    else:
        rows_top = list(resultado["rows"])
    return notified, rows_top


def _montar_snapshot(
    agora: datetime,
    janela: tuple[str, str],
    raw_count: int,
    resultado: dict[str, Any],
    decisoes: dict[str, tuple[bool, str]],
) -> dict[str, Any]:
    validadas = int(resultado.get("validadas", raw_count))
    qualified = int(resultado["total_alertas"])
    notified, rows_top = _selecionar_rows_top(resultado, decisoes)
    blocos = resultado["blocos"]

    return {
        "schema_version": "2.0",
        "automation_id": "OPC-08",
        "generated_at": agora.isoformat(timespec="seconds"),
        "data_operacional": resultado["data_operacional"],
        "data_operacional_filiais": resultado["data_operacional_filiais"],
        "data_operacional_clientes": resultado["data_operacional_clientes"],
        "janela_consulta": {"dt_ini": janela[0], "dt_fim": janela[1]},
        "total_extraidas_oracle": raw_count,
        "total_alertas": qualified,
        "d1_suprimidas": int(resultado.get("d1_suprimidas", 0)),
        "contagem_janelas": resultado["contagem_janelas"],
        "placar_filiais": resultado["placar_filiais"],
        "placar_clientes": resultado["placar_clientes"],
        "blocos": {
            "filiais": _serializar_bloco_snapshot(
                blocos["filiais"], *decisoes["filiais"]
            ),
            "clientes": _serializar_bloco_snapshot(
                blocos["clientes"], *decisoes["clientes"]
            ),
        },
        "record_counts": {
            "read": raw_count,
            "validated": validadas,
            "rejected": int(resultado.get("rejeitadas", 0)),
            "qualified": qualified,
            "notified": notified,
            "skipped": max(validadas - qualified, 0),
            "suppressed": max(qualified - notified, 0),
        },
        "rows": rows_top,
    }


def _montar_proximo_estado(
    resultado: dict[str, Any],
    prev_por_bloco: dict[str, dict[str, dict[str, Any]]],
    decisoes: dict[str, tuple[bool, str]],
) -> dict[str, dict[str, Any]]:
    proximo: dict[str, dict[str, Any]] = {}
    mapa_destino = {"filiais": TIPO_DESTINO_FILIAL, "clientes": TIPO_DESTINO_CLIENTE}
    for chave_bloco, tipo_destino in mapa_destino.items():
        bloco = resultado["blocos"][chave_bloco]
        notificar, motivo = decisoes[chave_bloco]
        if notificar:
            proximo.update(bloco["next_state"])
        elif motivo:
            for ob_id, entry in prev_por_bloco[chave_bloco].items():
                proximo[ob_id] = {
                    **entry,
                    "tipo_destino": entry.get("tipo_destino") or tipo_destino,
                }
    return proximo


def _logar_resumo_extracao(
    raw_count: int,
    resultado: dict[str, Any],
    decisoes: dict[str, tuple[bool, str]],
    exec_id: str,
) -> None:
    cont = resultado["contagem_janelas"]
    d1_sup = int(resultado.get("d1_suprimidas", 0))
    sup_msg = f" | d1_ocultadas={d1_sup}" if d1_sup else ""
    notificar_f, motivo_f = decisoes["filiais"]
    notificar_c, motivo_c = decisoes["clientes"]
    bf = resultado["blocos"]["filiais"]
    bc = resultado["blocos"]["clientes"]
    log(
        "Extracao concluida: "
        f"{raw_count} OBs na janela | "
        f"alertas={resultado['total_alertas']} "
        f"(ATRASADO={cont['ATRASADO']}, D0={cont['D0']}, D-1={cont['D-1']}){sup_msg} | "
        f"filiais={bf['total_alertas']}(notificar={notificar_f}, motivo={motivo_f or '-'}) | "
        f"clientes={bc['total_alertas']}(notificar={notificar_c}, motivo={motivo_c or '-'})",
        "INFO",
        exec_id,
    )


def _avaliar_decisoes(
    agora: datetime,
    resultado: dict[str, Any],
    prev_por_bloco: dict[str, dict[str, dict[str, Any]]],
    cfg: OpcConfig,
    override_dt: str,
) -> dict[str, tuple[bool, str]]:
    return {
        chave: _avaliar_silencio_bloco(
            agora, resultado["blocos"][chave], prev_por_bloco[chave], cfg, override_dt
        )
        for chave in ("filiais", "clientes")
    }


def _registrar_resultado_extracao(
    agora: datetime,
    janela: tuple[str, str],
    raw_count: int,
    resultado: dict[str, Any],
    exec_ctx: tuple[str, dict[str, tuple[bool, str]]],
) -> int:
    exec_id, decisoes = exec_ctx
    snapshot = _montar_snapshot(agora, janela, raw_count, resultado, decisoes)
    _write_json_atomic(RESULT_FILE, snapshot)
    _logar_resumo_extracao(raw_count, resultado, decisoes, exec_id)

    if not decisoes["filiais"][0] and not decisoes["clientes"][0]:
        log(
            "Nenhum bloco ira notificar nesta execucao; "
            "encerrando sem estado pendente (exit 2).",
            "INFO",
            exec_id,
        )
        return 2
    return 0


def _gravar_estado_se_notificar(
    agora: datetime,
    resultado: dict[str, Any],
    prev_por_bloco: dict[str, dict[str, dict[str, Any]]],
    decisoes: dict[str, tuple[bool, str]],
) -> None:
    _write_json_atomic(
        STATE_TMP_FILE,
        {
            "updated_at": agora.isoformat(timespec="seconds"),
            "data_operacional": resultado["data_operacional"],
            "data_operacional_filiais": resultado["data_operacional_filiais"],
            "data_operacional_clientes": resultado["data_operacional_clientes"],
            "notified": _montar_proximo_estado(resultado, prev_por_bloco, decisoes),
        },
    )


def _executar_extracao(agora: datetime, exec_id: str) -> int:
    try:
        cfg, dt_filiais, dt_clientes, override_dt = _carregar_config_e_datas(agora)
        janela = janela_datas_consulta_unificada(dt_filiais, dt_clientes, cfg)
    except (OSError, json.JSONDecodeError, ValueError, TypeError, OverflowError) as exc:
        log(f"Falha ao carregar configuracao/data operacional: {exc}", "ERROR", exec_id)
        return 5

    log(
        "Iniciando extracao OPC-08 | "
        f"data_op_filiais={dt_filiais.isoformat()} | "
        f"data_op_clientes={dt_clientes.isoformat()} | "
        f"janela_sql={janela[0]}..{janela[1]}",
        "INFO",
        exec_id,
    )

    raw_rows, err_code = _extrair_linhas_oracle(exec_id, janela[0], janela[1])
    if err_code:
        return err_code

    prev_state = _read_prev_state(STATE_FILE, exec_id)
    prev_blocos = dict(
        zip(("filiais", "clientes"), fatiar_estado_por_destino(prev_state), strict=True)
    )
    resultado = processar_extracao(
        raw_rows,
        dt_filiais,
        cfg,
        estado_anterior=prev_state,
        data_op_clientes=dt_clientes,
    )
    decisoes = _avaliar_decisoes(agora, resultado, prev_blocos, cfg, override_dt)
    status_code = _registrar_resultado_extracao(
        agora, janela, len(raw_rows), resultado, (exec_id, decisoes)
    )
    if status_code == 0:
        _gravar_estado_se_notificar(agora, resultado, prev_blocos, decisoes)
    return status_code


def main() -> int:
    """Ponto de entrada CLI do extrator OPC-08."""
    load_dotenv(ROOT_DIR / ".env", override=False)
    exec_id = (
        sys.argv[1] if len(sys.argv) > 1 else os.environ.get("HUB_EXEC_ID", "manual")
    )
    return _executar_extracao(datetime.now(), exec_id)


if __name__ == "__main__":
    sys.exit(main())
