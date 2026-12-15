"""Testes unitarios do motor declarativo de consultas promovidas."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import card_render
import hub_runner as hr
import hub_whatsapp as hw
import oracle_queue
import pytest
from app.services.promovidas import obter_historico
from card_resumo import ResumoAlerta
from PIL import Image, ImageDraw
from promovidas import (
    CondicaoFiltro,
    ConfigExcecao,
    ConfigPainel,
    ConfigPromocao,
    calcular_kpis,
    card as card_mod,
    card_legado as card_legado_mod,
    carregar_config,
    extrair_chave,
    filtrar_excecoes,
    run_promocao,
)
from promovidas.apresentacao import ColunaEfetiva, formatar_kpis
from promovidas.card import gerar_artefatos_whatsapp
from promovidas.esquema_card import ColunaCard, KpiCard
from promovidas.estado import gravar_estado, ler_estado, selecionar_pendentes
from promovidas.extracao import validar_sql_somente_leitura
from promovidas.run_promocao import (
    _despachar_excecoes,
    _executar_promocao,
    _resolver_destino_whatsapp,
)
from promovidas.snapshot import gravar_snapshot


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
            colunas_card=tuple(
                ColunaCard(col=c, rotulo=c)
                for c in ("NUMERO_OB", "RISCO", "AUTONOMIA", "KG_OB")
            ),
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
    assert msg_path is not None
    msg_texto = msg_path.read_text(encoding="utf-8")
    assert msg_texto.startswith("🟥 *ALERTA* · Alerta Teste · 1 item")
    assert "[MODO SOMBRA]" not in msg_texto
    assert "[SOMBRA]" not in msg_texto
    manifest = hw.read_cards_manifest(manifest_path, base_dir=tmp_path)
    assert manifest.valid is True
    assert len(manifest.cards) == 1
    assert manifest.cards[0].ob_ids == ("9001",)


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

    # 17 excecoes -> 2 paginas equilibradas (9 + 8)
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
    # Paginação equilibrada: 17 itens viram 9 + 8 (antes 15 + 2, com página órfã)
    assert set(notified.keys()) == {str(i) for i in range(1, 10)}
    assert not (tmp_path / "seen_state.json.tmp").exists()

    # Exit 22 preserva codigo 22 sem gravar os restantes
    monkeypatch.setattr(hw, "send_whatsapp", lambda *_a, **_k: 22)
    code22 = _despachar_excecoes(ctx, cfg, tmp_path, excecoes[15:], dry_run=False)
    assert code22 == 22
    assert set(ler_estado(tmp_path / "seen_state.json").keys()) == {
        str(i) for i in range(1, 10)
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

    # Texto longo nas linhas não estoura a legenda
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
    # Legenda enxuta tem tamanho limitado (manchete + 3 destaques de até 110
    # caracteres): texto longo não força mais página extra.
    assert len(manifest) == 1
    legenda = manifest[0]["caption"]
    assert len(legenda) <= 600 and len(legenda.splitlines()) <= 6
    assert "_+8 no card_" in legenda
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
        novas: Any = None,
    ) -> tuple[Path, Path | None, Path]:
        capturado["kpis"] = kpis
        capturado["novas"] = novas
        return orig_gerar(cfg_arg, pendentes_arg, pasta_arg, kpis=kpis, novas=novas)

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
    assert capturado["novas"] == 1


@pytest.mark.unitario
def test_kpis_card_sobre_pendentes_e_reconciliacao_card_unico(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "grupo-alerta@g.us")
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    (tmp_path / "consulta.sql").write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    # OB 100 ja notificada dentro do TTL; apenas OB 200 entra em pendentes
    gravar_estado(
        tmp_path / "seen_state.json",
        {"100": datetime.now(UTC).isoformat()},
        exec_id="PREV",
    )

    rows_sql = [
        {"NUMERO_OB": "100", "RISCO": "CRITICO", "AUTONOMIA": 1.0, "KG_OB": 500.0},
        {"NUMERO_OB": "200", "RISCO": "CRITICO", "AUTONOMIA": 2.0, "KG_OB": 40.0},
    ]
    capturado_kpis: list[Any] = []
    orig_gerar = card_mod.gerar_artefatos_whatsapp

    def _spy_gerar(
        cfg_arg: ConfigPromocao,
        pendentes_arg: Any,
        pasta_arg: Path,
        kpis: Any = None,
        novas: Any = None,
    ) -> tuple[Path, Path | None, Path]:
        capturado_kpis.append(novas)
        return orig_gerar(cfg_arg, pendentes_arg, pasta_arg, kpis=kpis, novas=novas)

    monkeypatch.setattr(card_mod, "gerar_artefatos_whatsapp", _spy_gerar)
    monkeypatch.setattr(hr, "run_preflight", lambda *_a, **_k: True)
    monkeypatch.setattr(
        "promovidas.extracao.executar_consulta_promovida",
        lambda *_a, **_k: rows_sql,
    )

    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST-PEND-KPI",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-PEND", project_root=tmp_path)

    # Sem batch_result.json (mesmo com exit_code=0), lote de 1 card NAO commita seen_state
    monkeypatch.setattr(hw, "send_whatsapp", lambda *_a, **_k: 0)
    code_sem_res = _executar_promocao(ctx, cfg, tmp_path, dry_run=False)
    assert code_sem_res == 4
    # Só a OB 200 é pendente e é nova (a 100 já estava no estado, dentro do TTL)
    assert capturado_kpis[-1] == 1
    assert set(ler_estado(tmp_path / "seen_state.json").keys()) == {"100"}

    # Com batch_result.json indicando success=False, NAO commita seen_state
    def _fake_fail_single(*_a: Any, **kwargs: Any) -> int:
        Path(kwargs["batch_result_file"]).write_text(
            json.dumps([{"phase_key": f"{cfg.slug}_p01", "success": False}]),
            encoding="utf-8",
        )
        return 0

    monkeypatch.setattr(hw, "send_whatsapp", _fake_fail_single)
    assert _executar_promocao(ctx, cfg, tmp_path, dry_run=False) == 4
    assert set(ler_estado(tmp_path / "seen_state.json").keys()) == {"100"}

    # Com batch_result.json indicando success=True e exit_code=0, commita seen_state
    def _fake_ok_single(*_a: Any, **kwargs: Any) -> int:
        Path(kwargs["batch_result_file"]).write_text(
            json.dumps([{"phase_key": f"{cfg.slug}_p01", "success": True}]),
            encoding="utf-8",
        )
        return 0

    monkeypatch.setattr(hw, "send_whatsapp", _fake_ok_single)
    assert _executar_promocao(ctx, cfg, tmp_path, dry_run=False) == 0
    assert set(ler_estado(tmp_path / "seen_state.json").keys()) == {"100", "200"}


@pytest.mark.unitario
def test_config_excecao_whatsapp_fallback_e_validacoes_tipos(tmp_path: Path) -> None:
    def _gravar(dados: dict[str, Any]) -> Path:
        p = tmp_path / "promocao.json"
        p.write_text(json.dumps(dados), encoding="utf-8")
        return p

    base: dict[str, Any] = {
        "slug": "teste-cfg",
        "nome": "Teste Config",
        "consulta": "consulta.sql",
        "modo": "producao",
        "chave": ["ID"],
        "destinos": ["whatsapp"],
        "painel": {"titulo": "Painel", "kpis": ["count"], "colunas": ["ID"]},
        "destino_whatsapp_env": "ENV_RAIZ",
        "client_id_whatsapp": "client-raiz",
        "excecao": {
            "condicoes": [{"coluna": "QTD", "op": "gt", "valor": 0}],
            "destino_whatsapp_env": "ENV_EXC",
            "client_id_whatsapp": "client-exc",
        },
    }
    cfg_exc = carregar_config(_gravar(base))
    assert cfg_exc.excecao is not None
    assert cfg_exc.excecao.destino_whatsapp_env == "ENV_EXC"
    assert cfg_exc.excecao.client_id_whatsapp == "client-exc"

    del base["excecao"]["destino_whatsapp_env"]
    del base["excecao"]["client_id_whatsapp"]
    cfg_raiz = carregar_config(_gravar(base))
    assert cfg_raiz.excecao is not None
    assert cfg_raiz.excecao.destino_whatsapp_env == "ENV_RAIZ"
    assert cfg_raiz.excecao.client_id_whatsapp == "client-raiz"

    invalidos: list[dict[str, Any]] = [
        {**base, "chave": [123]},
        {**base, "destinos": [True]},
        {**base, "sigla": "cp01"},
        {**base, "excecao": {"natureza": "urgente"}},
        {**base, "excecao": {"verbo": 1}},
        {**base, "excecao": {"itens": ["OB"]}},
        {**base, "excecao": {"max_destaques": 4}},
        {**base, "excecao": {"colunas_card": [{"col": "X", "tipo": "cor"}]}},
        {**base, "excecao": {"colunas_card": [{"col": "x minusculo"}]}},
        {**base, "excecao": {"colunas_card": [{"col": "X", "peso": 0}]}},
        {
            **base,
            "excecao": {
                "severidade": [{"coluna": "X", "op": "gt", "valor": 1, "nivel": "roxo"}]
            },
        },
        {
            **base,
            "excecao": {
                "severidade": [
                    {"coluna": "X", "op": "lt", "valor": "1", "nivel": "ambar"}
                ]
            },
        },
        {**base, "excecao": {"ordenar_por": [{"coluna": "X", "desc": "sim"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "avg:X"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "auto"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "texto"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "status"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "data"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "hora"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "id"}]}},
        {**base, "excecao": {"kpis_card": [{"agg": "sum:X", "tipo": "quantidade"}]}},
        {**base, "excecao": {"legenda_destaque": "{X|cor}"}},
        {**base, "excecao": {"legenda_destaque": "{X|KG}"}},
        {**base, "excecao": {"legenda_destaque": "{X|foo-bar}"}},
        {**base, "excecao": {"legenda_destaque": "{X|}"}},
        {**base, "excecao": {"legenda_curta": "false"}},
        {**base, "excecao": {"legenda_curta": 1}},
        {**base, "excecao": {"sublinha_coluna": 456}},
        {
            **base,
            "excecao": {"condicoes": [{"coluna": "X", "op": "gt", "valor": True}]},
        },
        {
            **base,
            "excecao": {"condicoes": [{"coluna": "X", "op": "lte", "valor": "10"}]},
        },
        {**base, "excecao": {"condicoes": [{"coluna": "X", "op": "in", "valor": []}]}},
        {
            **base,
            "excecao": {"condicoes": [{"coluna": "X", "op": "not_in", "valor": "A"}]},
        },
    ]
    for payload in invalidos:
        with pytest.raises(ValueError):
            carregar_config(_gravar(payload))


@pytest.mark.unitario
def test_complete_step_false_em_excecao_transform_e_dispatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "grupo@g.us")
    cfg = _cfg_exemplo(tmp_path, modo="sombra")
    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST-EXC-STEP",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-EXC", project_root=tmp_path)
    steps_ok: list[bool] = []
    orig_complete = hr.complete_step

    def _spy_complete(ctx_arg: Any, *, ok: bool = True, **_k: Any) -> None:
        steps_ok.append(ok)
        orig_complete(ctx_arg, ok=ok)

    monkeypatch.setattr(hr, "complete_step", _spy_complete)
    excecoes = [{"NUMERO_OB": "1", "RISCO": "CRITICO", "AUTONOMIA": 1.0, "KG_OB": 10.0}]

    monkeypatch.setattr(
        card_mod,
        "gerar_artefatos_whatsapp",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("falha transform")),
    )
    with pytest.raises(RuntimeError, match="falha transform"):
        _despachar_excecoes(ctx, cfg, tmp_path, excecoes, dry_run=False)
    assert steps_ok == [False]

    steps_ok.clear()
    monkeypatch.undo()
    monkeypatch.setenv("AUTOMACAO_ALERT_WHATSAPP", "grupo@g.us")
    monkeypatch.setattr(hr, "complete_step", _spy_complete)
    monkeypatch.setattr(
        hw,
        "send_whatsapp",
        lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("falha dispatch")),
    )
    with pytest.raises(RuntimeError, match="falha dispatch"):
        _despachar_excecoes(ctx, cfg, tmp_path, excecoes, dry_run=False)
    assert steps_ok == [True, False]
    assert not (tmp_path / "seen_state.json.tmp").exists()


@pytest.mark.unitario
def test_contraste_luminancia_clara_e_regressao_render_card_render(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Pill clara (#FEF08A) tambem aciona texto escuro no _draw_light_header_pill
    with Image.new("RGB", (800, 160), card_render.LIGHT_BG_CANVAS) as img_pill:
        draw = ImageDraw.Draw(img_pill)
        fills_pill: list[Any] = []
        orig_dt = draw.text

        def _cap_pill(xy: Any, text: str, *args: Any, **kwargs: Any) -> Any:
            fills_pill.append((text, kwargs.get("fill")))
            return orig_dt(xy, text, *args, **kwargs)

        monkeypatch.setattr(draw, "text", _cap_pill)
        card_render.draw_light_rounded_header(
            draw,
            card_render.CardHeaderSpec(
                title="Titulo",
                subtitle="Sub",
                right_text="99 itens muito longos para testar padding",
                accent=(254, 240, 138),
            ),
            card_render.load_card_fonts(),
        )
        assert any(fill == card_render.LIGHT_TEXT_PRIMARY for _, fill in fills_pill)

    # truncate_text com busca binaria sobre texto > 240 chars e truncate_message vazio
    with Image.new("RGB", (4000, 100), (0, 0, 0)) as probe:
        pdraw = ImageDraw.Draw(probe)
        font_p = card_render.load_font(20)
        alvo_w = card_render.text_width(pdraw, "i" * 260 + "…", font_p)
        assert len(card_render.truncate_text(pdraw, "i" * 300, font_p, alvo_w)) == 261

    assert card_render.truncate_message("*Titulo*", []) == "*Titulo*\n"
    assert (
        len(card_render.truncate_message("*Titulo muito longo*", [], max_chars=10))
        <= 10
    )


@pytest.mark.unitario
def test_kpis_card_aceita_apenas_tipos_numericos_suportados(tmp_path: Path) -> None:
    cfg_path = tmp_path / "promocao.json"
    cfg_path.write_text(
        json.dumps(
            {
                "slug": "kpi-valido",
                "nome": "KPI Valido",
                "consulta": "consulta.sql",
                "modo": "sombra",
                "chave": ["ID"],
                "destinos": ["whatsapp"],
                "painel": {"titulo": "Painel", "kpis": ["count"], "colunas": ["ID"]},
                "excecao": {
                    "kpis_card": [
                        {"agg": "count", "rotulo": "itens", "tipo": "numero"},
                        {"agg": "sum:KG", "rotulo": "{v}", "tipo": "kg"},
                        {"agg": "sum:PCS", "rotulo": "{v}", "tipo": "pecas"},
                        {"agg": "sum:H", "rotulo": "{v}", "tipo": "horas"},
                        {"agg": "min:D", "rotulo": "{v}", "tipo": "dias"},
                        {"agg": "min:PD", "rotulo": "{v}", "tipo": "prazo_dias"},
                        {"agg": "sum:VL", "rotulo": "{v}", "tipo": "moeda"},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    cfg = carregar_config(cfg_path)
    assert cfg.excecao is not None
    formatados = formatar_kpis(
        cfg,
        [{"ID": "1", "KG": 12.5, "PCS": 3, "H": 2.0, "D": 4, "PD": -1, "VL": 10.5}],
    )
    assert [k.texto for k in formatados] == [
        "itens 1",
        "12,5 kg",
        "3 pçs",
        "2 h",
        "4 d",
        "1 d atraso",
        "R$ 10,50",
    ]

    cfg_invalido = ConfigPromocao(
        slug="kpi-inv",
        nome="KPI Inv",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="P", kpis=("count",), colunas=("ID",)),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(),
            titulo_alerta="Teste",
            kpis_card=(KpiCard(agg="sum:Q", rotulo="{v}", tipo="quantidade"),),
        ),
    )
    with pytest.raises(ValueError, match="tipo invalido"):
        formatar_kpis(cfg_invalido, [{"ID": "1", "Q": 5.0}])


@pytest.mark.unitario
def test_sublinhas_normaliza_milhar_en_pt_e_preserva_unidade_no_fallback() -> None:
    exc = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="Sublinhas",
        sublinha_coluna="DETALHE",
    )
    row = {
        "DETALHE": (
            "101 · CORANTE A (1,234.50 KG); "
            "102 · CORANTE B (1.234,50 KG); "
            "103 · CORANTE C (12,5 KG); "
            "104 · CORANTE D (1.2.3 KG); "
            "105 · CORANTE E (1,2,3 L)"
        )
    }
    assert card_mod._sublinhas(exc, row) == [  # pylint: disable=protected-access
        "└ 101 · CORANTE A · 1.235 kg",
        "└ 102 · CORANTE B · 1.235 kg",
        "└ 103 · CORANTE C · 12,5 kg",
        "└ 104 · CORANTE D · 1.2.3 kg",
        "└ 105 · CORANTE E · 1,2,3 l",
    ]


@pytest.mark.unitario
def test_config_excecao_layout_e_alias_tema(tmp_path: Path) -> None:
    def _carregar(exc_dict: dict[str, Any]) -> ConfigPromocao:
        p = tmp_path / "promocao.json"
        p.write_text(
            json.dumps(
                {
                    "slug": "teste-layout",
                    "nome": "Teste Layout",
                    "consulta": "consulta.sql",
                    "modo": "sombra",
                    "chave": ["ID"],
                    "destinos": ["whatsapp"],
                    "painel": {"titulo": "T"},
                    "excecao": exc_dict,
                }
            ),
            encoding="utf-8",
        )
        return carregar_config(p)

    cfg_padrao = _carregar({})
    assert cfg_padrao.excecao is not None
    assert cfg_padrao.excecao.layout == "padrao"
    assert cfg_padrao.excecao.tema == "dark"

    cfg_layout_legado = _carregar({"layout": "legado"})
    assert cfg_layout_legado.excecao is not None
    assert cfg_layout_legado.excecao.layout == "legado"
    assert cfg_layout_legado.excecao.tema == "light"

    cfg_tema_light = _carregar({"tema": "light"})
    assert cfg_tema_light.excecao is not None
    assert cfg_tema_light.excecao.layout == "legado"
    assert cfg_tema_light.excecao.tema == "light"

    cfg_tema_dark = _carregar({"tema": "dark"})
    assert cfg_tema_dark.excecao is not None
    assert cfg_tema_dark.excecao.layout == "padrao"
    assert cfg_tema_dark.excecao.tema == "dark"

    cfg_ambos = _carregar({"layout": "legado", "tema": "light"})
    assert cfg_ambos.excecao is not None
    assert cfg_ambos.excecao.layout == "legado"
    assert cfg_ambos.excecao.tema == "light"

    for invalido in (
        {"layout": "antigo"},
        {"layout": ""},
        {"layout": 123},
        {"tema": "azul"},
        {"tema": ""},
        {"tema": False},
        {"layout": "legado", "tema": "dark"},
        {"layout": "padrao", "tema": "light"},
    ):
        with pytest.raises(ValueError):
            _carregar(invalido)

    exc_dir_legado = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="T",
        layout="legado",
    )
    assert exc_dir_legado.layout == "legado"
    assert exc_dir_legado.tema == "light"

    exc_dir_tema = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="T",
        tema="light",
    )
    assert exc_dir_tema.layout == "legado"
    assert exc_dir_tema.tema == "light"

    with pytest.raises(ValueError):
        ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(),
            titulo_alerta="T",
            layout="invalido",  # type: ignore[arg-type]
        )
    with pytest.raises(ValueError):
        ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(),
            titulo_alerta="T",
            tema="invalido",  # type: ignore[arg-type]
        )


def _cfg_multipagina(layout: str, *, cor_header: str | None = None) -> ConfigPromocao:
    layout_lit: Any = layout
    return ConfigPromocao(
        slug=f"multi-{layout}",
        nome=f"Multi {layout}",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(titulo="Multi", kpis=("count",), colunas=("ID", "KG")),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(
                ColunaCard(col="ID", rotulo="ID", tipo="id"),
                ColunaCard(col="KG", rotulo="Kg", tipo="kg"),
            ),
            titulo_alerta=f"Multi {layout}",
            itens_por_pagina=2,
            layout=layout_lit,
            cor_header=cor_header,
        ),
    )


@pytest.mark.unitario
def test_gerar_artefatos_padrao_retorna_none_em_multipagina(tmp_path: Path) -> None:
    rows = [
        {"ID": str(i), "DESCRICAO": f"Item {i}", "KG": 10.0 * i} for i in range(1, 5)
    ]
    (tmp_path / "message.txt").write_text("legado", encoding="utf-8")
    png_p, msg_p, man_p = gerar_artefatos_whatsapp(
        _cfg_multipagina("padrao"), rows, tmp_path
    )
    assert png_p == tmp_path / "card_01.png"
    assert png_p.is_file()
    assert msg_p is None
    assert not (tmp_path / "message.txt").exists()
    assert len(json.loads(man_p.read_text(encoding="utf-8"))) == 2


@pytest.mark.unitario
def test_gerar_artefatos_despacha_por_layout_legado_e_retorna_none_em_multipagina(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    rows = [
        {"ID": str(i), "DESCRICAO": f"Item {i}", "KG": 10.0 * i} for i in range(1, 5)
    ]
    (tmp_path / "message.txt").write_text("legado", encoding="utf-8")
    chamadas_legado: list[Any] = []
    orig_legado = card_legado_mod.gerar_artefatos_whatsapp

    def _spy_legado(
        cfg_arg: ConfigPromocao,
        pendentes_arg: Any,
        pasta_arg: Path,
        kpis: Any = None,
    ) -> tuple[Path, Path | None, Path]:
        chamadas_legado.append((cfg_arg.excecao and cfg_arg.excecao.layout, kpis))
        return orig_legado(cfg_arg, pendentes_arg, pasta_arg, kpis=kpis)

    monkeypatch.setattr(card_legado_mod, "gerar_artefatos_whatsapp", _spy_legado)
    png_l, msg_l, man_l = gerar_artefatos_whatsapp(
        _cfg_multipagina("legado", cor_header="#4472C4"),
        rows,
        tmp_path,
        kpis={"count": 4, "sum:KG": 100.0},
    )
    assert chamadas_legado == [("legado", {"count": 4, "sum:KG": 100.0})]
    assert png_l == tmp_path / "card_01.png"
    assert png_l.is_file()
    assert msg_l is None
    assert not (tmp_path / "message.txt").exists()
    assert len(json.loads(man_l.read_text(encoding="utf-8"))) == 2


@pytest.mark.unitario
def test_executar_promocao_repassa_kpis_para_card_legado(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "consulta.sql").write_text("SELECT 1 FROM DUAL", encoding="utf-8")
    cfg = ConfigPromocao(
        slug="teste-kpi-legado",
        nome="Teste KPI Legado",
        consulta="consulta.sql",
        modo="sombra",
        chave=("ID",),
        destinos=("whatsapp",),
        painel=ConfigPainel(
            titulo="Teste KPI",
            kpis=("count", "sum:KG_OB"),
            colunas=("ID", "KG_OB"),
        ),
        excecao=ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(
                ColunaCard(col="ID", rotulo="ID"),
                ColunaCard(col="KG_OB", rotulo="Kg"),
            ),
            titulo_alerta="Teste KPI Legado",
            layout="legado",
            cor_header="#4472C4",
        ),
    )
    rows_sql = [{"ID": "1", "KG_OB": 25.0}, {"ID": "2", "KG_OB": 50.0}]
    capturado: dict[str, Any] = {}
    orig_legado = card_legado_mod.gerar_artefatos_whatsapp

    def _spy_legado(
        cfg_arg: ConfigPromocao,
        pendentes_arg: Any,
        pasta_arg: Path,
        kpis: Any = None,
    ) -> tuple[Path, Path | None, Path]:
        capturado["kpis"] = kpis
        return orig_legado(cfg_arg, pendentes_arg, pasta_arg, kpis=kpis)

    monkeypatch.setattr(card_legado_mod, "gerar_artefatos_whatsapp", _spy_legado)
    monkeypatch.setattr(hr, "run_preflight", lambda *_a, **_k: True)
    monkeypatch.setattr(
        "promovidas.extracao.executar_consulta_promovida",
        lambda *_a, **_k: rows_sql,
    )
    spec = hr.AutomationSpec(
        automacao=cfg.nome,
        slug=cfg.slug,
        trace_slug=cfg.slug,
        lock_key="TEST-KPI-LEGADO",
        log_dir=tmp_path / "Logs",
        non_failure_codes=(0, 2, 22),
    )
    ctx = hr.create_run_context(spec, exec_id="TEST-KPI-LEGADO", project_root=tmp_path)
    assert _executar_promocao(ctx, cfg, tmp_path, dry_run=True) == 0
    assert capturado["kpis"] == {"count": 2, "sum:KG_OB": 75.0}
    assert (tmp_path / "card.png").is_file()
    assert (tmp_path / "message.txt").is_file()


@pytest.mark.unitario
def test_legenda_curta_rejeita_nao_booleano_direto_e_aceita_booleano(
    tmp_path: Path,
) -> None:
    cfg_path = tmp_path / "promocao.json"
    cfg_path.write_text(
        json.dumps(
            {
                "slug": "legenda-curta",
                "nome": "Legenda Curta",
                "consulta": "consulta.sql",
                "modo": "sombra",
                "chave": ["ID"],
                "destinos": ["whatsapp"],
                "painel": {"titulo": "P"},
                "excecao": {"legenda_curta": True},
            }
        ),
        encoding="utf-8",
    )
    cfg = carregar_config(cfg_path)
    assert cfg.excecao is not None and cfg.excecao.legenda_curta is True
    with pytest.raises(ValueError, match="legenda_curta"):
        ConfigExcecao(
            condicoes=(),
            renotificar_apos_horas=24.0,
            colunas_card=(),
            titulo_alerta="T",
            legenda_curta="sim",  # type: ignore[arg-type]
        )


@pytest.mark.unitario
def test_ficha_sem_status_usa_largura_total_para_titulo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    capturados: list[tuple[str, int]] = []
    orig_trunc = card_render.truncate_text

    def _spy_trunc(draw: Any, text: str, font: Any, max_width: int) -> str:
        capturados.append((text, max_width))
        return orig_trunc(draw, text, font, max_width)

    monkeypatch.setattr(card_mod, "truncate_text", _spy_trunc)
    titulo_longo = "DESCRICAO MUITO LONGA DE TESTE PARA TITULO DA FICHA"
    exc = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="T",
    )
    pagina_sem_status = card_mod.PaginaCard(
        exc=exc,
        resumo=ResumoAlerta(
            natureza="erro", verbo="CORRIGIR", assunto="Teste", totais="1 OB"
        ),
        rows=[{"OB": "100", "DESCRICAO": titulo_longo, "QTD": 5}],
        colunas=[
            ColunaEfetiva("OB", "OB", "id", None),
            ColunaEfetiva("DESCRICAO", "Descrição", "texto", None),
            ColunaEfetiva("QTD", "Qtd", "numero", None),
        ],
        specs=(),
        subtitulo="",
        rodape=("CP-01", "14/12/2026 08:00"),
        ficha=True,
    )
    card_mod.renderizar_pagina(pagina_sem_status, tmp_path / "sem_status.png")
    esperado_sem = card_render.scale_px(
        card_mod.CARD_W - 2 * card_mod.PAD - 2 * card_mod.FICHA_PAD - 8
    )
    assert any(titulo_longo in txt and mw == esperado_sem for txt, mw in capturados)

    capturados.clear()
    pagina_com_status = card_mod.PaginaCard(
        exc=exc,
        resumo=pagina_sem_status.resumo,
        rows=[{"OB": "100", "DESCRICAO": titulo_longo, "ST": "CRITICO"}],
        colunas=[
            ColunaEfetiva("OB", "OB", "id", None),
            ColunaEfetiva("DESCRICAO", "Descrição", "texto", None),
            ColunaEfetiva("ST", "Status", "status", None),
        ],
        specs=(),
        subtitulo="",
        rodape=("CP-01", "14/12/2026 08:00"),
        ficha=True,
    )
    card_mod.renderizar_pagina(pagina_com_status, tmp_path / "com_status.png")
    esperado_com = card_render.scale_px(card_mod.CARD_W - 2 * card_mod.PAD - 420)
    assert any(titulo_longo in txt and mw == esperado_com for txt, mw in capturados)
