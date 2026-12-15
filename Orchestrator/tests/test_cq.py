"""Testes unitários da automação oficial Controle de Químicos (CQ-11)."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import oracle_extract
import oracle_queue
import oracledb
import pytest
from PIL import Image

_REPO = Path(__file__).resolve().parents[2]
_CQ_DIR = _REPO / "Controle de Quimicos"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _preparar_pasta_cq(tmp_path: Path) -> None:
    (tmp_path / "config.json").write_text(
        (_CQ_DIR / "config.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "queries").mkdir()
    (tmp_path / "queries" / "controle_quimicos.sql").write_text(
        "SELECT 1 FROM DUAL", encoding="utf-8"
    )


def _linhas_oracle_exemplo() -> list[dict[str, Any]]:
    return [
        {
            "CHAVE_GRUPO": "ID:15326",
            "CD_REDUZIDO": 15326,
            "DESCRICAO": "COLORCLEAN S-E",
            "SITUACAO_ALERTA": "CRITICO",
            "ESTOQUE_DISPONIVEL_KG": 1391.01,
            "DEMANDA_OBS_KG": 1473.71,
            "FALTA_KG": 82.70,
            "HORARIO_FALTA": None,
            "ENTRADA_FUTURA_KG": 0,
            "UNIDADE_ESTOQUE": "KG",
            "DETALHE_CONTRATIPOS": None,
        },
        {
            "CHAVE_GRUPO": "ID:5383",
            "CD_REDUZIDO": 5383,
            "DESCRICAO": "COLORWHITE BS 200",
            "SITUACAO_ALERTA": "NORMAL",
            "ESTOQUE_DISPONIVEL_KG": 500.0,
            "DEMANDA_OBS_KG": 100.0,
            "FALTA_KG": 0.0,
            "HORARIO_FALTA": None,
            "ENTRADA_FUTURA_KG": 0,
            "UNIDADE_ESTOQUE": "KG",
            "DETALHE_CONTRATIPOS": None,
        },
    ]


@pytest.mark.unitario
def test_cq_whatsapp_config_usa_contato_individual_via_env() -> None:
    cfg = json.loads((_CQ_DIR / "whatsapp-config.json").read_text(encoding="utf-8"))
    assert cfg["target"]["enabled"] is True
    assert cfg["target"]["type"] == "contact"
    assert cfg["target"]["contactIdEnv"] == "CQ_WHATSAPP_TARGET"
    assert cfg["target"]["contactId"] == "550000000000@c.us"
    assert cfg["message"]["textFile"] == "message.txt"
    assert cfg["message"]["sendAttachment"] is True
    assert cfg["paths"]["attachmentPath"] == "card.png"


@pytest.mark.unitario
def test_cq_extract_e_format_geram_card_padrao_imagem2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar_pasta_cq(tmp_path)

    extract_mod = _load_module("extract_cq_test", _CQ_DIR / "extract_cq.py")
    format_mod = _load_module("format_cq_test", _CQ_DIR / "format_message.py")
    monkeypatch.setattr(extract_mod, "CQ_DIR", tmp_path)
    monkeypatch.setattr(format_mod, "CQ_DIR", tmp_path)

    linhas_oracle = _linhas_oracle_exemplo()
    monkeypatch.setattr(
        extract_mod, "executar_consulta_promovida", lambda *a, **kw: linhas_oracle
    )

    assert extract_mod.main() == 0
    result_path = tmp_path / "cq_result.json"
    assert result_path.is_file()
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["record_counts"] == {"read": 2, "eligible": 1, "notified": 1}
    assert (tmp_path / "cq_state.json.tmp").is_file()

    assert format_mod.main() == 0
    assert (tmp_path / "card.png").is_file()
    assert (tmp_path / "message.txt").read_text(
        encoding="utf-8"
    ) == "*Controle de Químicos* — 1 item(ns)\n"
    with Image.open(tmp_path / "card.png") as im:
        assert im.width == 980
        pixel = im.getpixel((490, 26))
        assert isinstance(pixel, tuple)
        assert pixel[:3] == (0x44, 0x72, 0xC4)


@pytest.mark.unitario
def test_cq_extract_retorna_2_quando_sem_pendencias(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar_pasta_cq(tmp_path)
    extract_mod = _load_module("extract_cq_empty_test", _CQ_DIR / "extract_cq.py")
    monkeypatch.setattr(extract_mod, "CQ_DIR", tmp_path)
    monkeypatch.setattr(extract_mod, "executar_consulta_promovida", lambda *a, **kw: [])
    assert extract_mod.main() == 2
    assert (tmp_path / "cq_state.json.tmp").is_file()
    result_path = tmp_path / "cq_result.json"
    assert result_path.is_file()
    payload = json.loads(result_path.read_text(encoding="utf-8"))
    assert payload["rows"] == []
    assert payload["record_counts"] == {"read": 0, "eligible": 0, "notified": 0}


@pytest.mark.unitario
def test_cq_extract_grava_record_counts_quando_excecoes_ja_notificadas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar_pasta_cq(tmp_path)
    extract_mod = _load_module("extract_cq_reenvio_test", _CQ_DIR / "extract_cq.py")
    monkeypatch.setattr(extract_mod, "CQ_DIR", tmp_path)
    linhas_oracle = _linhas_oracle_exemplo()
    monkeypatch.setattr(
        extract_mod, "executar_consulta_promovida", lambda *a, **kw: linhas_oracle
    )

    assert extract_mod.main() == 0
    os.replace(tmp_path / "cq_state.json.tmp", tmp_path / "cq_state.json")

    assert extract_mod.main() == 2
    payload = json.loads((tmp_path / "cq_result.json").read_text(encoding="utf-8"))
    assert payload["rows"] == []
    assert payload["record_counts"] == {"read": 2, "eligible": 1, "notified": 0}


@pytest.mark.unitario
def test_cq_extract_usa_make_logger_estruturado_sem_inverter_nivel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _preparar_pasta_cq(tmp_path)
    monkeypatch.setenv("HUB_LOG_STRUCTURED", "1")
    monkeypatch.setenv("HUB_AUTOMATION", "Controle de Quimicos")
    monkeypatch.setenv("HUB_EXEC_ID", "EX-CQ-STRUCT")
    monkeypatch.setenv("HUB_TRACE_ID", "cq-trace-123")
    monkeypatch.setenv("HUB_STEP", "extract")

    extract_mod = _load_module("extract_cq_struct_test", _CQ_DIR / "extract_cq.py")
    monkeypatch.setattr(extract_mod, "CQ_DIR", tmp_path)

    def _fake_consulta(*_args: object, **kwargs: Any) -> list[dict[str, Any]]:
        log_fn = kwargs["log_fn"]
        log_fn("Conectando ao Oracle", "WARN", kwargs["exec_id"])
        return []

    monkeypatch.setattr(extract_mod, "executar_consulta_promovida", _fake_consulta)
    assert extract_mod.main() == 2

    linhas = [
        json.loads(linha)
        for linha in capsys.readouterr().out.splitlines()
        if linha.strip()
    ]
    assert len(linhas) == 2
    assert linhas[0]["component"] == "python_domain"
    assert linhas[0]["event"] == "log"
    assert linhas[0]["automation"] == "Controle de Quimicos"
    assert linhas[0]["exec_id"] == "EX-CQ-STRUCT"
    assert linhas[0]["trace_id"] == "cq-trace-123"
    assert linhas[0]["step"] == "extract"
    assert linhas[0]["level"] == "WARN"
    assert linhas[0]["message"] == "Conectando ao Oracle"
    assert linhas[1]["level"] == "INFO"
    assert "0 linhas, 0 em alerta/critico, 0 pendente(s)" in linhas[1]["message"]


@pytest.mark.unitario
def test_cq_sql_deduplica_obs_sem_rec_por_numero_ob() -> None:
    sql = (_CQ_DIR / "queries" / "controle_quimicos.sql").read_text(encoding="utf-8")
    m = re.search(r"OBS_SEM_REC\s+AS\s*\((.*?)\)\s*,\s*OB_PESO\s+AS", sql, re.DOTALL)
    assert m is not None
    cte_obs_sem_rec = m.group(1)
    assert "ROW_NUMBER() OVER" in cte_obs_sem_rec
    assert "PARTITION BY OBF.NUMERO_OB" in cte_obs_sem_rec
    assert "ORDER BY OBF.SEQUENCIA" in cte_obs_sem_rec
    assert "RN = 1" in cte_obs_sem_rec


@pytest.mark.unitario
@pytest.mark.parametrize(
    ("exc", "codigo_esperado"),
    [
        (
            oracle_queue.OracleQueueWorkerOfflineError("worker_offline", "offline"),
            6,
        ),
        (
            oracle_queue.OracleQueueTimeoutError("prazo global atingido"),
            7,
        ),
        (
            oracle_queue.OracleQueueBlockedError("blocked", "sql bloqueado"),
            5,
        ),
        (
            oracle_queue.OracleQueueError("worker", "ORA-01722: invalid number"),
            5,
        ),
        (ValueError("SQL bloqueado pelo guard"), 5),
        (oracledb.NotSupportedError("DPY-3015"), 5),
        (
            oracle_queue.OracleQueueTransientError("smb", "share inalcancavel"),
            1,
        ),
        (
            oracle_queue.OracleQueueError(
                "worker", "ORA-03113: end-of-file on communication channel"
            ),
            1,
        ),
        (TimeoutError("Oracle excedeu 60s."), 1),
    ],
)
def test_cq_extract_retorna_codigo_classificado_em_erro_oracle(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    exc: Exception,
    codigo_esperado: int,
) -> None:
    _preparar_pasta_cq(tmp_path)
    extract_mod = _load_module("extract_cq_erro_test", _CQ_DIR / "extract_cq.py")
    monkeypatch.setattr(extract_mod, "CQ_DIR", tmp_path)

    def _falhar(*_args: object, **_kwargs: object) -> list[dict[str, Any]]:
        raise exc

    monkeypatch.setattr(extract_mod, "executar_consulta_promovida", _falhar)

    codigo = extract_mod.main()
    assert codigo == oracle_extract.classify_oracle_exit_code(exc)
    assert codigo == codigo_esperado
    assert codigo != extract_mod.EXIT_ERRO
    assert not (tmp_path / "cq_result.json").exists()
    assert not (tmp_path / "cq_state.json.tmp").exists()
