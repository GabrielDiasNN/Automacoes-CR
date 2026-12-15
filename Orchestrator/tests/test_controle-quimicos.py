# pylint: disable=invalid-name
"""Smoke de contrato da automação oficial Controle de Químicos (CQ-11)."""

from pathlib import Path


def test_controle_quimicos_scaffold_contract_files_exist() -> None:
    root = Path(__file__).resolve().parents[2]
    automation_dir = root / "Controle de Quimicos"

    assert (automation_dir / "run.ps1").exists()
    assert (automation_dir / "run_controle_quimicos.py").exists()
    assert (automation_dir / "extract_cq.py").exists()
    assert (automation_dir / "format_message.py").exists()
    assert (automation_dir / "config.json").exists()
    assert (automation_dir / "whatsapp-config.json").exists()
    assert (automation_dir / "queries" / "controle_quimicos.sql").exists()
    assert (automation_dir / "automation.manifest.json").exists()
    assert (automation_dir / "README.md").exists()
    assert (automation_dir / "CONTEXT.md").exists()
    assert (root / "docs" / "runbooks" / "controle-quimicos-runbook.md").exists()
