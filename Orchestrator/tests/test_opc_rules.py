"""Testes unitarios das regras de negocio, configuracao e renderizacao da OPC-08."""

from __future__ import annotations

import importlib
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pytest
from tests.carregadores_modulos import acessar_privado, carregar_modulo_automacao

pytestmark = pytest.mark.unitario

OPC_DIR = Path(__file__).resolve().parents[2] / "OBs Prioridade Carregamento"
_MODULOS_OPC = (
    "opc_config_unit",
    "opc_rules_unit",
    "opc_format_unit",
    "opc_extract_unit",
    "opc.caption",
    "opc.card",
    "opc.rules",
    "opc.config",
    "opc",
    "format_message",
    "extract_opc",
)


def _carregar_opc() -> tuple[Any, Any, Any, Any]:
    if str(OPC_DIR) not in sys.path:
        sys.path.insert(0, str(OPC_DIR))
    cfg_mod = importlib.import_module("opc.config")
    rules = importlib.import_module("opc.rules")
    fmt = carregar_modulo_automacao("opc_format_unit", OPC_DIR / "format_message.py")
    ext = carregar_modulo_automacao("opc_extract_unit", OPC_DIR / "extract_opc.py")
    return cfg_mod, rules, fmt, ext


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_opc() -> Any:
    """Evita vazamento de modulos locais da OPC-08 para outras suites na mesma sessao."""
    for nome in _MODULOS_OPC:
        sys.modules.pop(nome, None)
    yield
    for nome in _MODULOS_OPC:
        sys.modules.pop(nome, None)
    while str(OPC_DIR) in sys.path:
        sys.path.remove(str(OPC_DIR))


def _row(**overrides: Any) -> dict[str, Any]:
    obs_item = str(overrides.pop("obs_item", ""))
    destino = overrides.pop("destino", None)
    filial_val = overrides.pop("filial", "CR-SAO PAULO2/SP")
    tipo_pedido = overrides.pop("tipo_pedido", 2)
    subtipo_pedido = overrides.pop("subtipo_pedido", 1)
    if destino is None:
        destino = (
            "CLIENTE"
            if str(filial_val) and not str(filial_val).upper().startswith("CR-")
            else "FILIAL"
        )
    base: dict[str, Any] = {
        "NUMERO_OB": overrides.pop("ob", 194791),
        "PEDIDO": overrides.pop("pedido", 18029),
        "TIPO_PEDIDO": tipo_pedido,
        "SUBTIPO_PEDIDO": subtipo_pedido,
        "TIPO_DESTINO": destino,
        "PROGRAMACAO": overrides.pop("programacao", "2527"),
        "OBS_ITEM": obs_item,
        "EH_COMPLEMENTO": "S" if "COMPLEMENTO" in obs_item.upper() else "N",
        "FILIAL": filial_val,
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


def test_opc_config_blocos_reais_validacao_e_habilitado(tmp_path: Path) -> None:
    cfg_mod, _, _, _ = _carregar_opc()
    cfg_real = cfg_mod.OpcConfig.from_file(OPC_DIR / "config.json")
    assert cfg_real.janela_atraso_dias == 7
    assert cfg_real.hora_fim_madrugada == 6
    assert cfg_real.fase_tingimento == 40
    assert cfg_real.fase_expedicao == 150
    assert cfg_real.fase_cq == 160
    assert cfg_real.horas_parado_expedicao_150 == 0.0
    assert cfg_real.max_obs_por_card == 20

    assert cfg_real.filiais.habilitado is True
    assert cfg_real.filiais.hora_virada_dia == 6
    assert cfg_real.filiais.horas_parado_pre_tin_d1 == 4.0
    assert cfg_real.filiais.horas_parado_pos_tin_d1 == 12.0
    assert cfg_real.filiais.horas_parado_tin_d1 == 24.0

    assert cfg_real.clientes.habilitado is True
    assert cfg_real.clientes.hora_virada_dia == 0
    assert cfg_real.clientes.horas_parado_pre_tin_d1 == 2.0
    assert cfg_real.clientes.horas_parado_pos_tin_d1 == 6.0
    assert cfg_real.clientes.horas_parado_tin_d1 == 12.0

    assert cfg_real.perfil_para("FILIAL") is cfg_real.filiais
    assert cfg_real.perfil_para("filiais") is cfg_real.filiais
    assert cfg_real.perfil_para("CLIENTE") is cfg_real.clientes
    assert cfg_real.perfil_para("clientes") is cfg_real.clientes
    with pytest.raises(ValueError):
        cfg_real.perfil_para("OUTRO")

    # Modo legado plano continua compatibilizado
    cfg_legado = cfg_mod.OpcConfig.from_dict(
        {"hora_virada_dia": 5, "max_obs_por_card": 15}
    )
    assert cfg_legado.filiais.hora_virada_dia == 5
    assert cfg_legado.max_obs_por_card == 15
    assert cfg_legado.clientes.hora_virada_dia == 0

    # Tipos e faixas invalidas nos blocos
    invalidos = (
        "[1, 2]",
        '{"geral": []}',
        '{"filiais": "invalido"}',
        '{"clientes": 123}',
        '{"geral": {"hora_fim_madrugada": true}}',
        '{"geral": {"janela_atraso_dias": 99999}}',
        '{"geral": {"janela_atraso_dias": 1e400}}',
        '{"geral": {"max_obs_por_card": 0}}',
        '{"geral": {"horas_parado_expedicao_150": -0.1}}',
        '{"filiais": {"habilitado": "sim"}}',
        '{"filiais": {"hora_virada_dia": 24}}',
        '{"filiais": {"hora_virada_dia": 6.9}}',
        '{"filiais": {"fases_pre_tin_d1": [10.5]}}',
        '{"filiais": {"fases_pre_tin_d1": [-1]}}',
        '{"filiais": {"fases_pre_tin_d1": [true]}}',
        '{"clientes": {"horas_parado_pre_tin_d1": false}}',
        '{"clientes": {"horas_parado_tin_d1": -1}}',
        '{"clientes": {"silenciar_madrugada_so_d1": 1}}',
    )
    for idx, payload_txt in enumerate(invalidos):
        arq = tmp_path / f"cfg_invalida_{idx}.json"
        arq.write_text(payload_txt, encoding="utf-8")
        with pytest.raises(ValueError):
            cfg_mod.OpcConfig.from_file(arq)


def test_habilitado_false_desliga_apenas_o_bloco_correspondente() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=101, destino="FILIAL", filial="CR-BLUMENAU/SC", expedirem="20261201"),
        _row(
            ob=201,
            destino="CLIENTE",
            filial="FIRENZE INDUSTRIA, COMERCIO E SERVICOS LTDA",
            tipo_pedido=0,
            subtipo_pedido=4,
            expedirem="20261201",
        ),
    ]

    cfg_sem_filiais = cfg_mod.OpcConfig.from_dict(
        {
            "geral": {},
            "filiais": {"habilitado": False},
            "clientes": {"habilitado": True},
        }
    )
    res_cli = rules.processar_extracao(raw, op, cfg_sem_filiais)
    assert res_cli["blocos"]["filiais"]["habilitado"] is False
    assert res_cli["blocos"]["filiais"]["total_alertas"] == 0
    assert res_cli["blocos"]["filiais"]["rows"] == []
    assert res_cli["blocos"]["filiais"]["placar"] == []
    assert res_cli["blocos"]["clientes"]["habilitado"] is True
    assert [r["NUMERO_OB"] for r in res_cli["rows"]] == ["201"]

    cfg_sem_clientes = cfg_mod.OpcConfig.from_dict(
        {
            "geral": {},
            "filiais": {"habilitado": True},
            "clientes": {"habilitado": False},
        }
    )
    res_fil = rules.processar_extracao(raw, op, cfg_sem_clientes)
    assert res_fil["blocos"]["clientes"]["habilitado"] is False
    assert res_fil["blocos"]["clientes"]["total_alertas"] == 0
    assert [r["NUMERO_OB"] for r in res_fil["rows"]] == ["101"]


def test_normalizar_cliente_filial_e_resolver_tipo_destino() -> None:
    _, rules, _, _ = _carregar_opc()
    assert (
        rules.normalizar_cliente("FIRENZE INDUSTRIA, COMERCIO E SERVICOS LTDA")
        == "FIRENZE"
    )
    assert (
        rules.normalizar_cliente("BIG FORMA INDUSTRIA E COMERCIO LTDA") == "BIG FORMA"
    )
    assert rules.normalizar_cliente("AGRESTE MALHAS LTDA") == "AGRESTE MALHAS"
    assert rules.normalizar_cliente("LÉO MALHAS") == "LÉO MALHAS"
    assert rules.normalizar_cliente("  MALHAS   XYZ   S/A.  ") == "MALHAS XYZ"
    assert rules.normalizar_cliente("TEX ALFA EIRELI EPP") == "TEX ALFA"
    # Fallback seguro quando o nome inteiro casa com sufixo juridico ou fica vazio
    assert rules.normalizar_cliente("LTDA") == "LTDA"
    assert (
        rules.normalizar_cliente("INDUSTRIA E COMERCIO LTDA")
        == "INDUSTRIA E COMERCIO LTDA"
    )
    assert rules.normalizar_cliente(None) == ""

    assert rules.normalizar_filial("CR-SAO PAULO2/SP") == "SAO PAULO2/SP"
    assert rules.normalizar_destino("CR-BLUMENAU/SC", "FILIAL") == "BLUMENAU/SC"
    assert (
        rules.normalizar_destino("AGRESTE MALHAS LTDA", "CLIENTE") == "AGRESTE MALHAS"
    )

    assert rules.resolver_tipo_destino({"TIPO_DESTINO": "cliente"}) == "CLIENTE"
    assert rules.resolver_tipo_destino({"FILIAL": "CR-CARUARU1/PE"}) == "FILIAL"
    assert (
        rules.resolver_tipo_destino({"FILIAL": "LÉO MALHAS", "TIPO_PEDIDO": 3})
        == "CLIENTE"
    )
    assert (
        rules.resolver_tipo_destino({"FILIAL": "LÉO MALHAS", "TIPO_PEDIDO": 0})
        == "CLIENTE"
    )
    assert (
        rules.resolver_tipo_destino({"FILIAL": "SEM PREFIXO", "TIPO_PEDIDO": 2})
        == "FILIAL"
    )


def test_dia_operacional_independente_as_02h_e_janela_unificada() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    agora_02h = datetime(2026, 12, 2, 2, 0)
    data_op_filiais = rules.calcular_data_operacional(
        agora_02h, cfg.filiais.hora_virada_dia
    )
    data_op_clientes = rules.calcular_data_operacional(
        agora_02h, cfg.clientes.hora_virada_dia
    )
    assert data_op_filiais == date(2026, 12, 1)
    assert data_op_clientes == date(2026, 12, 2)

    # Virada as 06:00 alinha ambos os perfis no mesmo dia
    assert rules.calcular_data_operacional(datetime(2026, 12, 2, 5, 59), 6) == date(
        2026, 12, 1
    )
    assert rules.calcular_data_operacional(datetime(2026, 12, 2, 6, 0), 6) == date(
        2026, 12, 2
    )

    dt_ini, dt_fim = rules.janela_datas_consulta_unificada(
        data_op_filiais, data_op_clientes, cfg
    )
    assert (dt_ini, dt_fim) == ("20261124", "20261203")

    # Mesma data de entrega 20261202 e D-1 para Filiais (op 01/12) e D0 para Clientes (op 02/12)
    raw = [
        _row(
            ob=501,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
        _row(
            ob=502,
            destino="CLIENTE",
            filial="AGRESTE MALHAS LTDA",
            tipo_pedido=0,
            subtipo_pedido=4,
            expedirem="20261202",
            fase=40,
            horas=1.0,
        ),
    ]
    res = rules.processar_extracao(
        raw, data_op_filiais, cfg, data_op_clientes=data_op_clientes
    )
    assert res["data_operacional_filiais"] == "2026-12-01"
    assert res["data_operacional_clientes"] == "2026-12-02"
    assert res["blocos"]["filiais"]["rows"][0]["JANELA"] == "D-1"
    assert res["blocos"]["clientes"]["rows"][0]["JANELA"] == "D0"
    assert res["blocos"]["clientes"]["rows"][0]["FILIAL"] == "AGRESTE MALHAS"


def test_classificacao_janelas() -> None:
    _, rules, _, _ = _carregar_opc()
    op = date(2026, 12, 1)
    assert rules.classificar_janela("20261124", op, 7) == "ATRASADO"
    assert rules.classificar_janela("20261123", op, 7) is None
    assert rules.classificar_janela("20261130", op, 7) == "ATRASADO"
    assert rules.classificar_janela("20261201", op, 7) == "D0"
    assert rules.classificar_janela("20261202", op, 7) == "D-1"
    assert rules.classificar_janela("20261203", op, 7) is None


def test_regra_fase_150_integral_em_dia_atual_e_excluida_em_d1() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    for tipo_destino, filial, tipo_pedido in (
        ("FILIAL", "CR-SAO PAULO2/SP", 2),
        ("CLIENTE", "AGRESTE MALHAS LTDA", 0),
    ):
        for janela in ("ATRASADO", "D0"):
            linha = _row(
                fase=150,
                horas=0.0,
                destino=tipo_destino,
                filial=filial,
                tipo_pedido=tipo_pedido,
            )
            ok_zero, tags_zero = rules.avaliar_elegibilidade(
                linha, janela, cfg, tipo_destino=tipo_destino
            )
            assert ok_zero is True
            assert "FALTA EMBALAR" in tags_zero
            assert (
                rules.ob_esta_pronta(
                    linha, cfg, janela=janela, tipo_destino=tipo_destino
                )
                is False
            )

        linha_d1 = _row(
            fase=150,
            horas=30.0,
            destino=tipo_destino,
            filial=filial,
            tipo_pedido=tipo_pedido,
        )
        ok_d1, tags_d1 = rules.avaliar_elegibilidade(
            linha_d1, "D-1", cfg, tipo_destino=tipo_destino
        )
        assert ok_d1 is False
        assert tags_d1 == []
        assert (
            rules.ob_esta_pronta(linha_d1, cfg, janela="D-1", tipo_destino=tipo_destino)
            is True
        )


def _assert_cortes_d1(
    rules: Any,
    cfg: Any,
    perfil: tuple[str, str, int],
    cortes: tuple[tuple[int, float, bool, str | None], ...],
) -> None:
    destino, filial, tipo_pedido = perfil
    for fase, horas, esperado_ok, tag_esperada in cortes:
        ok, tags = rules.avaliar_elegibilidade(
            _row(
                destino=destino,
                filial=filial,
                tipo_pedido=tipo_pedido,
                fase=fase,
                horas=horas,
            ),
            "D-1",
            cfg,
        )
        assert ok is esperado_ok, f"{destino} fase={fase} horas={horas}"
        if tag_esperada is not None:
            assert tag_esperada in tags


def test_cortes_d1_filiais_e_clientes() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()

    # Filiais: 10 (0h), 20 (>4h), 40 (>24h), pos (>12h), 160 NC CQ (0h), 150 excluida
    _assert_cortes_d1(
        rules,
        cfg,
        ("FILIAL", "CR-SAO PAULO2/SP", 2),
        (
            (10, 0.0, True, "PRÉ-TIN"),
            (20, 4.0, False, None),
            (20, 4.1, True, ">4h RMC"),
            (40, 24.0, False, None),
            (40, 24.1, True, ">24h TIN"),
            (90, 12.0, False, None),
            (90, 12.1, True, ">12h PÓS-TIN"),
            (160, 12.0, False, None),
            (150, 50.0, False, None),
        ),
    )
    assert (
        rules.avaliar_elegibilidade(
            _row(destino="FILIAL", fase=160, horas=0.0, CQ_TIPO_DEFEITO="MANCHA"),
            "D-1",
            cfg,
        )[0]
        is True
    )

    # Clientes: 10 (0h), 20 (>2h), 40 (>12h), pos (>6h), 160 NC CQ (0h), 150 excluida
    _assert_cortes_d1(
        rules,
        cfg,
        ("CLIENTE", "BIG FORMA", 0),
        (
            (10, 0.0, True, "PRÉ-TIN"),
            (20, 2.0, False, None),
            (20, 2.1, True, ">2h RMC"),
            (40, 12.0, False, None),
            (40, 12.1, True, ">12h TIN"),
            (90, 6.0, False, None),
            (90, 6.1, True, ">6h PÓS-TIN"),
            (160, 6.0, False, None),
            (150, 50.0, False, None),
        ),
    )
    assert (
        rules.avaliar_elegibilidade(
            _row(
                destino="CLIENTE",
                filial="BIG FORMA",
                tipo_pedido=0,
                fase=160,
                horas=0.0,
                CQ_MOTIVO_ACPNC="TONALIDADE",
            ),
            "D-1",
            cfg,
        )[0]
        is True
    )


def test_ocultacao_independente_d1_entre_filiais_e_clientes() -> None:
    cfg_mod, rules, fmt, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)

    # Caso 1: Filial tem D0 + D-1 (D-1 ocultada), Cliente tem apenas D-1 (preservada!)
    raw_f_d0_c_d1 = [
        _row(
            ob=10,
            destino="FILIAL",
            filial="CR-SAO PAULO2/SP",
            expedirem="20261201",
            fase=40,
        ),
        _row(
            ob=11,
            destino="FILIAL",
            filial="CR-APUCARANA1/PR",
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
        _row(
            ob=12,
            destino="FILIAL",
            filial="CR-APUCARANA1/PR",
            expedirem="20261202",
            fase=150,
            horas=25.0,
        ),
        _row(
            ob=20,
            destino="CLIENTE",
            filial="FIRENZE INDUSTRIA, COMERCIO E SERVICOS LTDA",
            tipo_pedido=0,
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
    ]
    res1 = rules.processar_extracao(raw_f_d0_c_d1, op, cfg)
    bf1 = res1["blocos"]["filiais"]
    bc1 = res1["blocos"]["clientes"]
    assert bf1["d1_suprimidas"] == 1
    assert [r["NUMERO_OB"] for r in bf1["rows"]] == ["10"]
    assert {p["janela"] for p in bf1["placar"]} == {"D0", "D-1"}
    assert bc1["d1_suprimidas"] == 0
    assert [r["NUMERO_OB"] for r in bc1["rows"]] == ["20"]
    assert bc1["rows"][0]["JANELA"] == "D-1"

    placar_card = acessar_privado(fmt, "_filtrar_placar_relevante")(
        bf1["placar"], bf1["rows"]
    )
    assert [p["janela"] for p in placar_card] == ["D0"]

    # Caso 2: Cliente tem D0 + D-1 (D-1 ocultada), Filial tem apenas D-1 (preservada!)
    raw_c_d0_f_d1 = [
        _row(
            ob=30,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
        _row(
            ob=40,
            destino="CLIENTE",
            filial="LÉO MALHAS",
            tipo_pedido=3,
            subtipo_pedido=2,
            expedirem="20261201",
            fase=40,
            horas=3.0,
        ),
        _row(
            ob=41,
            destino="CLIENTE",
            filial="AGRESTE MALHAS LTDA",
            tipo_pedido=0,
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
    ]
    res2 = rules.processar_extracao(raw_c_d0_f_d1, op, cfg)
    assert res2["blocos"]["filiais"]["d1_suprimidas"] == 0
    assert [r["NUMERO_OB"] for r in res2["blocos"]["filiais"]["rows"]] == ["30"]
    assert res2["blocos"]["clientes"]["d1_suprimidas"] == 1
    assert [r["NUMERO_OB"] for r in res2["blocos"]["clientes"]["rows"]] == ["40"]
    assert set(res2["next_state"]) == {"30", "40"}


def test_silenciar_madrugada_clientes_usa_hora_fim_madrugada() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    assert cfg.clientes.hora_virada_dia == 0
    assert cfg.hora_fim_madrugada == 6

    # As 02:00 e as 05:59, cliente com apenas D-1 e silenciado (usa hora_fim_madrugada=6, nao hora_virada_dia=0)
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 2, 0),
            {"ATRASADO": 0, "D0": 0, "D-1": 3},
            cfg,
            tipo_destino="CLIENTE",
        )
        is True
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 5, 59),
            {"ATRASADO": 0, "D0": 0, "D-1": 3},
            cfg,
            tipo_destino="CLIENTE",
        )
        is True
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 6, 0),
            {"ATRASADO": 0, "D0": 0, "D-1": 3},
            cfg,
            tipo_destino="CLIENTE",
        )
        is False
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 2, 0),
            {"ATRASADO": 0, "D0": 1, "D-1": 3},
            cfg,
            tipo_destino="CLIENTE",
        )
        is False
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 2, 0),
            {"ATRASADO": 1, "D0": 0, "D-1": 0},
            cfg,
            tipo_destino="FILIAL",
        )
        is False
    )
    cfg_sem_silencio = cfg_mod.OpcConfig.from_dict(
        {"geral": {}, "filiais": {}, "clientes": {"silenciar_madrugada_so_d1": False}}
    )
    assert (
        rules.deve_silenciar_madrugada(
            datetime(2026, 12, 2, 2, 0),
            {"ATRASADO": 0, "D0": 0, "D-1": 3},
            cfg_sem_silencio,
            tipo_destino="CLIENTE",
        )
        is False
    )


def test_tag_terc_exclusiva_cliente_tipo_pedido_3() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(
            ob=601,
            destino="CLIENTE",
            filial="LÉO MALHAS",
            tipo_pedido=3,
            subtipo_pedido=2,
            expedirem="20261201",
        ),
        _row(
            ob=602,
            destino="CLIENTE",
            filial="BIG FORMA INDUSTRIA E COMERCIO LTDA",
            tipo_pedido=0,
            subtipo_pedido=4,
            expedirem="20261201",
        ),
        _row(
            ob=603,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            tipo_pedido=3,
            subtipo_pedido=1,
            expedirem="20261201",
        ),
        _row(
            ob=604,
            destino="FILIAL",
            filial="CR-CARUARU1/PE",
            tipo_pedido=2,
            subtipo_pedido=1,
            expedirem="20261201",
        ),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    por_ob = {r["NUMERO_OB"]: r for r in res["rows"]}
    assert "TERC" in por_ob["601"]["TAGS"]
    assert "TERC" not in por_ob["602"]["TAGS"]
    assert "TERC" not in por_ob["603"]["TAGS"]
    assert "TERC" not in por_ob["604"]["TAGS"]


def test_placar_filial_e_tags_evolucao() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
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
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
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


def test_formatar_tempo_parado_e_ordenacao() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    assert rules.formatar_tempo_parado(None) == "-"
    assert rules.formatar_tempo_parado(0.5) == "30m"
    assert rules.formatar_tempo_parado(4.5) == "4h30"
    assert rules.formatar_tempo_parado(27.0) == "1d 3h"
    assert rules.formatar_tempo_parado(float("nan")) == "-"
    assert rules.formatar_tempo_parado(float("inf")) == "-"
    assert rules.formatar_tempo_parado(float("-inf")) == "-"

    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)
    raw = [
        _row(ob=101, expedirem="20261201", fase=40, sequencia=5, descr_fase="TIN"),
        _row(ob=102, expedirem="20261201", fase=160, sequencia=2, descr_fase="CDQ"),
        _row(ob=103, expedirem="20261201", fase=90, sequencia=3, descr_fase="ABR"),
    ]
    res = rules.processar_extracao(raw, op, cfg)
    assert [r["CODIGO_FASE"] for r in res["rows"]] == [160, 90, 40]


def test_programacao_complemento_e_status_interditada() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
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

    raw_status = [
        _row(ob=1, status=0, expedirem="20261201"),
        _row(ob=2, status=3, fase=20, horas=1.0, expedirem="20261201"),
        _row(ob=3, status=5, fase=40, horas=2.0, expedirem="20261201"),
    ]
    res_st = rules.processar_extracao(raw_status, op, cfg)
    assert res_st["total_alertas"] == 2
    assert [r["NUMERO_OB"] for r in res_st["rows"]] == ["2", "3"]
    placar = res_st["placar_filiais"][0]
    assert (placar["prontas"], placar["total"], placar["pct_prontas"]) == (1, 3, 33)


def test_detalhe_cq_hibrido_negacoes_e_sublinha_render(tmp_path: Path) -> None:
    cfg_mod, rules, fmt, _ = _carregar_opc()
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

    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)
    r = _row(ob=195682, expedirem="20261201", fase=160, sequencia=6, descr_fase="CDQ")
    r["CQ_GRUPO_DEFEITO"] = "TINTURARIA"
    r["CQ_TIPO_DEFEITO"] = "MANCHA"
    r["CQ_OBS_TEXTO"] = "DESMEMBRADAS 8 PEÇAS MANCHADAS"
    res = rules.processar_extracao([r], op, cfg)
    assert "NC CQ" in res["rows"][0]["TAGS"]
    assert res["rows"][0]["CQ_DETALHE"].startswith("NC: MANCHA")

    out_png = tmp_path / "card_cq.png"
    fmt.build_card_image(res["blocos"]["filiais"], str(out_png), tipo_card="FILIAL")
    assert out_png.exists() and out_png.stat().st_size > 5000


def test_paginacao_consciente_nao_quebra_bloco(tmp_path: Path) -> None:
    cfg_mod, rules, fmt, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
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

    out_png = tmp_path / "card_test.png"
    fmt.build_card_image(res, str(out_png), page_info=(1, 2), total_batch_obs=22)
    assert out_png.exists() and out_png.stat().st_size > 5000


def test_legendas_separadas_filiais_e_clientes() -> None:
    cfg_mod, rules, fmt, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)
    raw_msg = [
        _row(
            ob=195045,
            destino="FILIAL",
            expedirem="20261130",
            filial="CR-CARUARU1/PE",
            fase=40,
            sequencia=2,
            descr_fase="TIN-TINGIMENTO",
            qt_kilos=626.3,
        ),
        _row(
            ob=194798,
            destino="FILIAL",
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
            destino="FILIAL",
            expedirem="20261201",
            filial="CR-APUCARANA1/PR",
            fase=80,
            sequencia=4,
            descr_fase="CLC-CALANDRA",
            obs_item="COMPLEMENTO",
            horas=10.0,
            qt_kilos=36.1,
        ),
        _row(
            ob=196001,
            destino="CLIENTE",
            filial="FIRENZE INDUSTRIA, COMERCIO E SERVICOS LTDA",
            tipo_pedido=3,
            subtipo_pedido=2,
            expedirem="20261201",
            fase=40,
            qt_kilos=150.0,
        ),
    ]
    res_msg = rules.processar_extracao(raw_msg, op, cfg)
    f_rows = res_msg["blocos"]["filiais"]["rows"]
    cap1 = fmt.build_message(
        {**res_msg["blocos"]["filiais"], "rows": f_rows[:2]},
        page_info=(1, 2),
        total_batch_obs=len(f_rows),
        all_rows=f_rows,
        tipo_card="FILIAL",
    )
    assert "*VENDAS PROGRAMADAS · FILIAIS (1/2)*" in cap1
    assert "🔴 *Atrasado" in cap1
    assert "🟠 *Hoje" in cap1
    assert "CARUARU1/PE (0%)" in cap1
    assert "SAO PAULO2/SP (0%), APUCARANA1/PR (0%)" in cap1
    assert "🔎 *OBs (" not in cap1
    assert "⚠️ *Foco:*" not in cap1
    assert "compl" not in cap1.lower()

    cap2 = fmt.build_message(
        {**res_msg["blocos"]["filiais"], "rows": f_rows[2:]},
        page_info=(2, 2),
        total_batch_obs=len(f_rows),
        all_rows=f_rows,
        tipo_card="FILIAL",
    )
    assert "*VENDAS PROGRAMADAS · FILIAIS (2/2)*" in cap2
    assert "Fases:" in cap2
    assert "🔴 *Atrasado" not in cap2

    cap_cli = fmt.build_message(
        res_msg["blocos"]["clientes"],
        all_rows=res_msg["blocos"]["clientes"]["rows"],
        tipo_card="CLIENTE",
    )
    assert "*CLIENTES · VENDA / TERCEIROS*" in cap_cli
    assert "FIRENZE (" in cap_cli


def test_legenda_agrega_pct_e_fase_dividida(tmp_path: Path) -> None:
    cfg_mod, rules, fmt, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig.from_dict({"geral": {"max_obs_por_card": 2}})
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
    out_p2 = tmp_path / "opc_p2_cont.png"
    fmt.build_card_image(
        {**res["blocos"]["filiais"], "rows": pages[1]},
        str(out_p2),
        page_info=(2, 2),
        total_batch_obs=len(res["rows"]),
    )
    assert out_p2.is_file()


def test_legenda_limite_chars_e_estado_corrompido(tmp_path: Path) -> None:
    cfg_mod, rules, fmt, ext = _carregar_opc()
    op = date(2026, 12, 1)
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
    res_muitas = rules.processar_extracao(muitas_obs, op, cfg_mod.OpcConfig())
    legenda = fmt.build_message(
        res_muitas, page_info=(1, 1), all_rows=res_muitas["rows"]
    )
    assert len(legenda) <= fmt.MAX_MESSAGE_CHARS
    assert "🟠 *Hoje (01/12):* 420 OBs" in legenda
    assert "🔎 *OBs (" not in legenda

    state_null = tmp_path / "state_null.json"
    state_null.write_text("null", encoding="utf-8")
    assert acessar_privado(ext, "_read_prev_state")(state_null) == {}

    res_nao_dict = rules.processar_extracao(
        [_row(ob=777, expedirem="20261201", fase=40)],
        op,
        cfg_mod.OpcConfig(),
        estado_anterior={"777": "corrompido"},
    )
    assert "NOVA" in res_nao_dict["rows"][0]["TAGS"]


def test_fatiar_estado_e_d1_sem_mudanca_por_bloco() -> None:
    cfg_mod, rules, _, _ = _carregar_opc()
    cfg = cfg_mod.OpcConfig()
    op = date(2026, 12, 1)

    prev_misto = {
        "301": {
            "tipo_destino": "FILIAL",
            "janela": "D-1",
            "codigo_fase": 160,
            "nc_cq": "NC: MANCHA",
        },
        "401": {
            "tipo_destino": "CLIENTE",
            "janela": "D-1",
            "codigo_fase": 10,
            "nc_cq": "",
        },
        "999": {"janela": "D0", "codigo_fase": 40},  # legado sem tipo_destino -> FILIAL
    }
    prev_f, prev_c = rules.fatiar_estado_por_destino(prev_misto)
    assert set(prev_f) == {"301", "999"}
    assert set(prev_c) == {"401"}

    raw_d1 = [
        _row(
            ob=301,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=160,
            horas=5.0,
            CQ_TIPO_DEFEITO="MANCHA",
        ),
        _row(
            ob=401,
            destino="CLIENTE",
            filial="AGRESTE MALHAS LTDA",
            tipo_pedido=0,
            expedirem="20261202",
            fase=10,
            horas=1.0,
        ),
    ]
    res_igual = rules.processar_extracao(raw_d1, op, cfg, estado_anterior=prev_misto)
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_igual["blocos"]["filiais"], prev_f, cfg, tipo_destino="FILIAL"
        )
        is True
    )
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_igual["blocos"]["clientes"], prev_c, cfg, tipo_destino="CLIENTE"
        )
        is True
    )

    # Mudanca apenas em Cliente nao quebra silencio de Filial
    raw_cli_mudou = [
        raw_d1[0],
        _row(
            ob=401,
            destino="CLIENTE",
            filial="AGRESTE MALHAS LTDA",
            tipo_pedido=0,
            expedirem="20261202",
            fase=20,
            horas=3.0,
        ),
    ]
    res_mudou = rules.processar_extracao(
        raw_cli_mudou, op, cfg, estado_anterior=prev_misto
    )
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_mudou["blocos"]["filiais"], prev_f, cfg, tipo_destino="FILIAL"
        )
        is True
    )
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_mudou["blocos"]["clientes"], prev_c, cfg, tipo_destino="CLIENTE"
        )
        is False
    )

    # Mudanca de NC CQ em Filial dispara apenas Filial
    raw_nc_mudou = [
        _row(
            ob=301,
            destino="FILIAL",
            filial="CR-BLUMENAU/SC",
            expedirem="20261202",
            fase=160,
            horas=5.0,
            CQ_TIPO_DEFEITO="TONALIDADE",
        ),
        raw_d1[1],
    ]
    res_nc = rules.processar_extracao(raw_nc_mudou, op, cfg, estado_anterior=prev_misto)
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_nc["blocos"]["filiais"], prev_f, cfg, tipo_destino="FILIAL"
        )
        is False
    )
    assert (
        rules.deve_silenciar_d1_sem_mudanca(
            res_nc["blocos"]["clientes"], prev_c, cfg, tipo_destino="CLIENTE"
        )
        is True
    )


def test_legenda_normaliza_janela_nula_ou_vazia_para_d0() -> None:
    _, _, fmt, _ = _carregar_opc()
    payload: dict[str, Any] = {
        "data_operacional": "2026-12-01",
        "placar_filiais": [
            {
                "janela": "D0",
                "filial": "BLUMENAU/SC",
                "expedirem": "20261201",
                "prontas": 1,
                "total": 2,
            }
        ],
        "rows": [
            {
                "NUMERO_OB": "195801",
                "JANELA": None,
                "FILIAL": "BLUMENAU/SC",
                "EXPEDIREM": "20261201",
                "QT_KILOS": 100.0,
            },
            {
                "NUMERO_OB": "195802",
                "JANELA": "",
                "FILIAL": "CARUARU1/PE",
                "EXPEDIREM": "20261201",
                "QT_KILOS": 50.0,
            },
        ],
    }
    msg = fmt.build_message(
        payload,
        page_info=(1, 1),
        all_rows=payload["rows"],
        tipo_card="FILIAL",
    )
    assert "🟠 *Hoje (01/12):* 2 OBs · 150 kg — BLUMENAU/SC (50%), CARUARU1/PE" in msg

    payload_cli: dict[str, Any] = {
        "data_operacional_clientes": "2026-12-01",
        "placar_clientes": [],
        "rows": [
            {
                "NUMERO_OB": "195803",
                "CLIENTE": "FIRENZE",
                "EXPEDIREM": "20261201",
                "QT_KILOS": 25.0,
            }
        ],
    }
    msg_cli = fmt.build_message(payload_cli, tipo_card="CLIENTE")
    assert "🟠 *Hoje (01/12):* 1 OB · 25 kg — FIRENZE" in msg_cli
