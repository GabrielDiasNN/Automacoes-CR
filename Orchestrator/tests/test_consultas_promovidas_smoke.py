"""Smoke tests de contrato das consultas promovidas em ``Consultas Promovidas/``."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from apscheduler.triggers.cron import CronTrigger
from promovidas.config import carregar_config
from promovidas.extracao import validar_sql_somente_leitura

_REPO_ROOT = Path(__file__).resolve().parents[2]

_SLUGS = (
    "rama-risco-atraso",
    "rama-pulmao-autonomia",
    "gargalo-receitas-tingimento",
    "quimicos-ruptura-compra",
    "qualidade-separacao-montagem",
    "qualidade-pecas-restricao-montagem",
    "fila-maquina-tingimento",
    "sincronismo-malha-ribana",
    "sentinela-preco-zero-pedidos",
    "quimicos-atributo-4",
)

_COR_HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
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


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_consulta_promovida_painel_e_cor_header_validos(slug: str) -> None:
    cfg = carregar_config(_REPO_ROOT / "Consultas Promovidas" / slug / "promocao.json")
    assert len(cfg.painel.colunas) > 0, f"{slug}: painel.colunas vazio"
    assert cfg.excecao is not None, f"{slug}: excecao ausente"
    assert cfg.excecao.cor_header is not None, f"{slug}: cor_header ausente"
    assert _COR_HEX_RE.fullmatch(
        cfg.excecao.cor_header
    ), f"{slug}: cor_header invalido ({cfg.excecao.cor_header})"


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
