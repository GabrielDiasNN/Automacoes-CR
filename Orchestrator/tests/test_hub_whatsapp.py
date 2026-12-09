"""Testes unitarios do contrato de reply/send_result em lib/python/hub_whatsapp.py."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import hub_runner as hr
import hub_whatsapp as hw
import pytest


@dataclass
class _ExecutorCaptura:
    """Executor duble que registra os comandos recebidos e devolve codigo configurado."""

    codigo: int = 0
    comandos: list[hw.ComandoWhatsApp] = field(default_factory=list)

    def __call__(
        self, comando: hw.ComandoWhatsApp, encaminhar: hw.EncaminharLinha
    ) -> int:
        del encaminhar
        self.comandos.append(comando)
        return self.codigo


def _contexto(tmp_path: Path) -> hr.HubRunContext:
    return hr.create_run_context(
        hr.AutomationSpec(
            automacao="Teste Reply WhatsApp",
            slug="teste_reply_whatsapp",
            trace_slug="trw",
            log_dir=tmp_path / "Logs",
        ),
        exec_id="EXEC_REPLY",
        project_root=tmp_path,
    )


def test_send_whatsapp_passa_quoted_message_id_e_send_result_file(
    tmp_path: Path,
) -> None:
    ctx = _contexto(tmp_path)
    executor = _ExecutorCaptura(codigo=0)
    result_path = tmp_path / "send_result.json"

    codigo = hw.send_whatsapp(
        ctx,
        script=tmp_path / "Send-WhatsApp.ps1",
        work_dir=tmp_path,
        client_id="hub-global",
        phone="120363@g.us",
        quoted_message_id="  true_120363@g.us_ORIG1  ",
        send_result_file=result_path,
        executor=executor,
    )

    assert codigo == 0
    argv = list(executor.comandos[0].argv)
    idx_q = argv.index("-QuotedMessageId")
    assert argv[idx_q + 1] == "true_120363@g.us_ORIG1"
    idx_r = argv.index("-SendResultFile")
    assert argv[idx_r + 1] == str(result_path)


def test_send_whatsapp_omite_quoted_e_send_result_quando_none_ou_vazios(
    tmp_path: Path,
) -> None:
    ctx = _contexto(tmp_path)
    executor = _ExecutorCaptura(codigo=0)

    codigo = hw.send_whatsapp(
        ctx,
        script=tmp_path / "Send-WhatsApp.ps1",
        work_dir=tmp_path,
        quoted_message_id="   ",
        send_result_file=None,
        executor=executor,
    )

    assert codigo == 0
    argv = executor.comandos[0].argv
    assert "-QuotedMessageId" not in argv
    assert "-SendResultFile" not in argv


def test_read_whatsapp_send_result_valido_com_e_sem_bom(tmp_path: Path) -> None:
    caminho = tmp_path / "send_result.json"
    caminho.write_text(
        '{"ok": true, "message_id": "true_120363@g.us_NEW1", '
        '"quoted_message_id": "true_120363@g.us_OLD1", "fallback_without_quote": false}',
        encoding="utf-8",
    )
    assert hw.read_whatsapp_send_result(caminho) == {
        "ok": True,
        "message_id": "true_120363@g.us_NEW1",
        "quoted_message_id": "true_120363@g.us_OLD1",
        "fallback_without_quote": False,
    }

    caminho_bom = tmp_path / "send_result_bom.json"
    caminho_bom.write_bytes(
        b"\xef\xbb\xbf"
        b'{"ok": true, "message_id": "m2", "quoted_message_id": null, "fallback_without_quote": true}'
    )
    assert hw.read_whatsapp_send_result(caminho_bom) == {
        "ok": True,
        "message_id": "m2",
        "quoted_message_id": None,
        "fallback_without_quote": True,
    }


def test_read_whatsapp_send_result_ausente_ou_invalido_devolve_none(
    tmp_path: Path,
) -> None:
    assert hw.read_whatsapp_send_result(tmp_path / "inexistente.json") is None
    assert hw.read_whatsapp_send_result(tmp_path) is None

    vazio = tmp_path / "vazio.json"
    vazio.write_text("   ", encoding="utf-8")
    assert hw.read_whatsapp_send_result(vazio) is None

    malformado = tmp_path / "malformado.json"
    malformado.write_text("{json invalido", encoding="utf-8")
    assert hw.read_whatsapp_send_result(malformado) is None

    lista = tmp_path / "lista.json"
    lista.write_text("[]", encoding="utf-8")
    assert hw.read_whatsapp_send_result(lista) is None

    sem_ok = tmp_path / "sem_ok.json"
    sem_ok.write_text('{"message_id": "m1"}', encoding="utf-8")
    assert hw.read_whatsapp_send_result(sem_ok) is None

    tipo_errado = tmp_path / "tipo_errado.json"
    tipo_errado.write_text(
        '{"ok": true, "message_id": 123, "fallback_without_quote": false}',
        encoding="utf-8",
    )
    assert hw.read_whatsapp_send_result(tipo_errado) is None

    fallback_invalido = tmp_path / "fallback_invalido.json"
    fallback_invalido.write_text(
        '{"ok": true, "message_id": "m1", "fallback_without_quote": "nao"}',
        encoding="utf-8",
    )
    assert hw.read_whatsapp_send_result(fallback_invalido) is None

    bytes_invalidos = tmp_path / "bytes.json"
    bytes_invalidos.write_bytes(b"\xff\xfe\x00")
    assert hw.read_whatsapp_send_result(bytes_invalidos) is None

    skipped_invalido = tmp_path / "skipped_invalido.json"
    skipped_invalido.write_text('{"ok": true, "skipped_reason": 123}', encoding="utf-8")
    assert hw.read_whatsapp_send_result(skipped_invalido) is None


def test_read_whatsapp_send_result_inclui_skipped_reason_quando_presente(
    tmp_path: Path,
) -> None:
    caminho = tmp_path / "send_result_nolid.json"
    caminho.write_text('{"ok": true, "skipped_reason": "no_lid"}', encoding="utf-8")
    assert hw.read_whatsapp_send_result(caminho) == {
        "ok": True,
        "message_id": None,
        "quoted_message_id": None,
        "fallback_without_quote": False,
        "skipped_reason": "no_lid",
    }


def test_send_whatsapp_remove_credenciais_sensiveis_do_ambiente(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    valor_ficticio = "ficticio-" + "nao-vazar"
    monkeypatch.setenv("ORACLE_READONLY_PASSWORD", valor_ficticio)
    monkeypatch.setenv("ORCHESTRATOR_API_KEY", valor_ficticio)
    monkeypatch.setenv("GITHUB_PERSONAL_ACCESS_TOKEN", valor_ficticio)
    monkeypatch.setenv("WHATSAPP_AUTH_PATH", str(tmp_path / "auth"))

    ctx = _contexto(tmp_path)
    executor = _ExecutorCaptura(codigo=0)
    codigo = hw.send_whatsapp(
        ctx,
        script=tmp_path / "Send-WhatsApp.ps1",
        work_dir=tmp_path,
        executor=executor,
    )

    assert codigo == 0
    env = executor.comandos[0].ambiente
    assert "ORACLE_READONLY_PASSWORD" not in env
    assert "ORCHESTRATOR_API_KEY" not in env
    assert "GITHUB_PERSONAL_ACCESS_TOKEN" not in env
    assert env["WHATSAPP_AUTH_PATH"] == str(tmp_path / "auth")
    assert env["HUB_LOG_STRUCTURED"] == "1"


def test_leitor_fluxo_continua_drenando_quando_encaminhar_falha(
    tmp_path: Path,
) -> None:
    codigo_filho = "import sys; [print(f'linha-{i}') for i in range(20)]; sys.exit(0)"
    comando = hw.ComandoWhatsApp(
        argv=(sys.executable, "-c", codigo_filho),
        work_dir=tmp_path,
        ambiente=dict(os.environ),
    )
    recebidas: list[str] = []

    def encaminhar_instavel(linha: str, _nivel: str) -> None:
        if linha == "linha-0":
            raise RuntimeError("falha simulada no encaminhamento")
        recebidas.append(linha)

    codigo = hw.executar_send_whatsapp(comando, encaminhar_instavel)
    assert codigo == 0
    assert len(recebidas) == 19
    assert "linha-19" in recebidas


def test_absolutizar_ignora_ponto_ponto_na_raiz_da_unidade() -> None:
    # pylint: disable=protected-access
    assert hw._absolutizar("C:\\..\\..\\whats", "C:\\base") == "C:\\whats"
    assert hw._absolutizar("C:\\a\\..\\..\\b", "C:\\base") == "C:\\b"


def test_resolve_whatsapp_target_case_insensitive_e_fallback_contact_id_em_branco(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    origem = tmp_path / "whatsapp-config.json"
    assert (
        hw.resolve_whatsapp_target(
            {"CONTACTID": "   ", "ContactPhone": "5511999999999"},
            origem,
        )
        == "5511999999999"
    )
    monkeypatch.setenv("HUB_WA_CASE_TARGET", "120363@g.us")
    assert (
        hw.resolve_whatsapp_target(
            {"contactidenv": "HUB_WA_CASE_TARGET", "contactId": "placeholder"},
            origem,
        )
        == "120363@g.us"
    )
