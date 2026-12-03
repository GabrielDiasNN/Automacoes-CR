"""Testes unitarios do motor declarativo de consultas promovidas."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import card_render
import hub_runner as hr
import hub_whatsapp as hw
import oracle_queue
import pytest
from app.services.promovidas import obter_historico
from PIL import Image, ImageDraw
from promovidas import (
    CondicaoFiltro,
    ConfigExcecao,
    ConfigPainel,
    ConfigPromocao,
    calcular_kpis,
    card as card_mod,
    carregar_config,
    extrair_chave,
    filtrar_excecoes,
    run_promocao,
)
from promovidas.card import gerar_artefatos_whatsapp
from promovidas.estado import gravar_estado, ler_estado, selecionar_pendentes
from promovidas.extracao import validar_sql_somente_leitura
from promovidas.run_promocao import (
    _despachar_excecoes,
    _executar_promocao,
    _resolver_destino_whatsapp,
)
from promovidas.snapshot import gravar_snapshot
from tests.carregadores_modulos import acessar_privado


def _cfg_exemplo(tmp_path: Path, *, modo: str = "sombra") -> ConfigPromocao:
    _ = tmp_path
    return ConfigPromocao(
        slug="teste-promovida",
        nome="Teste Promovida",
        consulta="consulta.sql",
        modo="sombra" if modo == "sombra" else "producao",
        chave=("NUMERO_OB",),
        destinos=("whatsapp", "dashboard"),
        painel=ConfigPainel(
            titulo="Teste Painel",
            kpis=("count", "sum:KG_OB", "min:AUTONOMIA"),
            colunas=(),
        ),
        excecao=ConfigExcecao(
            condicoes=(
                CondicaoFiltro(coluna="RISCO", op="in", valor=["CRITICO", "ALTO"]),
                CondicaoFiltro(coluna="AUTONOMIA", op="lt", valor=6.0),
            ),
            renotificar_apos_horas=24.0,
            colunas_card=("NUMERO_OB", "RISCO", "AUTONOMIA", "KG_OB"),
            titulo_alerta="Alerta Teste",
            destino_whatsapp_env="TESTE_WA_DESTINO",
        ),
    )


@pytest.mark.unitario
def test_regras_filtrar_excecoes_and_e_kpis() -> None:
    rows: list[dict[str, Any]] = [
        {"NUMERO_OB": 1, "RISCO": "CRITICO", "AUTONOMIA": 2.5, "KG_OB": 100.5},
        {"NUMERO_OB": 2, "RISCO": "CRITICO", "AUTONOMIA": 8.0, "KG_OB": 200.0},
        {"NUMERO_OB": 3, "RISCO": "REGULAR", "AUTONOMIA": 1.0, "KG_OB": 50.0},
    ]
    conds = [
        CondicaoFiltro("RISCO", "in", ["CRITICO", "ALTO"]),
        CondicaoFiltro("AUTONOMIA", "lt", 6.0),
    ]
    excecoes = filtrar_excecoes(rows, conds)
    assert [r["NUMERO_OB"] for r in excecoes] == [1]

    # "0 linhas" continua valido e variante relaxada (sem condicoes) retorna tudo
    assert filtrar_excecoes([], conds) == []
    assert len(filtrar_excecoes(rows, [])) == 3

    kpis = calcular_kpis(rows, ("count", "sum:KG_OB", "min:AUTONOMIA", "max:KG_OB"))
    assert kpis == {
        "count": 3,
        "sum:KG_OB": 350.5,
        "min:AUTONOMIA": 1.0,
        "max:KG_OB": 200.0,
    }
    assert extrair_chave(rows[0], ("NUMERO_OB", "RISCO")) == "1|CRITICO"


@pytest.mark.unitario
def test_estado_idempotencia_ttl_e_limpeza_de_chave_resolvida(tmp_path: Path) -> None:
    state_path = tmp_path / "seen_state.json"
    t0 = datetime(2026, 11, 21, 10, 0, tzinfo=UTC)
    exc = [{"NUMERO_OB": "100"}, {"NUMERO_OB": "200"}]

    pend1, st1 = selecionar_pendentes(
        exc, ("NUMERO_OB",), ler_estado(state_path), agora=t0, renotificar_apos_horas=24
    )
    assert [r["NUMERO_OB"] for r in pend1] == ["100", "200"]
    gravar_estado(state_path, st1, exec_id="EXEC-1")

    # Dentro da janela de 24h, nao renotifica
    t1 = t0 + timedelta(hours=2)
    pend2, st2 = selecionar_pendentes(
        exc, ("NUMERO_OB",), ler_estado(state_path), agora=t1, renotificar_apos_horas=24
    )
    assert not pend2
    assert set(st2.keys()) == {"100", "200"}

    # OB 100 saiu das excecoes e depois voltou: deve alertar imediatamente
    _, st3 = selecionar_pendentes(
        [{"NUMERO_OB": "200"}],
        ("NUMERO_OB",),
        st2,
        agora=t1 + timedelta(hours=1),
        renotificar_apos_horas=24,
    )
    assert "100" not in st3

    pend4, _ = selecionar_pendentes(
        exc,
        ("NUMERO_OB",),
        st3,
        agora=t1 + timedelta(hours=2),
        renotificar_apos_horas=24,
    )
    assert [r["NUMERO_OB"] for r in pend4] == ["100"]

    # Apos TTL de 24h, OB 200 volta a ser notificada
    pend5, _ = selecionar_pendentes(
        [{"NUMERO_OB": "200"}],
        ("NUMERO_OB",),
        st3,
        agora=t0 + timedelta(hours=25),
        renotificar_apos_horas=24,
    )
    assert [r["NUMERO_OB"] for r in pend5] == ["200"]


@pytest.mark.unitario
def test_snapshot_e_card_png_validado_por_hub_whatsapp(tmp_path: Path) -> None:
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    rows = [
        {"NUMERO_OB": "9001", "RISCO": "CRITICO", "AUTONOMIA": 1.5, "KG_OB": 320.0},
    ]
    kpis = calcular_kpis(rows, cfg.painel.kpis)
    snap_path = gravar_snapshot(tmp_path, cfg, rows, kpis, excecoes_count=1)
    assert snap_path.is_file()
    dados = json.loads(snap_path.read_text(encoding="utf-8"))
    assert dados["total_rows"] == 1
    assert dados["excecoes_count"] == 1

    hist = obter_historico(tmp_path, cfg.slug)
    assert len(hist) == 1
    assert hist[0]["total_rows"] == 1

    png_path, msg_path, manifest_path = gerar_artefatos_whatsapp(cfg, rows, tmp_path)
    assert png_path.is_file()
    msg_texto = msg_path.read_text(encoding="utf-8")
    assert "*Alerta Teste*" in msg_texto
    assert "[MODO SOMBRA]" not in msg_texto
    assert "[SOMBRA]" not in msg_texto
    manifest = hw.read_cards_manifest(manifest_path, base_dir=tmp_path)
    assert manifest.valid is True
    assert len(manifest.cards) == 1
    assert manifest.cards[0].ob_ids == ("9001",)


@pytest.mark.unitario
def test_legenda_whatsapp_inclui_ate_seis_colunas(tmp_path: Path) -> None:
    cfg = ConfigPromocao(
        slug="teste-seis-colunas",
        nome="Teste Seis Colunas",
        consulta="consulta.sql",
        modo="sombra",
        chave=("NF", "REDUZIDO"),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Teste", kpis=("count",), colunas=()),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=(
                "NF",
                "DEPOSITO",
                "REDUZIDO",
                "DESCRICAO",
                "QUANTIDADE",
                "RESERVA_RECEITAS",
            ),
            colunas_unidade=("QUANTIDADE", "RESERVA_RECEITAS"),
            cor_header="#8B5CF6",
            titulo_alerta="Alerta 6 Campos",
        ),
    )
    rows = [
        {
            "NF": "234762",
            "DEPOSITO": 20,
            "REDUZIDO": 21796,
            "DESCRICAO": "COLOREMULG EL 60 N",
            "QUANTIDADE": 600.13313,
            "RESERVA_RECEITAS": 220.0023,
            "UM": "KG",
        }
    ]
    png_path, msg_path, _ = gerar_artefatos_whatsapp(cfg, rows, tmp_path)
    assert png_path.is_file()
    texto = msg_path.read_text(encoding="utf-8")
    for campo in (
        "NF: 234762",
        "DEPOSITO: 20",
        "REDUZIDO: 21796",
        "DESCRICAO: COLOREMULG EL 60 N",
        "QUANTIDADE: 600.13313 kg",
        "RESERVA_RECEITAS: 220.0023 kg",
    ):
        assert campo in texto


@pytest.mark.unitario
def test_modo_sombra_forca_grupo_alerta_e_guard_bloqueia_dml(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "grupo-alerta@g.us")
    monkeypatch.setenv("TESTE_WA_DESTINO", "grupo-producao@g.us")

    cfg_sombra = _cfg_exemplo(tmp_path, modo="sombra")
    assert _resolver_destino_whatsapp(cfg_sombra) == ("grupo-alerta@g.us", "hub-global")

    cfg_prod = _cfg_exemplo(tmp_path, modo="producao")
    assert _resolver_destino_whatsapp(cfg_prod) == ("grupo-producao@g.us", "hub-global")

    cfg_json = tmp_path / "promocao.json"
    cfg_json.write_text(
        json.dumps(
            {
                "slug": "x",
                "nome": "X",
                "consulta": "consulta.sql",
                "modo": "sombra",
                "chave": ["ID"],
                "destinos": ["dashboard"],
                "painel": {"titulo": "X"},
            }
        ),
        encoding="utf-8",
    )
    carregada = carregar_config(cfg_json)
    assert carregada.slug == "x"
    assert carregada.excecao is None

    root = Path(__file__).resolve().parents[2]
    with pytest.raises(ValueError, match="bloqueado"):
        validar_sql_somente_leitura(root, "DELETE FROM SGTPRD.OB")


@pytest.mark.unitario
def test_carregar_config_rejeita_chave_vazia_destinos_invalido_e_traversal(
    tmp_path: Path,
) -> None:
    base = {
        "slug": "x",
        "nome": "X",
        "consulta": "consulta.sql",
        "modo": "sombra",
        "chave": ["  "],
        "destinos": ["dashboard"],
        "painel": {"titulo": "X"},
    }
    cfg_path = tmp_path / "promocao.json"
    cfg_path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="chave"):
        carregar_config(cfg_path)

    base["chave"] = ["ID"]
    base["destinos"] = "dashboard"
    cfg_path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="destinos"):
        carregar_config(cfg_path)

    base["destinos"] = ["dashboard"]
    base["consulta"] = "../fora.sql"
    cfg_path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="caminho relativo"):
        carregar_config(cfg_path)

    base["consulta"] = "consulta.sql"
    base["slug"] = "Slug_Invalido"
    cfg_path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="slug"):
        carregar_config(cfg_path)

    base["slug"] = "x"
    base["painel"] = {"titulo": "X", "kpis": "count"}
    cfg_path.write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(ValueError, match="painel.kpis"):
        carregar_config(cfg_path)

    with pytest.raises(ValueError, match="ao menos uma linha"):
        gerar_artefatos_whatsapp(_cfg_exemplo(tmp_path), [], tmp_path)


@pytest.mark.unitario
def test_run_promocao_reconciliacao_parcial_e_exit_codes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "grupo-alerta@g.us")
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-1", project_root=tmp_path)

    # 17 excecoes -> 2 paginas (MAX_OBS_PER_PAGE=15 + 2)
    excecoes = [
        {"NUMERO_OB": str(i), "RISCO": "CRITICO", "AUTONOMIA": 1.0, "KG_OB": 10.0}
        for i in range(1, 18)
    ]

    def _fake_send_partial(*_args: Any, **kwargs: Any) -> int:
        batch_out = Path(kwargs["batch_result_file"])
        batch_out.write_text(
            json.dumps(
                [
                    {"phase_key": f"{cfg.slug}_p01", "success": True},
                    {"phase_key": f"{cfg.slug}_p02", "success": False},
                ]
            ),
            encoding="utf-8",
        )
        return 1

    monkeypatch.setattr(hw, "send_whatsapp", _fake_send_partial)
    code = _despachar_excecoes(ctx, cfg, tmp_path, excecoes, dry_run=False)
    assert code == 4
    notified = ler_estado(tmp_path / "seen_state.json")
    assert set(notified.keys()) == {str(i) for i in range(1, 16)}
    assert not (tmp_path / "seen_state.json.tmp").exists()

    # Exit 22 preserva codigo 22 sem gravar os restantes
    monkeypatch.setattr(hw, "send_whatsapp", lambda *_a, **_k: 22)
    code22 = _despachar_excecoes(ctx, cfg, tmp_path, excecoes[15:], dry_run=False)
    assert code22 == 22
    assert set(ler_estado(tmp_path / "seen_state.json").keys()) == {
        str(i) for i in range(1, 16)
    }

    # Falha de extracao com OracleQueueWorkerOfflineError devolve 26 (canonico)
    (tmp_path / "consulta.sql").write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    (tmp_path / "card.png").write_bytes(b"stale")
    monkeypatch.setattr(hr, "run_preflight", lambda *_a, **_k: True)
    monkeypatch.setattr(
        "promovidas.extracao.executar_consulta_promovida",
        lambda *_a, **_k: (_ for _ in ()).throw(
            oracle_queue.OracleQueueWorkerOfflineError("WORKER_OFFLINE", "offline")
        ),
    )
    assert _executar_promocao(ctx, cfg, tmp_path, dry_run=False) == 26
    assert not (tmp_path / "card.png").exists()


@pytest.mark.unitario
def test_config_rejeita_consulta_rooted_e_card_pagina_por_tamanho(
    tmp_path: Path,
) -> None:
    promo = tmp_path / "promocao.json"
    promo.write_text(
        json.dumps(
            {
                "slug": "teste-rooted",
                "nome": "Teste Rooted",
                "consulta": "/fora/consulta.sql",
                "chave": ["ID"],
                "painel": {"titulo": "T", "kpis": ["count"], "colunas": ["ID"]},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        carregar_config(promo)

    # Paginacao por tamanho de legenda (sem truncar linhas quando excede 3500 chars)
    cfg = ConfigPromocao(
        slug="teste-pag-chars",
        nome="Teste Pag Chars",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Teste", kpis=("count",), colunas=("ID", "DESC")),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=(),
            titulo_alerta="Teste Pag",
        ),
    )
    rows = [{"ID": str(i), "DESC": "X" * 450} for i in range(1, 12)]
    _, _, manifest_path = gerar_artefatos_whatsapp(cfg, rows, tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest) >= 2
    assert all("consulte os logs" not in entry["caption"] for entry in manifest)
    assert sum(len(entry["ob_ids"]) for entry in manifest) == 11


@pytest.mark.unitario
def test_regras_rejeita_nao_finitos_e_compara_numericamente_eq_ne_in() -> None:
    rows: list[dict[str, Any]] = [
        {"COD": 0.0, "VAL": float("nan")},
        {"COD": "1.50", "VAL": float("inf")},
        {"COD": 2, "VAL": 10},
    ]
    assert [
        r["COD"] for r in filtrar_excecoes(rows, [CondicaoFiltro("COD", "eq", 0)])
    ] == [0.0]
    assert [
        r["COD"] for r in filtrar_excecoes(rows, [CondicaoFiltro("COD", "ne", "0")])
    ] == ["1.50", 2]
    assert [
        r["COD"]
        for r in filtrar_excecoes(rows, [CondicaoFiltro("COD", "in", [1.5, "2.0"])])
    ] == ["1.50", 2]
    assert [
        r["COD"]
        for r in filtrar_excecoes(rows, [CondicaoFiltro("COD", "not_in", [0, 1.5])])
    ] == [2]
    # NaN/inf ignorados em comparacoes e KPIs
    assert filtrar_excecoes(rows, [CondicaoFiltro("VAL", "gt", 0)]) == [
        {"COD": 2, "VAL": 10}
    ]
    assert calcular_kpis(rows, ["sum:VAL", "min:VAL", "max:VAL"]) == {
        "sum:VAL": 10.0,
        "min:VAL": 10.0,
        "max:VAL": 10.0,
    }


@pytest.mark.unitario
def test_despachar_excecoes_limpa_chaves_resolvidas_em_estado_fora_dry_run(
    tmp_path: Path,
) -> None:
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-CLEAN", project_root=tmp_path)
    state_path = tmp_path / "seen_state.json"
    agora_iso = datetime.now(UTC).isoformat()
    gravar_estado(state_path, {"100": agora_iso, "200": agora_iso}, exec_id="OLD")

    # Dry-run nao limpa seen_state.json
    assert _despachar_excecoes(ctx, cfg, tmp_path, [], dry_run=True) == 0
    assert set(ler_estado(state_path).keys()) == {"100", "200"}

    # Com "200" ainda dentro do TTL e "100" resolvida, persiste remocao de "100"
    assert (
        _despachar_excecoes(ctx, cfg, tmp_path, [{"NUMERO_OB": "200"}], dry_run=False)
        == 0
    )
    assert set(ler_estado(state_path).keys()) == {"200"}

    # Com 0 excecoes, limpa tambem a "200"
    assert _despachar_excecoes(ctx, cfg, tmp_path, [], dry_run=False) == 0
    assert ler_estado(state_path) == {}


@pytest.mark.unitario
def test_run_promocao_lock_timeout_encerra_telemetria_com_finish(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg_path = tmp_path / "promocao.json"
    cfg_path.write_text(
        json.dumps(
            {
                "slug": "teste-lock",
                "nome": "Teste Lock",
                "consulta": "consulta.sql",
                "modo": "sombra",
                "chave": ["ID"],
                "destinos": ["dashboard"],
                "painel": {"titulo": "T"},
            }
        ),
        encoding="utf-8",
    )

    class _MutexTravado:
        def __init__(self, *_a: Any, **_k: Any) -> None:
            pass

        def __enter__(self) -> None:
            raise hr.LockTimeoutError("mutex ocupado")

        def __exit__(self, *_a: Any) -> None:
            return None

    finishes: list[tuple[int, str]] = []

    def _fake_finish(_ctx: Any, code: int, msg: str = "", **_k: Any) -> int:
        finishes.append((code, msg))
        return code

    monkeypatch.setattr(hr, "AutomationMutex", _MutexTravado)
    monkeypatch.setattr(hr, "load_env_file", lambda *_a: None)
    monkeypatch.setattr(hr, "default_telemetry", lambda *_a: None)
    monkeypatch.setattr(hr, "finish", _fake_finish)

    assert run_promocao.main(["--config", str(cfg_path)]) == 0
    assert len(finishes) == 1
    assert finishes[0][0] == 0
    assert "mutex ocupado" in finishes[0][1]


@pytest.mark.unitario
def test_card_promovida_tabela_sete_colunas_e_cor_customizada(tmp_path: Path) -> None:
    cfg = ConfigPromocao(
        slug="sentinela-preco-zero-pedidos",
        nome="Sentinela Preco Zero Pedidos",
        consulta="consulta.sql",
        modo="sombra",
        chave=("CDPEDIDO", "CDITEMPEDIDO"),
        destinos=("whatsapp", "dashboard"),
        painel=ConfigPainel(
            titulo="Sentinela de Preço R$ 0,01 em Pedidos Abertos",
            kpis=("count",),
            colunas=(),
        ),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(
                "CDPEDIDO",
                "PEDIDOCLIENTE",
                "NOME_FANTASIA",
                "CDITEMPEDIDO",
                "DSPRODUTO",
                "VLDIGITACAO",
                "VLPADRAO",
            ),
            titulo_alerta="Pedido Aberto com Preço R$ 0,01",
            cor_header="#14B8AD",
        ),
    )
    rows = [
        {
            "CDPEDIDO": 981234,
            "PEDIDOCLIENTE": "OC-7712",
            "NOME_FANTASIA": "LOJA CENTRO",
            "CDITEMPEDIDO": 1,
            "DSPRODUTO": "RIBANA 30/1 OE PRETO",
            "VLDIGITACAO": 0.01,
            "VLPADRAO": 49.90,
        }
    ]

    png_path, msg_path, manifest_path = gerar_artefatos_whatsapp(cfg, rows, tmp_path)
    assert png_path.is_file()
    assert msg_path.is_file()
    assert manifest_path.is_file()
    _, expected_h = card_render.whatsapp_safe_layout(
        card_mod.CARD_W,
        card_render.HEADER_H
        + card_render.SUBBAR_H
        + card_render.COL_HEADER_H
        + card_render.FOOTER_H,
        len(rows),
        card_mod.ROW_H,
    )
    with Image.open(png_path) as img:
        assert img.format == "PNG"
        assert img.width == card_mod.CARD_W
        assert img.height == expected_h
        assert img.width / img.height <= 3.0
    legenda = msg_path.read_text(encoding="utf-8")
    assert "CDPEDIDO: 981234" in legenda
    assert "VLDIGITACAO: 0.01" in legenda
    assert "VLPADRAO: 49.9" in legenda


@pytest.mark.unitario
def test_card_promovida_moeda_fixa_e_paridade_legenda_bruta(tmp_path: Path) -> None:
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    fmt_vis = acessar_privado(card_mod, "_formatar_valor_visual")
    assert fmt_vis(cfg, {"VLPADRAO": 50.0}, "VLPADRAO") == "R$ 50,00"
    assert fmt_vis(cfg, {"VLDIGITACAO": 0.0}, "VLDIGITACAO") == "R$ 0,00"
    assert fmt_vis(cfg, {"VLPADRAO": 49.9}, "VLPADRAO") == "R$ 49,90"
    assert fmt_vis(cfg, {"VLPADRAO": float("nan")}, "VLPADRAO") == "—"
    assert fmt_vis(cfg, {"VLPADRAO": float("inf")}, "VLPADRAO") == "—"
    assert fmt_vis(cfg, {"VLPADRAO": "inf"}, "VLPADRAO") == "—"
    valor_card = acessar_privado(card_mod, "_valor_card")
    assert valor_card(cfg, {"VLPADRAO": float("nan")}, "VLPADRAO") == "—"
    assert valor_card(cfg, {"VLPADRAO": "-inf"}, "VLPADRAO") == "—"
    classif_sev = acessar_privado(card_mod, "_classificar_severidade_celula")
    assert classif_sev("DIAS_ATE_EXPEDICAO", float("-inf"), "-INF") == "normal"
    assert classif_sev("DIAS_ATE_EXPEDICAO", -1.0, "-1.0") == "red"

    # Paridade de comprimento entre _montar_legenda_bruta (usada na paginacao)
    # e _montar_legenda (truncate_message) exatamente no limite de 3500 chars.
    cfg_lim = ConfigPromocao(
        slug="teste-lim",
        nome="Teste Lim",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Teste", kpis=("count",), colunas=("ID", "DESC")),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=("ID", "DESC"),
            titulo_alerta="Titulo",
        ),
    )
    rows = [{"ID": str(i), "DESC": "A" * 290} for i in range(1, 11)]
    montar_bruta = acessar_privado(card_mod, "_montar_legenda_bruta")
    montar_final = acessar_privado(card_mod, "_montar_legenda")
    bruta = montar_bruta(cfg_lim, rows, None, len(rows))
    folga = 3500 - len(bruta)
    assert folga >= 0
    rows[-1]["DESC"] += "A" * folga
    bruta = montar_bruta(cfg_lim, rows, None, len(rows))
    final = montar_final(cfg_lim, rows, None, len(rows))
    assert len(bruta) == 3500
    assert bruta == final

    _, _, manifest_path = gerar_artefatos_whatsapp(cfg_lim, rows, tmp_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest) == 1
    assert "consulte os logs" not in manifest[0]["caption"]
    assert len(manifest[0]["caption"]) == 3500


@pytest.mark.unitario
def test_card_promovida_fallback_colunas_legenda_e_limpeza_card_unico(
    tmp_path: Path,
) -> None:
    cfg_sem_cols = ConfigPromocao(
        slug="teste-fallback",
        nome="Teste Fallback",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Teste", kpis=("count",), colunas=()),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=(),
            titulo_alerta="Sem Colunas",
        ),
    )
    (tmp_path / "card.png").write_bytes(b"stale")
    rows = [{"ID": str(i), "VALOR": float(i), "STATUS": "OK"} for i in range(1, 22)]
    _, msg_path, manifest_path = gerar_artefatos_whatsapp(cfg_sem_cols, rows, tmp_path)

    assert not (tmp_path / "card.png").exists()
    assert not msg_path.exists()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest) == 2
    assert "• ID: 1 | VALOR: 1.0 | STATUS: OK" in manifest[0]["caption"]

    with pytest.raises(ValueError):
        gerar_artefatos_whatsapp(cfg_sem_cols, [{"VALOR": 10}], tmp_path)


@pytest.mark.unitario
def test_card_promovida_7_colunas_sem_colisao_e_cor_hex_invalida(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg_7 = ConfigPromocao(
        slug="teste-7-colunas",
        nome="Teste 7",
        consulta="consulta.sql",
        modo="sombra",
        chave=("CDPEDIDO",),
        destinos=("whatsapp",),
        painel=ConfigPainel(
            titulo="Teste 7",
            kpis=("count",),
            colunas=(
                "CDPEDIDO",
                "CLIENTE",
                "DESCRICAO",
                "DIAS_ATE_EXPEDICAO",
                "VLDIGITACAO",
                "QTDE",
                "SITUACAO_ALERTA",
            ),
        ),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=(
                "CDPEDIDO",
                "CLIENTE",
                "DESCRICAO",
                "DIAS_ATE_EXPEDICAO",
                "VLDIGITACAO",
                "QTDE",
                "SITUACAO_ALERTA",
            ),
            titulo_alerta="7 Colunas",
            cor_header="invalido",
        ),
    )
    assert (
        acessar_privado(card_mod, "_resolver_cor_accent")(cfg_7)
        == card_render.SOLID_AMBER
    )
    desenhos: list[tuple[float, float, str, Any]] = []
    orig_text = ImageDraw.ImageDraw.text

    def spy_text(
        self: Any, xy: tuple[float, float], text: str, *args: Any, **kwargs: Any
    ) -> Any:
        desenhos.append((xy[0], xy[1], text, kwargs.get("font")))
        return orig_text(self, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy_text)
    rows = [
        {
            "CDPEDIDO": "981234567",
            "CLIENTE": "CLIENTE COM RAZAO SOCIAL MUITO EXTENSA LTDA",
            "DESCRICAO": "VISCOLYCRA VORTEX PRETO SUPER LONGA DESCRICAO",
            "DIAS_ATE_EXPEDICAO": -3,
            "VLDIGITACAO": 0.01,
            "QTDE": 1500.5,
            "SITUACAO_ALERTA": "CRITICO BLOQUEADO NO FATURAMENTO",
        }
    ]
    img_path, _, _ = gerar_artefatos_whatsapp(cfg_7, rows, tmp_path)
    assert img_path.is_file()
    linhas_tabela = [
        d
        for d in desenhos
        if d[1]
        >= (card_render.HEADER_H + card_render.SUBBAR_H + card_render.COL_HEADER_H)
        * card_render.SCALE
        and d[1]
        < (
            card_render.HEADER_H
            + card_render.SUBBAR_H
            + card_render.COL_HEADER_H
            + card_mod.ROW_H
        )
        * card_render.SCALE
    ]
    linhas_tabela.sort(key=lambda item: item[0])
    with Image.new("RGB", (card_mod.CARD_W * card_render.SCALE, 100)) as probe:
        draw = ImageDraw.Draw(probe)
        for atual, prox in zip(linhas_tabela, linhas_tabela[1:], strict=False):
            bbox = draw.textbbox((atual[0], atual[1]), atual[2], font=atual[3])
            assert bbox[2] <= prox[0]


def test_card_promovida_rejeita_infinity_text_e_decimal_nao_finito() -> None:
    cfg = ConfigPromocao(
        slug="teste-nf",
        nome="Teste NF",
        consulta="consulta.sql",
        modo="sombra",
        chave=("CDPEDIDO",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Teste", kpis=("count",), colunas=("QTDE",)),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=4.0,
            colunas_card=("QTDE",),
            titulo_alerta="Teste NF",
        ),
    )
    valor_card = acessar_privado(card_mod, "_valor_card")
    for nao_finito in ("Infinity", "-Infinity", Decimal("NaN"), Decimal("Infinity")):
        assert valor_card(cfg, {"QTDE": nao_finito}, "QTDE") == "—"
    extrair_numero = acessar_privado(card_mod, "_extrair_numero")
    assert extrair_numero(Decimal("50.25")) == 50.25
    assert extrair_numero(Decimal("NaN")) is None
    assert extrair_numero(10**400) is None
    fmt_visual = acessar_privado(card_mod, "_formatar_valor_visual")
    assert (
        fmt_visual(cfg, {"VLDIGITACAO": Decimal("50.00")}, "VLDIGITACAO") == "R$ 50,00"
    )
    assert fmt_visual(cfg, {"QTDE": 10**400}, "QTDE") != ""


@pytest.mark.unitario
def test_formatar_resumo_kpis_e_chrome_pagina(tmp_path: Path) -> None:
    fmt_kpis = acessar_privado(card_mod, "_formatar_resumo_kpis")
    montar_chrome = acessar_privado(card_mod, "_montar_chrome_pagina")

    assert fmt_kpis(None) == ""
    assert fmt_kpis({}) == ""
    assert fmt_kpis({"count": 11}) == ""
    assert (
        fmt_kpis({"count": 11, "sum:KG_OB": None, "min:AUTONOMIA_HORAS": float("nan")})
        == ""
    )

    assert fmt_kpis({"count": 11, "sum:KG_OB": 107878.0}) == "107.878 kg"
    assert (
        fmt_kpis(
            {
                "count": 4,
                "sum:TOTAL_KG": 1250.5,
                "min:AUTONOMIA_HORAS": 2.5,
                "max:DIAS_COBERTURA": 9,
            }
        )
        == "1.250,50 kg · 2,50 h"
    )
    assert (
        fmt_kpis(
            {
                "count": 2,
                "sum:PREVISTO_CONFIRMADO_KG": 300,
                "sum:QTD_SUGERIDA_COMPRA_KG": 45.25,
            }
        )
        == "300 kg · 45,25 kg"
    )
    assert fmt_kpis({"sum:HORAS_FILA": 18, "min:DIAS_COBERTURA": 0}) == "18 h · 0 d"
    assert (
        fmt_kpis({"max:DIAS_DESDE_EMISSAO": 7, "sum:PECAS_COM_RESTRICAO": 1500})
        == "7 d · 1.500"
    )

    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    header_sem, _, _ = montar_chrome(cfg, 11, None, 11)
    assert header_sem.right_sub == "11 itens no alerta"

    header_nulo, _, _ = montar_chrome(
        cfg, 1, None, 1, kpis={"count": 1, "sum:KG_OB": None}
    )
    assert header_nulo.right_sub == "1 item no alerta"

    header_com, _, _ = montar_chrome(
        cfg, 11, None, 11, kpis={"count": 11, "sum:KG_OB": 107878.0}
    )
    assert header_com.right_sub == "11 itens no alerta · 107.878 kg"

    rows = [{"NUMERO_OB": "9001", "RISCO": "CRITICO", "AUTONOMIA": 1.5, "KG_OB": 320.0}]
    png_path, _, _ = gerar_artefatos_whatsapp(
        cfg, rows, tmp_path, kpis={"count": 1, "sum:KG_OB": 320.0}
    )
    assert png_path.is_file()


@pytest.mark.unitario
@pytest.mark.parametrize(
    ("col", "raw", "expected"),
    [
        ("AUTONOMIA_HORAS", 2.9, "red"),
        ("AUTONOMIA_HORAS", 3.0, "amber"),
        ("AUTONOMIA_HORAS", 5.9, "amber"),
        ("AUTONOMIA_HORAS", 6.0, "normal"),
        ("AUTONOMIA_HORAS", float("nan"), "normal"),
        ("AUTONOMIA_HORAS", True, "normal"),
        ("DIAS_COBERTURA", 0, "red"),
        ("DIAS_COBERTURA", -2.5, "red"),
        ("DIAS_COBERTURA", 0.5, "amber"),
        ("DIAS_COBERTURA", 6.9, "amber"),
        ("DIAS_COBERTURA", 7.0, "normal"),
        ("QT_ATRASADAS", 1, "red"),
        ("QT_ATRASADAS", 0, "normal"),
        ("PECAS_COM_RESTRICAO", 10, "red"),
        ("PECAS_COM_RESTRICAO", 9, "amber"),
        ("PECAS_COM_RESTRICAO", 1, "amber"),
        ("PECAS_COM_RESTRICAO", 0, "normal"),
        ("DIAS_DESDE_EMISSAO", 5, "red"),
        ("DIAS_DESDE_EMISSAO", 4, "amber"),
        ("DIAS_DESDE_EMISSAO", 2, "amber"),
        ("DIAS_DESDE_EMISSAO", 1, "normal"),
        ("VLDIGITACAO", 0.01, "red"),
        ("VLDIGITACAO", Decimal("0.00"), "red"),
        ("VLDIGITACAO", 0.02, "normal"),
        ("RESERVA_RECEITAS", 0.1, "red"),
        ("RESERVA_RECEITAS", 0, "normal"),
        ("DIAS_ATE_EXPEDICAO", -1, "red"),
        ("DIAS_ATE_ENTREGA", -0.5, "red"),
        ("SITUACAO_ALERTA", "CRÍTICO NO SETOR", "red"),
        ("SITUACAO_ALERTA", "ALTO RISCO", "amber"),
    ],
)
def test_classificar_severidade_celula_novas_regras(
    col: str, raw: Any, expected: str
) -> None:
    classif = acessar_privado(card_mod, "_classificar_severidade_celula")
    assert classif(col, raw, str(raw).upper()) == expected


@pytest.mark.unitario
def test_calcular_colunas_tabela_com_colunas_compactas_e_texto_longo() -> None:
    calc_cols = acessar_privado(card_mod, "_calcular_colunas_tabela")
    cols_entrada = (
        "RAMA",
        "MQ",
        "ARTIGO",
        "COR",
        "REGRAS_VIOLADAS",
        "LOCALIZACAO_FISICA_WIP",
        "QTD_OBS",
    )
    rows = [
        {
            "RAMA": "R1",
            "MQ": "102",
            "ARTIGO": "1234",
            "COR": "001",
            "REGRAS_VIOLADAS": "SEM PESAGEM E FORA DO PADRAO",
            "LOCALIZACAO_FISICA_WIP": "CORREDOR B BOX 14",
            "QTD_OBS": 12,
        }
    ]
    specs = calc_cols(cols_entrada, rows)
    assert len(specs) == 7
    por_chave = {s.key: s for s in specs}

    assert por_chave["REGRAS_VIOLADAS"].width > por_chave["RAMA"].width
    assert por_chave["LOCALIZACAO_FISICA_WIP"].width > por_chave["MQ"].width
    assert por_chave["QTD_OBS"].align == "right"
    assert por_chave["MQ"].align == "left"
    assert por_chave["REGRAS_VIOLADAS"].label == "Regras violadas"
    assert por_chave["LOCALIZACAO_FISICA_WIP"].label == "Localização WIP"

    assert specs[0].x == card_render.PAD
    assert specs[-1].x + specs[-1].width <= card_mod.CARD_W - card_render.PAD
    assert specs[-1].x + specs[-1].width <= card_mod.CARD_W
    for atual, prox in zip(specs, specs[1:], strict=False):
        assert atual.x + atual.width + card_mod.TABLE_COL_GAP == prox.x


@pytest.mark.unitario
def test_despachar_excecoes_repassa_kpis_para_gerar_artefatos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST-KPI",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-KPI", project_root=tmp_path)
    capturado: dict[str, Any] = {}
    orig_gerar = card_mod.gerar_artefatos_whatsapp

    def _spy_gerar(
        cfg_arg: ConfigPromocao,
        pendentes_arg: Any,
        pasta_arg: Path,
        kpis: Any = None,
    ) -> tuple[Path, Path, Path]:
        capturado["kpis"] = kpis
        return orig_gerar(cfg_arg, pendentes_arg, pasta_arg, kpis=kpis)

    monkeypatch.setattr(card_mod, "gerar_artefatos_whatsapp", _spy_gerar)
    excecoes = [
        {"NUMERO_OB": "501", "RISCO": "CRITICO", "AUTONOMIA": 1.0, "KG_OB": 40.0}
    ]
    kpis_esperados = {"count": 1, "sum:KG_OB": 40.0}
    assert (
        _despachar_excecoes(
            ctx, cfg, tmp_path, excecoes, dry_run=True, kpis=kpis_esperados
        )
        == 0
    )
    assert capturado["kpis"] == kpis_esperados
