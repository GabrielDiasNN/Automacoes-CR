# {
#   "version": "2.0.0",
#   "description": "Regras puras de negocio da automacao OBs Prioridade Carregamento (OPC-08)"
# }
"""Regras puras de classificacao, placar por destino e evolucao da OPC-08."""

from __future__ import annotations

import math
import re
from datetime import date, datetime, timedelta
from typing import Any, Final

from opc.config import OpcConfig, PerfilClassificacaoConfig

JANELA_ORDEM: dict[str, int] = {
    "ATRASADO": 0,
    "D0": 1,
    "D-1": 2,
}

TIPO_DESTINO_FILIAL: Final[str] = "FILIAL"
TIPO_DESTINO_CLIENTE: Final[str] = "CLIENTE"
TIPO_PEDIDO_TERCEIROS: Final[int] = 3
FASE_CQ_PADRAO: int = 160

_RE_ESPACOS = re.compile(r"\s+")
# Corta apenas clausula de fechamento/assinatura ('REVISADO POR ...', ', LIBERADO'),
# preservando negacoes ou condicoes reais ('OB NAO LIBERADO POR MANCHA', 'AGUARDANDO VISTO').
_RE_ASSINATURA_CQ = re.compile(
    r"(?:^|(?<=[,.;\-/])\s*|(?:\s+E\s+)"
    r"|\s+(?=(?:REVISADO|LIBERADO|VISTO|APROVADO)\b"
    r"(?:\s+(?:POR|PELO|PELA|EM)\b|[:\-]|\s*$)))"
    r"(?<!\bNÃO\s)(?<!\bNAO\s)(?<!\bSEM\s)(?<!\bAGUARDANDO\s)(?<!\bAGUARD\.\s)"
    r"(?:REVISADO|LIBERADO|VISTO|APROVADO)\b"
    r"(?:\s+(?:POR|PELO|PELA|EM)\b.*|[:\-].*|\s*$)",
    flags=re.IGNORECASE,
)
_RE_SUFIXO_CLIENTE = re.compile(
    r"(?:^|[\s,;\-/]+)"
    r"(?:"
    r"IND(?:[ÚU]STRIA|\.)?\s*,?\s*(?:E\s+)?COM(?:[ÉE]RCIO|\.)?"
    r"(?:\s*,?\s*(?:E\s+)?SERV(?:I[ÇC]OS|\.)?)?"
    r"|COM(?:[ÉE]RCIO|\.)?\s+(?:E\s+)?SERV(?:I[ÇC]OS|\.)?"
    r"|LTDA\.?"
    r"|S\s*/\s*A\.?"
    r"|S\s*\.\s*A\.?"
    r"|EIRELI"
    r"|MEI"
    r"|ME"
    r"|EPP"
    r")"
    r"[\s,.;\-/]*$",
    flags=re.IGNORECASE,
)


def calcular_data_operacional(agora: datetime, hora_virada: int = 6) -> date:
    """Calcula o dia operacional considerando a hora de virada do perfil.

    Para ``hora_virada=6`` (filiais), entre 00:00 e 05:59 o dia pertence ao
    carregamento da noite anterior; para ``hora_virada=0`` (clientes), segue o
    dia calendario corrente.
    """
    if agora.hour < hora_virada:
        return agora.date() - timedelta(days=1)
    return agora.date()


def janela_datas_consulta(data_op: date, cfg: OpcConfig) -> tuple[str, str]:
    """Devolve ``(dt_ini, dt_fim)`` em YYYYMMDD para bind na consulta Oracle."""
    dt_ini = data_op - timedelta(days=cfg.janela_atraso_dias)
    dt_fim = data_op + timedelta(days=1)
    return dt_ini.strftime("%Y%m%d"), dt_fim.strftime("%Y%m%d")


def janela_datas_consulta_unificada(
    data_op_filiais: date, data_op_clientes: date, cfg: OpcConfig
) -> tuple[str, str]:
    """Devolve a janela unificada cobrindo os dias operacionais de filiais e clientes."""
    ini_f, fim_f = janela_datas_consulta(data_op_filiais, cfg)
    ini_c, fim_c = janela_datas_consulta(data_op_clientes, cfg)
    return min(ini_f, ini_c), max(fim_f, fim_c)


def parse_expedirem(valor: Any) -> date | None:
    """Converte EXPEDIREM (YYYYMMDD, YYYY-MM-DD ou date) para date."""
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


def normalizar_cliente(cliente: Any) -> str:
    """Remove sufixos juridicos no fim do nome preservando o nome comercial."""
    original = _RE_ESPACOS.sub(" ", str(cliente or "").strip())
    if not original:
        return ""
    atual = original
    while True:
        proximo = _RE_SUFIXO_CLIENTE.sub("", atual).strip(" ,.;-/")
        if proximo == atual:
            break
        atual = proximo
        if not atual:
            return original
    return atual or original


def normalizar_destino(nome: Any, tipo_destino: str) -> str:
    """Normaliza o nome do destino conforme a classificacao (FILIAL ou CLIENTE)."""
    if str(tipo_destino or "").strip().upper() == TIPO_DESTINO_CLIENTE:
        return normalizar_cliente(nome)
    return normalizar_filial(nome)


def resolver_tipo_destino(row: dict[str, Any]) -> str:
    """Resolve ``FILIAL`` ou ``CLIENTE`` usando TIPO_DESTINO ou fallback deterministico."""
    bruto = str(row.get("TIPO_DESTINO") or "").strip().upper()
    if bruto in (TIPO_DESTINO_FILIAL, TIPO_DESTINO_CLIENTE):
        return bruto
    filial_raw = str(row.get("FILIAL_RAW") or row.get("FILIAL") or "").strip().upper()
    if filial_raw.startswith("CR-"):
        return TIPO_DESTINO_FILIAL
    tipo_pedido = _to_int(row.get("TIPO_PEDIDO"))
    if tipo_pedido in (0, TIPO_PEDIDO_TERCEIROS):
        return TIPO_DESTINO_CLIENTE
    return TIPO_DESTINO_FILIAL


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


def _fmt_limite_horas(valor: float) -> str:
    return str(int(valor)) if float(valor).is_integer() else f"{valor:g}"


def ob_esta_pronta(
    row: dict[str, Any],
    cfg: OpcConfig,
    *,
    janela: str | None = None,
    tipo_destino: str | None = None,
) -> bool:
    """Indica se a OB conta como 'pronta' no placar do seu bloco.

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
    destino = tipo_destino or resolver_tipo_destino(row)
    perfil = cfg.perfil_para(destino)
    if janela == "D-1" and perfil.excluir_expedicao_d1:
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
    horas: float | None,
    janela: str,
    cfg: OpcConfig,
    perfil: PerfilClassificacaoConfig,
) -> tuple[bool, list[str]]:
    if janela == "D-1" and perfil.excluir_expedicao_d1:
        return False, []
    if cfg.horas_parado_expedicao_150 <= 0:
        return True, ["FALTA EMBALAR"]
    if horas is not None and horas > cfg.horas_parado_expedicao_150:
        return True, [f">{_fmt_limite_horas(cfg.horas_parado_expedicao_150)}h EXP"]
    return False, []


def _avaliar_corte_horas(
    horas: float | None, limite: float, tag: str
) -> tuple[bool, list[str]]:
    if horas is not None and horas > limite:
        return True, [tag]
    return False, []


def _avaliar_d1(
    row: dict[str, Any],
    fase: int | None,
    horas: float | None,
    cfg: OpcConfig,
    perfil: PerfilClassificacaoConfig,
) -> tuple[bool, list[str]]:
    if fase in perfil.fases_pre_tin_d1:
        return True, ["PRÉ-TIN"]
    if fase in perfil.fases_pre_tin_parada_d1:
        return _avaliar_corte_horas(
            horas,
            perfil.horas_parado_pre_tin_d1,
            f">{_fmt_limite_horas(perfil.horas_parado_pre_tin_d1)}h RMC",
        )
    if fase == cfg.fase_tingimento:
        return _avaliar_corte_horas(
            horas,
            perfil.horas_parado_tin_d1,
            f">{_fmt_limite_horas(perfil.horas_parado_tin_d1)}h TIN",
        )
    ok_pos, tags_pos = _avaliar_corte_horas(
        horas,
        perfil.horas_parado_pos_tin_d1,
        f">{_fmt_limite_horas(perfil.horas_parado_pos_tin_d1)}h PÓS-TIN",
    )
    if perfil.alertar_nc_cq_d1 and fase == cfg.fase_cq and _tem_nc_cq(row):
        return True, tags_pos
    return ok_pos, tags_pos


def avaliar_elegibilidade(
    row: dict[str, Any],
    janela: str,
    cfg: OpcConfig,
    *,
    tipo_destino: str | None = None,
) -> tuple[bool, list[str]]:
    """Avalia se a OB entra na lista de alerta e devolve tags de risco de negocio."""
    status = _to_int(row.get("OB_STATUS"))
    if status is None or status == 0:
        return False, []

    destino = tipo_destino or resolver_tipo_destino(row)
    perfil = cfg.perfil_para(destino)
    fase = _to_int(row.get("CODIGO_FASE"))
    horas = _to_float(row.get("HORAS_PARADO"))

    if fase == cfg.fase_expedicao:
        return _avaliar_expedicao(horas, janela, cfg, perfil)

    if janela in ("ATRASADO", "D0"):
        return True, []

    if janela == "D-1":
        return _avaliar_d1(row, fase, horas, cfg, perfil)

    return False, []


def deve_silenciar_madrugada(
    agora: datetime,
    contagem_janelas: dict[str, int],
    cfg: OpcConfig,
    *,
    tipo_destino: str = TIPO_DESTINO_FILIAL,
) -> bool:
    """Silencia disparos entre 00:00 e (hora_fim_madrugada - 1):59 quando so ha D-1."""
    perfil = cfg.perfil_para(tipo_destino)
    if not perfil.silenciar_madrugada_so_d1:
        return False
    if agora.hour >= cfg.hora_fim_madrugada:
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
    resultado_bloco: dict[str, Any],
    estado_anterior_bloco: dict[str, dict[str, Any]],
    cfg: OpcConfig,
    *,
    tipo_destino: str = TIPO_DESTINO_FILIAL,
) -> bool:
    """Quando ha apenas D-1 (ATRASADO=0 e D0=0), silencia sem mudanca relevante."""
    perfil = cfg.perfil_para(tipo_destino)
    if not perfil.so_d1_enviar_se_mudanca:
        return False
    contagem = resultado_bloco.get("contagem_janelas", {})
    if int(contagem.get("ATRASADO", 0)) > 0 or int(contagem.get("D0", 0)) > 0:
        return False
    alertas = resultado_bloco.get("rows", [])
    if not alertas:
        return False
    return not houve_mudanca_relevante_d1(alertas, estado_anterior_bloco)


def _acumular_placar(
    placar_acc: dict[tuple[str, str, str], dict[str, Any]],
    row: dict[str, Any],
    janela: str,
    cfg: OpcConfig,
    *,
    tipo_destino: str,
) -> None:
    filial_raw = str(row.get("FILIAL") or "").strip()
    filial_curta = normalizar_destino(filial_raw, tipo_destino)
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
    pronta = ob_esta_pronta(row, cfg, janela=janela, tipo_destino=tipo_destino)
    placar_acc[chave_placar]["prontas" if pronta else "pendentes"] += 1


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


def _extrair_flags_e_tags(
    row: dict[str, Any],
    ob_id: str,
    tags_risco: list[str],
    prev: dict[str, dict[str, Any]],
    destino: str,
) -> tuple[bool, str, list[str]]:
    fase_cod = _to_int(row.get("CODIGO_FASE"))
    tipo_pedido = _to_int(row.get("TIPO_PEDIDO"))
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
    eh_terceiros = (
        destino == TIPO_DESTINO_CLIENTE and tipo_pedido == TIPO_PEDIDO_TERCEIROS
    )
    todas_tags = (
        list(tags_risco)
        + _tags_evolucao(ob_id, fase_cod, prev)
        + (["NC CQ"] if cq_detalhe.startswith("NC:") else [])
        + (["TERC"] if eh_terceiros else [])
        + (["COMPL"] if eh_complemento else [])
    )
    return eh_complemento, cq_detalhe, todas_tags


def _montar_item_alerta(
    row: dict[str, Any],
    ob_id: str,
    janela: str,
    tags_risco: list[str],
    prev: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    destino = resolver_tipo_destino(row)
    filial_raw = str(row.get("FILIAL") or "").strip()
    horas = _to_float(row.get("HORAS_PARADO"))
    eh_complemento, cq_detalhe, todas_tags = _extrair_flags_e_tags(
        row, ob_id, tags_risco, prev, destino
    )
    return {
        "NUMERO_OB": ob_id,
        "PEDIDO": _to_int(row.get("PEDIDO")),
        "TIPO_PEDIDO": _to_int(row.get("TIPO_PEDIDO")),
        "SUBTIPO_PEDIDO": _to_int(row.get("SUBTIPO_PEDIDO")),
        "TIPO_DESTINO": destino,
        "PROGRAMACAO": str(row.get("PROGRAMACAO") or "").strip() or "-",
        "OBS_ITEM": str(row.get("OBS_ITEM") or "").strip(),
        "EH_COMPLEMENTO": eh_complemento,
        "CQ_DETALHE": cq_detalhe,
        "CQ_OBS_RAW": str(row.get("CQ_OBS_TEXTO") or "").strip(),
        "JANELA": janela,
        "EXPEDIREM": str(row.get("EXPEDIREM") or "").strip(),
        "FILIAL": normalizar_destino(filial_raw, destino),
        "FILIAL_RAW": filial_raw,
        "PLACA_KANBAN": str(row.get("PLACA_KANBAN") or "").strip() or "-",
        "ALTERNATIVO": str(row.get("ALTERNATIVO") or "").strip() or "-",
        "DESCRICAO": str(row.get("DESCRICAO") or "").strip() or "-",
        "SEQUENCIA_FASE": _to_int(row.get("SEQUENCIA_FASE")),
        "CODIGO_FASE": _to_int(row.get("CODIGO_FASE")),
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
    row: dict[str, Any], data_op: date, cfg: OpcConfig
) -> tuple[int, str] | None:
    """Retorna (ob_num, janela), None se fora da janela, ou (-1, '') se invalida."""
    dt_exp = parse_expedirem(row.get("EXPEDIREM"))
    ob_num = _to_int(row.get("NUMERO_OB"))
    status = _to_int(row.get("OB_STATUS"))
    if dt_exp is None or ob_num is None or ob_num <= 0 or status is None:
        return -1, ""
    janela = classificar_janela(dt_exp, data_op, cfg.janela_atraso_dias)
    return (ob_num, janela) if janela is not None else None


def _registro_estado_ob(
    item: dict[str, Any], janela: str, tipo_destino: str
) -> dict[str, Any]:
    return {
        "tipo_destino": tipo_destino,
        "janela": janela,
        "codigo_fase": item["CODIGO_FASE"],
        "expedirem": item["EXPEDIREM"],
        "filial": item["FILIAL"],
        "nc_cq": _extrair_assinatura_nc(item["CQ_DETALHE"]),
    }


def _processar_linhas(
    raw_rows: list[dict[str, Any]],
    data_op: date,
    cfg: OpcConfig,
    prev: dict[str, dict[str, Any]],
    *,
    tipo_destino: str,
) -> tuple[
    dict[tuple[str, str, str], dict[str, Any]],
    list[dict[str, Any]],
    dict[str, dict[str, Any]],
    tuple[int, int],
]:
    placar_acc: dict[tuple[str, str, str], dict[str, Any]] = {}
    alertas: list[dict[str, Any]] = []
    novo_estado: dict[str, dict[str, Any]] = {}
    contagem = [0, 0]

    for row in raw_rows:
        validada = _validar_linha_para_janela(row, data_op, cfg)
        if validada is None:
            continue
        if validada[0] < 0:
            contagem[1] += 1
            continue

        contagem[0] += 1
        _acumular_placar(placar_acc, row, validada[1], cfg, tipo_destino=tipo_destino)
        elegivel, tags_risco = avaliar_elegibilidade(
            row, validada[1], cfg, tipo_destino=tipo_destino
        )
        if not elegivel:
            continue

        item = _montar_item_alerta(row, str(validada[0]), validada[1], tags_risco, prev)
        alertas.append(item)
        novo_estado[str(validada[0])] = _registro_estado_ob(
            item, validada[1], tipo_destino
        )

    return placar_acc, alertas, novo_estado, (contagem[0], contagem[1])


def fatiar_estado_por_destino(
    estado_anterior: dict[str, dict[str, Any]] | None,
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Separa o estado persistido em ``(prev_filiais, prev_clientes)``."""
    prev_filiais: dict[str, dict[str, Any]] = {}
    prev_clientes: dict[str, dict[str, Any]] = {}
    if not estado_anterior:
        return prev_filiais, prev_clientes
    for ob_id, entry in estado_anterior.items():
        if not isinstance(entry, dict):
            continue
        destino = str(entry.get("tipo_destino") or TIPO_DESTINO_FILIAL).strip().upper()
        if destino == TIPO_DESTINO_CLIENTE:
            prev_clientes[ob_id] = entry
        else:
            prev_filiais[ob_id] = entry
    return prev_filiais, prev_clientes


def _processar_bloco(
    rows_bloco: list[dict[str, Any]],
    data_op_bloco: date,
    cfg: OpcConfig,
    prev_bloco: dict[str, dict[str, Any]],
    *,
    tipo_destino: str,
) -> dict[str, Any]:
    perfil = cfg.perfil_para(tipo_destino)
    if not perfil.habilitado:
        return {
            "tipo_destino": tipo_destino,
            "habilitado": False,
            "data_operacional": data_op_bloco.isoformat(),
            "total_alertas": 0,
            "validadas": 0,
            "rejeitadas": 0,
            "d1_suprimidas": 0,
            "contagem_janelas": {"ATRASADO": 0, "D0": 0, "D-1": 0},
            "placar": [],
            "rows": [],
            "next_state": {},
        }

    placar_acc, alertas, novo_estado, (validadas, rejeitadas) = _processar_linhas(
        rows_bloco, data_op_bloco, cfg, prev_bloco, tipo_destino=tipo_destino
    )
    d1_suprimidas = 0
    if perfil.ocultar_d1_com_dia_atual and any(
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
        "tipo_destino": tipo_destino,
        "habilitado": True,
        "data_operacional": data_op_bloco.isoformat(),
        "total_alertas": len(alertas),
        "validadas": validadas,
        "rejeitadas": rejeitadas,
        "d1_suprimidas": d1_suprimidas,
        "contagem_janelas": contagem_janelas,
        "placar": _finalizar_placar(placar_acc),
        "rows": alertas,
        "next_state": novo_estado,
    }


def _combinar_blocos(
    bloco_filiais: dict[str, Any],
    bloco_clientes: dict[str, Any],
    data_op_filiais: date,
    data_op_clientes: date,
) -> dict[str, Any]:
    contagem_janelas = {
        janela: (
            int(bloco_filiais["contagem_janelas"][janela])
            + int(bloco_clientes["contagem_janelas"][janela])
        )
        for janela in ("ATRASADO", "D0", "D-1")
    }
    alertas_totais = list(bloco_filiais["rows"]) + list(bloco_clientes["rows"])
    return {
        "data_operacional": data_op_filiais.isoformat(),
        "data_operacional_filiais": data_op_filiais.isoformat(),
        "data_operacional_clientes": data_op_clientes.isoformat(),
        "total_alertas": len(alertas_totais),
        "validadas": int(bloco_filiais["validadas"]) + int(bloco_clientes["validadas"]),
        "rejeitadas": int(bloco_filiais["rejeitadas"])
        + int(bloco_clientes["rejeitadas"]),
        "d1_suprimidas": int(bloco_filiais["d1_suprimidas"])
        + int(bloco_clientes["d1_suprimidas"]),
        "contagem_janelas": contagem_janelas,
        "placar_filiais": bloco_filiais["placar"],
        "placar_clientes": bloco_clientes["placar"],
        "blocos": {"filiais": bloco_filiais, "clientes": bloco_clientes},
        "rows": alertas_totais,
        "next_state": {**bloco_filiais["next_state"], **bloco_clientes["next_state"]},
    }


def processar_extracao(
    raw_rows: list[dict[str, Any]],
    data_op_filiais: date,
    cfg: OpcConfig,
    estado_anterior: dict[str, dict[str, Any]] | None = None,
    *,
    data_op_clientes: date | None = None,
) -> dict[str, Any]:
    """Processa linhas do Oracle em blocos independentes (filiais e clientes)."""
    dt_clientes = data_op_clientes if data_op_clientes is not None else data_op_filiais
    prev_filiais, prev_clientes = fatiar_estado_por_destino(estado_anterior)

    rows_filiais = [
        row for row in raw_rows if resolver_tipo_destino(row) != TIPO_DESTINO_CLIENTE
    ]
    rows_clientes = [
        row for row in raw_rows if resolver_tipo_destino(row) == TIPO_DESTINO_CLIENTE
    ]

    bloco_filiais = _processar_bloco(
        rows_filiais,
        data_op_filiais,
        cfg,
        prev_filiais,
        tipo_destino=TIPO_DESTINO_FILIAL,
    )
    bloco_clientes = _processar_bloco(
        rows_clientes,
        dt_clientes,
        cfg,
        prev_clientes,
        tipo_destino=TIPO_DESTINO_CLIENTE,
    )
    return _combinar_blocos(bloco_filiais, bloco_clientes, data_op_filiais, dt_clientes)
