"""Testes unitarios das regras de negocio e renderizacao da OVP-08."""

from __future__ import annotations

import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from tests.carregadores_modulos import acessar_privado, carregar_modulo_automacao

pytestmark = pytest.mark.unitario

OVP_DIR = Path(__file__).resolve().parents[2] / "OBs Vendas Programadas"


def _carregar_ovp() -> tuple[Any, Any, Any]:
    rules = carregar_modulo_automacao("ovp_rules_unit", OVP_DIR / "rules.py")
    sys.modules.setdefault("rules", rules)
    fmt = carregar_modulo_automacao("ovp_format_unit", OVP_DIR / "format_message.py")
    ext = carregar_modulo_automacao("ovp_extract_unit", OVP_DIR / "extract_ovp.py")
    return rules, fmt, ext


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_ovp() -> Any:
    """Evita vazamento de modulos locais da OVP-08 para outras suites na mesma sessao."""
    yield
    for nome in (
        "ovp_rules_unit",
        "ovp_format_unit",
        "ovp_extract_unit",
        "format_message",
        "rules",
        "extract_ovp",
    ):
        sys.modules.pop(nome, None)
    while str(OVP_DIR) in sys.path:
        sys.path.remove(str(OVP_DIR))


def _row(**overrides: Any) -> dict[str, Any]:
    obs_item = str(overrides.pop("obs_item", ""))
    base: dict[str, Any] = {
        "NUMERO_OB": overrides.pop("ob", 194791),
        "PEDIDO": 18029,
        "PROGRAMACAO": overrides.pop("programacao", "2527"),
        "OBS_ITEM": obs_item,
        "EH_COMPLEMENTO": "S" if "COMPLEMENTO" in obs_item.upper() else "N",
        "FILIAL": overrides.pop("filial", "CR-SAO PAULO2/SP"),
        "EXPEDIREM": overrides.pop("expedirem", "20261201"),
        "OB_STATUS": overrides.pop("status", 1),
        "PLACA_KANBAN": overrides.pop("kanban", "B184"),
        "ALTERNATIVO": overrides.pop("alt", "18951"),
        "DESCRICAO": overrides.pop("descr", "VISCOLYCRA VORTEX PRETO"),
        "SEQUENCIA_FASE": overrides.pop("sequencia", 2),
        "CODIGO_FASE": overrides.pop("fase", 40) if "fase" in overrides else 40,
        "DESCRICAO_FASE": overrides.pop("descr_fase", "TIN-TINGIMENTO"),
        "HORAS_PARADO": overrides.pop("horas", 5.0) if "horas" in overrides else 5.0,
        "QT_PECAS": overrides.pop("qt_pecas", 12),
        "QT_KILOS": overrides.pop("qt_kilos", 245.5),
    }
    base.update(overrides)
    return base


def test_dia_operacional_vira_as_06h() -> None:
    rules, _, _ = _carregar_ovp()
    assert rules.calcular_data_operacional(datetime(2026, 12, 2, 0, 15), 6) == date(
        2026, 12, 1
    )
    assert rules.calcular_data_operacional(datetime(2026, 12, 2, 5, 59), 6) == date(
        2026, 12, 1
    )
    assert rules.calcular_data_operacional(datetime(2026, 12, 2, 6, 0), 6) == date(
        2026, 12, 2
    )
    assert rules.calcular_data_operacional(datetime(2026, 12, 1, 22, 30), 6) == date(
        2026, 12, 1
    )


def test_classificacao_janelas() -> None:
    rules, _, _ = _carregar_ovp()
    op = date(2026, 12, 1)
    assert rules.classificar_janela("20261124", op, 7) == "ATRASADO"
    assert rules.classificar_janela("20261123", op, 7) is None
    assert rules.classificar_janela("20261130", op, 7) == "ATRASADO"
    assert rules.classificar_janela("20261201", op, 7) == "D0"
    assert rules.classificar_janela("20261202", op, 7) == "D-1"
    assert rules.classificar_janela("20261203", op, 7) is None


def test_regra_fase_150_integral_em_dia_atual_e_excluida_em_d1() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    for janela in ("ATRASADO", "D0"):
        ok_zero, tags_zero = rules.avaliar_elegibilidade(
            _row(fase=150, horas=0.0), janela, cfg
        )
        assert ok_zero is True
        assert "FALTA EMBALAR" in tags_zero
        assert (
            rules.ob_esta_pronta(_row(fase=150, horas=0.0), cfg, janela=janela) is False
        )

    ok_d1, tags_d1 = rules.avaliar_elegibilidade(_row(fase=150, horas=30.0), "D-1", cfg)
    assert ok_d1 is False
    assert tags_d1 == []
    assert rules.ob_esta_pronta(_row(fase=150, horas=30.0), cfg, janela="D-1") is True


def test_regra_d1_fases_e_tempos_especificos() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    ok10, tags10 = rules.avaliar_elegibilidade(_row(fase=10, horas=0.0), "D-1", cfg)
    assert ok10 is True and "PRÉ-TIN" in tags10

    ok20_ok, _ = rules.avaliar_elegibilidade(_row(fase=20, horas=4.0), "D-1", cfg)
    assert ok20_ok is False
    ok20_parado, tags20 = rules.avaliar_elegibilidade(
        _row(fase=20, horas=4.1), "D-1", cfg
    )
    assert ok20_parado is True and ">4h RMC" in tags20

    ok40_normal, _ = rules.avaliar_elegibilidade(_row(fase=40, horas=24.0), "D-1", cfg)
    assert ok40_normal is False
    ok40_travada, tags40 = rules.avaliar_elegibilidade(
        _row(fase=40, horas=24.1), "D-1", cfg
    )
    assert ok40_travada is True and ">24h TIN" in tags40

    ok_pos_ok, _ = rules.avaliar_elegibilidade(_row(fase=90, horas=12.0), "D-1", cfg)
    assert ok_pos_ok is False
    ok_pos_parado, tags_pos = rules.avaliar_elegibilidade(
        _row(fase=90, horas=12.1), "D-1", cfg
    )
    assert ok_pos_parado is True and ">12h PÓS-TIN" in tags_pos

    ok_cq_nc, _ = rules.avaliar_elegibilidade(
        _row(fase=160, horas=0.5, CQ_TIPO_DEFEITO="MANCHA"), "D-1", cfg
    )
    assert ok_cq_nc is True
    ok_cq_sem_nc, _ = rules.avaliar_elegibilidade(
        _row(fase=160, horas=12.0), "D-1", cfg
    )
    assert ok_cq_sem_nc is False


def test_silenciar_madrugada_quando_so_ha_d1() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 11, 30, 2, 0), {"ATRASADO": 0, "D0": 0, "D-1": 5}, cfg
        )
        is True
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 1, 2, 0), {"ATRASADO": 0, "D0": 3, "D-1": 5}, cfg
        )
        is False
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 11, 30, 6, 0), {"ATRASADO": 0, "D0": 0, "D-1": 5}, cfg
        )
        is False
    )


def test_placar_filial_e_tags_evolucao() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=1, status=0, expedirem="20261201"),
        _row(ob=2, status=1, fase=150, horas=2.0, expedirem="20261201"),
        _row(ob=3, status=1, fase=40, horas=8.0, expedirem="20261201"),
        _row(ob=4, status=1, fase=90, horas=6.0, expedirem="20261201"),
        _row(ob=5, status=1, fase=40, horas=12.0, expedirem="20261201"),
    ]
    prev = {"4": {"codigo_fase": 40}, "5": {"codigo_fase": 40}}
    res = rules.processar_extracao(raw, op, cfg, estado_anterior=prev)
    assert res["total_alertas"] == 4
    placar = res["placar_filiais"][0]
    assert placar["prontas"] == 1
    assert placar["total"] == 5
    assert placar["pct_prontas"] == 20

    tags_por_ob = {r["NUMERO_OB"]: r["TAGS"] for r in res["rows"]}
    assert "FALTA EMBALAR" in tags_por_ob["2"]
    assert "NOVA" in tags_por_ob["3"]
    assert "AVANÇOU" in tags_por_ob["4"]
    assert "TRAVADA" in tags_por_ob["5"]


def test_placar_atrasado_separa_datas_e_rejeita_linhas_invalidas() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=10, expedirem="20261128", filial="CR-BLUMENAU/SC", status=1, fase=40),
        _row(ob=11, expedirem="20261130", filial="CR-BLUMENAU/SC", status=0, fase=40),
        _row(ob=0, expedirem="20261130", filial="CR-BLUMENAU/SC", status=1, fase=40),
        _row(
            ob=12, expedirem="20261130", filial="CR-BLUMENAU/SC", status=None, fase=40
        ),
        _row(ob=13, expedirem="invalido", filial="CR-BLUMENAU/SC", status=1, fase=40),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    assert res["validadas"] == 2
    assert res["rejeitadas"] == 3
    assert res["total_alertas"] == 1
    assert [
        (p["expedirem"], p["total"], p["prontas"]) for p in res["placar_filiais"]
    ] == [
        ("20261128", 1, 0),
        ("20261130", 1, 1),
    ]


def test_formatar_tempo_parado() -> None:
    rules, _, _ = _carregar_ovp()
    assert rules.formatar_tempo_parado(None) == "-"
    assert rules.formatar_tempo_parado(0.5) == "30m"
    assert rules.formatar_tempo_parado(4.5) == "4h30"
    assert rules.formatar_tempo_parado(27.0) == "1d 3h"


def test_ordenacao_usa_sequencia_da_fase() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=101, expedirem="20261201", fase=40, sequencia=5, descr_fase="TIN"),
        _row(ob=102, expedirem="20261201", fase=160, sequencia=2, descr_fase="CDQ"),
        _row(ob=103, expedirem="20261201", fase=90, sequencia=3, descr_fase="ABR"),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    assert [r["CODIGO_FASE"] for r in res["rows"]] == [160, 90, 40]


def test_programacao_e_flag_complemento() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=201, expedirem="20261201", programacao="2527", obs_item="COMPLEMENTO"),
        _row(ob=202, expedirem="20261201", programacao="2528", obs_item="PRIORIDADE"),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    por_ob = {r["NUMERO_OB"]: r for r in res["rows"]}
    assert por_ob["201"]["PROGRAMACAO"] == "2527"
    assert por_ob["201"]["EH_COMPLEMENTO"] is True
    assert "COMPL" in por_ob["201"]["TAGS"]
    assert por_ob["202"]["EH_COMPLEMENTO"] is False
    assert "COMPL" not in por_ob["202"]["TAGS"]


def test_paginacao_consciente_nao_quebra_bloco_de_fase() -> None:
    rules, fmt, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=1000 + i, expedirem="20261201", fase=40, sequencia=2, descr_fase="TIN")
        for i in range(18)
    ] + [
        _row(ob=2000 + i, expedirem="20261201", fase=160, sequencia=5, descr_fase="CDQ")
        for i in range(4)
    ]
    res = rules.processar_extracao(raw, op, cfg)
    pages = fmt.paginate_by_phase_blocks(res["rows"], max_per_page=20)
    assert len(pages) == 2
    assert len(pages[0]) == 18
    assert len(pages[1]) == 4
    assert all(r["CODIGO_FASE"] == 160 for r in pages[1])


def test_detalhe_cq_hibrido_negacoes_e_sublinha_render(tmp_path: Path) -> None:
    rules, fmt, _ = _carregar_ovp()
    assert (
        rules.montar_detalhe_cq(40, tipo_defeito="MANCHA", obs_texto="REPROCESSO") == ""
    )

    det = rules.montar_detalhe_cq(
        160,
        grupo_defeito="TINTURARIA",
        tipo_defeito="MANCHA",
        obs_texto="DESMEMBRADAS 8 PEÇAS MANCHADAS, REVISADO POR RENAN E LIBERADO",
    )
    assert "NC: MANCHA (TINTURARIA)" in det
    assert "Obs: DESMEMBRADAS 8 PEÇAS MANCHADAS" in det
    assert "RENAN" not in det

    assert (
        rules.tratar_obs_cq_texto(
            "REPROCESSO\r\nENTREGA DO MES\r\nCMC ALTERADO LIBERADO"
        )
        == "REPROCESSO ENTREGA DO MES CMC ALTERADO"
    )
    assert (
        rules.tratar_obs_cq_texto("OB NAO LIBERADO POR MANCHA DE TINGIMENTO")
        == "OB NAO LIBERADO POR MANCHA DE TINGIMENTO"
    )
    assert (
        rules.tratar_obs_cq_texto("NAO APROVADO POR TONALIDADE")
        == "NAO APROVADO POR TONALIDADE"
    )

    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    r = _row(ob=195682, expedirem="20261201", fase=160, sequencia=6, descr_fase="CDQ")
    r["CQ_GRUPO_DEFEITO"] = "TINTURARIA"
    r["CQ_TIPO_DEFEITO"] = "MANCHA"
    r["CQ_OBS_TEXTO"] = "DESMEMBRADAS 8 PEÇAS MANCHADAS"
    res = rules.processar_extracao([r], op, cfg)
    assert "NC CQ" in res["rows"][0]["TAGS"]
    assert res["rows"][0]["CQ_DETALHE"].startswith("NC: MANCHA")

    out_png = tmp_path / "card_cq.png"
    fmt.build_card_image(res, str(out_png))
    assert out_png.exists() and out_png.stat().st_size > 5000


def test_render_card_e_paginacao_limite_20(tmp_path: Path) -> None:
    rules, fmt, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=190000 + i, expedirem="20261201", fase=40, horas=float(i))
        for i in range(21)
    ]
    res = rules.processar_extracao(raw, op, cfg)
    out_png = tmp_path / "card_test.png"
    fmt.build_card_image(res, str(out_png), page_info=(1, 2), total_batch_obs=21)
    assert out_png.exists() and out_png.stat().st_size > 5000

    pages = fmt.paginate_by_phase_blocks(res["rows"], max_per_page=cfg.max_obs_por_card)
    assert len(pages) == 2
    assert len(pages[0]) == 20
    assert len(pages[1]) == 1


def test_legenda_executiva_sem_complementos() -> None:
    rules, fmt, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(
            ob=195045,
            expedirem="20261130",
            filial="CR-CARUARU1/PE",
            fase=40,
            sequencia=2,
            descr_fase="TIN-TINGIMENTO",
            qt_kilos=626.3,
        ),
        _row(
            ob=194798,
            expedirem="20261201",
            filial="CR-SAO PAULO2/SP",
            fase=20,
            sequencia=1,
            descr_fase="RMC-REVISÃO MALHA CRUA",
            obs_item="COMPLEMENTO",
            qt_kilos=1022.7,
        ),
        _row(
            ob=194551,
            expedirem="20261201",
            filial="CR-APUCARANA1/PR",
            fase=80,
            sequencia=4,
            descr_fase="CLC-CALANDRA",
            obs_item="COMPLEMENTO",
            horas=10.0,
            qt_kilos=36.1,
        ),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    all_rows = res["rows"]
    cap1 = fmt.build_message(
        {**res, "rows": all_rows[:2]},
        page_info=(1, 2),
        total_batch_obs=len(all_rows),
        all_rows=all_rows,
    )
    assert "*PRIORIDADE CARREGAMENTO (1/2)*" in cap1
    assert "🔴 *Atrasado" in cap1
    assert "🟠 *Hoje" in cap1
    assert "🔎 *OBs (" in cap1
    assert "compl" not in cap1.lower()

    cap2 = fmt.build_message(
        {**res, "rows": all_rows[2:]},
        page_info=(2, 2),
        total_batch_obs=len(all_rows),
        all_rows=all_rows,
    )
    assert "*PRIORIDADE CARREGAMENTO (2/2)*" in cap2
    assert "Fases:" in cap2
    assert "🔎 *OBs (" in cap2
    assert "🔴 *Atrasado" not in cap2
    assert "compl" not in cap2.lower()


def test_ovp_config_e_prev_state_rejeitam_json_nao_objeto(tmp_path: Path) -> None:
    rules, _, ext = _carregar_ovp()
    cfg_lista = tmp_path / "cfg_lista.json"
    cfg_lista.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(ValueError):
        rules.OvpConfig.from_file(cfg_lista)

    cfg_hora = tmp_path / "cfg_hora.json"
    cfg_hora.write_text(json.dumps({"hora_virada_dia": 25}), encoding="utf-8")
    with pytest.raises(ValueError):
        rules.OvpConfig.from_file(cfg_hora)

    state_null = tmp_path / "state_null.json"
    state_null.write_text("null", encoding="utf-8")
    assert acessar_privado(ext, "_read_prev_state")(state_null) == {}

    res_nao_dict = rules.processar_extracao(
        [_row(ob=777, expedirem="20261201", fase=40)],
        date(2026, 12, 1),
        rules.OvpConfig(),
        estado_anterior={"777": "corrompido"},
    )
    assert "NOVA" in res_nao_dict["rows"][0]["TAGS"]


def test_legenda_agrega_pct_por_filial_multi_data_e_fase_dividida(
    tmp_path: Path,
) -> None:
    rules, fmt, _ = _carregar_ovp()
    cfg = rules.OvpConfig(max_obs_por_card=2)
    op = date(2026, 12, 1)
    raw = [
        _row(ob=1, expedirem="20261128", filial="CR-BLUMENAU/SC", status=1, fase=40),
        _row(ob=2, expedirem="20261128", filial="CR-BLUMENAU/SC", status=1, fase=40),
        _row(ob=3, expedirem="20261129", filial="CR-BLUMENAU/SC", status=0, fase=40),
        _row(ob=4, expedirem="20261128", filial="CR-BLUMENAU/SC", status=1, fase=40),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    linha_atr = acessar_privado(fmt, "_montar_linha_janela")(
        "ATRASADO", res["rows"], res["placar_filiais"]
    )
    assert "BLUMENAU/SC (25%)" in linha_atr

    pages = fmt.paginate_by_phase_blocks(res["rows"], max_per_page=2)
    assert len(pages) == 2
    assert pages[0][0]["_FASE_PARCIAL"] is True
    assert pages[1][0]["_FASE_CONT"] is True
    out_p2 = tmp_path / "ovp_p2_cont.png"
    fmt.build_card_image(
        {**res, "rows": pages[1]},
        str(out_p2),
        page_info=(2, 2),
        total_batch_obs=len(res["rows"]),
    )
    assert out_p2.is_file()


def test_ob_status_programada_e_interditada_nao_contam_como_prontas() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=1, status=0, expedirem="20261201"),
        _row(ob=2, status=3, fase=20, horas=1.0, expedirem="20261201"),
        _row(ob=3, status=5, fase=40, horas=2.0, expedirem="20261201"),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    assert res["total_alertas"] == 2
    assert [r["NUMERO_OB"] for r in res["rows"]] == ["2", "3"]
    placar = res["placar_filiais"][0]
    assert (placar["prontas"], placar["total"], placar["pct_prontas"]) == (1, 3, 33)


def test_ovp_config_validacao_int_estrita_e_tempo_parado_nao_finito(
    tmp_path: Path,
) -> None:
    rules, fmt, _ = _carregar_ovp()
    for nome, conteudo in (
        ("float_hora.json", '{"hora_virada_dia": 6.9}'),
        ("inf_janela.json", '{"janela_atraso_dias": 1e400}'),
        ("float_pre_tin.json", '{"fases_pre_tin_d1": [10.5]}'),
        ("neg_pre_tin.json", '{"fases_pre_tin_d1": [-1]}'),
    ):
        arq = tmp_path / nome
        arq.write_text(conteudo, encoding="utf-8")
        with pytest.raises(ValueError):
            rules.OvpConfig.from_file(arq)

    assert rules.formatar_tempo_parado(float("nan")) == "-"
    assert rules.formatar_tempo_parado(float("inf")) == "-"
    assert rules.formatar_tempo_parado(float("-inf")) == "-"

    muitas_obs = [
        _row(
            ob=10000000 + i,
            expedirem="20261201",
            fase=40,
            sequencia=1,
            descr_fase="TIN",
            horas=12.0,
        )
        for i in range(420)
    ]
    res = rules.processar_extracao(muitas_obs, date(2026, 12, 1), rules.OvpConfig())
    legenda = fmt.build_message(res, page_info=(1, 1), all_rows=res["rows"])
    assert len(legenda) <= fmt.MAX_MESSAGE_CHARS
    assert "... (+" in legenda
    trecho_ids = legenda.split("🔎 *OBs", 1)[1].split("... (+", 1)[0]
    for item in trecho_ids.split(":*", 1)[1].strip().rstrip(",").split(", "):
        if item:
            assert len(item) == 8 and item.isdigit()

    arq_atraso = tmp_path / "atraso_extremo.json"
    arq_atraso.write_text('{"janela_atraso_dias": 99999}', encoding="utf-8")
    with pytest.raises(ValueError):
        rules.OvpConfig.from_file(arq_atraso)

    trunc_base = acessar_privado(fmt, "_truncar_bloco_base")(
        "*HEADER*\nLinha 1\nLinha 2 excedente muito longa", 20
    )
    assert len(trunc_base) <= 20
    assert "consulte os logs" not in trunc_base
    assert trunc_base == "*HEADER*\nLinha 1"


def test_d1_oculta_quando_ha_dia_atual_mas_preserva_placar_no_json() -> None:
    rules, fmt, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=10, expedirem="20261201", filial="CR-SAO PAULO2/SP", fase=40),
        _row(
            ob=20,
            expedirem="20261202",
            filial="CR-APUCARANA1/PR",
            fase=10,
            horas=1.0,
        ),
        _row(
            ob=21,
            expedirem="20261202",
            filial="CR-APUCARANA1/PR",
            fase=150,
            horas=25.0,
        ),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    assert res["total_alertas"] == 1
    assert res["d1_suprimidas"] == 1
    assert res["contagem_janelas"] == {"ATRASADO": 0, "D0": 1, "D-1": 0}
    assert [r["NUMERO_OB"] for r in res["rows"]] == ["10"]
    assert set(res["next_state"]) == {"10"}
    assert {p["janela"] for p in res["placar_filiais"]} == {"D0", "D-1"}

    placar_card = acessar_privado(fmt, "_filtrar_placar_relevante")(
        res["placar_filiais"], res["rows"]
    )
    assert [p["janela"] for p in placar_card] == ["D0"]


def test_so_d1_detecta_mudanca_relevante_e_silencia_repeticao() -> None:
    rules, _, _ = _carregar_ovp()
    cfg = rules.OvpConfig()
    op = date(2026, 12, 1)
    raw_d1 = [
        _row(
            ob=301,
            expedirem="20261202",
            fase=160,
            horas=5.0,
            CQ_TIPO_DEFEITO="MANCHA",
        ),
        _row(ob=302, expedirem="20261202", fase=10, horas=1.0),
    ]
    res1 = rules.processar_extracao(raw_d1, op, cfg, estado_anterior={})
    assert res1["total_alertas"] == 2
    assert rules.deve_silenciar_d1_sem_mudanca(res1, {}, cfg) is False

    prev = res1["next_state"]
    res_igual = rules.processar_extracao(raw_d1, op, cfg, estado_anterior=prev)
    assert rules.deve_silenciar_d1_sem_mudanca(res_igual, prev, cfg) is True

    raw_fase = [
        raw_d1[0],
        _row(ob=302, expedirem="20261202", fase=20, horas=5.0),
    ]
    res_fase = rules.processar_extracao(raw_fase, op, cfg, estado_anterior=prev)
    assert rules.deve_silenciar_d1_sem_mudanca(res_fase, prev, cfg) is False

    raw_nc = [
        _row(
            ob=301,
            expedirem="20261202",
            fase=160,
            horas=5.0,
            CQ_TIPO_DEFEITO="TONALIDADE",
        ),
        raw_d1[1],
    ]
    res_nc = rules.processar_extracao(raw_nc, op, cfg, estado_anterior=prev)
    assert rules.deve_silenciar_d1_sem_mudanca(res_nc, prev, cfg) is False
