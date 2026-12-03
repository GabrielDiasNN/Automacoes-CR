"""Testes unitarios do runner de OBs Prioridade Carregamento (run_obs_prioridade_carregamento.py)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import hub_runner as hr
import hub_whatsapp as hw
import obs_cards_runner as ocr
import pytest
from tests.carregadores_modulos import carregar_modulo_automacao

pytestmark = pytest.mark.unitario

# Os dublês de teste sao deliberadamente minimos (um metodo cada).
# pylint: disable=too-few-public-methods

RAIZ_REPO = Path(__file__).resolve().parents[2]
OPC_DIR = RAIZ_REPO / "OBs Prioridade Carregamento"
ro: Any = carregar_modulo_automacao(
    "run_obs_prioridade_carregamento", OPC_DIR / "run_obs_prioridade_carregamento.py"
)

DESTINO_ENV = "AUTOMACAO_ALERT_WHATSAPP"
DESTINO = "TESTE-DESTINO-OPC-0001"
EXEC_ID = "EXEC-TESTE-OPC-0001"
PNG = b"\x89PNG-teste"
ESTADO_TMP = {"notified": {"1001": {"janela": "D0", "codigo_fase": 40}}}
EXTRACAO_OK = hr.PythonStepResult(
    success=True,
    idempotent=False,
    non_retryable=False,
    output="",
    exit_code=0,
    attempts=1,
)
CardSpec = tuple[str, str, str, tuple[str, ...]]


class _ExtractFalso:
    """Dublê de hr.run_python_step para extract_opc.py."""

    def __init__(
        self, resposta: hr.PythonStepResult | BaseException, grava_tmp: bool
    ) -> None:
        self.resposta = resposta
        self.grava_tmp = grava_tmp
        self.chamadas: list[hr.PythonStepSpec] = []

    def __call__(
        self, _ctx: Any, spec: hr.PythonStepSpec, **_kwargs: object
    ) -> hr.PythonStepResult:
        self.chamadas.append(spec)
        if isinstance(self.resposta, BaseException):
            raise self.resposta
        pasta = Path(spec.script_path).parent
        if self.grava_tmp:
            (pasta / "opc_state.json.tmp").write_text(
                json.dumps(ESTADO_TMP), encoding="utf-8"
            )
            (pasta / "opc_result.json").write_text(
                json.dumps({"record_counts": {"qualified": 2, "notified": 2}}),
                encoding="utf-8",
            )
        return self.resposta


class _FormatadorFalso:
    """Dublê de ocr.executar_formatador."""

    def __init__(self, codigo: int, cards: tuple[CardSpec, ...]) -> None:
        self.codigo = codigo
        self.cards = cards

    def __call__(self, _ctx: Any, caminhos: ocr.Caminhos) -> int:
        if self.codigo != 0:
            return self.codigo
        manifesto = [
            {
                "phase_key": chave,
                "image_path": imagem,
                "caption": legenda,
                "ob_ids": list(obs),
            }
            for chave, imagem, legenda, obs in self.cards
        ]
        for _, imagem, legenda, _ in self.cards:
            (caminhos.pasta / imagem).write_bytes(PNG)
            caminhos.mensagem.write_text(legenda, encoding="utf-8")
        caminhos.manifesto.write_text(json.dumps(manifesto), encoding="utf-8")
        return 0


class _WhatsAppFalso:
    """Dublê de hw.send_whatsapp."""

    def __init__(
        self, codigo: int, resultados: list[dict[str, Any]] | None = None
    ) -> None:
        self.codigo = codigo
        self.resultados = resultados
        self.chamadas: list[dict[str, Any]] = []

    def __call__(self, _ctx: Any, **kwargs: Any) -> int:
        self.chamadas.append(kwargs)
        batch_out = kwargs.get("batch_result_file")
        if batch_out is not None and self.resultados is not None:
            Path(batch_out).write_text(json.dumps(self.resultados), encoding="utf-8")
        return self.codigo


class _MutexFalso:
    """Substituto do mutex global Windows."""

    def __init__(self, _chave: str, **_kwargs: object) -> None:
        pass

    def __enter__(self) -> _MutexFalso:
        return self

    def __exit__(self, _t: object, _v: object, _r: object) -> None:
        return None


@dataclass
class _Cenario:
    extract: hr.PythonStepResult | BaseException = EXTRACAO_OK
    grava_tmp: bool = True
    formato: int = 0
    cards: tuple[CardSpec, ...] = (("page_01", "card.png", "Legenda 1", ("1001",)),)
    envio_codigo: int = 0
    lote: list[dict[str, Any]] | None = None


@pytest.fixture(autouse=True)
def _ambiente_isolado(monkeypatch: pytest.MonkeyPatch) -> None:
    for chave in (
        "HUB_TRACE_ID",
        "ORACLE_CONNECT_STRING",
        "ORACLE_DRIVER_MODE",
        "ORACLE_QUEUE_DIR",
        "ENVIRONMENT",
    ):
        monkeypatch.delenv(chave, raising=False)
    monkeypatch.setenv(DESTINO_ENV, DESTINO)


@pytest.fixture(name="pasta")
def _pasta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(hr, "free_disk_gb", lambda _caminho: 10.0)
    (tmp_path / "extract_opc.py").write_text("# mock\n", encoding="utf-8")
    (tmp_path / "format_message.py").write_text("# mock\n", encoding="utf-8")
    (tmp_path / "whatsapp-config.json").write_text(
        json.dumps(
            {
                "app": {"enabled": True},
                "auth": {"clientId": "hub-global"},
                "target": {
                    "enabled": True,
                    "type": "group",
                    "contactIdEnv": DESTINO_ENV,
                },
                "message": {"textFile": "message.txt", "sendAttachment": True},
                "paths": {"attachmentPath": "card.png"},
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def _rodar(
    monkeypatch: pytest.MonkeyPatch,
    pasta: Path,
    cenario: _Cenario,
    *,
    dry_run: bool = False,
) -> tuple[int, ocr.Caminhos, _WhatsAppFalso]:
    monkeypatch.setattr(
        hr, "run_python_step", _ExtractFalso(cenario.extract, cenario.grava_tmp)
    )
    monkeypatch.setattr(
        ocr, "executar_formatador", _FormatadorFalso(cenario.formato, cenario.cards)
    )
    wa = _WhatsAppFalso(cenario.envio_codigo, cenario.lote)
    monkeypatch.setattr(hw, "send_whatsapp", wa)
    monkeypatch.setattr(hr, "AutomationMutex", _MutexFalso)
    caminhos = ro.Caminhos.da_pasta(pasta, pasta)
    ctx = hr.create_run_context(
        hr.AutomationSpec(
            automacao=ro.AUTOMACAO,
            slug=ro.SLUG_LOG,
            trace_slug=ro.SLUG_TRACE,
            lock_key=ro.CHAVE_LOCK,
            log_dir=pasta / "Logs",
            non_failure_codes=ro.CODIGOS_SEM_FALHA,
        ),
        exec_id=EXEC_ID,
        telemetry=None,
        project_root=pasta,
    )
    codigo = ro.executar(ctx, caminhos, dry_run=dry_run)
    return codigo, caminhos, wa


def test_identidade_e_caminhos_opc() -> None:
    assert ro.AUTOMACAO == "OBs Prioridade Carregamento"
    assert ro.CHAVE_LOCK == "OPC-08"
    assert ro.CODIGOS_SEM_FALHA == (0, 2, 22)
    caminhos = ro.Caminhos.da_pasta(OPC_DIR, RAIZ_REPO)
    assert caminhos.extract_py.name == "extract_opc.py"
    assert caminhos.estado.name == "opc_state.json"
    assert caminhos.estado_tmp.name == "opc_state.json.tmp"
    assert caminhos.resultado.name == "opc_result.json"


def test_executar_fluxo_feliz_card_unico_e_dry_run(
    pasta: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cod_dry, cam_dry, wa_dry = _rodar(monkeypatch, pasta, _Cenario(), dry_run=True)
    assert cod_dry == 0
    assert not wa_dry.chamadas
    assert not cam_dry.estado.exists()

    cod, cam, wa = _rodar(monkeypatch, pasta, _Cenario())
    assert cod == 0
    assert len(wa.chamadas) == 1
    assert cam.estado.is_file()
    assert not cam.estado_tmp.exists()


def test_executar_lote_partial_sent_e_idempotencia_e_main(
    pasta: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cards = (
        ("page_01", "card_01.png", "Cap 1", ("1001",)),
        ("page_02", "card_02.png", "Cap 2", ("1002",)),
    )
    cod_parcial, cam_p, _ = _rodar(
        monkeypatch,
        pasta,
        _Cenario(
            cards=cards,
            envio_codigo=1,
            lote=[
                {"phase_key": "page_01", "success": True},
                {"phase_key": "page_02", "success": False},
            ],
        ),
    )
    assert cod_parcial == 4
    assert not cam_p.estado_tmp.exists()

    cod_idem, cam_i, wa_i = _rodar(
        monkeypatch,
        pasta,
        _Cenario(
            extract=hr.PythonStepResult(
                success=False,
                idempotent=True,
                non_retryable=False,
                output="",
                exit_code=2,
                attempts=1,
            ),
            grava_tmp=False,
        ),
    )
    assert cod_idem == 2
    assert not wa_i.chamadas
    assert not cam_i.estado_tmp.exists()

    chamado: dict[str, Any] = {}
    monkeypatch.setattr(
        ocr,
        "rodar_cli",
        lambda spec, odir, raiz, argv: chamado.update(
            {"spec": spec, "odir": odir, "raiz": raiz, "argv": argv}
        )
        or 0,
    )
    assert ro.main(["MANUAL", "--dry-run"]) == 0
    assert chamado["spec"].chave_lock == "OPC-08"
    assert chamado["argv"] == ["MANUAL", "--dry-run"]


def test_executar_bordas_reaut_adiado_formato_e_desabilitado(
    pasta: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cod_fmt, cam_fmt, _ = _rodar(monkeypatch, pasta, _Cenario(formato=1))
    assert cod_fmt == 4
    assert not cam_fmt.estado_tmp.exists()

    for wa_code, expected in ((21, 21), (22, 22), (1, 4)):
        cod, cam, _ = _rodar(
            monkeypatch,
            pasta,
            _Cenario(envio_codigo=wa_code),
        )
        assert cod == expected
        assert not cam.estado_tmp.exists()

    (pasta / "whatsapp-config.json").write_text(
        json.dumps(
            {
                "app": {"enabled": False},
                "auth": {"clientId": "hub-global"},
                "target": {
                    "enabled": True,
                    "type": "group",
                    "contactIdEnv": DESTINO_ENV,
                },
            }
        ),
        encoding="utf-8",
    )
    cod_off, _, wa_off = _rodar(monkeypatch, pasta, _Cenario())
    assert cod_off == 2
    assert not wa_off.chamadas
