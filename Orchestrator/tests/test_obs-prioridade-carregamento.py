# Residual: obs-prioridade-carregamento e o nome do arquivo sao contrato com Tools/New-Automation.ps1.
# pylint: disable=invalid-name
"""Testes de integracao e renderizacao de cards/legendas da OPC-08."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import hub_whatsapp as hw
import pytest
from PIL import Image
from tests.carregadores_modulos import acessar_privado

_OPC_DIR = Path(__file__).resolve().parents[2] / "OBs Prioridade Carregamento"
_MODULOS_OPC = (
    "opc_format_test",
    "opc_extract_test",
    "opc_config_test",
    "opc.caption",
    "opc.card",
    "opc.rules",
    "opc.config",
    "opc",
    "format_message",
    "extract_opc",
)


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_opc() -> Any:
    """Limpa modulos locais da OPC-08 e sys.path ao fim do modulo de testes."""
    for nome in _MODULOS_OPC:
        sys.modules.pop(nome, None)
    yield
    for nome in _MODULOS_OPC:
        sys.modules.pop(nome, None)
    while str(_OPC_DIR) in sys.path:
        sys.path.remove(str(_OPC_DIR))


def _load_opc_module(mod_name: str, filename: str) -> ModuleType:
    if str(_OPC_DIR) not in sys.path:
        sys.path.insert(0, str(_OPC_DIR))
    mod_path = _OPC_DIR / filename
    spec = importlib.util.spec_from_file_location(mod_name, mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_opc_format() -> ModuleType:
    return _load_opc_module("opc_format_test", "format_message.py")


def _load_opc_extract() -> ModuleType:
    return _load_opc_module("opc_extract_test", "extract_opc.py")


def _fake_datetime_class(fixed: datetime) -> type:
    class _FixedDT:
        @classmethod
        def now(cls) -> datetime:
            return fixed

        @classmethod
        def strptime(cls, s: str, fmt: str) -> datetime:
            return datetime.strptime(s, fmt)

    return _FixedDT


_COLS_EXTRACT = [
    "NUMERO_OB",
    "PEDIDO",
    "TIPO_PEDIDO",
    "SUBTIPO_PEDIDO",
    "TIPO_DESTINO",
    "PROGRAMACAO",
    "OBS_ITEM",
    "EH_COMPLEMENTO",
    "FILIAL",
    "EXPEDIREM",
    "OB_STATUS",
    "PLACA_KANBAN",
    "ALTERNATIVO",
    "DESCRICAO",
    "SEQUENCIA_FASE",
    "CODIGO_FASE",
    "DESCRICAO_FASE",
    "HORAS_PARADO",
    "QT_PECAS",
    "QT_KILOS",
]


def _raw_tuple(**kw: Any) -> tuple[Any, ...]:
    ob = int(kw["ob"])
    descr_fase = str(kw["descr_fase"])
    return (
        ob,
        100 + ob,
        int(kw.get("tipo_pedido", 2)),
        int(kw.get("subtipo_pedido", 1)),
        str(kw["destino"]),
        "2527",
        "",
        "N",
        str(kw["filial"]),
        str(kw["expedirem"]),
        1,
        "A1",
        "010",
        descr_fase,
        1,
        int(kw["fase"]),
        descr_fase,
        float(kw["horas"]),
        10,
        50.0,
    )


def _setup_extract_sandbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[ModuleType, Path, Path, Path]:
    ext = _load_opc_extract()
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        (_OPC_DIR / "config.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    sql_file = tmp_path / "query.sql"
    sql_file.write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    result_file = tmp_path / "opc_result.json"
    state_file = tmp_path / "opc_state.json"
    state_tmp = tmp_path / "opc_state.json.tmp"

    monkeypatch.setattr(ext, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(ext, "SQL_FILE", sql_file)
    monkeypatch.setattr(ext, "RESULT_FILE", result_file)
    monkeypatch.setattr(ext, "STATE_FILE", state_file)
    monkeypatch.setattr(ext, "STATE_TMP_FILE", state_tmp)
    monkeypatch.setattr(ext, "load_dotenv", lambda *_a, **_k: None)
    monkeypatch.setattr(ext, "resolve_oracle_credentials", lambda *_a, **_k: object())
    monkeypatch.setattr(ext, "init_thick_mode", lambda *_a, **_k: None)
    monkeypatch.delenv("OPC_DATA_OP_OVERRIDE", raising=False)
    monkeypatch.setattr(ext.sys, "argv", ["extract_opc.py", "TESTE-OPC"])
    return ext, result_file, state_file, state_tmp


def _setup_format_sandbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, arg_tag: str
) -> tuple[ModuleType, dict[str, Path]]:
    fmt = _load_opc_format()
    paths = {
        "result": tmp_path / "opc_result.json",
        "message": tmp_path / "message.txt",
        "card": tmp_path / "card.png",
        "manifest": tmp_path / "cards_manifest.json",
        "config": tmp_path / "config.json",
    }
    paths["config"].write_text(
        (_OPC_DIR / "config.json").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(fmt, "CONFIG_FILE", paths["config"])
    monkeypatch.setattr(fmt, "RESULT_FILE", str(paths["result"]))
    monkeypatch.setattr(fmt, "MESSAGE_FILE", str(paths["message"]))
    monkeypatch.setattr(fmt, "CARD_FILE", str(paths["card"]))
    monkeypatch.setattr(fmt, "CARDS_MANIFEST_FILE", str(paths["manifest"]))
    monkeypatch.setattr(fmt.sys, "argv", ["format_message.py", arg_tag])
    return fmt, paths


def _spy_draw_texts(
    fmt: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, float, Any, Any]]:
    desenhos: list[tuple[str, float, Any, Any]] = []
    orig_text = fmt.ImageDraw.ImageDraw.text

    def spy_text(
        self: Any, xy: tuple[float, float], text: str, *args: Any, **kwargs: Any
    ) -> Any:
        desenhos.append((text, float(xy[0]), kwargs.get("font"), kwargs.get("fill")))
        return orig_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(fmt.ImageDraw.ImageDraw, "text", spy_text)
    return desenhos


def _make_card_row(**kw: Any) -> dict[str, Any]:
    tipo_pedido = int(kw.get("tipo_pedido", 2))
    return {
        "NUMERO_OB": str(kw["ob"]),
        "PEDIDO": 18029,
        "TIPO_PEDIDO": tipo_pedido,
        "SUBTIPO_PEDIDO": 2 if tipo_pedido == 3 else 1,
        "TIPO_DESTINO": str(kw["destino"]),
        "JANELA": str(kw["janela"]),
        "CODIGO_FASE": int(kw["fase"]),
        "DESCRICAO_FASE": str(kw["descr_fase"]),
        "PLACA_KANBAN": "A012",
        "PROGRAMACAO": "4421",
        "FILIAL": str(kw["filial"]),
        "EXPEDIREM": str(kw["expedirem"]),
        "ALTERNATIVO": "01051",
        "DESCRICAO": "RIBANA 30/1 OE PRETO",
        "QT_PECAS": 20,
        "QT_KILOS": 240.5,
        "HORAS_PARADO": 14.0,
        "TEMPO_PARADO_FMT": "14h",
        "TAGS": list(kw["tags"]),
        "CQ_DETALHE": str(kw.get("cq_detalhe", "")),
    }


def test_obs_prioridade_carregamento_scaffold_contract_files_exist() -> None:
    root = Path(__file__).resolve().parents[2]
    for rel in (
        "run.ps1",
        "run_obs_prioridade_carregamento.py",
        "automation.manifest.json",
        "README.md",
        "CONTEXT.md",
        "config.json",
        "extract_opc.py",
        "format_message.py",
        "opc/config.py",
        "opc/rules.py",
        "opc/card.py",
        "opc/caption.py",
        "queries/obs_prioridade_carregamento.sql",
    ):
        assert (_OPC_DIR / rel).exists(), rel
    assert (
        root / "docs" / "runbooks" / "obs-prioridade-carregamento-runbook.md"
    ).exists()

    cfg_mod = _load_opc_module("opc_config_test", "opc/config.py")
    cfg_real = cfg_mod.OpcConfig.from_file(_OPC_DIR / "config.json")
    assert cfg_real.max_obs_por_card >= 1
    wa_cfg = json.loads((_OPC_DIR / "whatsapp-config.json").read_text(encoding="utf-8"))
    assert wa_cfg["target"]["contactIdEnv"] == "AUTOMACAO_ALERT_WHATSAPP"


def test_extract_opc_cenario_cruzado_filial_dispara_cliente_madrugada(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, result_file, state_file, state_tmp = _setup_extract_sandbox(
        monkeypatch, tmp_path
    )
    state_file.write_text(
        json.dumps(
            {
                "notified": {
                    "8801": {
                        "tipo_destino": "CLIENTE",
                        "janela": "D-1",
                        "codigo_fase": 10,
                        "nc_cq": "",
                    },
                    "7701": {
                        "tipo_destino": "FILIAL",
                        "janela": "D0",
                        "codigo_fase": 40,
                        "nc_cq": "",
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 12, 2, 2, 0, 0))
    )
    rows = [
        _raw_tuple(
            ob=1001,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261201",
            fase=40,
            descr_fase="TIN-TINGIMENTO",
            horas=5.0,
        ),
        _raw_tuple(
            ob=2001,
            destino="CLIENTE",
            filial="FIRENZE INDUSTRIA, COMERCIO E SERVICOS LTDA",
            expedirem="20261203",
            fase=10,
            descr_fase="MTG-MONTAGEM",
            horas=1.0,
            tipo_pedido=0,
            subtipo_pedido=4,
        ),
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows))

    assert ext.main() == 0
    assert state_tmp.exists()
    snap = json.loads(result_file.read_text(encoding="utf-8"))
    assert snap["schema_version"] == "2.0"
    assert snap["data_operacional_filiais"] == "2026-12-01"
    assert snap["data_operacional_clientes"] == "2026-12-02"
    assert snap["blocos"]["filiais"]["notificar"] is True
    assert snap["blocos"]["clientes"]["notificar"] is False
    assert snap["blocos"]["clientes"]["motivo_silencio"] == "madrugada"
    assert [r["NUMERO_OB"] for r in snap["rows"]] == ["1001"]
    assert snap["record_counts"]["qualified"] == 2
    assert snap["record_counts"]["notified"] == 1
    assert snap["record_counts"]["suppressed"] == 1
    tmp_data = json.loads(state_tmp.read_text(encoding="utf-8"))
    assert set(tmp_data["notified"]) == {"1001", "8801"}
    assert tmp_data["notified"]["8801"]["tipo_destino"] == "CLIENTE"


def test_extract_opc_cenario_cruzado_cliente_dispara_filial_sem_mudanca(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, result_file, state_file, state_tmp = _setup_extract_sandbox(
        monkeypatch, tmp_path
    )
    state_file.write_text(
        json.dumps(
            {
                "notified": {
                    "1001": {
                        "tipo_destino": "FILIAL",
                        "janela": "D-1",
                        "codigo_fase": 10,
                        "nc_cq": "",
                    },
                    "8801": {
                        "tipo_destino": "CLIENTE",
                        "janela": "D-1",
                        "codigo_fase": 10,
                        "nc_cq": "",
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 12, 2, 14, 0, 0))
    )
    rows = [
        _raw_tuple(
            ob=1001,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261203",
            fase=10,
            descr_fase="MTG-MONTAGEM",
            horas=1.0,
        ),
        _raw_tuple(
            ob=2002,
            destino="CLIENTE",
            filial="LÉO MALHAS",
            expedirem="20261202",
            fase=40,
            descr_fase="TIN-TINGIMENTO",
            horas=4.0,
            tipo_pedido=3,
            subtipo_pedido=2,
        ),
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows))

    assert ext.main() == 0
    assert state_tmp.exists()
    snap = json.loads(result_file.read_text(encoding="utf-8"))
    assert snap["blocos"]["filiais"]["notificar"] is False
    assert snap["blocos"]["filiais"]["motivo_silencio"] == "d1_sem_mudanca"
    assert snap["blocos"]["clientes"]["notificar"] is True
    assert [r["NUMERO_OB"] for r in snap["rows"]] == ["2002"]
    assert "TERC" in snap["rows"][0]["TAGS"]
    tmp_data = json.loads(state_tmp.read_text(encoding="utf-8"))
    assert set(tmp_data["notified"]) == {"1001", "2002"}
    assert tmp_data["notified"]["1001"]["tipo_destino"] == "FILIAL"


def test_extract_opc_ambos_silenciados_exit2_sem_tmp(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, result_file, _, state_tmp = _setup_extract_sandbox(monkeypatch, tmp_path)
    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 12, 2, 2, 0, 0))
    )
    rows = [
        _raw_tuple(
            ob=1002,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=10,
            descr_fase="MTG-MONTAGEM",
            horas=1.0,
        ),
        _raw_tuple(
            ob=2003,
            destino="CLIENTE",
            filial="AGRESTE MALHAS LTDA",
            expedirem="20261203",
            fase=10,
            descr_fase="MTG-MONTAGEM",
            horas=1.0,
            tipo_pedido=0,
            subtipo_pedido=4,
        ),
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows))

    assert ext.main() == 2
    assert not state_tmp.exists(), "ambos silenciados nao podem gerar .tmp"
    snap = json.loads(result_file.read_text(encoding="utf-8"))
    assert snap["blocos"]["filiais"]["notificar"] is False
    assert snap["blocos"]["filiais"]["motivo_silencio"] == "madrugada"
    assert snap["blocos"]["clientes"]["notificar"] is False
    assert snap["blocos"]["clientes"]["motivo_silencio"] == "madrugada"
    assert snap["record_counts"]["qualified"] == 2
    assert snap["record_counts"]["notified"] == 0
    assert snap["record_counts"]["suppressed"] == 2


def test_format_message_main_cards_separados_filiais_e_clientes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt, paths = _setup_format_sandbox(monkeypatch, tmp_path, "TESTE-MULTI")
    assert fmt.main() == 1

    desenhos = _spy_draw_texts(fmt, monkeypatch)
    paths["card"].write_bytes(b"stale")
    payload: dict[str, Any] = {
        "schema_version": "2.0",
        "data_operacional": "2026-12-01",
        "data_operacional_filiais": "2026-12-01",
        "data_operacional_clientes": "2026-12-02",
        "blocos": {
            "filiais": {
                "tipo_destino": "FILIAL",
                "habilitado": True,
                "notificar": True,
                "data_operacional": "2026-12-01",
                "contagem_janelas": {"ATRASADO": 0, "D0": 1, "D-1": 0},
                "placar": [
                    {
                        "janela": "D0",
                        "filial": "BLUMENAU/SC",
                        "expedirem": "20261201",
                        "prontas": 3,
                        "pendentes": 1,
                        "total": 4,
                        "pct_prontas": 75,
                    }
                ],
                "rows": [
                    _make_card_row(
                        ob="195100",
                        janela="D0",
                        destino="FILIAL",
                        filial="BLUMENAU/SC",
                        expedirem="20261201",
                        fase=40,
                        descr_fase="TIN-TINGIMENTO",
                        tags=["NOVA"],
                    )
                ],
            },
            "clientes": {
                "tipo_destino": "CLIENTE",
                "habilitado": True,
                "notificar": True,
                "data_operacional": "2026-12-02",
                "contagem_janelas": {"ATRASADO": 0, "D0": 1, "D-1": 0},
                "placar": [
                    {
                        "janela": "D0",
                        "filial": "LÉO MALHAS",
                        "expedirem": "20261202",
                        "prontas": 1,
                        "pendentes": 1,
                        "total": 2,
                        "pct_prontas": 50,
                    }
                ],
                "rows": [
                    _make_card_row(
                        ob="195200",
                        janela="D0",
                        destino="CLIENTE",
                        filial="LÉO MALHAS",
                        expedirem="20261202",
                        fase=80,
                        descr_fase="CLC-CALANDRA",
                        tags=["NOVA", "TERC"],
                        tipo_pedido=3,
                    )
                ],
            },
        },
        "rows": [],
    }
    paths["result"].write_text(json.dumps(payload), encoding="utf-8")

    assert fmt.main() == 0
    assert not paths["card"].exists()
    for nome in ("card_01.png", "card_02.png"):
        card_path = tmp_path / nome
        assert card_path.is_file()
        with Image.open(card_path) as img:
            assert img.format == "PNG"
            assert img.width == fmt.CARD_W
            assert img.width / img.height <= 3.0

    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    assert len(manifest) == 2
    assert manifest[0]["phase_key"] == "filial_01"
    assert manifest[0]["image_path"] == "card_01.png"
    assert "*VENDAS PROGRAMADAS · FILIAIS*" in manifest[0]["caption"]
    assert manifest[1]["phase_key"] == "cliente_01"
    assert manifest[1]["image_path"] == "card_02.png"
    assert "*CLIENTES · VENDA / TERCEIROS*" in manifest[1]["caption"]
    assert paths["message"].read_text(encoding="utf-8") == manifest[0]["caption"]

    textos = {t for t, _, _, _ in desenhos}
    assert "OBs Vendas Programadas · Filiais" in textos
    assert "OBs Clientes · Venda e Terceiros" in textos
    assert "Filial" in textos
    assert "Cliente" in textos
    assert "TERC" in textos


def test_format_message_main_card_unico_clientes_e_exit2_sem_blocos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt, paths = _setup_format_sandbox(monkeypatch, tmp_path, "TESTE-CLI")
    desenhos = _spy_draw_texts(fmt, monkeypatch)

    blocos_so_cli: dict[str, Any] = {
        "filiais": {
            "tipo_destino": "FILIAL",
            "habilitado": True,
            "notificar": False,
            "motivo_silencio": "d1_sem_mudanca",
            "data_operacional": "2026-12-01",
            "contagem_janelas": {"ATRASADO": 0, "D0": 0, "D-1": 1},
            "placar": [],
            "rows": [
                _make_card_row(
                    ob="195100",
                    janela="D-1",
                    destino="FILIAL",
                    filial="BLUMENAU/SC",
                    expedirem="20261202",
                    fase=10,
                    descr_fase="MTG",
                    tags=["TRAVADA"],
                )
            ],
        },
        "clientes": {
            "tipo_destino": "CLIENTE",
            "habilitado": True,
            "notificar": True,
            "data_operacional": "2026-12-02",
            "contagem_janelas": {"ATRASADO": 0, "D0": 1, "D-1": 0},
            "placar": [],
            "rows": [
                _make_card_row(
                    ob="195201",
                    janela="D0",
                    destino="CLIENTE",
                    filial="FIRENZE",
                    expedirem="20261202",
                    fase=40,
                    descr_fase="TIN-TINGIMENTO",
                    tags=["NOVA", "TERC"],
                    tipo_pedido=3,
                )
            ],
        },
    }
    payload_so_clientes: dict[str, Any] = {
        "schema_version": "2.0",
        "data_operacional": "2026-12-01",
        "data_operacional_filiais": "2026-12-01",
        "data_operacional_clientes": "2026-12-02",
        "blocos": blocos_so_cli,
        "rows": [],
    }
    paths["result"].write_text(json.dumps(payload_so_clientes), encoding="utf-8")

    assert fmt.main() == 0
    assert paths["card"].is_file()
    assert not (tmp_path / "card_01.png").exists()
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    assert len(manifest) == 1
    assert manifest[0]["phase_key"] == "cliente_01"
    assert manifest[0]["image_path"] == "card.png"
    assert "*CLIENTES · VENDA / TERCEIROS*" in manifest[0]["caption"]
    textos = {t for t, _, _, _ in desenhos}
    assert "OBs Clientes · Venda e Terceiros" in textos
    assert "Cliente" in textos
    assert "OBs Vendas Programadas · Filiais" not in textos

    # Nenhum bloco ativo -> exit 2
    payload_sem_ativos: dict[str, Any] = {
        **payload_so_clientes,
        "blocos": {
            **blocos_so_cli,
            "clientes": {**blocos_so_cli["clientes"], "notificar": False},
        },
    }
    paths["result"].write_text(json.dumps(payload_sem_ativos), encoding="utf-8")
    assert fmt.main() == 2


def test_tags_extremas_e_terc_cabem_na_coluna_status_sem_corte(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt = _load_opc_format()
    card_mod = sys.modules["opc.card"]
    col_tags = fmt.COLUMN_SPECS_CLIENTE[10]
    limites_x = (
        card_mod.scale_px(col_tags.x),
        card_mod.scale_px(col_tags.x + col_tags.width),
    )
    desenhos = _spy_draw_texts(fmt, monkeypatch)

    base_row = _make_card_row(
        ob="195200",
        janela="D0",
        destino="CLIENTE",
        filial="LÉO MALHAS",
        expedirem="20261201",
        fase=160,
        descr_fase="CDQ-CQ",
        tags=["NOVA"],
        tipo_pedido=3,
    )
    base_row["PLACA_KANBAN"] = "-"
    base_payload: dict[str, Any] = {
        "data_operacional": "2026-12-01",
        "data_operacional_clientes": "2026-12-01",
        "contagem_janelas": {"ATRASADO": 0, "D0": 1, "D-1": 0},
        "placar": [],
        "rows": [base_row],
    }

    for specs in (fmt.COLUMN_SPECS_FILIAL, fmt.COLUMN_SPECS_CLIENTE):
        assert specs[10].x - (specs[9].x + specs[9].width) >= 20

    fmt.build_card_image(
        base_payload, str(tmp_path / "opc_kanban_hifen.png"), tipo_card="CLIENTE"
    )
    assert fmt.LIGHT_TEXT_MUTED == (107, 114, 128)
    assert any(t == "—" and fill == fmt.LIGHT_TEXT_MUTED for t, _, _, fill in desenhos)

    for idx, tags in enumerate(
        (
            [">12h PÓS-TIN", "TRAVADA", "NC CQ", "TERC", "COMPL"],
            ["FALTA EMBALAR", "TRAVADA", "TERC", "COMPL"],
            [">4h PÓS-TIN", "TRAVADA", "NC CQ", "COMPL"],
        )
    ):
        desenhos.clear()
        fmt.build_card_image(
            {**base_payload, "rows": [{**base_row, "TAGS": tags}]},
            str(tmp_path / f"opc_tags_{idx}.png"),
            tipo_card="CLIENTE",
        )
        por_texto = {t: x for t, x, _, _ in desenhos}
        for tag in tags:
            assert tag in por_texto, f"tag '{tag}' foi cortada no card {idx}"
            assert limites_x[0] <= por_texto[tag] < limites_x[1]


def test_card_padrao_claro_mpt_sem_zebra_e_total_geral(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt = _load_opc_format()
    card_mod = sys.modules["opc.card"]
    desenhos = _spy_draw_texts(fmt, monkeypatch)

    payload_claro: dict[str, Any] = {
        "data_operacional": "2026-12-01",
        "contagem_janelas": {"ATRASADO": 1, "D0": 2, "D-1": 1},
        "placar_filiais": [
            {
                "janela": "ATRASADO",
                "filial": "CARUARU1/PE",
                "expedirem": "20261130",
                "prontas": 2,
                "pendentes": 1,
                "total": 3,
                "pct_prontas": 67,
            },
            {
                "janela": "D0",
                "filial": "BLUMENAU/SC",
                "expedirem": "20261201",
                "prontas": 4,
                "pendentes": 1,
                "total": 5,
                "pct_prontas": 80,
            },
        ],
        "rows": [
            _make_card_row(
                ob="195045",
                janela="ATRASADO",
                destino="FILIAL",
                filial="CARUARU1/PE",
                expedirem="20261130",
                fase=160,
                descr_fase="CDQ-CQ",
                tags=["TRAVADA", "NC CQ"],
                cq_detalhe="NC: MANCHA (TINTURARIA)",
            ),
            _make_card_row(
                ob="195100",
                janela="D0",
                destino="FILIAL",
                filial="BLUMENAU/SC",
                expedirem="20261201",
                fase=40,
                descr_fase="TIN-TINGIMENTO",
                tags=["NOVA"],
            ),
            _make_card_row(
                ob="195101",
                janela="D0",
                destino="FILIAL",
                filial="BLUMENAU/SC",
                expedirem="20261201",
                fase=40,
                descr_fase="TIN-TINGIMENTO",
                tags=["AVANÇOU", "COMPL"],
            ),
            _make_card_row(
                ob="195102",
                janela="D-1",
                destino="FILIAL",
                filial="APUCARANA1/PR",
                expedirem="20261202",
                fase=10,
                descr_fase="MTG-MONTAGEM",
                tags=["PRÉ-TIN"],
            ),
        ],
    }

    out_png = tmp_path / "opc_light_mpt.png"
    fmt.build_card_image(payload_claro, str(out_png), tipo_card="FILIAL")
    assert out_png.is_file()
    with Image.open(out_png) as img:
        assert img.width == fmt.CARD_W
        assert img.width / img.height <= 3.0
        assert img.getpixel((0, 0)) == (255, 255, 255)
        assert img.getpixel((card_mod.PAD + 500, card_mod.PAD + 15)) == (68, 114, 196)
        assert img.getpixel((0, img.height - 1)) == (244, 246, 250)
        # Duas linhas seguidas de D0 devem compartilhar fundo branco #FFFFFF (sem zebra)
        y_primeira_d0 = (
            card_mod.PAD
            + card_mod.HEADER_H
            + card_mod.SECTION_GAP
            + card_mod.PLACAR_CARD_H
            + card_mod.SECTION_GAP
            + card_mod.COL_HEADER_H
            + 2 * card_mod.SECTION_H
            + 2 * card_mod.PHASE_H
            + card_mod.ROW_H
            + card_mod.SUBROW_CQ_H
            + 10
        )
        y_segunda_d0 = y_primeira_d0 + card_mod.ROW_H
        assert img.getpixel((card_mod.CARD_W - card_mod.PAD - 10, y_primeira_d0)) == (
            255,
            255,
            255,
        )
        assert img.getpixel((card_mod.CARD_W - card_mod.PAD - 10, y_segunda_d0)) == (
            255,
            255,
            255,
        )

    textos = {t for t, _, _, _ in desenhos}
    assert "Total Geral (4 OBs)" in textos
    assert "CQ · NC" in textos
    assert "NC: MANCHA (TINTURARIA)" in textos
    assert "4 OBs em alerta" in textos
    assert not any(t.startswith("Exibindo ") and t.endswith("OB(s)") for t in textos)
    chrome_fn = acessar_privado(card_mod, "_build_opc_chrome")
    chrome_obj = chrome_fn(payload_claro, payload_claro["rows"], None, 4, "FILIAL")
    assert not hasattr(chrome_obj, "right_sub")

    # Borda com rows vazia não quebra renderização e preserva aspecto WhatsApp
    out_vazio = tmp_path / "opc_light_vazio.png"
    fmt.build_card_image(
        {"data_operacional": "2026-12-01", "contagem_janelas": {}, "rows": []},
        str(out_vazio),
        tipo_card="FILIAL",
    )
    with Image.open(out_vazio) as img_vazio:
        assert img_vazio.width == fmt.CARD_W
        assert img_vazio.width / img_vazio.height <= 3.0


def test_opc_foco_datas_e_valores_nao_finitos(tmp_path: Path) -> None:
    fmt = _load_opc_format()

    rows_datas = [
        {"EXPEDIREM": "20261201", "FILIAL": "APUCARANA1/PR", "QT_KILOS": 10.0},
        {"EXPEDIREM": "20261130", "FILIAL": "APUCARANA1/PR", "QT_KILOS": 15.0},
    ]
    assert (
        acessar_privado(fmt, "_section_title_text")("ATRASADO", "ATRASADO", rows_datas)
        == "ATRASADO · entrega 30/11, 01/12"
    )
    linha = acessar_privado(fmt, "_montar_linha_janela")("ATRASADO", rows_datas, [])
    assert "Atrasado (30/11, 01/12):" in linha

    assert acessar_privado(fmt, "_fmt_kg")(float("nan")) == "-"
    assert acessar_privado(fmt, "_fmt_kg")(float("inf")) == "-"
    assert acessar_privado(fmt, "_fmt_kg_int")(float("nan")) == "0"
    assert acessar_privado(fmt, "_safe_int_nonneg")("abc") == 0

    payload_inf = {
        "data_operacional": "2026-12-01",
        "contagem_janelas": {"D0": None},
        "placar_filiais": [
            {
                "janela": "D0",
                "filial": "BLUMENAU/SC",
                "expedirem": "20261201",
                "prontas": None,
                "total": 2,
                "pct_prontas": None,
            }
        ],
        "rows": [
            {
                "NUMERO_OB": "3001",
                "JANELA": "D0",
                "FILIAL": "CR-BLUMENAU/SC",
                "EXPEDIREM": "20261201",
                "QT_PECAS": float("inf"),
                "QT_KILOS": float("nan"),
                "TEMPO_PARADO_FMT": "1h",
                "CODIGO_FASE": 10,
                "DESCRICAO_FASE": "10-TEC",
                "TAGS": ["NOVA"],
            }
        ],
    }
    assert acessar_privado(fmt, "_totais_pagina")(payload_inf["rows"]) == (0, 0.0)
    card_inf = tmp_path / "card_inf.png"
    fmt.build_card_image(payload_inf, str(card_inf))
    assert card_inf.is_file()

    legenda = fmt.build_message(payload_inf, tipo_card="CLIENTE")
    assert "nan" not in legenda.lower() and "inf" not in legenda.lower()


def test_extract_opc_override_e_partial_sent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, _, _, state_tmp = _setup_extract_sandbox(monkeypatch, tmp_path)

    monkeypatch.setenv("OPC_DATA_OP_OVERRIDE", "data-invalida")
    assert ext.main() == 5

    monkeypatch.setenv("OPC_DATA_OP_OVERRIDE", "2026-12-01")
    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 12, 1, 2, 0, 0))
    )
    rows_ovr = [
        _raw_tuple(
            ob=3001,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=10,
            descr_fase="TEC",
            horas=5.0,
        ),
        _raw_tuple(
            ob=3002,
            destino="CLIENTE",
            filial="LÉO MALHAS",
            expedirem="20261202",
            fase=10,
            descr_fase="TEC",
            horas=5.0,
            tipo_pedido=3,
            subtipo_pedido=2,
        ),
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows_ovr))
    assert ext.main() == 0
    assert state_tmp.exists()

    batch_res = tmp_path / "batch_result.json"
    batch_res.write_text(
        json.dumps(
            [
                {"phase_key": "filial_01", "success": True},
                {"phase_key": "cliente_01", "success": False},
            ]
        ),
        encoding="utf-8",
    )
    cards = (
        hw.CardPagina("filial_01", "card_01.png", "c1", ("3001",)),
        hw.CardPagina("cliente_01", "card_02.png", "c2", ("3002",)),
    )
    entrega = hw.resolve_whatsapp_batch_delivery(
        cards, batch_res, state_tmp, wa_exit_code=1
    )
    assert entrega.status == "PartialSent"
    pos_parcial = json.loads(state_tmp.read_text(encoding="utf-8"))
    assert set(pos_parcial["notified"]) == {"3001"}


def test_extract_opc_estado_legado_e_contratos_exit5(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, _, state_file, _ = _setup_extract_sandbox(monkeypatch, tmp_path)

    legado = tmp_path / "legado_state.json"
    legado.write_text(
        json.dumps({"obs": {"999": {"codigo_fase": 40}}}), encoding="utf-8"
    )
    assert acessar_privado(ext, "_read_prev_state")(legado) == {
        "999": {"codigo_fase": 40}
    }
    state_file.write_text("corrompido", encoding="utf-8")
    assert acessar_privado(ext, "_read_prev_state")(state_file) == {}

    monkeypatch.setattr(ext, "SQL_FILE", tmp_path / "inexistente.sql")
    assert acessar_privado(ext, "_extrair_linhas_oracle")(
        "OPC-SQL", "20261201", "20261202"
    ) == ([], 5)
    monkeypatch.setattr(
        ext, "SQL_FILE", _OPC_DIR / "queries" / "obs_prioridade_carregamento.sql"
    )
    monkeypatch.setattr(ext, "resolve_oracle_credentials", lambda *_a: None)
    assert acessar_privado(ext, "_extrair_linhas_oracle")(
        "OPC-CRED", "20261201", "20261202"
    ) == ([], 5)


def test_opc_sanitize_default_vazio_tags_plus_n_e_limpeza_exit2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt, paths = _setup_format_sandbox(monkeypatch, tmp_path, "TESTE-OPC-EDGE")
    card_mod = sys.modules["opc.card"]
    caption_mod = sys.modules["opc.caption"]

    # Item 5: sanitize_text(..., default="") evita 40-— e ativa fallbacks
    assert (
        acessar_privado(card_mod, "_resumo_fases_pagina")(
            [{"CODIGO_FASE": 40, "DESCRICAO_FASE": None}]
        )
        == "`40` (1)"
    )
    assert (
        acessar_privado(card_mod, "_fmt_fase_label")(
            {"CODIGO_FASE": 40, "DESCRICAO_FASE": None}
        )
        == "40 · Sem fase"
    )
    assert (
        acessar_privado(card_mod, "_resolve_cell_text")({"FILIAL": None}, "FILIAL")
        == "-"
    )
    assert (
        acessar_privado(caption_mod, "_formatar_filiais_janela")(
            "D0", [{"FILIAL": None, "CLIENTE": None}], []
        )
        == "-"
    )

    # Item 12: paginate_by_phase_blocks normaliza JANELA None -> D0
    paginas = fmt.paginate_by_phase_blocks(
        [
            {"NUMERO_OB": "1", "JANELA": None, "CODIGO_FASE": 40},
            {"NUMERO_OB": "2", "JANELA": "D0", "CODIGO_FASE": 40},
        ],
        max_per_page=10,
    )
    assert len(paginas) == 1 and len(paginas[0]) == 2

    # Item 12: payloads nulos/invalidos, TAGS nao-lista e indicador +N quando tags excedem largura
    desenhos = _spy_draw_texts(fmt, monkeypatch)
    payload_borda: dict[str, Any] = {
        "data_operacional": "2026-12-01",
        "contagem_janelas": None,
        "placar": [],
        "placar_filiais": [
            {
                "janela": "D0",
                "filial": "NAO DEVE APARECER",
                "expedirem": "20261201",
                "prontas": 1,
                "total": 2,
                "pct_prontas": 50,
            }
        ],
        "rows": [
            {
                **_make_card_row(
                    ob="195900",
                    janela="D0",
                    destino="FILIAL",
                    filial="BLUMENAU/SC",
                    expedirem="20261201",
                    fase=40,
                    descr_fase="TIN-TINGIMENTO",
                    tags=[],
                ),
                "QT_PECAS": 0,
                "QT_KILOS": 0.0,
                "TAGS": [
                    "FALTA EMBALAR",
                    "TRAVADA",
                    ">12h PÓS-TIN",
                    "NC CQ",
                    "TERC",
                    "COMPL",
                    "EXTRA1",
                    "EXTRA2",
                ],
            },
            {
                **_make_card_row(
                    ob="195901",
                    janela="D0",
                    destino="FILIAL",
                    filial="BLUMENAU/SC",
                    expedirem="20261201",
                    fase=40,
                    descr_fase="TIN-TINGIMENTO",
                    tags=[],
                ),
                "QT_PECAS": 0,
                "QT_KILOS": 0.0,
                "TAGS": "nao-lista",
            },
        ],
    }
    fmt.build_card_image(payload_borda, str(tmp_path / "opc_borda.png"))
    textos_borda = [t for t, _, _, _ in desenhos]
    assert any(t.startswith("+") and t[1:].isdigit() for t in textos_borda)
    assert "NAO DEVE APARECER" not in textos_borda
    assert textos_borda.count("0,0") >= 1
    assert "2 OB(s) · 0 pçs · 0,0 kg" in textos_borda
    assert "Subtotal: 2 OB(s) · 0 pçs · 0,0 kg" in textos_borda
    assert any("Total página: 0 pçs · 0,0 kg" in t for t in textos_borda)
    assert not any("- kg" in t for t in textos_borda)

    # rows=None nao quebra build_card_image e preserva "0,0 kg" no rodape
    desenhos.clear()
    fmt.build_card_image(
        {"rows": None, "contagem_janelas": None}, str(tmp_path / "vazio.png")
    )
    textos_vazio = [t for t, _, _, _ in desenhos]
    assert any("Total página: 0 pçs · 0,0 kg" in t for t in textos_vazio)
    assert not any("- kg" in t for t in textos_vazio)

    # format_message.main() com exit 2 limpa artefatos obsoletos
    stale_page = tmp_path / "card_01.png"
    stale_page.write_bytes(b"stale")
    paths["card"].write_bytes(b"stale")
    paths["message"].write_text("stale", encoding="utf-8")
    paths["manifest"].write_text("[]", encoding="utf-8")
    paths["result"].write_text(json.dumps({"rows": []}), encoding="utf-8")
    assert fmt.main() == 2
    assert not stale_page.exists()
    assert not paths["card"].exists()
    assert not paths["message"].exists()
    assert not paths["manifest"].exists()


def _cq_row(ob: str, cq_detalhe: Any, *, zero_qtd: bool = False) -> dict[str, Any]:
    row = _make_card_row(
        ob=ob,
        janela="D0",
        destino="FILIAL",
        filial="BLUMENAU/SC",
        expedirem="20261201",
        fase=160,
        descr_fase="CDQ-CQ",
        tags=["NC CQ"] if not zero_qtd else ["NOVA"],
    )
    row["CQ_DETALHE"] = cq_detalhe
    if zero_qtd:
        row["QT_PECAS"] = 0
        row["QT_KILOS"] = float("nan")
    return row


def test_opc_cq_detalhe_multilinha_sem_valueerror(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt = _load_opc_format()
    card_mod = sys.modules["opc.card"]
    desenhos = _spy_draw_texts(fmt, monkeypatch)

    row_multilinha = _cq_row("195950", 'NC: MANCHA\nObs: "REPROCESSO"\r\nURGENTE')
    out_png = tmp_path / "opc_cq_multilinha.png"
    fmt.build_card_image(
        {
            "data_operacional": "2026-12-01",
            "contagem_janelas": {"D0": 1},
            "rows": [row_multilinha],
        },
        str(out_png),
    )
    assert out_png.is_file()
    with Image.open(out_png) as img:
        assert img.format == "PNG"
    textos = [t for t, _, _, _ in desenhos]
    assert "CQ · NC" in textos
    assert "NC: MANCHA Obs: 'REPROCESSO' URGENTE" in textos

    # Resiliencia direta de _draw_cq_subrow contra texto multilinha
    canvas = Image.new("RGB", (card_mod.CARD_W * card_mod.SCALE, 100))
    desenhos.clear()
    next_y = acessar_privado(card_mod, "_draw_cq_subrow")(
        fmt.ImageDraw.Draw(canvas),
        (
            "ATENÇÃO:" + "\nCONFERIR\r\nPESO",
            10,
            card_mod.IND_D0,
            card_mod.COLUMN_SPECS_FILIAL,
        ),
        acessar_privado(card_mod, "_load_fonts")(),
    )
    assert next_y == 10 + card_mod.SUBROW_CQ_H
    assert "ATENÇÃO: CONFERIR PESO" in [t for t, _, _, _ in desenhos]


def test_opc_cq_detalhe_espacos_e_nan_totais_zero_kg(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt = _load_opc_format()
    card_mod = sys.modules["opc.card"]
    desenhos = _spy_draw_texts(fmt, monkeypatch)

    rows_vazias = [
        _cq_row("195951", "  \n\t  ", zero_qtd=True),
        _cq_row("195952", None, zero_qtd=True),
    ]
    rows_misto = [_cq_row("195950", "NC: MANCHA\nURGENTE"), *rows_vazias]
    layout_misto = acessar_privado(card_mod, "_compute_layout_y")(
        rows_misto, [], acessar_privado(card_mod, "_agrupar_janela_fase")(rows_misto)
    )
    layout_sem_sub = acessar_privado(card_mod, "_compute_layout_y")(
        rows_vazias, [], acessar_privado(card_mod, "_agrupar_janela_fase")(rows_vazias)
    )
    assert layout_misto[2] - layout_sem_sub[2] == card_mod.ROW_H + card_mod.SUBROW_CQ_H

    fmt.build_card_image(
        {
            "data_operacional": "2026-12-01",
            "contagem_janelas": {"D0": 2},
            "rows": rows_vazias,
        },
        str(tmp_path / "opc_cq_vazio.png"),
    )
    textos_sem_cq = [t for t, _, _, _ in desenhos]
    assert "CQ · NC" not in textos_sem_cq
    assert "CQ · ATENÇÃO" not in textos_sem_cq
    assert "2 OB(s) · 0 pçs · 0,0 kg" in textos_sem_cq
    assert "Subtotal: 2 OB(s) · 0 pçs · 0,0 kg" in textos_sem_cq
    assert any("Total página: 0 pçs · 0,0 kg" in t for t in textos_sem_cq)
    assert not any("- kg" in t for t in textos_sem_cq)
