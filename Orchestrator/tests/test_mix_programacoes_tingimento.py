"""Testes unitários e de smoke da automação Mix Programações Tingimento (MPT-09)."""

from __future__ import annotations

import importlib.util
import json
import sys
import warnings
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

import hub_runner as hw_hr
import hub_whatsapp as hw
import pytest
from PIL import Image

_ROOT = Path(__file__).resolve().parents[2]
_MPT_DIR = _ROOT / "Mix Programacoes Tingimento"
_MODULOS_MPT = (
    "mpt_extract_test",
    "mpt_runner_test",
    "mpt.card",
    "mpt.config",
    "mpt.rules",
    "mpt.state",
    "mpt",
    "extract_mpt",
    "run_mix_programacoes_tingimento",
)


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_mpt() -> Any:
    for nome in _MODULOS_MPT:
        sys.modules.pop(nome, None)
    yield
    for nome in _MODULOS_MPT:
        sys.modules.pop(nome, None)
    while str(_MPT_DIR) in sys.path:
        sys.path.remove(str(_MPT_DIR))


def _load_mpt_module(mod_name: str, rel_path: str) -> ModuleType:
    if str(_MPT_DIR) not in sys.path:
        sys.path.insert(0, str(_MPT_DIR))
    target = _MPT_DIR / rel_path
    spec = importlib.util.spec_from_file_location(mod_name, target)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_mix_programacoes_tingimento_scaffold_and_manifest_contract() -> None:
    for rel in (
        "run.ps1",
        "run_mix_programacoes_tingimento.py",
        "extract_mpt.py",
        "automation.manifest.json",
        "config.json",
        "whatsapp-config.json",
        "README.md",
        "CONTEXT.md",
        "queries/mix_programacoes.sql",
        "mpt/__init__.py",
        "mpt/config.py",
        "mpt/rules.py",
        "mpt/card.py",
        "mpt/state.py",
    ):
        assert (_MPT_DIR / rel).is_file(), f"Arquivo obrigatório ausente: {rel}"

    assert (
        _ROOT / "docs" / "runbooks" / "mix-programacoes-tingimento-runbook.md"
    ).is_file()

    manifest = json.loads(
        (_MPT_DIR / "automation.manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["id"] == "MPT-09"
    assert manifest["slug"] == "mix-programacoes-tingimento"
    assert manifest["criticality"] == "medium"
    assert manifest["owner_area"] == "PCP / Tinturaria"
    assert manifest["channels"] == ["whatsapp"]
    assert manifest["queue_group"] == "oracle"
    assert manifest["dependencies"] == {
        "oracle": True,
        "outlook": False,
        "whatsapp": True,
    }
    assert manifest["smoke_tests"] == [
        "Orchestrator/tests/test_mix_programacoes_tingimento.py"
    ]
    assert "0 16 * * 4" in manifest["schedule_summary"]
    assert "0 16 * * 4" in manifest["schedule"]

    wa_cfg = json.loads((_MPT_DIR / "whatsapp-config.json").read_text(encoding="utf-8"))
    assert wa_cfg["target"]["contactIdEnv"] == "AUTOMACAO_ALERT_WHATSAPP"

    sql_text = (_MPT_DIR / "queries" / "mix_programacoes.sql").read_text(
        encoding="utf-8"
    )
    assert ":dt_inicio" in sql_text and ":dt_fim" in sql_text
    assert "TIPOPEDIDO" in sql_text and "ORIGEM_PROGRAMACAO" in sql_text
    assert "PD.FLUXO NULLS LAST" in sql_text and "PROCESSO NULLS LAST" in sql_text

    bat_text = (_MPT_DIR / "RunWhatsApp.bat").read_text(encoding="utf-8")
    assert "Import-HubEnv" in bat_text and "Send-WhatsApp.ps1" in bat_text
    assert "LIST_GROUPS" in bat_text and "VISUAL" in bat_text
    assert 'if not exist "%~dp0message.txt"' in bat_text

    ps1_bytes = (_MPT_DIR / "run.ps1").read_bytes()
    assert ps1_bytes.startswith(b"\xef\xbb\xbf"), "run.ps1 deve ter UTF-8 BOM"


def test_mpt_config_validation(tmp_path: Path) -> None:
    cfg_mod = _load_mpt_module("mpt.config", "mpt/config.py")
    real_cfg = cfg_mod.MptConfig.from_file(_MPT_DIR / "config.json")
    assert real_cfg.theme == "light"
    assert real_cfg.max_programacoes_per_col == 20

    dark_cfg = cfg_mod.MptConfig.from_dict(
        {"theme": "DARK", "max_programacoes_per_col": 25}
    )
    assert dark_cfg.theme == "dark"
    assert dark_cfg.max_programacoes_per_col == 25

    with pytest.raises(ValueError, match="theme"):
        cfg_mod.MptConfig.from_dict({"theme": "sepia"})

    with pytest.raises(ValueError, match="max_programacoes_per_col"):
        cfg_mod.MptConfig.from_dict({"theme": "light", "max_programacoes_per_col": 0})

    bad_file = tmp_path / "bad.json"
    bad_file.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="objeto JSON"):
        cfg_mod.MptConfig.from_file(bad_file)


def test_rules_dedup_aggregation_natural_sort_and_hash() -> None:
    rules = _load_mpt_module("mpt.rules", "mpt/rules.py")

    w49 = rules.resolve_iso_week_window(iso_week_str="2026-W49")
    assert w49.start_date == date(2026, 11, 30)
    assert w49.end_date == date(2026, 12, 4)
    assert w49.end_exclusive_date == date(2026, 12, 5)
    assert w49.period_label == "30/11 a 04/12/2026"

    assert rules.item_key({"NRPEDIDO": 1001, "ITEMPEDIDO": 2}) == "1001:2"
    assert rules.item_key({"NRPEDIDO": 18156.0, "ITEMPEDIDO": 1.0}) == "18156:1"
    assert (
        rules.item_key({"NRPEDIDO": Decimal("18156.00"), "ITEMPEDIDO": Decimal("2")})
        == "18156:2"
    )
    assert (
        rules.item_key({"NRPEDIDO": Decimal("18156.5"), "ITEMPEDIDO": 1}) == "18156.5:1"
    )
    assert rules.item_key({"NRPEDIDO": float("nan"), "ITEMPEDIDO": 1}) is None
    assert rules.item_key({"NRPEDIDO": 1001, "ITEMPEDIDO": None}) is None
    assert rules.item_key({"NRPEDIDO": " ", "ITEMPEDIDO": 1}) is None

    rows = [
        # Mesmo item (1001:1) duplicado -> segunda ocorrencia descartada
        {
            "NRPEDIDO": 1001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2547",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
            "DATAEMISSAO": "2026-12-03T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 1500.0,
            "PROCESSO": "REATIVO",
        },
        {
            "NRPEDIDO": 1001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2547",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
            "DATAEMISSAO": "2026-12-03T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 1500.0,
            "PROCESSO": "REATIVO",
        },
        # Mesma programacao 2547 emitida em outro dia (01/12 < 03/12) -> soma kg e usa min(data)
        {
            "NRPEDIDO": 1002,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2547",
            "TIPOPEDIDO": 2,
            "DATAEMISSAO": "2026-12-01T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 500.0,
            "PROCESSO": "REATIVO",
        },
        # 2535-T e 2535 para validar ordenacao 2535 antes de 2535-T e 0 no topo
        {
            "NRPEDIDO": 1003,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2535-T",
            "TIPOPEDIDO": 2,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 300.0,
            "PROCESSO": "BRANCO",
        },
        {
            "NRPEDIDO": 1004,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2535",
            "TIPOPEDIDO": 2,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 200.0,
            "PROCESSO": "BRANCO",
        },
        {
            "NRPEDIDO": 1005,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "0",
            "TIPOPEDIDO": 2,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 100.0,
            "PROCESSO": "REATIVO",
        },
        # Clientes: 10 em dois dias diferentes + 1 + 21 + 2548-R
        {
            "NRPEDIDO": 2001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "21",
            "TIPOPEDIDO": 3,
            "DATAEMISSAO": "2026-12-01T00:00:00",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 400.0,
            "PROCESSO": "BRANCO",
        },
        {
            "NRPEDIDO": 2002,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "10",
            "TIPOPEDIDO": 3,
            "DATAEMISSAO": "2026-12-03T00:00:00",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 600.0,
            "PROCESSO": "BRANCO",
        },
        {
            "NRPEDIDO": 2003,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "10",
            "TIPOPEDIDO": 3,
            "DATAEMISSAO": "2026-12-02T00:00:00",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 150.0,
            "PROCESSO": "BRANCO",
        },
        {
            "NRPEDIDO": 2004,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "1",
            "TIPOPEDIDO": 3,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": None,
            "QTDEPADRAO": 50.0,
            "PROCESSO": None,
        },
        {
            "NRPEDIDO": 2005,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2548-R",
            "TIPOPEDIDO": 0,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 250.0,
            "PROCESSO": "REATIVO",
        },
    ]

    summary = rules.build_mix_summary(rows, w49)
    assert summary.caption == "*MIX SEMANA 49*"
    assert summary.duplicated_items_dropped == 1
    assert summary.total_registros == 10
    assert summary.total_kg == pytest.approx(4050.0)
    assert summary.total_matriz_kg == pytest.approx(2600.0)
    assert summary.total_clientes_kg == pytest.approx(1450.0)
    assert summary.total_matriz_kg + summary.total_clientes_kg == pytest.approx(
        summary.total_kg
    )

    assert [
        (p.programacao, p.data_emissao_str, p.kg) for p in summary.programacoes_matriz
    ] == [
        ("0", "04/12/2026", 100.0),
        ("2535", "04/12/2026", 200.0),
        ("2535-T", "04/12/2026", 300.0),
        ("2547", "01/12/2026", 2000.0),
    ]
    assert [
        (p.programacao, p.data_emissao_str, p.kg) for p in summary.programacoes_clientes
    ] == [
        ("1", "04/12/2026", 50.0),
        ("10", "02/12/2026", 750.0),
        ("21", "01/12/2026", 400.0),
        ("2548-R", "04/12/2026", 250.0),
    ]

    h1 = rules.compute_summary_hash(summary)
    h2 = rules.compute_summary_hash(rules.build_mix_summary(rows, w49))
    w50 = rules.resolve_iso_week_window(iso_week_str="2026-W50")
    h_w50 = rules.compute_summary_hash(rules.build_mix_summary(rows, w50))
    assert h1 == h2 == h_w50 and len(h1) == 64

    rows_changed = list(rows) + [
        {
            "NRPEDIDO": 9999,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2555-T",
            "TIPOPEDIDO": 2,
            "DATAEMISSAO": "2026-12-04T00:00:00",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 10.0,
            "PROCESSO": "REATIVO",
        }
    ]
    assert rules.compute_summary_hash(rules.build_mix_summary(rows_changed, w49)) != h1


def test_card_render_light_without_zebra_matriz_clientes_and_aspect(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rules = _load_mpt_module("mpt.rules", "mpt/rules.py")
    card_mod = _load_mpt_module("mpt.card", "mpt/card.py")

    assert card_mod.LIGHT_PALETTE.bg_row_even == (255, 255, 255)
    assert card_mod.LIGHT_PALETTE.bg_row_odd == (255, 255, 255)
    assert card_mod.LIGHT_PALETTE.border_grid == (226, 232, 240)

    window = rules.resolve_iso_week_window(iso_week_str="2026-W48")
    rows = [
        {
            "NRPEDIDO": 2000 + i,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": f"{2500 + i}-T" if i % 2 else f"{2500 + i}",
            "TIPOPEDIDO": 3 if i < 4 else 2,
            "ORIGEM_PROGRAMACAO": "CLIENTES" if i < 4 else "MATRIZ",
            "DATAEMISSAO": f"2026-11-{23 + (i % 5):02d}T00:00:00",
            "FLUXO": "TUBULAR" if i % 3 else "RAMADO",
            "QTDEPADRAO": 7500.0 + i * 10.0,
            "PROCESSO": ["REATIVO", "DIRETO", "BRANCO", "PRETO ENXOFRE"][i % 4],
        }
        for i in range(44)
    ]
    summary = rules.build_mix_summary(rows, window)
    assert len(summary.programacoes_matriz) == 40
    assert len(summary.programacoes_clientes) == 4

    drawn_texts: list[str] = []
    orig_text = card_mod.ImageDraw.ImageDraw.text

    def _spy_text(
        self: Any, xy: tuple[float, float], text: str, *args: Any, **kwargs: Any
    ) -> Any:
        drawn_texts.append(text)
        return orig_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(card_mod.ImageDraw.ImageDraw, "text", _spy_text)

    light_png = tmp_path / "card_light.png"
    card_mod.build_card_image(summary, light_png, theme="light")
    assert light_png.is_file()
    with Image.open(light_png) as img:
        assert img.format == "PNG"
        assert img.width == 1316
        assert img.width / img.height <= 2.94
        assert img.height / img.width <= 2.94

    assert "Programações — Matriz" in drawn_texts
    assert "Programações — Clientes" in drawn_texts
    assert "Subtotal Matriz" in drawn_texts
    assert "Subtotal Clientes" in drawn_texts
    assert rules.format_kg(summary.total_matriz_kg) in drawn_texts
    assert rules.format_kg(summary.total_clientes_kg) in drawn_texts

    drawn_texts.clear()
    summary_matriz = rules.build_mix_summary(
        [r for r in rows if r["ORIGEM_PROGRAMACAO"] == "MATRIZ"], window
    )
    card_mod.build_card_image(
        summary_matriz, tmp_path / "matriz_only.png", theme="light"
    )
    assert "Programações — Clientes" not in drawn_texts

    empty_png = tmp_path / "card_empty.png"
    card_mod.build_card_image(
        rules.build_mix_summary([], window), empty_png, theme="light"
    )
    with Image.open(empty_png) as img:
        assert img.width / img.height <= 2.94


def test_card_aspect_ratio_warning(monkeypatch: pytest.MonkeyPatch) -> None:
    rules = _load_mpt_module("mpt.rules", "mpt/rules.py")
    card_mod = _load_mpt_module("mpt.card", "mpt/card.py")
    summary = rules.build_mix_summary(
        [], rules.resolve_iso_week_window(iso_week_str="2026-W48")
    )
    monkeypatch.setattr(card_mod, "WHATSAPP_MAX_ASPECT", 0.1)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        card_mod._compute_layout(summary, 20)  # pylint: disable=protected-access
    assert any("WHATSAPP_MAX_ASPECT" in str(w.message) for w in caught)


def test_state_persistence_item_filter_hash_and_pruning(tmp_path: Path) -> None:
    state_mod = _load_mpt_module("mpt.state", "mpt/state.py")
    state_path = tmp_path / "mpt_state.json"

    s0 = state_mod.load_state(state_path)
    assert s0 == {"schema_version": 1, "targets": {}}
    assert not state_mod.should_skip_week(s0, "grupo1@g.us", "2026-W48")

    # Simula 13 semanas enviadas para testar poda para ultimas 12
    st = s0
    for wk in range(36, 49):
        wk_key = f"2026-W{wk:02d}"
        st = state_mod.record_sent(
            st,
            "grupo1@g.us",
            week_key=wk_key,
            message_id=f"MSG_{wk}",
            total_kg=1000.0,
            content_hash=f"HASH_{wk}",
            sent_items_week={
                f"{wk}:1": {"week": wk_key, "kg": 1000.0, "programacao": f"P{wk}"}
            },
        )
    state_mod.save_state_atomic(state_path, st)
    loaded = state_mod.load_state(state_path)

    sent_items = loaded["targets"]["grupo1@g.us"]["sent_items"]
    assert "36:1" not in sent_items, "Semana mais antiga (>12 semanas) deve ser podada"
    assert "37:1" in sent_items and "48:1" in sent_items
    assert len({v["week"] for v in sent_items.values()}) == 12

    assert state_mod.is_duplicate_content(loaded, "grupo1@g.us", "HASH_48") is True
    assert (
        state_mod.is_duplicate_content(loaded, "grupo1@g.us", "HASH_48", force=True)
        is False
    )
    assert state_mod.is_duplicate_content(loaded, "grupo1@g.us", "HASH_99") is False

    # Filtro remove item da W48 ao rodar W49, mas preserva item da propria W49 ou novo
    kept, f_cnt, f_kg = state_mod.filter_unsent_items(
        [
            {"NRPEDIDO": 48, "ITEMPEDIDO": 1, "QTDEPADRAO": 1000.0},
            {"NRPEDIDO": 49, "ITEMPEDIDO": 1, "QTDEPADRAO": 500.0},
        ],
        loaded,
        "grupo1@g.us",
        "2026-W49",
    )
    assert f_cnt == 1 and f_kg == pytest.approx(1000.0)
    assert len(kept) == 1 and kept[0]["NRPEDIDO"] == 49

    # Substituicao de entradas da mesma semana (re-envio W48 com outro item)
    st_replaced = state_mod.record_sent(
        loaded,
        "grupo1@g.us",
        week_key="2026-W48",
        message_id="MSG_48_V2",
        total_kg=200.0,
        content_hash="HASH_48_V2",
        sent_items_week={
            "480:1": {"week": "2026-W48", "kg": 200.0, "programacao": "P480"}
        },
    )
    rep_items = st_replaced["targets"]["grupo1@g.us"]["sent_items"]
    assert "48:1" not in rep_items and "480:1" in rep_items

    warn_log: list[str] = []
    state_path.write_text("{corrupt", encoding="utf-8")
    assert state_mod.load_state(state_path, on_warn=warn_log.append) == {
        "schema_version": 1,
        "targets": {},
    }
    assert len(warn_log) == 1


def test_state_sent_weeks_retrocompatibility_and_backfill() -> None:
    state_mod = _load_mpt_module("mpt.state", "mpt/state.py")
    st: dict[str, Any] = {"schema_version": 1, "targets": {}}
    for wk in range(36, 49):
        st = state_mod.record_sent(
            st,
            "grupo1@g.us",
            week_key=f"2026-W{wk:02d}",
            message_id=f"MSG_{wk}",
            total_kg=1000.0,
            content_hash=f"HASH_{wk}",
        )
    sent_weeks = st["targets"]["grupo1@g.us"]["sent_weeks"]
    assert len(sent_weeks) == 12
    assert sent_weeks[0] == "2026-W37" and sent_weeks[-1] == "2026-W48"
    assert state_mod.should_skip_week(st, "grupo1@g.us", "2026-W40") is True
    assert (
        state_mod.should_skip_week(st, "grupo1@g.us", "2026-W40", force=True) is False
    )
    assert state_mod.should_skip_week(st, "grupo1@g.us", "2026-W36") is False

    # Retrocompatibilidade: estado antigo apenas com last_sent_week (sem sent_weeks)
    legacy_state = {
        "schema_version": 1,
        "targets": {"grupo1@g.us": {"last_sent_week": "2026-W45"}},
    }
    assert state_mod.should_skip_week(legacy_state, "grupo1@g.us", "2026-W45") is True
    assert state_mod.should_skip_week(legacy_state, "grupo1@g.us", "2026-W46") is False

    # Backfill de semana anterior (W36 sobre W48) nao sobrescreve last_sent_week/msg/hash
    st_backfill = state_mod.record_sent(
        st,
        "grupo1@g.us",
        week_key="2026-W36",
        message_id="MSG_36_BACKFILL",
        total_kg=123.0,
        content_hash="HASH_36_BACKFILL",
    )
    bf_entry = st_backfill["targets"]["grupo1@g.us"]
    assert bf_entry["last_sent_week"] == "2026-W48"
    assert bf_entry["last_message_id"] == "MSG_48"
    assert bf_entry["last_content_hash"] == "HASH_48"


def test_extract_mpt_writes_compact_items_and_deduplicates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext = _load_mpt_module("mpt_extract_test", "extract_mpt.py")
    sql_copy = tmp_path / "mix_programacoes.sql"
    sql_copy.write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    res_file = tmp_path / "mpt_result.json"

    monkeypatch.setattr(ext, "SQL_FILE", sql_copy)
    monkeypatch.setattr(ext, "RESULT_FILE", res_file)
    monkeypatch.setattr(ext, "load_dotenv", lambda *_a, **_k: None)
    monkeypatch.setattr(ext, "resolve_oracle_credentials", lambda *_a, **_k: object())
    monkeypatch.setattr(ext, "init_thick_mode", lambda *_a, **_k: None)

    def fake_fetch(
        _creds: Any, _sql: str, _exec_id: str, _params: dict[str, Any]
    ) -> tuple[list[str], list[tuple[Any, ...]]]:
        cols = [
            "NRPEDIDO",
            "ITEMPEDIDO",
            "PEDIDOCLIENTE",
            "TIPOPEDIDO",
            "ORIGEM_PROGRAMACAO",
            "DATAEMISSAO",
            "FLUXO",
            "QTDEPADRAO",
            "PROCESSO",
        ]
        rows = [
            (
                1,
                1,
                "2540",
                2,
                "MATRIZ",
                datetime(2026, 11, 25),
                "TUBULAR",
                1500.0,
                "REATIVO",
            ),
            (
                1,
                1,
                "2540",
                2,
                "MATRIZ",
                datetime(2026, 11, 25),
                "TUBULAR",
                1500.0,
                "REATIVO",
            ),
            (
                2,
                1,
                "19",
                3,
                "CLIENTES",
                datetime(2026, 11, 27),
                "RAMADO",
                500.0,
                "BRANCO",
            ),
        ]
        return cols, rows

    monkeypatch.setattr(ext, "_fetch", fake_fetch)
    assert ext.main(["EXEC-1", "--week", "2026-W48"]) == 0

    data = json.loads(res_file.read_text(encoding="utf-8"))
    assert data["total_kg"] == 2000.0
    assert data["duplicated_items_dropped"] == 1
    assert len(data["items"]) == 2
    assert data["record_counts"]["notified"] == 0
    assert ext.main(["EXEC-2", "--week", "invalida"]) == 5

    def _fail_write(_path: Path, _payload: dict[str, Any]) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(ext, "write_json_atomic", _fail_write)
    assert ext.main(["EXEC-3", "--week", "2026-W48"]) == 5


def _make_runner_sandbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[ModuleType, Any, Any]:
    runner = _load_mpt_module("mpt_runner_test", "run_mix_programacoes_tingimento.py")
    for nome in ("config.json", "whatsapp-config.json"):
        (tmp_path / nome).write_text(
            (_MPT_DIR / nome).read_text(encoding="utf-8"), encoding="utf-8"
        )
    (tmp_path / "queries").mkdir(parents=True, exist_ok=True)
    (tmp_path / "queries" / "mix_programacoes.sql").write_text(
        "SELECT 1 FROM DUAL", encoding="utf-8"
    )
    (tmp_path / "extract_mpt.py").write_text("# stub", encoding="utf-8")
    (tmp_path / "Logs").mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "120363000000000000@g.us")
    monkeypatch.setattr(hw_hr, "oracle_preflight_from_env", lambda: None)
    monkeypatch.setattr(hw_hr, "run_preflight", lambda *_a, **_k: True)
    monkeypatch.setattr(hw_hr, "default_telemetry", lambda *_a, **_k: None)

    paths = runner.MptPaths.from_dir(tmp_path, _ROOT)
    ctx = hw_hr.create_run_context(
        hw_hr.AutomationSpec(
            automacao="Mix Programacoes Tingimento",
            slug="Mpt",
            trace_slug="mpt",
            lock_key="MPT-09",
            log_dir=tmp_path / "Logs",
            non_failure_codes=(0, 2, 22),
        ),
        exec_id="TEST-MPT",
        telemetry=None,
        project_root=_ROOT,
    )
    return runner, paths, ctx


def _fake_extract_items_factory(paths: Any, items: list[dict[str, Any]]) -> Any:
    def _fake_step(_ctx: Any, _spec: Any) -> hw_hr.PythonStepResult:
        payload = {
            "schema_version": "1.2",
            "automation_id": "MPT-09",
            "generated_at": "2026-12-04T16:00:00",
            "week": {
                "iso_year": 2026,
                "iso_week": 49,
                "week_key": "2026-W49",
                "start_date": "2026-11-30",
                "end_date": "2026-12-04",
                "end_exclusive_date": "2026-12-05",
                "period_label": "30/11 a 04/12/2026",
            },
            "items": items,
            "record_counts": {
                "read": len(items),
                "validated": len(items),
                "rejected": 0,
            },
        }
        paths.resultado.write_text(json.dumps(payload), encoding="utf-8")
        return hw_hr.PythonStepResult(
            success=True,
            idempotent=False,
            non_retryable=False,
            output="",
            exit_code=0,
            attempts=1,
        )

    return _fake_step


def test_runner_filters_sent_items_skips_duplicate_hash_and_commits(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner, paths, ctx = _make_runner_sandbox(monkeypatch, tmp_path)
    state_mod = _load_mpt_module("mpt.state", "mpt/state.py")
    rules = _load_mpt_module("mpt.rules", "mpt/rules.py")

    # Estado previo da W48 com item 1001:1 ja enviado
    prev_state = state_mod.record_sent(
        {"schema_version": 1, "targets": {}},
        "120363000000000000@g.us",
        week_key="2026-W48",
        message_id="MSG_W48",
        total_kg=1000.0,
        content_hash="HASH_W48",
        sent_items_week={
            "1001:1": {"week": "2026-W48", "kg": 1000.0, "programacao": "2540"}
        },
    )
    state_mod.save_state_atomic(paths.estado, prev_state)

    # Se W49 trouxer apenas o item ja enviado na W48 -> filtrado para 0 kg -> exit 2
    monkeypatch.setattr(
        hw_hr,
        "run_python_step",
        _fake_extract_items_factory(
            paths,
            [
                {
                    "NRPEDIDO": 1001,
                    "ITEMPEDIDO": 1,
                    "PEDIDOCLIENTE": "2540",
                    "DATAEMISSAO": "2026-12-01",
                    "FLUXO": "TUBULAR",
                    "QTDEPADRAO": 1000.0,
                    "PROCESSO": "REATIVO",
                    "TIPOPEDIDO": 2,
                    "ORIGEM_PROGRAMACAO": "MATRIZ",
                }
            ],
        ),
    )
    assert runner.executar(ctx, paths, runner.RunOptions(week="2026-W49")) == 2
    assert not paths.card.exists()

    # Trazendo item novo 2001:1 (500 kg) -> envia e grava sent_items + last_content_hash
    new_items = [
        {
            "NRPEDIDO": 1001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2540",
            "DATAEMISSAO": "2026-12-01",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 1000.0,
            "PROCESSO": "REATIVO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        },
        {
            "NRPEDIDO": 2001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2555-T",
            "DATAEMISSAO": "2026-12-03",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 500.0,
            "PROCESSO": "BRANCO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        },
    ]
    monkeypatch.setattr(
        hw_hr, "run_python_step", _fake_extract_items_factory(paths, new_items)
    )
    send_calls: list[dict[str, Any]] = []

    def _fake_send(_ctx: Any, **kwargs: Any) -> int:
        send_calls.append(kwargs)
        Path(kwargs["send_result_file"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "message_id": "MSG_W49",
                    "quoted_message_id": kwargs.get("quoted_message_id"),
                    "fallback_without_quote": False,
                }
            ),
            encoding="utf-8",
        )
        return 0

    monkeypatch.setattr(hw, "send_whatsapp", _fake_send)
    assert runner.executar(ctx, paths, runner.RunOptions(week="2026-W49")) == 0
    assert len(send_calls) == 1
    assert send_calls[0]["quoted_message_id"] == "MSG_W48"

    saved = state_mod.load_state(paths.estado)
    entry = saved["targets"]["120363000000000000@g.us"]
    assert entry["last_total_kg"] == 500.0
    assert "2001:1" in entry["sent_items"]
    assert "1001:1" in entry["sent_items"]
    res_after_send = json.loads(paths.resultado.read_text(encoding="utf-8"))
    assert res_after_send["record_counts"]["notified"] == 1

    # Semana distinta (W50) com item diferente (3001:1) mas mesmo conteudo consolidado ->
    # SKIPPED_DUPLICATE_CONTENT sem adulterar last_sent_week
    assert entry["last_content_hash"] == rules.compute_summary_hash(
        rules.build_mix_summary(
            [new_items[1]], rules.resolve_iso_week_window(iso_week_str="2026-W49")
        )
    )

    send_calls.clear()
    monkeypatch.setattr(
        hw_hr,
        "run_python_step",
        _fake_extract_items_factory(paths, [dict(new_items[1], NRPEDIDO=3001)]),
    )
    assert runner.executar(ctx, paths, runner.RunOptions(week="2026-W50")) == 2
    assert not send_calls
    assert (
        json.loads(paths.resultado.read_text(encoding="utf-8"))["record_counts"][
            "notified"
        ]
        == 0
    )


def test_runner_dry_run_warnings_preview_cleanup_and_preflight_short_circuit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner, paths, ctx = _make_runner_sandbox(monkeypatch, tmp_path)
    items = [
        {
            "NRPEDIDO": 4001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2600",
            "DATAEMISSAO": "2026-12-03",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 320.0,
            "PROCESSO": "BRANCO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        }
    ]
    monkeypatch.setattr(
        hw_hr, "run_python_step", _fake_extract_items_factory(paths, items)
    )

    # Dry-run nao notifica e mantem notified=0; preview_both limpa previews antigos
    paths.preview_dark.write_bytes(b"stale")
    paths.preview_light.write_bytes(b"stale")
    assert (
        runner.executar(
            ctx,
            paths,
            runner.RunOptions(dry_run=True, week="2026-W49", preview_both=True),
        )
        == 0
    )
    res_dry = json.loads(paths.resultado.read_text(encoding="utf-8"))
    assert res_dry["record_counts"]["notified"] == 0
    assert paths.preview_dark.read_bytes() != b"stale"
    assert paths.preview_light.read_bytes() != b"stale"

    # Envio com send_result ausente e depois fallback_without_quote=True -> gera WARN no step commit
    warn_msgs: list[tuple[str, str | None]] = []
    orig_log = hw_hr.log

    def _spy_log(
        log_ctx: Any, msg: str, nivel: str = "INFO", *, step: str | None = None
    ) -> None:
        if nivel == "WARN":
            warn_msgs.append((msg, step))
        orig_log(log_ctx, msg, nivel, step=step)

    monkeypatch.setattr(hw_hr, "log", _spy_log)
    monkeypatch.setattr(hw, "send_whatsapp", lambda *_a, **_k: 0)
    assert runner.executar(ctx, paths, runner.RunOptions(week="2026-W49")) == 0
    assert any(step == "commit" and "ausente" in msg for msg, step in warn_msgs)

    warn_msgs.clear()

    def _fake_send_fallback(_ctx: Any, **kwargs: Any) -> int:
        Path(kwargs["send_result_file"]).write_text(
            json.dumps(
                {
                    "ok": True,
                    "message_id": "",
                    "quoted_message_id": None,
                    "fallback_without_quote": True,
                }
            ),
            encoding="utf-8",
        )
        return 0

    monkeypatch.setattr(hw, "send_whatsapp", _fake_send_fallback)
    assert (
        runner.executar(ctx, paths, runner.RunOptions(week="2026-W49", force=True)) == 0
    )
    commit_warns = [msg for msg, step in warn_msgs if step == "commit"]
    assert any("message_id" in m for m in commit_warns)
    assert any("fallback_without_quote=True" in m for m in commit_warns)

    # Pre-flight curto-circuita _carregar_configs se files_ok falhar e nao loga apos complete_step
    monkeypatch.setattr(
        hw_hr,
        "oracle_preflight_from_env",
        lambda: hw_hr.OraclePreflight(modo="thin", linhas=()),
    )
    monkeypatch.setattr(hw_hr, "run_preflight", lambda *_a, **_k: False)
    called_configs = False

    def _should_not_run(*_a: Any, **_k: Any) -> None:
        nonlocal called_configs
        called_configs = True

    monkeypatch.setattr(runner, "_carregar_configs", _should_not_run)
    # pylint: disable=protected-access
    code, *_ = runner._executar_preflight(ctx, paths)
    assert code == 9
    assert not called_configs
    assert ctx.step_ativo is None


@pytest.mark.parametrize(
    ("send_payload", "expected_token"),
    [
        (
            {
                "ok": True,
                "message_id": "",
                "quoted_message_id": None,
                "fallback_without_quote": False,
                "skipped_reason": "no_lid",
            },
            "skipped_reason=no_lid",
        ),
        (
            {
                "ok": False,
                "message_id": "",
                "quoted_message_id": None,
                "fallback_without_quote": False,
            },
            "ok=False",
        ),
    ],
)
def test_runner_does_not_commit_state_when_send_result_unconfirmed(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    send_payload: dict[str, Any],
    expected_token: str,
) -> None:
    runner, paths, ctx = _make_runner_sandbox(monkeypatch, tmp_path)
    items = [
        {
            "NRPEDIDO": 5001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2700",
            "DATAEMISSAO": "2026-12-03",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 450.0,
            "PROCESSO": "REATIVO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        }
    ]
    monkeypatch.setattr(
        hw_hr, "run_python_step", _fake_extract_items_factory(paths, items)
    )

    erro_msgs: list[tuple[str, str | None]] = []
    orig_log = hw_hr.log

    def _spy_log(
        log_ctx: Any, msg: str, nivel: str = "INFO", *, step: str | None = None
    ) -> None:
        if nivel == "ERRO":
            erro_msgs.append((msg, step))
        orig_log(log_ctx, msg, nivel, step=step)

    monkeypatch.setattr(hw_hr, "log", _spy_log)

    def _fake_send(_ctx: Any, **kwargs: Any) -> int:
        Path(kwargs["send_result_file"]).write_text(
            json.dumps(send_payload), encoding="utf-8"
        )
        return 0

    monkeypatch.setattr(hw, "send_whatsapp", _fake_send)
    assert runner.executar(ctx, paths, runner.RunOptions(week="2026-W49")) == 4
    assert ctx.step_ativo is None
    assert not paths.estado.exists()
    res = json.loads(paths.resultado.read_text(encoding="utf-8"))
    assert res["record_counts"]["notified"] == 0
    assert any(expected_token in msg and step == "dispatch" for msg, step in erro_msgs)


def test_runner_syncs_mpt_result_json_after_prior_week_filter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    runner, paths, ctx = _make_runner_sandbox(monkeypatch, tmp_path)
    state_mod = _load_mpt_module("mpt.state", "mpt/state.py")

    prev_state = state_mod.record_sent(
        {"schema_version": 1, "targets": {}},
        "120363000000000000@g.us",
        week_key="2026-W48",
        message_id="MSG_W48",
        total_kg=1000.0,
        content_hash="HASH_W48",
        sent_items_week={
            "1001:1": {"week": "2026-W48", "kg": 1000.0, "programacao": "2540"}
        },
    )
    state_mod.save_state_atomic(paths.estado, prev_state)

    items = [
        {
            "NRPEDIDO": 1001,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2540",
            "DATAEMISSAO": "2026-12-01",
            "FLUXO": "TUBULAR",
            "QTDEPADRAO": 1000.0,
            "PROCESSO": "REATIVO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        },
        {
            "NRPEDIDO": 2002,
            "ITEMPEDIDO": 1,
            "PEDIDOCLIENTE": "2556",
            "DATAEMISSAO": "2026-12-03",
            "FLUXO": "RAMADO",
            "QTDEPADRAO": 600.0,
            "PROCESSO": "BRANCO",
            "TIPOPEDIDO": 2,
            "ORIGEM_PROGRAMACAO": "MATRIZ",
        },
    ]
    monkeypatch.setattr(
        hw_hr, "run_python_step", _fake_extract_items_factory(paths, items)
    )
    assert (
        runner.executar(ctx, paths, runner.RunOptions(dry_run=True, week="2026-W49"))
        == 0
    )

    raw_bytes = paths.resultado.read_bytes()
    assert not raw_bytes.startswith(b"\xef\xbb\xbf")
    synced = json.loads(raw_bytes.decode("utf-8"))
    assert synced["total_kg"] == pytest.approx(600.0)
    assert synced["total_programacoes"] == 1
    assert synced["fluxos"] == [{"label": "RAMADO", "kg": 600.0, "pct": 1.0}]
    assert synced["processos"] == [{"label": "BRANCO", "kg": 600.0, "pct": 1.0}]
    assert [p["programacao"] for p in synced["programacoes"]] == ["2556"]
    assert [i["NRPEDIDO"] for i in synced["items"]] == [2002]
    assert synced["excluded_prior_week"] == {"count": 1, "kg": 1000.0}
    assert synced["record_counts"]["validated"] == 1
    assert synced["record_counts"]["qualified"] == 1
    assert synced["record_counts"]["notified"] == 0


def test_resolve_origem_handles_decimal_strings_and_non_finite_values() -> None:
    rules = _load_mpt_module("mpt.rules", "mpt/rules.py")

    assert rules.resolve_origem({"TIPOPEDIDO": "2.0"}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": "3.0"}) == "CLIENTES"
    assert rules.resolve_origem({"TIPOPEDIDO": 2.0}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": 3.0}) == "CLIENTES"
    assert rules.resolve_origem({"TIPOPEDIDO": Decimal("2.0")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": Decimal("3.0")}) == "CLIENTES"
    assert rules.resolve_origem({"TIPOPEDIDO": float("inf")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": float("-inf")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": float("nan")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": Decimal("Infinity")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": Decimal("NaN")}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": "invalido"}) == "MATRIZ"
    assert rules.resolve_origem({"TIPOPEDIDO": object()}) == "MATRIZ"


@pytest.mark.parametrize(
    ("bad_last_total_kg", "expected_kg"),
    [
        ("ausente", 321.45),
        (None, 321.45),
        ("corrompido", 321.45),
        (True, 321.45),
        (float("nan"), 321.45),
        (-50.0, 321.45),
        (0.0, 0.0),
    ],
)
def test_record_sent_backfill_handles_invalid_or_missing_last_total_kg(
    bad_last_total_kg: Any,
    expected_kg: float,
) -> None:
    state_mod = _load_mpt_module("mpt.state", "mpt/state.py")
    entry: dict[str, Any] = {
        "last_sent_week": "2026-W48",
        "last_message_id": "MSG_48",
        "last_content_hash": "HASH_48",
        "sent_weeks": ["2026-W48"],
    }
    if bad_last_total_kg != "ausente":
        entry["last_total_kg"] = bad_last_total_kg

    state = {"schema_version": 1, "targets": {"grupo1@g.us": entry}}
    updated = state_mod.record_sent(
        state,
        "grupo1@g.us",
        week_key="2026-W40",
        message_id="MSG_40",
        total_kg=321.45,
        content_hash="HASH_40",
    )
    assert updated["targets"]["grupo1@g.us"]["last_total_kg"] == pytest.approx(
        expected_kg
    )
