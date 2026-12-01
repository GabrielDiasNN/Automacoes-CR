# Residual: obs_vendas_programadas e o nome do arquivo são contrato com Tools/New-Automation.ps1 (fora desta partição).
# pylint: disable=invalid-name
"""Smoke e testes de renderizacao de cards da OVP-08."""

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

_OVP_DIR = Path(__file__).resolve().parents[2] / "OBs Vendas Programadas"


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_ovp() -> Any:
    """Limpa modulos locais da OVP-08 e sys.path ao fim do modulo de testes."""
    for nome in (
        "ovp_format_test",
        "ovp_extract_test",
        "rules",
        "format_message",
        "extract_ovp",
    ):
        sys.modules.pop(nome, None)
    yield
    for nome in (
        "ovp_format_test",
        "ovp_extract_test",
        "rules",
        "format_message",
        "extract_ovp",
    ):
        sys.modules.pop(nome, None)
    while str(_OVP_DIR) in sys.path:
        sys.path.remove(str(_OVP_DIR))


def _load_ovp_module(mod_name: str, filename: str) -> ModuleType:
    root = Path(__file__).resolve().parents[2]
    mod_path = root / "OBs Vendas Programadas" / filename
    spec = importlib.util.spec_from_file_location(mod_name, mod_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _load_ovp_format() -> ModuleType:
    return _load_ovp_module("ovp_format_test", "format_message.py")


def _load_ovp_extract() -> ModuleType:
    return _load_ovp_module("ovp_extract_test", "extract_ovp.py")


def test_obs_vendas_programadas_scaffold_contract_files_exist() -> None:
    root = Path(__file__).resolve().parents[2]
    automation_dir = root / "OBs Vendas Programadas"

    assert (automation_dir / "run.ps1").exists()
    assert (automation_dir / "run_obs_vendas_programadas.py").exists()
    assert (automation_dir / "automation.manifest.json").exists()
    assert (automation_dir / "README.md").exists()
    assert (automation_dir / "CONTEXT.md").exists()
    assert (root / "docs" / "runbooks" / "obs-vendas-programadas-runbook.md").exists()


def test_ovp_build_card_image_e_paginacao_por_bloco(tmp_path: Path) -> None:
    mod = _load_ovp_format()
    rows: list[dict[str, Any]] = [
        {
            "JANELA": "ATRASADO",
            "CODIGO_FASE": 160,
            "DESCRICAO_FASE": "CDQ-CONTROLE DE QUALIDADE",
            "NUMERO_OB": 195100,
            "PLACA_KANBAN": "A012",
            "PROGRAMACAO": "4421",
            "FILIAL": "APUCARANA1/PR",
            "EXPEDIREM": "20261127",
            "ALTERNATIVO": "01051",
            "DESCRICAO": "RIBANA 30/1 OE PRETO",
            "QT_PECAS": 20,
            "QT_KILOS": 240.5,
            "HORAS_PARADO": 28.0,
            "TEMPO_PARADO_FMT": "28h",
            "TAGS": ["TRAVADA", "NC CQ"],
            "CQ_DETALHE": "NC: Tonalidade fora do padrão",
        },
        {
            "JANELA": "D0",
            "CODIGO_FASE": 80,
            "DESCRICAO_FASE": "CLC-CALANDRA DE COMPACTACAO",
            "NUMERO_OB": 195200,
            "PLACA_KANBAN": None,
            "PROGRAMACAO": "4422",
            "FILIAL": "BLUMENAU/SC",
            "EXPEDIREM": "20261128",
            "ALTERNATIVO": "01551",
            "DESCRICAO": "RIBANA 2X1 24/1 OE PRETO",
            "QT_PECAS": 10,
            "QT_KILOS": 120.0,
            "HORAS_PARADO": 6.5,
            "TEMPO_PARADO_FMT": "6h30",
            "TAGS": ["NOVA", "COMPL"],
            "CQ_DETALHE": "",
        },
        {
            "JANELA": "D-1",
            "CODIGO_FASE": 40,
            "DESCRICAO_FASE": "TIN-TINGIMENTO",
            "NUMERO_OB": 195300,
            "PLACA_KANBAN": "B105",
            "PROGRAMACAO": "4423",
            "FILIAL": "BRUSQUE/SC",
            "EXPEDIREM": "20261129",
            "ALTERNATIVO": "02001",
            "DESCRICAO": "MEIA MALHA 30/1 BRANCO",
            "QT_PECAS": 15,
            "QT_KILOS": 180.0,
            "HORAS_PARADO": 50.0,
            "TEMPO_PARADO_FMT": "50h",
            "TAGS": ["AVANÇOU", ">48h TIN"],
            "CQ_DETALHE": "",
        },
    ]
    payload: dict[str, Any] = {
        "data_operacional": "2026-11-28",
        "contagem_janelas": {"ATRASADO": 1, "D0": 1, "D-1": 1},
        "placar_filiais": [
            {
                "janela": "ATRASADO",
                "filial": "APUCARANA1/PR",
                "expedirem": "20261127",
                "prontas": 10,
                "pendentes": 1,
                "total": 11,
                "pct_prontas": 91,
            },
            {
                "janela": "D0",
                "filial": "BLUMENAU/SC",
                "expedirem": "20261128",
                "prontas": 3,
                "pendentes": 2,
                "total": 5,
                "pct_prontas": 60,
            },
        ],
        "rows": rows,
    }
    pages = mod.paginate_by_phase_blocks(rows, max_per_page=2)
    assert len(pages) == 2

    out_path = tmp_path / "ovp_card.png"
    mod.build_card_image(payload, str(out_path))
    assert out_path.is_file()
    with Image.open(out_path) as img:
        assert img.format == "PNG"
        assert img.width == mod.CARD_W
        assert img.height > mod.HEADER_H + mod.SUBBAR_H + mod.FOOTER_H
        assert img.width / img.height <= 3.0

    one_row_payload = {**payload, "placar_filiais": [], "rows": rows[:1]}
    out_one = tmp_path / "ovp_card_1ob.png"
    mod.build_card_image(one_row_payload, str(out_one))
    with Image.open(out_one) as img_1:
        assert img_1.width == mod.CARD_W
        assert img_1.width / img_1.height <= 3.0


def test_ovp_foco_line_conta_todas_as_obs_acima_de_cinco() -> None:
    mod = _load_ovp_format()
    rows = [
        {
            "NUMERO_OB": 1000 + i,
            "JANELA": "ATRASADO",
            "CQ_DETALHE": "NC: MANCHA" if i < 6 else "",
        }
        for i in range(7)
    ]
    foco = acessar_privado(mod, "_build_foco_line")(rows)
    assert foco is not None
    assert "7 atrasadas (" in foco
    assert "+2" in foco
    assert "6 NC CQ (" in foco
    assert "+1" in foco


def test_ovp_datas_ordenadas_cronologicamente_na_virada_de_mes() -> None:
    mod = _load_ovp_format()
    rows = [
        {"EXPEDIREM": "20261201", "FILIAL": "APUCARANA1/PR", "QT_KILOS": 10.0},
        {"EXPEDIREM": "20261130", "FILIAL": "APUCARANA1/PR", "QT_KILOS": 15.0},
    ]
    assert (
        acessar_privado(mod, "_section_title_text")("ATRASADO", "ATRASADO", rows)
        == "ATRASADO · entrega 30/11, 01/12"
    )
    linha = acessar_privado(mod, "_montar_linha_janela")("ATRASADO", rows, [])
    assert "Atrasado (30/11, 01/12):" in linha


def test_ovp_kanban_hifen_renderiza_travessao_esmaecido(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mod = _load_ovp_format()
    desenhos: list[tuple[str, Any]] = []
    orig_text = mod.ImageDraw.ImageDraw.text

    def spy_text(
        self: Any, xy: tuple[float, float], text: str, *args: Any, **kwargs: Any
    ) -> Any:
        desenhos.append((text, kwargs.get("fill")))
        return orig_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(mod.ImageDraw.ImageDraw, "text", spy_text)
    payload: dict[str, Any] = {
        "data_operacional": "2026-11-28",
        "contagem_janelas": {"ATRASADO": 0, "D0": 1, "D-1": 0},
        "placar_filiais": [],
        "rows": [
            {
                "JANELA": "D0",
                "CODIGO_FASE": 40,
                "DESCRICAO_FASE": "TIN-TINGIMENTO",
                "NUMERO_OB": "195200",
                "PLACA_KANBAN": "-",
                "PROGRAMACAO": "4422",
                "FILIAL": "BLUMENAU/SC",
                "EXPEDIREM": "20261128",
                "ALTERNATIVO": "01551",
                "DESCRICAO": "RIBANA",
                "QT_PECAS": 10,
                "QT_KILOS": 120.0,
                "HORAS_PARADO": 2.0,
                "TEMPO_PARADO_FMT": "2h",
                "TAGS": ["NOVA"],
                "CQ_DETALHE": "",
            }
        ],
    }
    mod.build_card_image(payload, str(tmp_path / "ovp_kanban_hifen.png"))
    assert ("—", mod.TEXT_DIM) in desenhos

    # Todas as 4 tags extremas (>4h POS-TIN, TRAVADA, NC CQ, COMPL) cabem na coluna Status
    desenhos.clear()
    payload_tags = {
        **payload,
        "rows": [
            {
                **payload["rows"][0],
                "TAGS": [">4h PÓS-TIN", "TRAVADA", "NC CQ", "COMPL"],
            }
        ],
    }
    mod.build_card_image(payload_tags, str(tmp_path / "ovp_tags_cheias.png"))
    textos_desenhados = {t for t, _ in desenhos}
    for tag in (">4h PÓS-TIN", "TRAVADA", "NC CQ", "COMPL"):
        assert tag in textos_desenhados

    desenhos.clear()
    payload_emb = {
        **payload,
        "rows": [
            {
                **payload["rows"][0],
                "TAGS": ["FALTA EMBALAR", "TRAVADA", "COMPL"],
            }
        ],
    }
    mod.build_card_image(payload_emb, str(tmp_path / "ovp_tags_emb.png"))
    textos_emb = {t for t, _ in desenhos}
    for tag in ("FALTA EMBALAR", "TRAVADA", "COMPL"):
        assert tag in textos_emb


def test_ovp_format_main_trata_erro_e_limpa_card_unico_em_multipagina(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mod = _load_ovp_format()
    result_file = tmp_path / "ovp_result.json"
    message_file = tmp_path / "message.txt"
    card_file = tmp_path / "card.png"
    manifest_file = tmp_path / "cards_manifest.json"
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text('{"max_obs_por_card": 1}', encoding="utf-8")

    monkeypatch.setattr(mod, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(mod, "RESULT_FILE", str(result_file))
    monkeypatch.setattr(mod, "MESSAGE_FILE", str(message_file))
    monkeypatch.setattr(mod, "CARD_FILE", str(card_file))
    monkeypatch.setattr(mod, "CARDS_MANIFEST_FILE", str(manifest_file))
    monkeypatch.setattr(mod.sys, "argv", ["format_message.py", "TESTE"])

    # Arquivo ausente -> exit 1 sem levantar excecao
    assert mod.main() == 1

    # Multipagina remove card.png obsoleto
    card_file.write_bytes(b"stale")
    rows = [
        {
            "JANELA": "D0",
            "CODIGO_FASE": 40 + i,
            "DESCRICAO_FASE": f"FASE-{40 + i}",
            "NUMERO_OB": str(195100 + i),
            "PLACA_KANBAN": "A1",
            "PROGRAMACAO": "1",
            "FILIAL": "BLUMENAU/SC",
            "EXPEDIREM": "20261128",
            "ALTERNATIVO": "010",
            "DESCRICAO": "MALHA",
            "QT_PECAS": 5,
            "QT_KILOS": 50.0,
            "HORAS_PARADO": 2.0,
            "TEMPO_PARADO_FMT": "2h",
            "TAGS": ["NOVA"],
            "CQ_DETALHE": "",
        }
        for i in range(2)
    ]
    result_file.write_text(
        json.dumps({"data_operacional": "2026-11-28", "rows": rows}),
        encoding="utf-8",
    )
    assert mod.main() == 0
    assert not card_file.exists()
    assert (tmp_path / "card_01.png").is_file()
    assert (tmp_path / "card_02.png").is_file()


def _setup_extract_sandbox(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[ModuleType, Path, Path, Path]:
    ext = _load_ovp_extract()
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(
        json.dumps({"silenciar_madrugada_so_d1": True, "hora_virada_dia": 6}),
        encoding="utf-8",
    )
    sql_file = tmp_path / "query.sql"
    sql_file.write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    result_file = tmp_path / "ovp_result.json"
    state_file = tmp_path / "ovp_state.json"
    state_tmp = tmp_path / "ovp_state.json.tmp"

    monkeypatch.setattr(ext, "CONFIG_FILE", cfg_file)
    monkeypatch.setattr(ext, "SQL_FILE", sql_file)
    monkeypatch.setattr(ext, "RESULT_FILE", result_file)
    monkeypatch.setattr(ext, "STATE_FILE", state_file)
    monkeypatch.setattr(ext, "STATE_TMP_FILE", state_tmp)
    monkeypatch.setattr(ext, "load_dotenv", lambda *_a, **_k: None)
    monkeypatch.setattr(ext, "resolve_oracle_credentials", lambda *_a, **_k: object())
    monkeypatch.setattr(ext, "init_thick_mode", lambda *_a, **_k: None)
    monkeypatch.delenv("OVP_DATA_OP_OVERRIDE", raising=False)
    monkeypatch.setattr(ext.sys, "argv", ["extract_ovp.py", "TESTE-OVP"])
    return ext, result_file, state_tmp, tmp_path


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


def test_ovp_extract_madrugada_nao_cria_state_tmp_e_parcial_remove_notified(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, result_file, state_tmp, _ = _setup_extract_sandbox(monkeypatch, tmp_path)

    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 11, 30, 2, 0, 0))
    )
    rows_d1 = [
        (
            1001,
            1,
            "1",
            "",
            "N",
            "CR-BLUMENAU/SC",
            "20261130",
            1,
            "A1",
            "010",
            "MALHA",
            1,
            10,
            "MTG-MONTAGEM",
            1.0,
            10,
            50.0,
        )
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows_d1))

    assert ext.main() == 2
    assert not state_tmp.exists(), "madrugada silenciada nao pode gerar .tmp"
    snap = json.loads(result_file.read_text(encoding="utf-8"))
    assert snap["record_counts"]["qualified"] == 1
    assert snap["record_counts"]["notified"] == 0
    assert snap["record_counts"]["suppressed"] == 1

    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 11, 30, 8, 0, 0))
    )
    rows_d0 = [
        (
            1001,
            1,
            "1",
            "",
            "N",
            "CR-BLUMENAU/SC",
            "20261130",
            1,
            "A1",
            "010",
            "MALHA",
            1,
            40,
            "TIN-TINGIMENTO",
            5.0,
            10,
            50.0,
        ),
        (
            1002,
            2,
            "2",
            "",
            "N",
            "CR-BLUMENAU/SC",
            "20261130",
            1,
            "A2",
            "010",
            "MALHA",
            1,
            40,
            "TIN-TINGIMENTO",
            5.0,
            10,
            50.0,
        ),
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows_d0))
    assert ext.main() == 0
    assert state_tmp.exists()
    gravado = json.loads(state_tmp.read_text(encoding="utf-8"))
    assert set(gravado["notified"]) == {"1001", "1002"}

    batch_res = tmp_path / "batch_result.json"
    batch_res.write_text(
        json.dumps(
            [
                {"phase_key": "p1", "success": True},
                {"phase_key": "p2", "success": False},
            ]
        ),
        encoding="utf-8",
    )
    cards = (
        hw.CardPagina("p1", "card_01.png", "c1", ("1001",)),
        hw.CardPagina("p2", "card_02.png", "c2", ("1002",)),
    )
    entrega = hw.resolve_whatsapp_batch_delivery(
        cards, batch_res, state_tmp, wa_exit_code=1
    )
    assert entrega.status == "PartialSent"
    pos_parcial = json.loads(state_tmp.read_text(encoding="utf-8"))
    assert set(pos_parcial["notified"]) == {"1001"}

    legado = tmp_path / "legado_state.json"
    legado.write_text(
        json.dumps({"obs": {"999": {"codigo_fase": 40}}}), encoding="utf-8"
    )
    assert acessar_privado(ext, "_read_prev_state")(legado) == {
        "999": {"codigo_fase": 40}
    }
    assert acessar_privado(ext, "_read_prev_state")(state_tmp).keys() == {"1001"}


def test_extract_ovp_override_data_e_format_valores_nao_finitos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext = _load_ovp_module("ovp_extract_edge_test", "extract_ovp.py")
    fmt = _load_ovp_module("ovp_format_edge_test", "format_message.py")

    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({"hora_virada_dia": 6}), encoding="utf-8")
    monkeypatch.setattr(ext, "CONFIG_FILE", cfg_path)
    monkeypatch.setenv("OVP_DATA_OP_OVERRIDE", "data-invalida")
    monkeypatch.setattr(ext.sys, "argv", ["extract_ovp.py", "TESTE-OVR"])
    assert ext.main() == 5

    class _FakeDt(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "_FakeDt":
            return cls(2026, 12, 1, 2, 0, 0)

    monkeypatch.setenv("OVP_DATA_OP_OVERRIDE", "2026-12-01")
    monkeypatch.setattr(ext, "datetime", _FakeDt)
    result_path = tmp_path / "ovp_result.json"
    state_path = tmp_path / "ovp_state.json"
    state_tmp = tmp_path / "ovp_state.json.tmp"
    monkeypatch.setattr(ext, "RESULT_FILE", result_path)
    monkeypatch.setattr(ext, "STATE_FILE", state_path)
    monkeypatch.setattr(ext, "STATE_TMP_FILE", state_tmp)
    monkeypatch.setattr(
        ext,
        "_extrair_linhas_oracle",
        lambda *_a, **_k: (
            [
                {
                    "NUMERO_OB": 3001,
                    "PEDIDO": 1,
                    "PROGRAMACAO": "1",
                    "OBS_ITEM": "",
                    "EH_COMPLEMENTO": "N",
                    "FILIAL": "CR-BLUMENAU/SC",
                    "EXPEDIREM": "20261202",
                    "OB_STATUS": 1,
                    "PLACA_KANBAN": "A1",
                    "ALTERNATIVO": "010",
                    "DESCRICAO": "MALHA",
                    "SEQUENCIA_FASE": 1,
                    "CODIGO_FASE": 10,
                    "DESCRICAO_FASE": "TEC",
                    "HORAS_PARADO": 5.0,
                    "QT_PECAS": 2,
                    "QT_KILOS": 10.0,
                }
            ],
            0,
        ),
    )
    assert ext.main() == 0

    legenda = fmt.build_message(
        {
            "data_operacional": "2026-12-01",
            "placar_filiais": [],
            "rows": [
                {
                    "NUMERO_OB": "3001",
                    "JANELA": "D0",
                    "FILIAL": "CR-BLUMENAU/SC",
                    "EXPEDIREM": "20261201",
                    "QT_PECAS": float("nan"),
                    "QT_KILOS": float("inf"),
                }
            ],
        }
    )
    assert "nan" not in legenda.lower() and "inf" not in legenda.lower()


def test_format_card_valores_nao_finitos_e_extract_exit5_contratos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fmt = _load_ovp_module("ovp_format_card_inf_test", "format_message.py")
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

    ext_err = _load_ovp_module("ovp_extract_err5_test", "extract_ovp.py")
    monkeypatch.setattr(ext_err, "SQL_FILE", tmp_path / "inexistente.sql")
    assert acessar_privado(ext_err, "_extrair_linhas_oracle")(
        "OVP-SQL", "20261201", "20261202"
    ) == ([], 5)
    monkeypatch.setattr(
        ext_err, "SQL_FILE", _OVP_DIR / "queries" / "obs_vendas_programadas.sql"
    )
    monkeypatch.setattr(ext_err, "resolve_oracle_credentials", lambda *_a: None)
    assert acessar_privado(ext_err, "_extrair_linhas_oracle")(
        "OVP-CRED", "20261201", "20261202"
    ) == ([], 5)

    rules = _load_ovp_module("ovp_rules_cfg_real", "rules.py")
    cfg_real = rules.OvpConfig.from_file(_OVP_DIR / "config.json")
    assert cfg_real.max_obs_por_card >= 1
    wa_cfg = json.loads((_OVP_DIR / "whatsapp-config.json").read_text(encoding="utf-8"))
    assert wa_cfg["target"]["contactIdEnv"] == "AUTOMACAO_ALERT_WHATSAPP"


def test_ovp_extract_silencia_d1_repetida_de_dia_e_envia_quando_muda(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ext, result_file, state_tmp, _ = _setup_extract_sandbox(monkeypatch, tmp_path)
    state_file = tmp_path / "ovp_state.json"
    monkeypatch.setattr(
        ext, "datetime", _fake_datetime_class(datetime(2026, 11, 30, 14, 0, 0))
    )
    rows_d1 = [
        (
            2001,
            1,
            "1",
            "",
            "N",
            "CR-BLUMENAU/SC",
            "20261201",
            1,
            "A1",
            "010",
            "MALHA",
            1,
            10,
            "MTG-MONTAGEM",
            1.0,
            10,
            50.0,
        )
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows_d1))

    # 1a execucao: OB nova -> exit 0 e grava state_tmp
    assert ext.main() == 0
    assert state_tmp.exists()
    state_file.write_text(state_tmp.read_text(encoding="utf-8"), encoding="utf-8")
    state_tmp.unlink()

    # 2a execucao sem mudanca -> exit 2 silencioso e sem state_tmp, mas atualiza ovp_result.json
    assert ext.main() == 2
    assert not state_tmp.exists()
    snap = json.loads(result_file.read_text(encoding="utf-8"))
    assert snap["record_counts"]["qualified"] == 1
    assert snap["record_counts"]["notified"] == 0
    assert snap["record_counts"]["suppressed"] == 1

    # 3a execucao com mudanca de fase (10 -> 20 >4h) -> exit 0
    rows_d1_mudou = [
        (
            2001,
            1,
            "1",
            "",
            "N",
            "CR-BLUMENAU/SC",
            "20261201",
            1,
            "A1",
            "010",
            "MALHA",
            2,
            20,
            "RMC-REVISAO",
            5.0,
            10,
            50.0,
        )
    ]
    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (_COLS_EXTRACT, rows_d1_mudou))
    assert ext.main() == 0
    assert state_tmp.exists()
