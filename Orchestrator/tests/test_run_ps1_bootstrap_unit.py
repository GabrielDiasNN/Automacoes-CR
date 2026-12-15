"""Contratos de bootstrap das 8 automacoes com `run.ps1`.

Desde a 1.3.117 todo `run.ps1` e um shim: resolve o interpretador, chama o
runner Python da pasta e repassa o exit code. Lock, pre-flight, telemetria e
envio vivem no runner (sobre `lib/python/hub_runner.py`). Estes testes leem os
arquivos como texto e travam os contratos que a validacao em producao de
08/09/2026 encontrou quebrados (`CHANGELOG.md` [1.3.82]) e a padronizacao da
[1.3.110], agora no lugar onde cada contrato mora. O comportamento e coberto
pelos testes `test_run_<automacao>_unit.py`.
"""

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# (pasta, runner, chave do lock, codigos que nao sao falha)
AUTOMACOES = [
    ("Receitas Bloqueadas", "run_receitas_bloqueadas.py", "RB-01", "NAO_FALHA"),
    ("Montagem de Terceirizados", "run_montagem.py", "MT-02", "(0,)"),
    ("Receitas Emitidas", "run_receitas.py", "RE-03", "(0,)"),
    ("OBs Paradas Fase", "run_obs_paradas.py", "OBP-04", "NAO_FALHA"),
    ("OBs Fluxo Sem Tingimento", "run_ofst.py", "OFST-06", "CODIGOS_SEM_FALHA"),
    ("OBs Restricao Branco", "run_orb.py", "ORB-07", "CODIGOS_SEM_FALHA"),
    (
        "OBs Prioridade Carregamento",
        "run_obs_prioridade_carregamento.py",
        "OPC-08",
        "CODIGOS_SEM_FALHA",
    ),
    (
        "Mix Programacoes Tingimento",
        "run_mix_programacoes_tingimento.py",
        "MPT-09",
        "CODIGOS_SEM_FALHA",
    ),
    (
        "Montagem Segunda Qualidade",
        "run_montagem_segunda_qualidade.py",
        "MSQ-10",
        "CODIGOS_SEM_FALHA",
    ),
    (
        "Controle de Quimicos",
        "run_controle_quimicos.py",
        "CQ-11",
        "CODIGOS_SEM_FALHA",
    ),
]
_OBS_CARDS_RUNNERS = (
    "run_ofst.py",
    "run_orb.py",
    "run_obs_prioridade_carregamento.py",
    "run_montagem_segunda_qualidade.py",
    "run_controle_quimicos.py",
)
PASTAS = [a[0] for a in AUTOMACOES]
OBS_CARDS_MOTOR = REPO_ROOT / "lib" / "python" / "obs_cards_runner.py"


def _motor_cards() -> str:
    assert OBS_CARDS_MOTOR.exists(), "obs_cards_runner.py ausente"
    return OBS_CARDS_MOTOR.read_text(encoding="utf-8")


def _run_ps1(nome: str) -> str:
    caminho = REPO_ROOT / nome / "run.ps1"
    assert caminho.exists(), f"run.ps1 ausente em {nome}"
    return caminho.read_text(encoding="utf-8-sig")


def _runner(nome: str, arquivo: str) -> str:
    caminho = REPO_ROOT / nome / arquivo
    assert caminho.exists(), f"{arquivo} ausente em {nome}"
    return caminho.read_text(encoding="utf-8")


@pytest.mark.parametrize("automacao", PASTAS)
def test_run_ps1_resolve_o_venv_pela_funcao_compartilhada(automacao: str) -> None:
    """O interpretador nao pode ser derivado so de $projectRoot.

    O `.venv` vive na raiz do repositorio principal e nao e versionado, entao um
    worktree de agente nao tem copia propria. Hardcodear o venv em $projectRoot
    faz a execucao falhar em toda automacao rodada de um worktree, como em
    08/09/2026.
    """
    fonte = _run_ps1(automacao)

    assert "Resolve-HubPythonExe" in fonte
    assert '$projectRoot ".venv' not in fonte


@pytest.mark.parametrize(("automacao", "runner", "_lock", "_nf"), AUTOMACOES)
def test_shim_delega_ao_runner_e_repassa_o_exit_code(
    automacao: str, runner: str, _lock: str, _nf: str
) -> None:
    """O shim chama o runner e sai com o mesmo exit code.

    Lock, pre-flight, telemetria e envio ficam no runner: o shim nao pode voltar
    a te-los, senao o contrato passa a existir em dois lugares.
    """
    fonte = _run_ps1(automacao)

    assert f'"{runner}"' in fonte
    assert "Invoke-HubPythonRunner" in fonte
    assert "exit $exitCode" in fonte
    assert "& $pythonExe" not in fonte
    assert "--dry-run" in fonte
    assert "Enter-AutomationLock" not in fonte
    assert "Register-ExecutionTelemetry" not in fonte
    assert '-match "Processo finalizado"' not in fonte


@pytest.mark.parametrize("automacao", PASTAS)
def test_shim_valida_o_python_antes_de_delegar(automacao: str) -> None:
    """Interpretador ausente sai com 9 (codigo de pre-flight), nunca com sucesso.

    Antes, o RB-01 tratava Python ausente como `exit 2` (sucesso).
    """
    fonte = _run_ps1(automacao)

    assert re.search(r"Test-Path\s+-LiteralPath\s+\$pythonExe", fonte)
    assert "exit 9" in fonte


@pytest.mark.parametrize(("automacao", "runner", "_lock", "_nf"), AUTOMACOES)
def test_runner_fecha_a_telemetria_em_todo_ponto_de_saida(
    automacao: str, runner: str, _lock: str, _nf: str
) -> None:
    """Toda saida passa por _encerrar, que devolve hr.finish.

    hr.finish fecha o execution.end e a telemetria (o equivalente de
    Exit-WithCode). Sem isso a execucao fica RUNNING no Orchestrator e passa a
    rejeitar a telemetria dos ciclos seguintes (caso do MT-02 em 08/09/2026).
    """
    fonte = _runner(automacao, runner)
    assert "sys.exit(main())" in fonte

    alvo = _motor_cards() if runner in _OBS_CARDS_RUNNERS else fonte
    chamadas = alvo.count("hr.finish(")
    assert chamadas == alvo.count("return hr.finish("), "hr.finish sempre com return"
    assert 1 <= chamadas <= 2


@pytest.mark.parametrize(("automacao", "runner", "lock", "_nf"), AUTOMACOES)
def test_runner_adquire_o_lock_global_pela_chave_da_automacao(
    automacao: str, runner: str, lock: str, _nf: str
) -> None:
    """O lock e o mutex nomeado da automacao, o mesmo de Enter-AutomationLock."""
    fonte = _runner(automacao, runner)

    assert f'CHAVE_LOCK: Final[str] = "{lock}"' in fonte
    if runner in _OBS_CARDS_RUNNERS:
        assert "obs_cards_runner" in fonte
        assert "hr.AutomationMutex(chave_lock" in _motor_cards()
    else:
        assert "hr.AutomationMutex(CHAVE_LOCK" in fonte


@pytest.mark.parametrize(("automacao", "runner", "_lock", "nao_falha"), AUTOMACOES)
def test_runner_declara_os_codigos_de_nao_falha_num_lugar_so(
    automacao: str, runner: str, _lock: str, nao_falha: str
) -> None:
    """Os codigos que nao sao falha vem de uma constante, como o $NonFailureCodes."""
    fonte = _runner(automacao, runner)

    if runner in _OBS_CARDS_RUNNERS:
        assert f"{nao_falha}: Final[tuple[int, ...]]" in fonte
        assert "non_failure_codes=CODIGOS_SEM_FALHA" in _motor_cards()
    else:
        assert f"non_failure_codes={nao_falha}" in fonte


@pytest.mark.parametrize(("automacao", "runner", "_lock", "_nf"), AUTOMACOES)
def test_runner_valida_o_python_no_preflight_e_rotaciona_o_log(
    automacao: str, runner: str, _lock: str, _nf: str
) -> None:
    """O pre-flight confere o interpretador e o log tem retencao de 15 dias."""
    fonte = _runner(automacao, runner)
    assert "RETENCAO_LOG_DIAS: Final[int] =" in fonte

    if runner in _OBS_CARDS_RUNNERS:
        motor = _motor_cards()
        assert "Path(sys.executable)" in motor
        assert "hr.rotate_log(" in motor
        hub = (REPO_ROOT / "lib" / "python" / "hub_runner.py").read_text(
            encoding="utf-8"
        )
        assert "RETENCAO_LOG_DIAS_PADRAO: Final[int] = 15" in hub
    else:
        assert "Path(sys.executable)" in fonte
        assert "RETENCAO_LOG_DIAS: Final[int] = 15" in fonte
        assert "hr.rotate_log(" in fonte


@pytest.mark.parametrize(
    ("automacao", "runner"),
    [
        ("OBs Paradas Fase", "run_obs_paradas.py"),
        ("OBs Fluxo Sem Tingimento", "run_ofst.py"),
        ("OBs Restricao Branco", "run_orb.py"),
        ("OBs Prioridade Carregamento", "run_obs_prioridade_carregamento.py"),
        ("Montagem Segunda Qualidade", "run_montagem_segunda_qualidade.py"),
        ("Controle de Quimicos", "run_controle_quimicos.py"),
    ],
)
def test_runners_whatsapp_gravam_o_lote_pelo_helper_compartilhado(
    automacao: str, runner: str
) -> None:
    """O lote passa por hub_whatsapp, que grava sempre uma lista JSON."""
    fonte = _runner(automacao, runner)

    if runner == "run_obs_paradas.py":
        assert "hub_whatsapp" in fonte
    else:
        # Lote 2: ORB/OFST/OPC/MSQ/CQ delegam ao obs_cards_runner e nao limpam chrome.exe antes do Oracle.
        assert "obs_cards_runner" in fonte
        motor = _motor_cards()
        assert "hub_whatsapp" in motor
        assert "chrome.exe" not in motor


@pytest.mark.parametrize(
    ("automacao", "runner"),
    [
        ("OBs Restricao Branco", "run_orb.py"),
        ("OBs Fluxo Sem Tingimento", "run_ofst.py"),
        ("OBs Prioridade Carregamento", "run_obs_prioridade_carregamento.py"),
        ("Montagem Segunda Qualidade", "run_montagem_segunda_qualidade.py"),
        ("Controle de Quimicos", "run_controle_quimicos.py"),
    ],
)
def test_orb_e_ofst_so_reportam_record_counts_de_result_fresco(
    automacao: str, runner: str
) -> None:
    """Como o $HasFreshResult: record_counts so sai de um result desta execucao."""
    fonte = _runner(automacao, runner)
    assert "ocr.executar" in fonte and "ocr.rodar_cli" in fonte

    motor = _motor_cards()
    assert "resultado_fresco: bool = False" in motor
    assert "sessao.resultado_fresco = True" in motor
    assert "if sessao.resultado_fresco else None" in motor


TEMPLATE_DIR = REPO_ROOT / "_Template"


def test_template_shim_segue_o_contrato_do_run_ps1_de_automacao() -> None:
    """O _Template/run.ps1 e um shim como os seis: delega ao runner Python da pasta.

    O scaffold troca TEMPLATE_RUNNER pelo nome run_<id>.py; o shim nao pode voltar a
    importar a pilha Lib-* nem a tomar lock ou telemetria.
    """
    fonte = (TEMPLATE_DIR / "run.ps1").read_text(encoding="utf-8-sig")

    assert "Resolve-HubPythonExe" in fonte
    assert 'Join-Path $ScriptDir "TEMPLATE_RUNNER"' in fonte
    assert "exit 9" in fonte
    assert "Invoke-HubPythonRunner" in fonte
    assert "exit $exitCode" in fonte
    assert "& $pythonExe" not in fonte
    assert "--dry-run" in fonte
    assert "Enter-AutomationLock" not in fonte
    assert "Register-ExecutionTelemetry" not in fonte
    assert "Lib-Logging" not in fonte


def test_template_runner_usa_o_hub_runner_e_fecha_a_execucao() -> None:
    """O runner do template usa o mesmo contrato que os runners de dominio."""
    fonte = (TEMPLATE_DIR / "run_template.py").read_text(encoding="utf-8")

    assert "hub_runner" in fonte
    assert 'CHAVE_LOCK: Final[str] = "TEMPLATE_SLUG"' in fonte
    assert "hr.AutomationMutex(" in fonte
    assert "CHAVE_LOCK, on_warning=" in fonte
    assert "non_failure_codes=(0, hr.EXIT_IDEMPOTENTE)" in fonte
    assert fonte.count("hr.finish(") == fonte.count("return hr.finish(")
    assert "sys.exit(main())" in fonte


def test_template_runner_compila() -> None:
    """py_compile do runner do template: erro de sintaxe falha antes de qualquer scaffold."""
    fonte = (TEMPLATE_DIR / "run_template.py").read_text(encoding="utf-8")

    compile(fonte, str(TEMPLATE_DIR / "run_template.py"), "exec")


@pytest.mark.skipif(
    sys.platform != "win32", reason="AutomationMutex usa o mutex nomeado do Windows"
)
def test_template_runner_dry_run_sai_com_zero(tmp_path: Path) -> None:
    """Roda o runner do template em --dry-run numa copia temporaria, sem Oracle nem rede.

    A copia reproduz o layout (_Template/ e lib/python/ irmaos), entao Logs/ e o
    .env ficam fora do repositorio. Sem .env, nao ha telemetria nem chamada ao
    Orchestrator.
    """
    destino = tmp_path / "_Template"
    destino.mkdir()
    shutil.copy2(TEMPLATE_DIR / "run_template.py", destino / "run_template.py")
    shutil.copytree(
        REPO_ROOT / "lib" / "python",
        tmp_path / "lib" / "python",
        ignore=shutil.ignore_patterns("__pycache__"),
    )

    resultado = subprocess.run(
        [sys.executable, str(destino / "run_template.py"), "--dry-run"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=120,
        check=False,
    )

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr
    assert "[DRY-RUN]" in resultado.stdout
    logs = list((destino / "Logs").glob("*.jsonl"))
    assert logs, "o runner deve gravar o log"
    assert (
        not logs[0].read_bytes().startswith(b"\xef\xbb\xbf")
    ), "log jsonl nao pode ter BOM"
