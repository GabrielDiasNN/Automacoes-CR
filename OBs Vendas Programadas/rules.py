# {
#   "version": "1.0.0",
#   "description": "Regras puras de negocio da automacao OBs Vendas Programadas (OVP-08)"
# }
"""Regras puras de classificacao, placar por filial e evolucao da OVP-08."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

JANELA_ORDEM: dict[str, int] = {
    "ATRASADO": 0,
    "D0": 1,
    "D-1": 2,
}


def _validar_bool(raw: dict[str, Any], chave: str, default: bool) -> bool:
    val = raw.get(chave, default)
    if not isinstance(val, bool):
        raise ValueError(f"{chave} deve ser booleano")
    return val


def _validar_int_min(
    raw: dict[str, Any],
    chave: str,
    default: int,
    minimo: int,
    maximo: int | None = None,
) -> int:
    val = raw.get(chave, default)
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{chave} deve ser inteiro")
    if val < minimo or (maximo is not None and val > maximo):
        raise ValueError(f"{chave} fora da faixa permitida")
    return val


def _validar_float_nonneg(raw: dict[str, Any], chave: str, default: float) -> float:
    val = raw.get(chave, default)
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{chave} deve ser numerico")
    num = float(val)
    if not math.isfinite(num) or num < 0:
        raise ValueError(f"{chave} deve ser finito e >= 0")
    return num


def _validar_lista_int_nonneg(
    raw: dict[str, Any], chave: str, default: list[int]
) -> tuple[int, ...]:
    fases_raw = raw.get(chave, default)
    if not isinstance(fases_raw, (list, tuple)) or any(
        isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in fases_raw
    ):
        raise ValueError(f"{chave} deve ser uma lista de inteiros >= 0")
    return tuple(fases_raw)


@dataclass(frozen=True)
class OvpConfig:  # pylint: disable=too-many-instance-attributes
    """Parametros de negocio carregados de config.json."""

    janela_atraso_dias: int = 7
    hora_virada_dia: int = 6
    fases_pre_tin_d1: tuple[int, ...] = (10,)
    fases_pre_tin_parada_d1: tuple[int, ...] = (20,)
    horas_parado_pre_tin_d1: float = 4.0
    fase_tingimento: int = 40
    fase_expedicao: int = 150
    fase_cq: int = 160
    horas_parado_pos_tin_d1: float = 12.0
    horas_parado_tin_d1: float = 24.0
    horas_parado_expedicao_150: float = 0.0
    excluir_expedicao_d1: bool = True
    alertar_nc_cq_d1: bool = True
    ocultar_d1_com_dia_atual: bool = True
    silenciar_madrugada_so_d1: bool = True
    so_d1_enviar_se_mudanca: bool = True
    max_obs_por_card: int = 20

    @classmethod
    def from_file(cls, path: Path) -> OvpConfig:
        """Le config.json e devolve OvpConfig validado."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("config.json deve conter um objeto JSON")
        return cls(
            janela_atraso_dias=_validar_int_min(raw, "janela_atraso_dias", 7, 0, 3650),
            hora_virada_dia=_validar_int_min(raw, "hora_virada_dia", 6, 0, 23),
            fases_pre_tin_d1=_validar_lista_int_nonneg(raw, "fases_pre_tin_d1", [10]),
            fases_pre_tin_parada_d1=_validar_lista_int_nonneg(
                raw, "fases_pre_tin_parada_d1", [20]
            ),
            horas_parado_pre_tin_d1=_validar_float_nonneg(
                raw, "horas_parado_pre_tin_d1", 4.0
            ),
            fase_tingimento=_validar_int_min(raw, "fase_tingimento", 40, 0),
            fase_expedicao=_validar_int_min(raw, "fase_expedicao", 150, 0),
            fase_cq=_validar_int_min(raw, "fase_cq", 160, 0),
            horas_parado_pos_tin_d1=_validar_float_nonneg(
                raw, "horas_parado_pos_tin_d1", 12.0
            ),
            horas_parado_tin_d1=_validar_float_nonneg(raw, "horas_parado_tin_d1", 24.0),
            horas_parado_expedicao_150=_validar_float_nonneg(
                raw, "horas_parado_expedicao_150", 0.0
            ),
            excluir_expedicao_d1=_validar_bool(raw, "excluir_expedicao_d1", True),
            alertar_nc_cq_d1=_validar_bool(raw, "alertar_nc_cq_d1", True),
            ocultar_d1_com_dia_atual=_validar_bool(
                raw, "ocultar_d1_com_dia_atual", True
            ),
            silenciar_madrugada_so_d1=_validar_bool(
                raw, "silenciar_madrugada_so_d1", True
            ),
            so_d1_enviar_se_mudanca=_validar_bool(raw, "so_d1_enviar_se_mudanca", True),
            max_obs_por_card=_validar_int_min(raw, "max_obs_por_card", 20, 1),
        )


def calcular_data_operacional(agora: datetime, hora_virada: int = 6) -> date:
    """Calcula o dia operacional considerando carregamentos noturnos (22h ate amanhecer).

    Entre 00:00 e (hora_virada - 1):59, o carregamento da noite ainda pertence
    ao dia anterior; a partir de hora_virada:00, vira para o dia corrente.
    """
    if agora.hour < hora_virada:
        return agora.date() - timedelta(days=1)
    return agora.date()


def janela_datas_consulta(data_op: date, cfg: OvpConfig) -> tuple[str, str]:
    """Devolve (dt_ini, dt_fim) em YYYYMMDD para bind na consulta Oracle."""
    dt_ini = data_op - timedelta(days=cfg.janela_atraso_dias)
    dt_fim = data_op + timedelta(days=1)
    return dt_ini.strftime("%Y%m%d"), dt_fim.strftime("%Y%m%d")


def parse_expedirem(valor: Any) -> date | None:
    """Converte EXPEDIREM (YYYYMMDD ou YYYY-MM-DD ou date) para date."""
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    texto = str(valor or "").strip().replace("-", "").replace("/", "")
    if len(texto) == 8 and texto.isdigit():
        try:
            return date(int(texto[0:4]), int(texto[4:6]), int(texto[6:8]))
        except ValueError:
            return None
    return None


def classificar_janela(
    expedirem: Any,
    data_op: date,
    janela_atraso_dias: int = 7,
) -> str | None:
    """Classifica a data de carregamento em ATRASADO, D0, D-1 ou None (fora do escopo)."""
    dt_exp = parse_expedirem(expedirem)
    if dt_exp is None:
        return None
    delta = (dt_exp - data_op).days
    if -janela_atraso_dias <= delta < 0:
        return "ATRASADO"
    if delta == 0:
        return "D0"
    if delta == 1:
        return "D-1"
    return None


def _to_int(valor: Any) -> int | None:
    if valor is None or valor == "" or isinstance(valor, bool):
        return None
    try:
        num = float(valor)
        if not math.isfinite(num):
            return None
        return int(num)
    except (TypeError, ValueError, OverflowError):
        return None


def _to_float(valor: Any) -> float | None:
    if valor is None or valor == "" or isinstance(valor, bool):
        return None
    try:
        num = float(valor)
        return num if math.isfinite(num) else None
    except (TypeError, ValueError, OverflowError):
        return None


def normalizar_filial(filial: Any) -> str:
    """Remove prefixo 'CR-' para exibicao enxuta no card sem perder cidade/UF."""
    texto = str(filial or "").strip()
    if texto.upper().startswith("CR-"):
        return texto[3:].strip()
    return texto


FASE_CQ_PADRAO: int = 160

_RE_ESPACOS = re.compile(r"\s+")
# Corta apenas clausula de fechamento/assinatura ('REVISADO POR ...', ', LIBERADO', '- APROVADO EM ...'),
# preservando negacoes ou condicoes reais ('OB NAO LIBERADO POR MANCHA', 'AGUARDANDO VISTO').
_RE_ASSINATURA_CQ = re.compile(
    r"(?:^|(?<=[,.;\-/])\s*|(?:\s+E\s+)|\s+(?=(?:REVISADO|LIBERADO|VISTO|APROVADO)\b(?:\s+(?:POR|PELO|PELA|EM)\b|[:\-]|\s*$)))"
    r"(?<!\bNÃO\s)(?<!\bNAO\s)(?<!\bSEM\s)(?<!\bAGUARDANDO\s)(?<!\bAGUARD\.\s)"
    r"(?:REVISADO|LIBERADO|VISTO|APROVADO)\b"
    r"(?:\s+(?:POR|PELO|PELA|EM)\b.*|[:\-].*|\s*$)",
    flags=re.IGNORECASE,
)


def tratar_obs_cq_texto(texto: Any) -> str:
    """Extrai resumo objetivo da observacao livre do CQ (remove ruido e nomes)."""
    bruto = str(texto or "").replace("\r", " ").replace("\n", " ").strip()
    if not bruto:
        return ""
    limpo = _RE_ESPACOS.sub(" ", bruto)
    sem_ass = _RE_ASSINATURA_CQ.sub("", limpo).strip(" ,.-;:")
    base = sem_ass if len(sem_ass) >= 4 else limpo
    if len(base) > 78:
        base = base[:75].rstrip(" ,.-;:") + "..."
    return base


def montar_detalhe_cq(
    codigo_fase: int | None,
    *,
    grupo_defeito: Any = None,
    tipo_defeito: Any = None,
    motivo_acpnc: Any = None,
    obs_texto: Any = None,
) -> str:
    """Combina OB_QUALIDADE (NC estruturada) + OBSERVACAO tratada para OBs no CQ (160)."""
    if codigo_fase != FASE_CQ_PADRAO:
        return ""

    partes: list[str] = []
    grupo = str(grupo_defeito or "").strip()
    tipo = str(tipo_defeito or "").strip()
    motivo = str(motivo_acpnc or "").strip()

    if tipo and grupo and tipo.upper() != grupo.upper():
        partes.append(f"NC: {tipo} ({grupo})")
    elif tipo:
        partes.append(f"NC: {tipo}")
    elif motivo:
        partes.append(f"NC: {motivo}")
    elif grupo:
        partes.append(f"NC: {grupo}")

    obs_tratada = tratar_obs_cq_texto(obs_texto)
    if obs_tratada:
        partes.append(f"Obs: {obs_tratada}")

    return " · ".join(partes)


def formatar_tempo_parado(horas: float | None) -> str:
    """Formata horas parado em texto curto: '3h15', '18h', '1d 4h' ou '-'."""
    num = _to_float(horas)
    if num is None or num < 0:
        return "-"
    try:
        total_min = round(num * 60)
    except (TypeError, ValueError, OverflowError):
        return "-"
    if total_min < 60:
        return f"{total_min}m"
    h, m = divmod(total_min, 60)
    if h >= 24:
        dias, resto_h = divmod(h, 24)
        return f"{dias}d {resto_h}h" if resto_h else f"{dias}d"
    return f"{h}h{m:02d}" if m else f"{h}h"


def ob_esta_pronta(
    row: dict[str, Any], cfg: OvpConfig, *, janela: str | None = None
) -> bool:
    """Indica se a OB conta como 'pronta' no placar da filial.

    Conta como pronta:
    - OB encerrada (OB_STATUS == 0); ou
    - OB aberta na fase de expedicao (150-EXP) em D-1 (quando excluida de D-1),
      ou em ATRASADO/D0 dentro do corte configurado (se > 0h).
    """
    status = _to_int(row.get("OB_STATUS"))
    if status is None:
        return False
    if status == 0:
        return True
    fase = _to_int(row.get("CODIGO_FASE"))
    if fase != cfg.fase_expedicao:
        return False
    if janela == "D-1" and cfg.excluir_expedicao_d1:
        return True
    if cfg.horas_parado_expedicao_150 <= 0:
        return False
    horas = _to_float(row.get("HORAS_PARADO"))
    return horas is None or horas <= cfg.horas_parado_expedicao_150


def _tem_nc_cq(row: dict[str, Any]) -> bool:
    """Indica se ha nao conformidade estruturada de CQ (OB_QUALIDADE)."""
    return any(
        bool(str(row.get(campo) or "").strip())
        for campo in ("CQ_TIPO_DEFEITO", "CQ_MOTIVO_ACPNC", "CQ_GRUPO_DEFEITO")
    )


def _extrair_assinatura_nc(cq_detalhe: str) -> str:
    txt = str(cq_detalhe or "").strip()
    if not txt.startswith("NC:"):
        return ""
    return txt.split(" · ", 1)[0].strip()


def _avaliar_expedicao(
    horas: float | None, janela: str, cfg: OvpConfig
) -> tuple[bool, list[str]]:
    if janela == "D-1" and cfg.excluir_expedicao_d1:
        return False, []
    if cfg.horas_parado_expedicao_150 <= 0:
        return True, ["FALTA EMBALAR"]
    if horas is not None and horas > cfg.horas_parado_expedicao_150:
        return True, [f">{int(cfg.horas_parado_expedicao_150)}h EXP"]
    return False, []


def _avaliar_corte_horas(
    horas: float | None, limite: float, tag: str
) -> tuple[bool, list[str]]:
    if horas is not None and horas > limite:
        return True, [tag]
    return False, []


def _avaliar_d1(
    row: dict[str, Any], fase: int | None, horas: float | None, cfg: OvpConfig
) -> tuple[bool, list[str]]:
    if fase in cfg.fases_pre_tin_d1:
        return True, ["PRÉ-TIN"]
    if fase in cfg.fases_pre_tin_parada_d1:
        return _avaliar_corte_horas(
            horas,
            cfg.horas_parado_pre_tin_d1,
            f">{int(cfg.horas_parado_pre_tin_d1)}h RMC",
        )
    if fase == cfg.fase_tingimento:
        return _avaliar_corte_horas(
            horas, cfg.horas_parado_tin_d1, f">{int(cfg.horas_parado_tin_d1)}h TIN"
        )
    ok_pos, tags_pos = _avaliar_corte_horas(
        horas,
        cfg.horas_parado_pos_tin_d1,
        f">{int(cfg.horas_parado_pos_tin_d1)}h PÓS-TIN",
    )
    if cfg.alertar_nc_cq_d1 and fase == cfg.fase_cq and _tem_nc_cq(row):
        return True, tags_pos
    return ok_pos, tags_pos


def avaliar_elegibilidade(
    row: dict[str, Any],
    janela: str,
    cfg: OvpConfig,
) -> tuple[bool, list[str]]:
    """Avalia se a OB entra na lista de alerta e devolve tags de risco de negocio."""
    status = _to_int(row.get("OB_STATUS"))
    if status is None or status == 0:
        return False, []

    fase = _to_int(row.get("CODIGO_FASE"))
    horas = _to_float(row.get("HORAS_PARADO"))

    if fase == cfg.fase_expedicao:
        return _avaliar_expedicao(horas, janela, cfg)

    if janela in ("ATRASADO", "D0"):
        return True, []

    if janela == "D-1":
        return _avaliar_d1(row, fase, horas, cfg)

    return False, []


def deve_silenciar_madrugada(
    agora: datetime,
    contagem_janelas: dict[str, int],
    cfg: OvpConfig,
) -> bool:
    """Silencia disparos entre 00:00 e (hora_virada - 1):59 quando so ha D-1."""
    if not cfg.silenciar_madrugada_so_d1:
        return False
    if agora.hour >= cfg.hora_virada_dia:
        return False
    return (
        int(contagem_janelas.get("ATRASADO", 0)) == 0
        and int(contagem_janelas.get("D0", 0)) == 0
    )


def houve_mudanca_relevante_d1(
    alertas: list[dict[str, Any]],
    estado_anterior: dict[str, dict[str, Any]],
) -> bool:
    """Retorna True quando ha OB nova, troca de fase ou NC CQ nova/alterada."""
    for item in alertas:
        ob_id = str(item.get("NUMERO_OB") or "")
        anterior = estado_anterior.get(ob_id)
        if not isinstance(anterior, dict):
            return True
        if _to_int(anterior.get("codigo_fase")) != _to_int(item.get("CODIGO_FASE")):
            return True
        nc_ant = str(anterior.get("nc_cq") or "").strip()
        if _extrair_assinatura_nc(str(item.get("CQ_DETALHE") or "")) != nc_ant:
            return True
    return False


def deve_silenciar_d1_sem_mudanca(
    resultado: dict[str, Any],
    estado_anterior: dict[str, dict[str, Any]],
    cfg: OvpConfig,
) -> bool:
    """Quando ha apenas D-1 (ATRASADO=0 e D0=0), silencia sem mudanca relevante."""
    if not cfg.so_d1_enviar_se_mudanca:
        return False
    contagem = resultado.get("contagem_janelas", {})
    if int(contagem.get("ATRASADO", 0)) > 0 or int(contagem.get("D0", 0)) > 0:
        return False
    alertas = resultado.get("rows", [])
    if not alertas:
        return False
    return not houve_mudanca_relevante_d1(alertas, estado_anterior)


def _acumular_placar(
    placar_acc: dict[tuple[str, str, str], dict[str, Any]],
    row: dict[str, Any],
    janela: str,
    cfg: OvpConfig,
) -> None:
    filial_raw = str(row.get("FILIAL") or "").strip()
    filial_curta = normalizar_filial(filial_raw)
    expedirem = str(row.get("EXPEDIREM") or "").strip()
    chave_placar = (janela, filial_curta, expedirem)
    if chave_placar not in placar_acc:
        placar_acc[chave_placar] = {
            "janela": janela,
            "filial": filial_curta,
            "filial_raw": filial_raw,
            "expedirem": expedirem,
            "prontas": 0,
            "pendentes": 0,
            "total": 0,
        }
    placar_acc[chave_placar]["total"] += 1
    chave_cont = "prontas" if ob_esta_pronta(row, cfg, janela=janela) else "pendentes"
    placar_acc[chave_placar][chave_cont] += 1


def _tags_evolucao(
    ob_id: str, fase_cod: int | None, prev: dict[str, dict[str, Any]]
) -> list[str]:
    anterior = prev.get(ob_id)
    if not isinstance(anterior, dict):
        return ["NOVA"]
    fase_ant = _to_int(anterior.get("codigo_fase"))
    if fase_ant is not None and fase_cod is not None and fase_ant != fase_cod:
        return ["AVANÇOU"]
    return ["TRAVADA"]


def _montar_item_alerta(
    row: dict[str, Any],
    ob_id: str,
    janela: str,
    tags_risco: list[str],
    prev: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    filial_raw = str(row.get("FILIAL") or "").strip()
    filial_curta = normalizar_filial(filial_raw)
    fase_cod = _to_int(row.get("CODIGO_FASE"))
    horas = _to_float(row.get("HORAS_PARADO"))
    eh_complemento = (
        str(row.get("EH_COMPLEMENTO") or "").strip().upper() == "S"
        or "COMPLEMENTO" in str(row.get("OBS_ITEM") or "").upper()
    )
    cq_detalhe = montar_detalhe_cq(
        fase_cod,
        grupo_defeito=row.get("CQ_GRUPO_DEFEITO"),
        tipo_defeito=row.get("CQ_TIPO_DEFEITO"),
        motivo_acpnc=row.get("CQ_MOTIVO_ACPNC"),
        obs_texto=row.get("CQ_OBS_TEXTO"),
    )
    tags_cq = ["NC CQ"] if cq_detalhe.startswith("NC:") else []
    todas_tags = (
        tags_risco
        + _tags_evolucao(ob_id, fase_cod, prev)
        + tags_cq
        + (["COMPL"] if eh_complemento else [])
    )
    return {
        "NUMERO_OB": ob_id,
        "PEDIDO": _to_int(row.get("PEDIDO")),
        "PROGRAMACAO": str(row.get("PROGRAMACAO") or "").strip() or "-",
        "OBS_ITEM": str(row.get("OBS_ITEM") or "").strip(),
        "EH_COMPLEMENTO": eh_complemento,
        "CQ_DETALHE": cq_detalhe,
        "CQ_OBS_RAW": str(row.get("CQ_OBS_TEXTO") or "").strip(),
        "JANELA": janela,
        "EXPEDIREM": str(row.get("EXPEDIREM") or "").strip(),
        "FILIAL": filial_curta,
        "FILIAL_RAW": filial_raw,
        "PLACA_KANBAN": str(row.get("PLACA_KANBAN") or "").strip() or "-",
        "ALTERNATIVO": str(row.get("ALTERNATIVO") or "").strip() or "-",
        "DESCRICAO": str(row.get("DESCRICAO") or "").strip() or "-",
        "SEQUENCIA_FASE": _to_int(row.get("SEQUENCIA_FASE")),
        "CODIGO_FASE": fase_cod,
        "DESCRICAO_FASE": str(row.get("DESCRICAO_FASE") or "").strip() or "-",
        "HORAS_PARADO": horas,
        "TEMPO_PARADO_FMT": formatar_tempo_parado(horas),
        "QT_PECAS": _to_int(row.get("QT_PECAS")) or 0,
        "QT_KILOS": round(_to_float(row.get("QT_KILOS")) or 0.0, 1),
        "TAGS": todas_tags,
    }


def _ordenar_alertas(alertas: list[dict[str, Any]]) -> None:
    seq_por_fase: dict[tuple[str, int | None], int] = {}
    for r in alertas:
        fase = r["CODIGO_FASE"] if isinstance(r["CODIGO_FASE"], int) else None
        chave_f = (str(r["JANELA"]), fase)
        seq_val = r["SEQUENCIA_FASE"] if isinstance(r["SEQUENCIA_FASE"], int) else 9999
        if chave_f not in seq_por_fase or seq_val < seq_por_fase[chave_f]:
            seq_por_fase[chave_f] = seq_val

    alertas.sort(
        key=lambda r: (
            JANELA_ORDEM.get(str(r["JANELA"]), 99),
            seq_por_fase.get(
                (
                    str(r["JANELA"]),
                    r["CODIGO_FASE"] if isinstance(r["CODIGO_FASE"], int) else None,
                ),
                9999,
            ),
            int(r["CODIGO_FASE"]) if isinstance(r["CODIGO_FASE"], int) else 9999,
            -(
                r["HORAS_PARADO"]
                if isinstance(r["HORAS_PARADO"], (int, float))
                else -1.0
            ),
            str(r["FILIAL"]),
            int(r["NUMERO_OB"]) if str(r["NUMERO_OB"]).isdigit() else 0,
        )
    )


def _finalizar_placar(
    placar_acc: dict[tuple[str, str, str], dict[str, Any]],
) -> list[dict[str, Any]]:
    placar_lista = sorted(
        placar_acc.values(),
        key=lambda p: (
            JANELA_ORDEM.get(str(p["janela"]), 99),
            str(p["expedirem"]),
            str(p["filial"]),
        ),
    )
    for p in placar_lista:
        tot = int(p["total"])
        p["pct_prontas"] = round((int(p["prontas"]) / tot) * 100) if tot > 0 else 100
    return placar_lista


def _validar_linha_para_janela(
    row: dict[str, Any], data_op: date, cfg: OvpConfig
) -> tuple[int, str] | None:
    """Retorna (ob_num, janela), None se fora da janela, ou (-1, '') se invalida."""
    dt_exp = parse_expedirem(row.get("EXPEDIREM"))
    ob_num = _to_int(row.get("NUMERO_OB"))
    status = _to_int(row.get("OB_STATUS"))
    if dt_exp is None or ob_num is None or ob_num <= 0 or status is None:
        return -1, ""
    janela = classificar_janela(dt_exp, data_op, cfg.janela_atraso_dias)
    return (ob_num, janela) if janela is not None else None


def _processar_linhas(
    raw_rows: list[dict[str, Any]],
    data_op: date,
    cfg: OvpConfig,
    prev: dict[str, dict[str, Any]],
) -> tuple[
    dict[tuple[str, str, str], dict[str, Any]],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    tuple[int, int],
]:
    placar_acc: dict[tuple[str, str, str], dict[str, Any]] = {}
    alertas: list[dict[str, Any]] = []
    novo_estado: dict[str, dict[str, Any]] = {}
    contadores = [0, 0]  # [validadas, rejeitadas]

    for row in raw_rows:
        validada = _validar_linha_para_janela(row, data_op, cfg)
        if validada is None:
            continue
        ob_num, janela = validada
        if ob_num < 0:
            contadores[1] += 1
            continue

        contadores[0] += 1
        _acumular_placar(placar_acc, row, janela, cfg)
        elegivel, tags_risco = avaliar_elegibilidade(row, janela, cfg)
        if not elegivel:
            continue

        item = _montar_item_alerta(row, str(ob_num), janela, tags_risco, prev)
        alertas.append(item)
        novo_estado[str(ob_num)] = {
            "janela": janela,
            "codigo_fase": item["CODIGO_FASE"],
            "expedirem": item["EXPEDIREM"],
            "filial": item["FILIAL"],
            "nc_cq": _extrair_assinatura_nc(item["CQ_DETALHE"]),
        }

    return placar_acc, alertas, novo_estado, (contadores[0], contadores[1])


def processar_extracao(
    raw_rows: list[dict[str, Any]],
    data_op: date,
    cfg: OvpConfig,
    estado_anterior: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Processa linhas brutas do Oracle em estrutura de alertas, placar e novo estado."""
    placar_acc, alertas, novo_estado, (validadas, rejeitadas) = _processar_linhas(
        raw_rows, data_op, cfg, estado_anterior or {}
    )
    d1_suprimidas = 0
    if cfg.ocultar_d1_com_dia_atual and any(
        r["JANELA"] in ("ATRASADO", "D0") for r in alertas
    ):
        d1_suprimidas = sum(1 for r in alertas if r["JANELA"] == "D-1")
        alertas = [r for r in alertas if r["JANELA"] != "D-1"]
        novo_estado = {
            ob_id: st for ob_id, st in novo_estado.items() if st.get("janela") != "D-1"
        }

    _ordenar_alertas(alertas)
    contagem_janelas = {
        "ATRASADO": sum(1 for r in alertas if r["JANELA"] == "ATRASADO"),
        "D0": sum(1 for r in alertas if r["JANELA"] == "D0"),
        "D-1": sum(1 for r in alertas if r["JANELA"] == "D-1"),
    }
    return {
        "data_operacional": data_op.isoformat(),
        "total_alertas": len(alertas),
        "validadas": validadas,
        "rejeitadas": rejeitadas,
        "d1_suprimidas": d1_suprimidas,
        "contagem_janelas": contagem_janelas,
        "placar_filiais": _finalizar_placar(placar_acc),
        "rows": alertas,
        "next_state": novo_estado,
    }
