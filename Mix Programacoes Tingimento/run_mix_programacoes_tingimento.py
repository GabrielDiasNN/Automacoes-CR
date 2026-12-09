"""Runner Python da automação Mix Programações Tingimento (MPT-09).

Orquestra pre-flight, lock global ``MPT-09``, verificação de idempotência semanal
e por item/conteúdo em ``mpt_state.json``, extração Oracle (3 tentativas),
renderização do card PNG 2x (``light`` sem zebra ou ``dark``) e envio único via
WhatsApp com citação (quote) da semana anterior para o mesmo grupo/chat.

Uso:
    ``python run_mix_programacoes_tingimento.py [ExecId] [--dry-run] [--force]``
    ``[--week YYYY-WNN] [--preview-both]``
"""

# pylint: disable=import-error,wrong-import-position
from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Final

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent
sys.path.insert(0, str(ROOT_DIR / "lib" / "python"))
sys.path.insert(0, str(SCRIPT_DIR))

import hub_runner as hr  # noqa: E402
import hub_whatsapp as hw  # noqa: E402
from automation_log import ensure_utf8_streams  # noqa: E402
from mpt.card import build_card_image  # noqa: E402
from mpt.config import MptConfig  # noqa: E402
from mpt.rules import (  # noqa: E402
    FluxoRow,
    MixSummary,
    OrigemProgramacao,
    ProcessoRow,
    ProgramacaoItem,
    WeekWindow,
    build_mix_summary,
    compute_summary_hash,
    deduplicate_rows,
    item_key,
    resolve_iso_week_window,
    resolve_programacao,
    safe_nonneg_float,
)
from mpt.state import (  # noqa: E402
    filter_unsent_items,
    get_quoted_message_id,
    is_duplicate_content,
    load_state,
    record_sent,
    save_state_atomic,
    should_skip_week,
)

AUTOMACAO: Final[str] = "Mix Programacoes Tingimento"
CHAVE_LOCK: Final[str] = "MPT-09"
SLUG_LOG: Final[str] = "Mpt"
SLUG_TRACE: Final[str] = "mpt"
RETENCAO_LOG_DIAS: Final[int] = 15

EXIT_ERRO_FATAL_PREFLIGHT: Final[int] = 1
EXIT_NADA_A_NOTIFICAR: Final[int] = 2
EXIT_FALHA_EXTRACAO: Final[int] = 3
EXIT_FALHA_ORQUESTRACAO: Final[int] = 4
EXIT_REAUTENTICACAO: Final[int] = 21
EXIT_ADIADO: Final[int] = 22
CODIGOS_SEM_FALHA: Final[tuple[int, ...]] = (
    0,
    EXIT_NADA_A_NOTIFICAR,
    EXIT_ADIADO,
)


@dataclass(frozen=True)
class MptPaths:  # pylint: disable=too-many-instance-attributes
    """Caminhos operacionais da automação MPT-09."""

    pasta: Path
    extract_py: Path
    sql_file: Path
    config_mpt: Path
    config_wa: Path
    send_wa: Path
    estado: Path
    resultado: Path
    mensagem: Path
    card: Path
    preview_dark: Path
    preview_light: Path
    send_result: Path

    @classmethod
    def from_dir(cls, pasta: Path, raiz: Path = ROOT_DIR) -> MptPaths:
        """Constrói os caminhos padrão a partir da pasta da automação e da raiz."""
        return cls(
            pasta=pasta,
            extract_py=pasta / "extract_mpt.py",
            sql_file=pasta / "queries" / "mix_programacoes.sql",
            config_mpt=pasta / "config.json",
            config_wa=pasta / "whatsapp-config.json",
            send_wa=raiz / "lib" / "Send-WhatsApp.ps1",
            estado=pasta / "mpt_state.json",
            resultado=pasta / "mpt_result.json",
            mensagem=pasta / "message.txt",
            card=pasta / "card.png",
            preview_dark=pasta / "card_preview_dark.png",
            preview_light=pasta / "card_preview_light.png",
            send_result=pasta / "send_result.json",
        )


@dataclass(frozen=True)
class RunOptions:
    """Opções de execução da linha de comando."""

    dry_run: bool = False
    force: bool = False
    week: str | None = None
    preview_both: bool = False


@dataclass(frozen=True)
class _FilterTarget:
    window: WeekWindow
    state: dict[str, Any]
    chat_id: str


@dataclass(frozen=True)
class _DispatchInput:  # pylint: disable=too-many-instance-attributes
    summary: MixSummary
    config_wa: dict[str, Any]
    chat_id: str
    state: dict[str, Any]
    dry_run: bool
    content_hash: str
    sent_items_week: dict[str, dict[str, Any]]


def mascarar_destino(valor: str) -> str:
    """Mascara JID/telefone no log deixando visíveis apenas os 4 últimos caracteres."""
    return "***" + valor[-4:] if len(valor) > 4 else "***"


def _preflight_paths(paths: MptPaths) -> tuple[Path, ...]:
    return (
        Path(sys.executable),
        paths.extract_py,
        paths.sql_file,
        paths.config_mpt,
        paths.config_wa,
    )


def _carregar_configs(
    ctx: hr.HubRunContext,
    paths: MptPaths,
) -> tuple[MptConfig, dict[str, Any], str] | None:
    try:
        cfg = MptConfig.from_file(paths.config_mpt)
        config_wa = hw.read_whatsapp_config(paths.config_wa)
        chat_id = hw.resolve_whatsapp_target(config_wa.get("target"), paths.config_wa)
    except (OSError, ValueError) as exc:
        hr.log(ctx, f"Pre-flight config falhou: {exc}", "ERRO", step="preflight")
        return None
    return cfg, config_wa, chat_id


def _executar_preflight(
    ctx: hr.HubRunContext,
    paths: MptPaths,
) -> tuple[int | None, MptConfig | None, dict[str, Any] | None, str]:
    hr.start_step(ctx, "preflight", mensagem="Oracle, Python, config e WhatsApp")
    oracle = hr.oracle_preflight_from_env()
    files_ok = hr.run_preflight(ctx, _preflight_paths(paths), oracle)
    loaded = _carregar_configs(ctx, paths) if files_ok else None
    ok = files_ok and loaded is not None
    if ok and loaded is not None:
        hr.complete_step(ctx, ok=True)
        cfg, config_wa, chat_id = loaded
        return None, cfg, config_wa, chat_id

    code = hr.oracle_preflight_exit_code(
        oracle,
        outros_checks=lambda: (
            hr.run_preflight(ctx, _preflight_paths(paths))
            and _carregar_configs(ctx, paths) is not None
        ),
    )
    hr.complete_step(ctx, ok=False)
    return code, None, None, ""


def _parse_programacoes(
    items: Sequence[dict[str, Any]],
    default_origem: OrigemProgramacao | None = None,
) -> tuple[ProgramacaoItem, ...]:
    parsed: list[ProgramacaoItem] = []
    for i in items:
        raw_orig = str(i.get("origem") or default_origem or "MATRIZ").strip().upper()
        origem: OrigemProgramacao = "CLIENTES" if raw_orig == "CLIENTES" else "MATRIZ"
        parsed.append(
            ProgramacaoItem(
                programacao=str(i["programacao"]),
                data_emissao=date.fromisoformat(str(i["data_emissao"])),
                data_emissao_str=str(i["data_emissao_str"]),
                kg=float(i.get("kg", 0.0)),
                origem=origem,
            )
        )
    return tuple(parsed)


def _summary_from_result_json(raw: dict[str, Any]) -> MixSummary:
    w_raw = raw["week"]
    window = WeekWindow(
        iso_year=int(w_raw["iso_year"]),
        iso_week=int(w_raw["iso_week"]),
        week_key=str(w_raw["week_key"]),
        start_date=date.fromisoformat(str(w_raw["start_date"])),
        end_date=date.fromisoformat(str(w_raw["end_date"])),
        end_exclusive_date=date.fromisoformat(str(w_raw["end_exclusive_date"])),
        period_label=str(w_raw["period_label"]),
    )
    fluxos = tuple(
        FluxoRow(label=str(i["label"]), kg=float(i["kg"]), pct=float(i["pct"]))
        for i in raw.get("fluxos", [])
    )
    processos = tuple(
        ProcessoRow(label=str(i["label"]), kg=float(i["kg"]), pct=float(i["pct"]))
        for i in raw.get("processos", [])
    )
    programacoes = _parse_programacoes(raw.get("programacoes", []))
    raw_matriz = raw.get("programacoes_matriz")
    raw_clientes = raw.get("programacoes_clientes")
    programacoes_matriz = (
        _parse_programacoes(raw_matriz, "MATRIZ")
        if isinstance(raw_matriz, list)
        else tuple(p for p in programacoes if p.origem == "MATRIZ")
    )
    programacoes_clientes = (
        _parse_programacoes(raw_clientes, "CLIENTES")
        if isinstance(raw_clientes, list)
        else tuple(p for p in programacoes if p.origem == "CLIENTES")
    )
    total_matriz_kg = float(
        raw.get("total_matriz_kg", sum(p.kg for p in programacoes_matriz))
    )
    total_clientes_kg = float(
        raw.get("total_clientes_kg", sum(p.kg for p in programacoes_clientes))
    )
    return MixSummary(
        window=window,
        total_kg=float(raw.get("total_kg", 0.0)),
        total_registros=int(raw.get("total_registros", 0)),
        total_programacoes=int(raw.get("total_programacoes", len(programacoes))),
        fluxos=fluxos,
        processos=processos,
        programacoes=programacoes,
        programacoes_matriz=programacoes_matriz,
        programacoes_clientes=programacoes_clientes,
        total_matriz_kg=total_matriz_kg,
        total_clientes_kg=total_clientes_kg,
        caption=str(raw.get("caption") or f"*MIX SEMANA {window.iso_week:02d}*"),
        duplicated_items_dropped=int(raw.get("duplicated_items_dropped", 0)),
    )


def _build_sent_items_week(
    rows: Sequence[Mapping[str, Any]],
    week_key: str,
) -> dict[str, dict[str, Any]]:
    unique_rows, _ = deduplicate_rows(rows)
    sent: dict[str, dict[str, Any]] = {}
    for row in unique_rows:
        key = item_key(row)
        if key is None:
            continue
        sent[key] = {
            "week": week_key,
            "kg": round(safe_nonneg_float(row.get("QTDEPADRAO")), 4),
            "programacao": resolve_programacao(row),
        }
    return sent


def _limpar_artefatos_execucao(paths: MptPaths, *, preview_both: bool = False) -> None:
    alvos: list[Path] = [
        paths.resultado,
        paths.mensagem,
        paths.card,
        paths.send_result,
    ]
    if preview_both:
        alvos.extend((paths.preview_dark, paths.preview_light))
    for arquivo in alvos:
        hr.remove_quietly(arquivo)


def _atualizar_record_counts(
    result_path: Path,
    *,
    validated: int | None = None,
    qualified: int | None = None,
    notified: int | None = None,
) -> None:
    """Atualiza campos de ``record_counts`` em ``mpt_result.json`` atomicamente."""
    if not result_path.exists():
        return
    try:
        raw: Any = json.loads(result_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    if not isinstance(raw, dict):
        return
    counts = raw.get("record_counts")
    if not isinstance(counts, dict):
        counts = {}
        raw["record_counts"] = counts
    if validated is not None:
        counts["validated"] = validated
    if qualified is not None:
        counts["qualified"] = qualified
    if notified is not None:
        counts["notified"] = notified
    hr.write_json_atomic(result_path, raw)


def _rodar_extracao(
    ctx: hr.HubRunContext,
    paths: MptPaths,
    window: WeekWindow,
) -> tuple[dict[str, Any] | None, int | None]:
    hr.start_step(
        ctx,
        "extract",
        mensagem=f"Extração Oracle MPT-09 ({window.week_key}: {window.period_label})",
    )
    prev_week = os.environ.get("MPT_WEEK")
    os.environ["MPT_WEEK"] = window.week_key
    try:
        resultado = hr.run_python_step(
            ctx,
            hr.PythonStepSpec(
                python_exe=sys.executable,
                script_path=str(paths.extract_py),
                operation_name=f"Extracao {AUTOMACAO} ({paths.extract_py.name})",
                step="extract",
                max_attempts=3,
                backoff_seconds=(30, 60, 120),
            ),
        )
    finally:
        if prev_week is None:
            os.environ.pop("MPT_WEEK", None)
        else:
            os.environ["MPT_WEEK"] = prev_week

    ok = resultado.success or resultado.idempotent
    hr.complete_step(ctx, ok=ok)
    if resultado.idempotent:
        return None, EXIT_NADA_A_NOTIFICAR
    if not resultado.success:
        code = hr.resolve_oracle_failure_exit_code(
            resultado.exit_code, default_exit_code=EXIT_FALHA_EXTRACAO
        )
        return None, code

    try:
        payload: Any = json.loads(paths.resultado.read_text(encoding="utf-8-sig"))
        if not isinstance(payload, dict):
            raise ValueError("mpt_result.json deve conter um objeto JSON")
    except (OSError, ValueError, TypeError) as exc:
        hr.log(ctx, f"Falha ao ler mpt_result.json: {exc}", "ERRO", step="extract")
        return None, EXIT_FALHA_ORQUESTRACAO

    return payload, None


def _encerrar(
    ctx: hr.HubRunContext,
    codigo: int,
    mensagem: str,
    *,
    record_counts_path: Path | None = None,
) -> int:
    """Ponto único de saída: fecha etapa aberta, execution.end e telemetria."""
    return hr.finish(
        ctx,
        codigo,
        mensagem,
        record_counts_path=record_counts_path,
    )


def _serialize_programacoes(items: Sequence[ProgramacaoItem]) -> list[dict[str, Any]]:
    return [
        {
            "programacao": item.programacao,
            "data_emissao": item.data_emissao.isoformat(),
            "data_emissao_str": item.data_emissao_str,
            "kg": item.kg,
            "origem": item.origem,
        }
        for item in items
    ]


def _atualizar_resultado_pos_filtro(
    result_path: Path,
    payload: dict[str, Any],
    summary: MixSummary,
    filtered: tuple[list[dict[str, Any]], int, float],
) -> None:
    """Atualiza ``mpt_result.json`` atomicamente (UTF-8 sem BOM) com dados pós-filtro."""
    filtered_items, filtered_count, filtered_kg = filtered
    unique_items, _ = deduplicate_rows(filtered_items)
    updated = dict(payload)
    updated.update(
        {
            "total_kg": summary.total_kg,
            "total_matriz_kg": summary.total_matriz_kg,
            "total_clientes_kg": summary.total_clientes_kg,
            "total_registros": summary.total_registros,
            "total_programacoes": summary.total_programacoes,
            "caption": summary.caption,
            "fluxos": [
                {"label": f.label, "kg": f.kg, "pct": f.pct} for f in summary.fluxos
            ],
            "processos": [
                {"label": p.label, "kg": p.kg, "pct": p.pct} for p in summary.processos
            ],
            "programacoes": _serialize_programacoes(summary.programacoes),
            "programacoes_matriz": _serialize_programacoes(summary.programacoes_matriz),
            "programacoes_clientes": _serialize_programacoes(
                summary.programacoes_clientes
            ),
            "items": unique_items,
            "excluded_prior_week": {
                "count": filtered_count,
                "kg": round(filtered_kg, 4),
            },
        }
    )
    hr.write_json_atomic(result_path, updated)


def _consolidar_mix_filtrado(
    ctx: hr.HubRunContext,
    payload: dict[str, Any],
    target: _FilterTarget,
    *,
    result_path: Path | None = None,
) -> tuple[MixSummary, dict[str, dict[str, Any]]]:
    raw_items = payload.get("items")
    if not isinstance(raw_items, list):
        return _summary_from_result_json(payload), {}

    dict_items = [item for item in raw_items if isinstance(item, dict)]
    filtered = filter_unsent_items(
        dict_items, target.state, target.chat_id, target.window.week_key
    )
    filtered_items, filtered_count, filtered_kg = filtered
    summary = build_mix_summary(filtered_items, target.window)
    if filtered_count > 0:
        hr.log(
            ctx,
            f"Itens ja enviados em semanas anteriores filtrados: {filtered_count} "
            f"item(ns) ({filtered_kg:.2f} kg excluidos).",
            "WARN",
            step="extract",
        )
        if result_path is not None:
            _atualizar_resultado_pos_filtro(
                result_path,
                payload,
                summary,
                filtered,
            )
    return summary, _build_sent_items_week(filtered_items, target.window.week_key)


def _rodar_transformacao(
    ctx: hr.HubRunContext,
    paths: MptPaths,
    summary: MixSummary,
    cfg: MptConfig,
    *,
    preview_both: bool,
) -> bool:
    hr.start_step(ctx, "transform", mensagem="Renderizando card(s) PNG 2x e legenda")
    try:
        paths.mensagem.write_bytes(summary.caption.encode("utf-8"))
        if preview_both:
            build_card_image(
                summary,
                paths.preview_dark,
                theme="dark",
                max_programacoes_per_col=cfg.max_programacoes_per_col,
            )
            build_card_image(
                summary,
                paths.preview_light,
                theme="light",
                max_programacoes_per_col=cfg.max_programacoes_per_col,
            )
            hr.log(
                ctx,
                f"Previews gerados: {paths.preview_dark.name} e {paths.preview_light.name}",
                "INFO",
                step="transform",
            )
        build_card_image(
            summary,
            paths.card,
            theme=cfg.theme,
            max_programacoes_per_col=cfg.max_programacoes_per_col,
        )
    except (OSError, ValueError) as exc:
        hr.log(
            ctx, f"Falha ao renderizar card/legenda: {exc}", "ERRO", step="transform"
        )
        hr.complete_step(ctx, ok=False)
        return False

    hr.complete_step(ctx, ok=True)
    return True


def _mapear_falha_whatsapp(wa_code: int) -> tuple[int, str]:
    if wa_code == EXIT_REAUTENTICACAO:
        return EXIT_REAUTENTICACAO, "WhatsApp requer reautenticacao."
    if wa_code == EXIT_ADIADO:
        return (
            EXIT_ADIADO,
            "WhatsApp adiado por lock ou cooldown da sessao hub-global.",
        )
    return (
        EXIT_FALHA_ORQUESTRACAO,
        f"Falha no envio WhatsApp (ExitCode={wa_code}). State NAO commitado.",
    )


def _rodar_envio(
    ctx: hr.HubRunContext,
    paths: MptPaths,
    di: _DispatchInput,
) -> int:
    destino_mask = mascarar_destino(di.chat_id)
    quoted_id = get_quoted_message_id(di.state, di.chat_id)
    hr.start_step(ctx, "dispatch", mensagem=f"Enviando card MPT-09 para {destino_mask}")

    if not hw.whatsapp_config_enabled(di.config_wa):
        hr.log(
            ctx,
            f"Envio WhatsApp desabilitado em {paths.config_wa.name}. State preservado.",
            "WARN",
            step="dispatch",
        )
        hr.complete_step(ctx, ok=True)
        return _encerrar(
            ctx,
            EXIT_NADA_A_NOTIFICAR,
            "Envio WhatsApp desabilitado na configuracao.",
            record_counts_path=paths.resultado,
        )

    if di.dry_run:
        hr.log(
            ctx,
            f"[DRY-RUN] Envio WhatsApp nao executado: enviaria {paths.card.name} "
            f"({di.summary.caption}) para {destino_mask} "
            f"(quoted_message_id={quoted_id or 'nenhum'}).",
            "INFO",
            step="dispatch",
        )
        hr.complete_step(ctx, ok=True)
        return _encerrar(
            ctx,
            0,
            "[DRY-RUN] Validacao concluida: nenhum envio WhatsApp e nenhum commit.",
            record_counts_path=paths.resultado,
        )

    hr.remove_quietly(paths.send_result)
    wa_code = hw.send_whatsapp(
        ctx,
        script=paths.send_wa,
        work_dir=paths.pasta,
        mode="AUTO",
        config_path=paths.config_wa,
        quoted_message_id=quoted_id,
        send_result_file=paths.send_result,
        step="dispatch",
    )
    hr.log(ctx, f"Motor WhatsApp ExitCode={wa_code}", step="dispatch")
    if wa_code != 0:
        hr.complete_step(ctx, ok=wa_code == EXIT_ADIADO)
        err_code, err_msg = _mapear_falha_whatsapp(wa_code)
        return _encerrar(ctx, err_code, err_msg, record_counts_path=paths.resultado)

    send_res = hw.read_whatsapp_send_result(paths.send_result)
    if isinstance(send_res, dict) and (
        send_res.get("ok") is not True or bool(send_res.get("skipped_reason"))
    ):
        partes: list[str] = []
        skipped_reason = str(send_res.get("skipped_reason") or "").strip()
        if skipped_reason:
            partes.append(f"skipped_reason={skipped_reason}")
        if send_res.get("ok") is not True:
            partes.append(f"ok={send_res.get('ok')!r}")
        motivo = ", ".join(partes)
        hr.log(
            ctx,
            f"Envio WhatsApp nao confirmado em {paths.send_result.name} ({motivo}). State NAO commitado.",
            "ERRO",
            step="dispatch",
        )
        hr.complete_step(ctx, ok=False)
        return _encerrar(
            ctx,
            EXIT_FALHA_ORQUESTRACAO,
            f"Envio WhatsApp nao confirmado ({motivo}). State NAO commitado.",
            record_counts_path=paths.resultado,
        )

    hr.complete_step(ctx, ok=True)
    msg_id = (
        str(send_res.get("message_id") or "").strip()
        if isinstance(send_res, dict)
        else ""
    )

    hr.start_step(
        ctx, "commit", mensagem="Persistindo estado semanal em mpt_state.json"
    )
    if send_res is None:
        hr.log(
            ctx,
            f"{paths.send_result.name} ausente ou invalido; estado salvo sem message_id desta execucao.",
            "WARN",
            step="commit",
        )
    else:
        if not msg_id:
            hr.log(
                ctx,
                f"{paths.send_result.name} nao retornou message_id; mantendo quote anterior se existir.",
                "WARN",
                step="commit",
            )
        if send_res.get("fallback_without_quote") is True:
            hr.log(
                ctx,
                "Envio WhatsApp ocorreu com fallback_without_quote=True (mensagem citada indisponivel).",
                "WARN",
                step="commit",
            )
    next_state = record_sent(
        di.state,
        di.chat_id,
        week_key=di.summary.window.week_key,
        message_id=msg_id,
        total_kg=di.summary.total_kg,
        content_hash=di.content_hash,
        sent_items_week=di.sent_items_week,
    )
    save_state_atomic(paths.estado, next_state)
    _atualizar_record_counts(paths.resultado, notified=di.summary.total_programacoes)
    hr.complete_step(ctx, ok=True)

    return _encerrar(
        ctx,
        0,
        f"Mix Semana {di.summary.window.iso_week:02d} enviado com sucesso "
        f"({di.summary.window.week_key}).",
        record_counts_path=paths.resultado,
    )


def _executar_no_lock(
    ctx: hr.HubRunContext,
    paths: MptPaths,
    options: RunOptions,
    window: WeekWindow,
    configs: tuple[MptConfig, dict[str, Any], str],
) -> int:
    cfg, config_wa, chat_id = configs
    hr.rotate_log(ctx.log_path, RETENCAO_LOG_DIAS)
    state = load_state(paths.estado, on_warn=hr.warn_logger(ctx, "preflight"))
    if should_skip_week(state, chat_id, window.week_key, force=options.force):
        hr.log(
            ctx,
            f"Semana {window.week_key} ja enviada para {mascarar_destino(chat_id)} "
            "(use --force para reenviar).",
            "INFO",
            step="preflight",
        )
        return _encerrar(
            ctx,
            EXIT_NADA_A_NOTIFICAR,
            f"Semana {window.week_key} ja enviada — nada a notificar.",
        )

    _limpar_artefatos_execucao(paths, preview_both=options.preview_both)
    payload, err_ext = _rodar_extracao(ctx, paths, window)
    if err_ext is not None or payload is None:
        msg = (
            "Nada a notificar (sem volume programado)."
            if err_ext == EXIT_NADA_A_NOTIFICAR
            else f"Falha na extracao Oracle (exit={err_ext})."
        )
        return _encerrar(
            ctx,
            err_ext or EXIT_FALHA_EXTRACAO,
            msg,
            record_counts_path=paths.resultado if paths.resultado.exists() else None,
        )

    summary, sent_items_week = _consolidar_mix_filtrado(
        ctx,
        payload,
        _FilterTarget(window=window, state=state, chat_id=chat_id),
        result_path=paths.resultado,
    )
    _atualizar_record_counts(
        paths.resultado,
        validated=summary.total_registros,
        qualified=summary.total_programacoes,
        notified=0,
    )
    if summary.total_kg <= 0.0:
        hr.log(
            ctx,
            f"Sem volume restante na semana {window.week_key} (total_kg=0) — nada a enviar.",
            "INFO",
            step="extract",
        )
        return _encerrar(
            ctx,
            EXIT_NADA_A_NOTIFICAR,
            "Nada a notificar (sem volume programado apos filtro).",
            record_counts_path=paths.resultado,
        )

    content_hash = compute_summary_hash(summary)
    if is_duplicate_content(state, chat_id, content_hash, force=options.force):
        hr.log(
            ctx,
            f"SKIPPED_DUPLICATE_CONTENT: hash {content_hash[:12]} identico ao ultimo envio "
            f"para {mascarar_destino(chat_id)}.",
            "INFO",
            step="extract",
        )
        return _encerrar(
            ctx,
            EXIT_NADA_A_NOTIFICAR,
            "SKIPPED_DUPLICATE_CONTENT: conteudo identico ao envio anterior.",
            record_counts_path=paths.resultado,
        )

    if not _rodar_transformacao(
        ctx, paths, summary, cfg, preview_both=options.preview_both
    ):
        return _encerrar(
            ctx,
            EXIT_FALHA_ORQUESTRACAO,
            "Falha ao gerar card PNG / legenda.",
            record_counts_path=paths.resultado,
        )

    return _rodar_envio(
        ctx,
        paths,
        _DispatchInput(
            summary=summary,
            config_wa=config_wa,
            chat_id=chat_id,
            state=state,
            dry_run=options.dry_run,
            content_hash=content_hash,
            sent_items_week=sent_items_week,
        ),
    )


def executar(
    ctx: hr.HubRunContext,
    paths: MptPaths,
    options: RunOptions,
    *,
    aviso_env: str | None = None,
) -> int:
    """Executa o fluxo completo da MPT-09 e devolve o exit code."""
    hr.execution_start(
        ctx, f"INICIO — {AUTOMACAO} ({CHAVE_LOCK}). ExecId={ctx.exec_id}"
    )
    if aviso_env is not None:
        hr.log(ctx, f"Aviso ao carregar .env: {aviso_env}", "WARN", step="preflight")
    if options.dry_run:
        hr.log(
            ctx,
            "[DRY-RUN] Modo validacao: sem envio WhatsApp e sem alterar mpt_state.json.",
            "WARN",
        )

    try:
        err_pre, cfg, config_wa, chat_id = _executar_preflight(ctx, paths)
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return _encerrar(ctx, EXIT_ERRO_FATAL_PREFLIGHT, f"ERRO FATAL: {exc}")

    if err_pre is not None or cfg is None or config_wa is None:
        return _encerrar(
            ctx,
            err_pre or EXIT_ERRO_FATAL_PREFLIGHT,
            "FALHA NO PRE-FLIGHT CHECK. Abortando.",
        )

    try:
        window = resolve_iso_week_window(
            ref_date=datetime.now(), iso_week_str=options.week
        )
    except ValueError as exc:
        return _encerrar(ctx, EXIT_FALHA_ORQUESTRACAO, f"Semana ISO invalida: {exc}")

    try:
        hr.start_step(ctx, "lock", mensagem="Adquirindo lock global")
        with hr.AutomationMutex(CHAVE_LOCK, on_warning=hr.warn_logger(ctx, "lock")):
            hr.complete_step(ctx)
            return _executar_no_lock(
                ctx, paths, options, window, (cfg, config_wa, chat_id)
            )
    except Exception as exc:  # pylint: disable=broad-exception-caught
        return _encerrar(
            ctx, EXIT_FALHA_ORQUESTRACAO, f"Falha critica na orquestracao: {exc}"
        )


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=f"Runner {AUTOMACAO} ({CHAVE_LOCK})")
    parser.add_argument("exec_id", nargs="?", default="", help="ExecId do Orchestrator")
    parser.add_argument(
        "--dry-run", action="store_true", help="Executa sem enviar WhatsApp"
    )
    parser.add_argument(
        "--force", action="store_true", help="Reenvia mesmo se semana ja enviada"
    )
    parser.add_argument("--week", default="", help="Semana ISO no formato YYYY-WNN")
    parser.add_argument(
        "--preview-both",
        action="store_true",
        help="Gera card_preview_dark.png e card_preview_light.png",
    )
    return parser.parse_args(list(argv) if argv is not None else None)


def main(argv: Sequence[str] | None = None) -> int:
    """Ponto de entrada CLI da automação Mix Programações Tingimento."""
    ensure_utf8_streams()
    args = _parse_args(argv)
    aviso_env = hr.load_env_file(ROOT_DIR)
    ctx = hr.create_run_context(
        hr.AutomationSpec(
            automacao=AUTOMACAO,
            slug=SLUG_LOG,
            trace_slug=SLUG_TRACE,
            lock_key=CHAVE_LOCK,
            log_dir=SCRIPT_DIR / "Logs",
            non_failure_codes=CODIGOS_SEM_FALHA,
        ),
        exec_id=args.exec_id.strip(),
        telemetry=hr.default_telemetry(ROOT_DIR),
        project_root=ROOT_DIR,
    )
    options = RunOptions(
        dry_run=bool(args.dry_run),
        force=bool(args.force),
        week=args.week.strip() or None,
        preview_both=bool(args.preview_both),
    )
    return executar(
        ctx, MptPaths.from_dir(SCRIPT_DIR, ROOT_DIR), options, aviso_env=aviso_env
    )


if __name__ == "__main__":
    sys.exit(main())
