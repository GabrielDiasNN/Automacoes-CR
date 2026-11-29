"""Smoke tests para OBs Paradas Fase (OBP-04)."""

import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from carregadores_modulos import acessar_privado
from PIL import Image

ROOT = Path(__file__).parent.parent.parent
AUTOMATION_DIR = ROOT / "OBs Paradas Fase"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_manifest_valido() -> None:
    manifest_path = AUTOMATION_DIR / "automation.manifest.json"
    assert manifest_path.exists(), "automation.manifest.json ausente"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["id"] == "OBP-04"
    assert manifest["runtime"] == "powershell"
    assert "whatsapp" in manifest["channels"]


def test_entrypoint_existe() -> None:
    assert (AUTOMATION_DIR / "run.ps1").exists()


def test_scripts_python_existem() -> None:
    assert (AUTOMATION_DIR / "extract_obs.py").exists()
    assert (AUTOMATION_DIR / "generate_phase_cards.py").exists()


def test_whatsapp_config_valido() -> None:
    cfg_path = AUTOMATION_DIR / "whatsapp-config.json"
    assert cfg_path.exists(), "whatsapp-config.json ausente"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert cfg["auth"]["clientId"] == "hub-global"
    assert cfg["target"]["type"] == "group"
    assert re.match(
        r"^[\d\-]+@g\.us$", cfg["target"]["contactId"]
    ), f"contactId inválido: {cfg['target']['contactId']!r} — esperado formato <digitos>@g.us ou <digitos-timestamp>@g.us"


def test_docs_existem() -> None:
    assert (AUTOMATION_DIR / "README.md").exists()
    assert (AUTOMATION_DIR / "CONTEXT.md").exists()


def test_config_json_valido() -> None:
    cfg_path = AUTOMATION_DIR / "config.json"
    assert cfg_path.exists(), "config.json ausente"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    assert "contatos" not in cfg, (
        "config.json não deve mais conter 'contatos' — números/nomes reais vivem só no "
        ".env local, nunca versionados (ver OBP_CONTATO_* em .env.example)"
    )
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    contatos = acessar_privado(module, "_load_contatos_from_env")()
    assert "fases_monitoradas" in cfg, "config.json deve conter 'fases_monitoradas'"
    fases = cfg["fases_monitoradas"]
    assert isinstance(fases, dict), "'fases_monitoradas' deve ser um objeto"
    assert len(fases) > 0, "'fases_monitoradas' não pode ser vazio"
    for codigo, dados in fases.items():
        assert (
            codigo.isdigit()
        ), f"chave '{codigo}' de fases_monitoradas deve ser um código numérico"
        assert isinstance(
            dados, dict
        ), f"fases_monitoradas['{codigo}'] deve ser um objeto"
        assert dados.get("descricao"), f"fases_monitoradas['{codigo}'] sem 'descricao'"
        assert isinstance(
            dados.get("ativo"), bool
        ), f"fases_monitoradas['{codigo}'] sem 'ativo' booleano"
        assert isinstance(
            dados.get("threshold_dias"), (int, float)
        ), f"fases_monitoradas['{codigo}'] sem 'threshold_dias' numérico"
        resp_ref = dados.get("responsavel")
        assert resp_ref, f"fases_monitoradas['{codigo}'] sem 'responsavel'"
        assert (
            resp_ref in contatos
        ), f"fases_monitoradas['{codigo}'].responsavel = '{resp_ref}' não existe em 'contatos'"
    # Fase 26 (IVF-INVERSÃO P/FELPAGEM) e fase 65 (FEL-FELPAGEM) devem ter
    # responsáveis distintos, mesmo com texto de descrição parecido.
    assert fases["26"]["responsavel"] != fases["65"]["responsavel"]
    assert "ordem_codigos_fase" in cfg, "config.json deve conter 'ordem_codigos_fase'"
    ordem = cfg["ordem_codigos_fase"]
    assert isinstance(
        ordem, dict
    ), "'ordem_codigos_fase' deve ser um objeto {codigo: descricao}"
    assert len(ordem) > 0, "'ordem_codigos_fase' não pode ser vazio"
    for codigo in ordem:
        assert (
            codigo in fases
        ), f"ordem_codigos_fase referencia código '{codigo}' ausente em fases_monitoradas"
    sql_path = AUTOMATION_DIR / "SQL-ObsParadasFase.sql"
    assert sql_path.exists(), "SQL-ObsParadasFase.sql ausente"


def test_sql_nao_vazio() -> None:
    sql_path = AUTOMATION_DIR / "SQL-ObsParadasFase.sql"
    assert sql_path.exists(), "SQL-ObsParadasFase.sql ausente"
    content = sql_path.read_text(encoding="utf-8").strip()
    assert len(content) > 0, "SQL-ObsParadasFase.sql está vazio"
    assert "SELECT" in content.upper(), "SQL-ObsParadasFase.sql não contém SELECT"
    assert (
        "DT_ENTREGA" in content.upper()
    ), "SQL-ObsParadasFase.sql não contém DT_ENTREGA"
    assert (
        "CODIGO_FASE" in content.upper()
    ), "SQL-ObsParadasFase.sql não expõe CODIGO_FASE"


def test_get_fase_config_resolve_por_codigo_exato() -> None:
    """Regressão: fase 26 (IVF-INVERSÃO P/FELPAGEM) e fase 65 (FEL-FELPAGEM) compartilham
    a substring 'FELPAGEM' no texto da descrição — o matching hoje é 100% por código
    exato (sem nenhum fallback por palavra-chave), então as duas devem resolver para
    configurações independentes mesmo com texto parecido."""
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    fases = {
        "26": module.FaseConfig("IVF-INVERSÃO P/FELPAGEM", 1, "5500000000026"),
        "65": module.FaseConfig("FEL-FELPAGEM", 1, "5500000000065"),
    }

    cfg_26 = module.get_fase_config("26", fases)
    cfg_65 = module.get_fase_config("65", fases)

    assert cfg_26 is not None and cfg_26.responsavel == "5500000000026"
    assert cfg_65 is not None and cfg_65.responsavel == "5500000000065"
    assert module.get_fase_config("999", fases) is None


def test_fase_inativa_e_excluida_do_envio() -> None:
    """Fase com 'ativo': False não deve gerar card/mensagem, mesmo que exceda o threshold."""
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    fases = {
        "26": module.FaseConfig(
            "IVF-INVERSÃO P/FELPAGEM", 1, "5500000000026", ativo=True
        ),
        "65": module.FaseConfig("FEL-FELPAGEM", 1, "5500000000065", ativo=False),
    }
    obs = [
        {
            "NUMERO_OB": 1,
            "FASE_ATUAL": "IVF-INVERSÃO P/FELPAGEM",
            "CODIGO_FASE": 26,
            "DIAS_PARADO": 2,
        },
        {
            "NUMERO_OB": 2,
            "FASE_ATUAL": "FEL-FELPAGEM",
            "CODIGO_FASE": 65,
            "DIAS_PARADO": 2,
        },
    ]

    filtradas = acessar_privado(module, "_filter_obs")(obs, fases, {})

    assert [ob["NUMERO_OB"] for ob in filtradas] == [1]


def test_resolve_contato_aceita_objeto_lista_e_string_legada() -> None:
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    assert (
        acessar_privado(module, "_resolve_contato")(
            {"nome": "Fulano de Tal", "numero": "5500000000001"}
        )
        == "5500000000001"
    )
    assert (
        acessar_privado(module, "_resolve_contato")(
            [
                {"nome": "Fulano de Tal", "numero": "5500000000001"},
                {"nome": "Ciclano da Silva", "numero": "5500000000002"},
            ]
        )
        == "5500000000001 @5500000000002"
    )
    assert (
        acessar_privado(module, "_resolve_contato")("5500000000001") == "5500000000001"
    )


def test_config_real_resolve_contatos_por_variavel(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Regressão de ponta a ponta: 'responsavel' em fases_monitoradas referencia uma
    chave resolvida via .env (nunca um número literal), e cada variável resolve para
    o telefone configurado no ambiente."""
    monkeypatch.setenv("OBP_CONTATO_LIDER_3_TURNO", "5500000000026")
    monkeypatch.setenv("OBP_CONTATO_LIDER_RESERVA_1_TURNO", "5500000000065")
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    cfg_path = AUTOMATION_DIR / "config.json"
    fases, _, _, _ = acessar_privado(module, "_load_config")(str(cfg_path))

    # Fase 26 (líder 3º turno) e fase 65 (líder reserva 1º turno) devem resolver
    # para números de telefone diferentes.
    assert fases["26"].responsavel == "5500000000026"
    assert fases["65"].responsavel == "5500000000065"
    assert fases["26"].responsavel != fases["65"].responsavel
    # Fase 25 foi explicitamente desativada (decisão de negócio), mesmo mapeada por código.
    assert fases["25"].ativo is False


def test_codigo_fase_key_normaliza_tipos_oracle() -> None:
    """CODIGO_FASE pode chegar como int, float ou str do Oracle/JSON — todos devem
    normalizar para a mesma chave string usada em fases_monitoradas."""
    module = _load_module(
        "generate_phase_cards_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    assert acessar_privado(module, "_codigo_fase_key")({"CODIGO_FASE": 26}) == "26"
    assert acessar_privado(module, "_codigo_fase_key")({"CODIGO_FASE": 26.0}) == "26"
    assert acessar_privado(module, "_codigo_fase_key")({"CODIGO_FASE": "26"}) == "26"
    assert acessar_privado(module, "_codigo_fase_key")({"CODIGO_FASE": None}) is None


def test_build_phase_image_gera_png_2x_com_dimensoes_esperadas(tmp_path: Path) -> None:
    module = _load_module(
        "generate_phase_cards_render_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    out_path = tmp_path / "CALANDRA_DE_COMPACTACAO.png"
    obs_fase = [
        {
            "NUMERO_OB": 194821,
            "PLACA_KANBAN": "A050",
            "ALTERNATIVO": "01067",
            "DS_ITEM": "RIBANA 30/1 OE VERMELHO",
            "NOME_CLIENTE": "CR-MATRIZ/PR",
            "DT_ENTREGA": "2026-12-04T00:00:00",
            "QT_PECAS": 70,
            "QT_KILOS_REAL": 860.0,
            "_dias_float": 2.7,
            "_threshold": 1.0,
            "_is_new": True,
        },
        {
            "NUMERO_OB": 194637,
            "PLACA_KANBAN": "SEM KANBAN",
            "ALTERNATIVO": "",
            "DS_ITEM": "RIBANA 30/1 OE PRETO",
            "NOME_CLIENTE": "CR-APUCARANA2/PR",
            "DT_ENTREGA": "2026-12-03T00:00:00",
            "QT_PECAS": 5,
            "QT_KILOS_REAL": 60.0,
            "_dias_float": 1.4,
            "_threshold": 1.0,
            "_is_new": False,
        },
    ]

    module.build_phase_image("Calandra de Compactação", obs_fase, 1.0, str(out_path))

    assert out_path.is_file()
    assert not (tmp_path / "CALANDRA_DE_COMPACTACAO.png.tmp").exists()
    _, expected_h = module.whatsapp_safe_layout(
        module.CARD_W,
        module.HEADER_H + module.SUBBAR_H + module.FOOTER_H,
        len(obs_fase),
        module.OB_ROW_H,
    )
    with Image.open(out_path) as img:
        assert img.format == "PNG"
        assert img.width == 800
        assert img.height == expected_h
        assert img.width / img.height <= 3.0

    out_one = tmp_path / "CALANDRA_1_OB.png"
    module.build_phase_image("Revisão Malha Crua", obs_fase[:1], 1.0, str(out_one))
    with Image.open(out_one) as img_1:
        assert img_1.width == 800
        assert img_1.width / img_1.height <= 3.0


def test_build_phase_image_desenha_bolinhas_coloridas_no_rodape(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_footer_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    elipses: list[tuple[Any, Any]] = []
    orig_ellipse = module.ImageDraw.ImageDraw.ellipse

    def spy_ellipse(self: Any, xy: Any, *args: Any, **kwargs: Any) -> Any:
        elipses.append((xy, kwargs.get("fill")))
        return orig_ellipse(self, xy, *args, **kwargs)

    monkeypatch.setattr(module.ImageDraw.ImageDraw, "ellipse", spy_ellipse)
    obs_fase = [
        {
            "NUMERO_OB": 194821,
            "PLACA_KANBAN": "A050",
            "ALTERNATIVO": "01067",
            "DS_ITEM": "RIBANA 30/1 OE VERMELHO",
            "NOME_CLIENTE": "CR-MATRIZ/PR",
            "DT_ENTREGA": "2026-12-04T00:00:00",
            "QT_PECAS": 70,
            "QT_KILOS_REAL": 860.0,
            "_dias_float": 2.7,
            "_threshold": 1.0,
            "_is_new": True,
        }
    ]
    out_path = tmp_path / "FOOTER_DOTS.png"
    module.build_phase_image("Calandra de Compactação", obs_fase, 1.0, str(out_path))

    _, img_h = module.whatsapp_safe_layout(
        module.CARD_W,
        module.HEADER_H + module.SUBBAR_H + module.FOOTER_H,
        len(obs_fase),
        module.OB_ROW_H,
    )
    footer_y_min = (img_h - module.FOOTER_H) * module.SCALE
    footer_fills = [
        fill
        for xy, fill in elipses
        if (xy[0][1] if isinstance(xy[0], (tuple, list)) else xy[1]) >= footer_y_min
    ]
    assert module.SIGNAL_GREEN in footer_fills
    assert module.BORDER_STRONG in footer_fills


def _capturar_desenhos_phase(
    module: Any,
    monkeypatch: pytest.MonkeyPatch,
    obs_fase: list[dict[str, Any]],
    out_path: Path,
) -> tuple[list[tuple[float, float, str, Any]], list[tuple[Any, Any]]]:
    textos: list[tuple[float, float, str, Any]] = []
    elipses: list[tuple[Any, Any]] = []
    orig_text = module.ImageDraw.ImageDraw.text
    orig_ellipse = module.ImageDraw.ImageDraw.ellipse

    def spy_text(
        self: Any, xy: tuple[float, float], text: str, *args: Any, **kwargs: Any
    ) -> Any:
        textos.append((xy[0], xy[1], text, kwargs.get("font")))
        return orig_text(self, xy, text, *args, **kwargs)

    def spy_ellipse(self: Any, xy: Any, *args: Any, **kwargs: Any) -> Any:
        elipses.append((xy, kwargs.get("fill")))
        return orig_ellipse(self, xy, *args, **kwargs)

    monkeypatch.setattr(module.ImageDraw.ImageDraw, "text", spy_text)
    monkeypatch.setattr(module.ImageDraw.ImageDraw, "ellipse", spy_ellipse)
    module.build_phase_image("Calandra de Compactação", obs_fase, 1.0, str(out_path))
    return textos, elipses


def _assert_colunas_linha_ob(
    module: Any,
    draw: Any,
    textos: list[tuple[float, float, str, Any]],
    footer_y_min: int,
) -> None:
    dias_item = next(t for t in textos if t[2].endswith(" d") and t[1] < footer_y_min)
    ob_item = next(t for t in textos if t[2].startswith("OB ") and t[1] < footer_y_min)
    ob_bbox = draw.textbbox((ob_item[0], ob_item[1]), ob_item[2], font=ob_item[3])
    limite_esq = dias_item[0] - 15 * module.SCALE
    assert ob_bbox[2] < limite_esq

    kb_item = next(
        t
        for t in textos
        if t[1] < footer_y_min
        and t[0] > ob_item[0]
        and t[0] < dias_item[0]
        and (t[2].startswith("KAN") or t[2].startswith("K…") or t[2].endswith("…"))
    )
    kb_bbox = draw.textbbox((kb_item[0], kb_item[1]), kb_item[2], font=kb_item[3])
    assert kb_bbox[2] < limite_esq

    vol_item = next(
        t
        for t in textos
        if "pçs ·" in t[2] and t[1] >= ob_item[1] and t[1] < footer_y_min
    )
    prod_item = next(t for t in textos if "RIBANA" in t[2])
    prod_bbox = draw.textbbox(
        (prod_item[0], prod_item[1]), prod_item[2], font=prod_item[3]
    )
    assert prod_bbox[2] < vol_item[0]


def _assert_sem_sobreposicao_phase(
    module: Any,
    textos: list[tuple[float, float, str, Any]],
    elipses: list[tuple[Any, Any]],
    footer_y_min: int,
) -> None:
    footer_itens = [t for t in textos if t[1] >= footer_y_min]
    with Image.new("RGB", (module.CARD_W * module.SCALE, 100)) as probe:
        draw = module.ImageDraw.Draw(probe)
        nova_item = next(t for t in footer_itens if t[2] == "Nova")
        nova_bbox = draw.textbbox(
            (nova_item[0], nova_item[1]), nova_item[2], font=nova_item[3]
        )
        perm_dots = [
            xy
            for xy, fill in elipses
            if fill == module.BORDER_STRONG
            and (xy[0][1] if isinstance(xy[0], (tuple, list)) else xy[1])
            >= footer_y_min
        ]
        assert perm_dots
        assert nova_bbox[2] < perm_dots[0][0][0]
        _assert_colunas_linha_ob(module, draw, textos, footer_y_min)


def test_generate_phase_cards_main_group_obs_seen_tmp_e_erros(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_main_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    grupos = acessar_privado(module, "_group_obs")(
        [
            {
                "CODIGO_FASE": 80,
                "FASE_ATUAL": "CLC-CALANDRA DE COMPACTACAO",
                "_dias_float": 2.0,
                "_threshold": 1.0,
            }
        ],
        0,
        [80],
    )
    assert len(grupos[0][1]) == 1

    result_file = tmp_path / "obs_result.json"
    cfg_file = tmp_path / "config.json"
    images_dir = tmp_path / "images"
    manifest_file = tmp_path / "phase_cards.json"
    seen_file = tmp_path / "obs_seen_state.json"
    seen_tmp = tmp_path / "obs_seen_state.json.tmp"
    monkeypatch.setattr(module, "RESULT_FILE", str(result_file))
    monkeypatch.setattr(module, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setattr(module, "IMAGES_DIR", str(images_dir))
    monkeypatch.setattr(module, "SCRIPT_DIR", str(tmp_path))
    monkeypatch.setattr(module, "MANIFEST_FILE", str(manifest_file))
    monkeypatch.setattr(module, "SEEN_STATE_FILE", str(seen_file))
    monkeypatch.setattr(module, "SEEN_STATE_TMP_FILE", str(seen_tmp))
    monkeypatch.setattr(module.sys, "argv", ["generate_phase_cards.py", "TESTE-OBP"])

    result_file.write_text("{json invalido", encoding="utf-8")
    with pytest.raises(SystemExit) as exc_err:
        module.main()
    assert exc_err.value.code == 1

    cfg_file.write_text(json.dumps({"max_obs_por_mensagem": 0}), encoding="utf-8")
    result_file.write_text(json.dumps({"rows": []}), encoding="utf-8")
    with pytest.raises(SystemExit) as exc_cfg:
        module.main()
    assert exc_cfg.value.code == 1

    cfg_file.write_text(json.dumps({"max_obs_por_mensagem": 5}), encoding="utf-8")
    result_file.write_text(
        json.dumps(
            {
                "rows": [
                    {
                        "NUMERO_OB": 194821,
                        "CODIGO_FASE": 80,
                        "FASE_ATUAL": "CLC-CALANDRA DE COMPACTACAO",
                        "PLACA_KANBAN": "A050",
                        "ALTERNATIVO": "01067",
                        "DS_ITEM": "RIBANA 30/1 OE",
                        "NOME_CLIENTE": "CR-MATRIZ/PR",
                        "DT_ENTREGA": "2026-12-04T00:00:00",
                        "QT_PECAS": 10,
                        "QT_KILOS_REAL": 120.0,
                        "DIAS_PARADO": 2.5,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(SystemExit) as exc_ok:
        module.main()
    assert exc_ok.value.code == 0
    assert (
        not seen_file.exists()
    ), "nao deve sobrescrever obs_seen_state.json antes do envio"
    assert seen_tmp.is_file()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert manifest[0]["phase_key"] == "CALANDRA_DE_COMPACTACAO"
    assert "1 OB parada" in manifest[0]["caption"]


def test_build_phase_image_rodape_sem_sobreposicao_e_ob_longa_com_dias_altos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_colisao_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    obs_fase = [
        {
            "NUMERO_OB": "1948219999",
            "PLACA_KANBAN": "KANBAN123",
            "ALTERNATIVO": "01067",
            "DS_ITEM": "RIBANA 30/1 OE VERMELHO",
            "NOME_CLIENTE": "CR-MATRIZ/PR",
            "DT_ENTREGA": "  2026-12-04T00:00:00  ",
            "QT_PECAS": "invalido",
            "QT_KILOS_REAL": float("inf"),
            "_dias_float": 125.4,
            "_threshold": 1.0,
            "_is_new": True,
        }
    ]
    assert module.fmt_entrega("  2026-12-04T00:00:00  ") == "04/12"
    textos, elipses = _capturar_desenhos_phase(
        module, monkeypatch, obs_fase, tmp_path / "COLISAO_CHECK.png"
    )
    _, img_h = module.whatsapp_safe_layout(
        module.CARD_W,
        module.HEADER_H + module.SUBBAR_H + module.FOOTER_H,
        len(obs_fase),
        module.OB_ROW_H,
    )
    _assert_sem_sobreposicao_phase(
        module, textos, elipses, (img_h - module.FOOTER_H) * module.SCALE
    )


def test_obp_seen_tmp_pos_corte_colisao_phase_key_e_nan_inf(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_edge_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    obp_cfg = sys.modules["obp_config"]
    assert (
        acessar_privado(obp_cfg, "_codigo_fase_key")({"CODIGO_FASE": float("inf")})
        is None
    )
    filtradas = acessar_privado(obp_cfg, "_filter_obs")(
        [
            {"CODIGO_FASE": 80, "DIAS_PARADO": float("nan")},
            {"CODIGO_FASE": 80, "DIAS_PARADO": float("inf")},
            {"CODIGO_FASE": 80, "DIAS_PARADO": 2.0},
        ],
        {"80": obp_cfg.FaseConfig("CLC-CALANDRA", 1.0, "")},
        {},
    )
    assert len(filtradas) == 1

    usados: set[str] = set()
    norm_key = acessar_privado(module, "_normalizar_phase_key")
    assert norm_key("Indefinida", 80, usados) == "INDEFINIDA"
    assert norm_key("Indefinida", 90, usados) == "INDEFINIDA_90"

    seen_file = tmp_path / "obs_seen_state.json"
    seen_file.write_text("[]", encoding="utf-8")
    assert acessar_privado(module, "_load_seen_obs")(str(seen_file)) == set()

    cfg_file = tmp_path / "config.json"
    cfg_file.write_text(json.dumps({"max_obs_por_mensagem": 1}), encoding="utf-8")
    result_file = tmp_path / "obs_result.json"
    result_file.write_text(
        json.dumps(
            {
                "rows": [
                    {
                        "NUMERO_OB": 1001,
                        "CODIGO_FASE": 80,
                        "FASE_ATUAL": "CLC-CALANDRA DE COMPACTACAO",
                        "DS_ITEM": "MALHA",
                        "NOME_CLIENTE": "CR-MATRIZ",
                        "DIAS_PARADO": 5.0,
                    },
                    {
                        "NUMERO_OB": 1002,
                        "CODIGO_FASE": 80,
                        "FASE_ATUAL": "CLC-CALANDRA DE COMPACTACAO",
                        "DS_ITEM": "MALHA",
                        "NOME_CLIENTE": "CR-MATRIZ",
                        "DIAS_PARADO": 2.0,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    seen_tmp = tmp_path / "obs_seen_state.json.tmp"
    images_dir = tmp_path / "images"
    images_dir.mkdir(exist_ok=True)
    stale_png = images_dir / "FASE_ANTIGA.png"
    stale_png.write_bytes(b"PNG-OBSOLETO")
    monkeypatch.setattr(module, "CONFIG_FILE", str(cfg_file))
    monkeypatch.setattr(module, "RESULT_FILE", str(result_file))
    monkeypatch.setattr(module, "IMAGES_DIR", str(images_dir))
    monkeypatch.setattr(module, "SCRIPT_DIR", str(tmp_path))
    monkeypatch.setattr(module, "MANIFEST_FILE", str(tmp_path / "phase_cards.json"))
    monkeypatch.setattr(module, "SEEN_STATE_FILE", str(seen_file))
    monkeypatch.setattr(module, "SEEN_STATE_TMP_FILE", str(seen_tmp))
    monkeypatch.setattr(module.sys, "argv", ["generate_phase_cards.py", "TESTE-CORTE"])

    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 0
    assert json.loads(seen_tmp.read_text(encoding="utf-8"))["numero_obs"] == ["1001"]
    assert not stale_png.exists()


def test_obp_fmt_threshold_e_colisao_volume_extremo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_colisao_vol_test",
        AUTOMATION_DIR / "generate_phase_cards.py",
    )
    obp_cfg = sys.modules["obp_config"]
    assert obp_cfg.fmt_dias(float("nan")) == "—"
    assert obp_cfg.fmt_kg(10**400) == "—"
    assert acessar_privado(module, "_safe_fase_nome")("   ") == "Indefinida"
    assert acessar_privado(module, "_safe_fase_nome")("RMC-") == "Indefinida"

    for thr_invalido in (-1.0, float("nan")):
        cfg_bad = tmp_path / "cfg_bad.json"
        cfg_bad.write_text(
            json.dumps(
                {
                    "fases_monitoradas": {
                        "80": {"descricao": "CLC", "threshold_dias": thr_invalido}
                    }
                }
            ),
            encoding="utf-8",
        )
        with pytest.raises(SystemExit) as exc_bad:
            obp_cfg._load_config(cfg_bad)  # pylint: disable=protected-access
        assert exc_bad.value.code == 1

    obs_extrema = [
        {
            "NUMERO_OB": "194821999999",
            "PLACA_KANBAN": "KANBAN123",
            "ALTERNATIVO": "01067",
            "DS_ITEM": "RIBANA 30/1 OE VERMELHO EXTRA LONGA",
            "NOME_CLIENTE": "CR-MATRIZ/PR",
            "DT_ENTREGA": "2026-12-04T00:00:00",
            "QT_PECAS": 999999999999999,
            "QT_KILOS_REAL": 999999999999999.0,
            "_dias_float": 9999.5,
            "_threshold": 1.0,
            "_is_new": True,
        }
    ]
    textos_ex, elipses_ex = _capturar_desenhos_phase(
        module, monkeypatch, obs_extrema, tmp_path / "COLISAO_VOL.png"
    )
    _, h_ex = module.whatsapp_safe_layout(
        module.CARD_W,
        module.HEADER_H + module.SUBBAR_H + module.FOOTER_H,
        len(obs_extrema),
        module.OB_ROW_H,
    )
    _assert_sem_sobreposicao_phase(
        module, textos_ex, elipses_ex, (h_ex - module.FOOTER_H) * module.SCALE
    )


def test_obp_load_config_bom_e_tipos_invalidos(tmp_path: Path) -> None:
    _load_module(
        "generate_phase_cards_cfg_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    obp_cfg = sys.modules["obp_config"]

    assert acessar_privado(obp_cfg, "_apply_phase_filter")(
        {"CAMPO": float("inf")}, "80", {"80": {"CAMPO": 1}}
    )
    assert (
        obp_cfg.group_obs_by_phase([{"CODIGO_FASE": None, "_dias_float": 2.0}], [])[0][
            0
        ]
        == 0
    )

    cfg_bom = tmp_path / "cfg_bom.json"
    cfg_bom.write_bytes(b"\xef\xbb\xbf" + b'{"max_obs_por_mensagem": 5}')
    load_cfg = acessar_privado(obp_cfg, "_load_config")
    _, max_obs, _, _ = load_cfg(str(cfg_bom))
    assert max_obs == 5

    payloads_invalidos: tuple[dict[str, Any], ...] = (
        {"max_obs_por_mensagem": True},
        {"filtros_por_codigo_fase": {"80": "invalido"}},
        {"ordem_codigos_fase": "204"},
        {"fases_monitoradas": {}},
        {"fases_monitoradas": {"80": {"descricao": "CLC", "ativo": "false"}}},
    )
    for payload in payloads_invalidos:
        cfg_bad = tmp_path / "cfg_invalid.json"
        cfg_bad.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(SystemExit) as exc_bad:
            load_cfg(str(cfg_bad))
        assert exc_bad.value.code == 1


def test_obp_main_exit2_limpa_artefatos_obsoletos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = _load_module(
        "generate_phase_cards_exit2_test", AUTOMATION_DIR / "generate_phase_cards.py"
    )
    cfg_ok = tmp_path / "cfg_ok.json"
    cfg_ok.write_text('{"max_obs_por_mensagem": 5}', encoding="utf-8")
    images_dir = tmp_path / "images"
    images_dir.mkdir()
    stale_png = images_dir / "ANTIGA.png"
    stale_png.write_bytes(b"PNG")
    manifest_file = tmp_path / "phase_cards.json"
    manifest_file.write_text("[]", encoding="utf-8")
    result_file = tmp_path / "obs_result.json"
    result_file.write_text(json.dumps({"rows": []}), encoding="utf-8")
    monkeypatch.setattr(module, "CONFIG_FILE", str(cfg_ok))
    monkeypatch.setattr(module, "RESULT_FILE", str(result_file))
    monkeypatch.setattr(module, "IMAGES_DIR", str(images_dir))
    monkeypatch.setattr(module, "MANIFEST_FILE", str(manifest_file))
    monkeypatch.setattr(module.sys, "argv", ["generate_phase_cards.py", "TESTE-EXIT2"])
    with pytest.raises(SystemExit) as exc_vazio:
        module.main()
    assert exc_vazio.value.code == 2
    assert not manifest_file.exists()
    assert not stale_png.exists()
