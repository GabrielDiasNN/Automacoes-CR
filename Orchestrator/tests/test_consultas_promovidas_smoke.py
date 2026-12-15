"""Smoke tests de contrato das consultas promovidas em ``Consultas Promovidas/``."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from apscheduler.triggers.cron import CronTrigger
from promovidas.config import carregar_config
from promovidas.extracao import validar_sql_somente_leitura

_REPO_ROOT = Path(__file__).resolve().parents[2]

_SLUGS = (
    "rama-risco-atraso",
    "rama-pulmao-autonomia",
    "gargalo-receitas-tingimento",
    "qualidade-separacao-montagem",
    "qualidade-pecas-restricao-montagem",
    "fila-maquina-tingimento",
    "sincronismo-malha-ribana",
    "sentinela-preco-zero-pedidos",
    "quimicos-atributo-4",
)

_PLACEHOLDER_RE = re.compile(r"\{([A-Z0-9_]+)(?:\|[a-z_]+)?\}")
_SQL_COMMENT_OR_STR_RE = re.compile(
    r"('(?:''|[^'])*')|(/\*.*?\*/)|(--[^\r\n]*)",
    flags=re.DOTALL,
)
_VIEW_VW_RE = re.compile(r"\bVW_[A-Z0-9_]+\b", flags=re.IGNORECASE)


def _remover_comentarios_sql(sql: str) -> str:
    """Remove comentarios `--` e `/* ... */` preservando literais string."""
    return _SQL_COMMENT_OR_STR_RE.sub(
        lambda m: m.group(1) if m.group(1) is not None else " ",
        sql,
    )


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_artefatos_obrigatorios_existem(slug: str) -> None:
    root = _REPO_ROOT
    pasta = root / "Consultas Promovidas" / slug

    assert (pasta / "run.ps1").is_file()
    assert (pasta / "promocao.json").is_file()
    assert (pasta / "consulta.sql").is_file()
    assert (pasta / "automation.manifest.json").is_file()
    assert (pasta / "README.md").is_file()
    assert (pasta / "CONTEXT.md").is_file()
    assert (root / "docs" / "runbooks" / f"{slug}-runbook.md").is_file()

    cfg = carregar_config(pasta / "promocao.json")
    assert cfg.slug == slug
    assert cfg.modo == "sombra"
    assert (pasta / cfg.consulta).is_file()


def _colunas_referenciadas(cfg: Any) -> set[str]:
    exc = cfg.excecao
    cols = {c.col for c in exc.colunas_card}
    cols |= {r.coluna for r in exc.severidade}
    cols |= {o.coluna for o in exc.ordenar_por}
    cols |= {k.agg.split(":", 1)[1] for k in exc.kpis_card if ":" in k.agg}
    cols |= set(_PLACEHOLDER_RE.findall(exc.legenda_destaque or ""))
    if exc.sublinha_coluna:
        cols.add(exc.sublinha_coluna)
    return cols


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_card_declarado_e_coerente_com_sql(slug: str) -> None:
    """Card do grupo de alertas (12/12/2026): natureza, verbo, sigla e colunas tipadas."""
    pasta = _REPO_ROOT / "Consultas Promovidas" / slug
    cfg = carregar_config(pasta / "promocao.json")
    manifesto = json.loads(
        (pasta / "automation.manifest.json").read_text(encoding="utf-8-sig")
    )
    assert len(cfg.painel.colunas) > 0, f"{slug}: painel.colunas vazio"
    assert cfg.excecao is not None, f"{slug}: excecao ausente"
    assert cfg.sigla == manifesto["id"], f"{slug}: sigla difere do manifesto"
    assert cfg.excecao.natureza in {"erro", "prazo", "acao"}
    assert cfg.excecao.verbo != "ALERTA", f"{slug}: verbo não declarado"
    if cfg.modo == "sombra":
        assert (
            cfg.excecao.setor_destino
        ), f"{slug}: setor_destino ausente (selo de sombra)"
    assert all(c.tipo != "auto" for c in cfg.excecao.colunas_card), slug
    sql = _remover_comentarios_sql(
        (pasta / cfg.consulta).read_text(encoding="utf-8-sig")
    ).upper()
    ausentes = sorted(
        c for c in _colunas_referenciadas(cfg) if not re.search(rf"\b{c}\b", sql)
    )
    assert not ausentes, f"{slug}: colunas do card fora da consulta: {ausentes}"


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_sql_somente_leitura(slug: str) -> None:
    sql = (_REPO_ROOT / "Consultas Promovidas" / slug / "consulta.sql").read_text(
        encoding="utf-8-sig"
    )
    validar_sql_somente_leitura(_REPO_ROOT, sql)


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_sql_sem_views_vw(slug: str) -> None:
    sql = (_REPO_ROOT / "Consultas Promovidas" / slug / "consulta.sql").read_text(
        encoding="utf-8-sig"
    )
    sql_executavel = _remover_comentarios_sql(sql)
    views = sorted(set(_VIEW_VW_RE.findall(sql_executavel)))
    assert not views, f"{slug}: SQL executavel referencia views proibidas: {views}"


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_cron_apscheduler_e_sem_vixie_dow(slug: str) -> None:
    manifest = json.loads(
        (
            _REPO_ROOT / "Consultas Promovidas" / slug / "automation.manifest.json"
        ).read_text(encoding="utf-8-sig")
    )
    schedule = json.loads(manifest["schedule"])
    exprs = schedule["cron_expression"]
    assert isinstance(exprs, list) and exprs
    tz = schedule.get("timezone", "America/Sao_Paulo")
    summary = str(manifest["schedule_summary"])

    for expr in exprs:
        CronTrigger.from_crontab(expr, timezone=tz)
        parts = expr.split()
        assert len(parts) == 5
        dow = parts[4]
        if "Seg-Sex" in summary or "Seg-Sab" in summary:
            assert dow not in {
                "1-5",
                "1-6",
                "6",
            }, f"{slug}: dow '{dow}' usa convencao Vixie para '{summary}'"


@pytest.mark.unitario
def test_consultas_promovidas_minutos_escalonados_distintos() -> None:
    donos_por_minuto: dict[int, list[str]] = {}

    for slug in _SLUGS:
        manifest = json.loads(
            (
                _REPO_ROOT / "Consultas Promovidas" / slug / "automation.manifest.json"
            ).read_text(encoding="utf-8-sig")
        )
        schedule = json.loads(manifest["schedule"])
        for expr in schedule["cron_expression"]:
            minuto_campo = expr.split()[0]
            assert minuto_campo.isdigit(), f"{slug}: minuto deve ser fixo ({expr})"
            minuto = int(minuto_campo)
            donos_por_minuto.setdefault(minuto, []).append(slug)

    colisoes = {
        minuto: sorted(set(slugs))
        for minuto, slugs in donos_por_minuto.items()
        if len(set(slugs)) > 1
    }
    assert not colisoes, f"Colisoes de minuto entre consultas: {colisoes}"
    assert len(donos_por_minuto) == len(_SLUGS)
