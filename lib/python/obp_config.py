"""Configuracao compartilhada de fases monitoradas para OBP-04 (OBs Paradas Fase).

`format_message.py` e `generate_phase_cards.py` definiam `DEFAULT_FASES_MONITORADAS`
e as funcoes auxiliares que a consomem de forma independente. Ao longo do tempo os
dois arquivos divergiram em `threshold_dias` e no responsavel de algumas fases, o que
podia fazer a mensagem de texto e o card de imagem da MESMA execucao reportarem
conjuntos diferentes de OBs paradas para o mesmo destinatario (achado de revisao
OBP-04 Q1, severidade critica). Este modulo passa a ser a fonte unica de verdade
para os dois scripts, seguindo a convencao de `lib/python/` do projeto para codigo
compartilhado entre scripts de dominio (CLAUDE.md).

Reconciliacao dos valores que divergiam entre os dois arquivos: `generate_phase_cards.py`
foi adotado como fonte da verdade (arquivo mais recentemente mantido — inclui a fase 47,
ausente em format_message.py, e um contato dedicado `_LIDER_CQ` para a fase 160 em vez
do fallback generico `_EQUIPE_QUALIDADE`). Os valores abaixo refletem exatamente o que
estava em `generate_phase_cards.py` antes desta consolidacao:

- Fase 20 (RMC): threshold_dias = 1 (format_message.py tinha 3)
- Fase 45 (CDC): threshold_dias = 0.1 (format_message.py tinha 0.5)
- Fase 46 (PPA): threshold_dias = 1 (format_message.py tinha 0.25)
- Fase 47 (UMM): ausente em format_message.py, incluida aqui
- Fase 160 (CDQ): responsavel = _LIDER_CQ (format_message.py usava _EQUIPE_QUALIDADE)
- Fase 165 (CDF): threshold_dias = 0.1 (format_message.py tinha 1)
"""

from __future__ import annotations

import json
import math
import os
import re
import sys
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Any


def _join_responsavel(numeros: list[Any]) -> str:
    return " @".join(
        str(x).strip() for x in numeros if x is not None and str(x).strip()
    )


def _resolve_contato(contato: Any) -> str:
    """Resolve uma entrada de 'contatos': objeto {nome, numero}, lista desses, ou string legada."""
    if contato is None:
        return ""
    if isinstance(contato, list):
        return _join_responsavel(
            [c.get("numero", "") if isinstance(c, dict) else c for c in contato]
        )
    if isinstance(contato, dict):
        numero = contato.get("numero")
        return "" if numero is None else str(numero).strip()
    return str(contato).strip()


@dataclass(frozen=True)
class FaseConfig:
    descricao: str
    threshold_dias: float
    responsavel: str
    ativo: bool = True


def _load_contatos_from_env() -> dict[str, str]:
    """Mesmas chaves de referencia de 'responsavel' em fases_monitoradas, valor lido do .env.

    Le os.environ diretamente porque `obp_config` e importado uma unica vez por processo:
    uma vez em `sys.modules`, seu corpo nao roda de novo, entao os testes que fazem
    `monkeypatch.setenv(...)` antes de chamar `_load_config` ou recarregar os scripts
    so veem o valor atualizado se a leitura for feita aqui, em tempo de chamada.
    """
    return {
        "lider_1_turno": os.environ.get("OBP_CONTATO_LIDER_1_TURNO", ""),
        "lider_reserva_1_turno": os.environ.get(
            "OBP_CONTATO_LIDER_RESERVA_1_TURNO", ""
        ),
        "lider_2_turno": os.environ.get("OBP_CONTATO_LIDER_2_TURNO", ""),
        "lider_reserva_2_turno": os.environ.get(
            "OBP_CONTATO_LIDER_RESERVA_2_TURNO", ""
        ),
        "lider_3_turno": os.environ.get("OBP_CONTATO_LIDER_3_TURNO", ""),
        "lider_reserva_3_turno": os.environ.get(
            "OBP_CONTATO_LIDER_RESERVA_3_TURNO", ""
        ),
        "lider_cq": os.environ.get("OBP_CONTATO_LIDER_CQ", ""),
        "equipe_cq": _join_responsavel(
            os.environ.get("OBP_CONTATO_EQUIPE_CQ", "").split(",")
        ),
    }


def _default_fases_monitoradas() -> dict[str, FaseConfig]:
    """Constroi o mapa padrao de fases lendo contatos do ambiente em tempo de chamada."""
    c = _load_contatos_from_env()
    return {
        "20": FaseConfig("RMC-REVISÃO MALHA CRUA", 1, c["lider_3_turno"]),
        "25": FaseConfig("CDP-CONFERENCIA DE PESO", 0.5, c["equipe_cq"], ativo=False),
        "26": FaseConfig("IVF-INVERSÃO P/FELPAGEM", 1, c["lider_3_turno"]),
        "45": FaseConfig("CDC-CONFERENCIA DE COR", 0.1, c["lider_reserva_3_turno"]),
        "46": FaseConfig("PPA-PREPARAÇÃO AMACIANTE", 1, c["lider_1_turno"]),
        "47": FaseConfig("UMM-UMEDECIMENTO DE MALHA", 0.5, c["lider_reserva_3_turno"]),
        "50": FaseConfig("HID-HIDRO UMIDO", 1, c["lider_1_turno"]),
        "55": FaseConfig("HIS-HIDRO SECO", 1, c["lider_1_turno"]),
        "60": FaseConfig("SEC-SECADOR", 1, c["lider_1_turno"]),
        "65": FaseConfig("FEL-FELPAGEM", 1, c["lider_reserva_1_turno"]),
        "70": FaseConfig("CLB-CALANDRA DE BRILHO", 1, c["lider_reserva_1_turno"]),
        "80": FaseConfig("CLC-CALANDRA DE COMPACTACAO", 1, c["lider_reserva_1_turno"]),
        "90": FaseConfig("ABR-ABRIDOR", 1, c["lider_2_turno"]),
        "100": FaseConfig("RAU-RAMAR UMIDO", 1, c["lider_2_turno"]),
        "110": FaseConfig("RAS-RAMAR SECO", 1, c["lider_2_turno"]),
        "150": FaseConfig("EXP-EXPEDICAO ACABADO", 1, c["lider_reserva_2_turno"]),
        "160": FaseConfig("CDQ-CONTROLE DE QUALIDADE", 1, c["lider_cq"]),
        "165": FaseConfig("CDF-CONFERÊNCIA DE FELPA", 0.1, c["equipe_cq"]),
    }


# Contatos reais (nome/numero) nunca ficam no codigo-fonte nem no config.json —
# vivem só no .env local (nao versionado), lido via os.environ pelo run.ps1/Lib-Config.psm1.
# Sem .env configurado, o fallback abaixo fica vazio e a mensagem sai sem mencao.
DEFAULT_FASES_MONITORADAS: dict[str, FaseConfig] = _default_fases_monitoradas()
DEFAULT_PHASE_ORDER: list[int] = [
    20,
    46,
    47,
    50,
    55,
    60,
    90,
    100,
    110,
    26,
    65,
    25,
    45,
    80,
    70,
    160,
    165,
    150,
]
DEFAULT_MAX_OBS = 10

_PREFIX_RE = re.compile(r"^[A-Z0-9]{2,5}-")
_PREPOSICOES_LOWER = frozenset({"de", "da", "do", "das", "dos", "e", "p/"})
_MAPEAMENTO_FASES: dict[str, str] = {
    "REVISAO MALHA CRUA": "Revisão Malha Crua",
    "REVISAO": "Revisão",
    "CONFERENCIA DE PESO": "Conferência de Peso",
    "INVERSAO P/FELPAGEM": "Inversão p/ Felpagem",
    "INVERSAO P/ FELPAGEM": "Inversão p/ Felpagem",
    "CONFERENCIA DE COR": "Conferência de Cor",
    "PREPARACAO AMACIANTE": "Preparação Amaciante",
    "UMEDECIMENTO DE MALHA": "Umedecimento de Malha",
    "HIDRO UMIDO": "Hidro Úmido",
    "HIDRO SECO": "Hidro Seco",
    "SECADOR": "Secador",
    "FELPAGEM": "Felpagem",
    "CALANDRA DE BRILHO": "Calandra de Brilho",
    "CALANDRA DE COMPACTACAO": "Calandra de Compactação",
    "ABRIDOR": "Abridor",
    "RAMAR UMIDO": "Ramar Úmido",
    "RAMAR SECO": "Ramar Seco",
    "EXPEDICAO ACABADO": "Expedição Acabado",
    "CONTROLE DE QUALIDADE": "Controle de Qualidade",
    "CONFERENCIA DE FELPA": "Conferência de Felpa",
    "CONFERENCIA": "Conferência",
    "PRODUCAO": "Produção",
    "COMPACTACAO": "Compactação",
}


def _chave_fase_sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return " ".join(sem_acentos.upper().split())


def normalize_fase(fase: str) -> str:
    """Normaliza nome da fase removendo sigla inicial e aplicando acentuação PT-BR."""
    clean = _PREFIX_RE.sub("", fase.strip()).strip()
    chave = _chave_fase_sem_acento(clean)
    if chave in _MAPEAMENTO_FASES:
        return _MAPEAMENTO_FASES[chave]

    palavras = clean.title().split()
    return " ".join(
        p.lower() if idx > 0 and p.lower() in _PREPOSICOES_LOWER else p
        for idx, p in enumerate(palavras)
    )


def _codigo_fase_key(ob: dict[str, Any]) -> str | None:
    """Normaliza CODIGO_FASE (int/float/str vindos do Oracle) para a chave usada em fases_monitoradas."""
    raw = ob.get("CODIGO_FASE")
    if raw is None or isinstance(raw, bool):
        return None
    try:
        num = float(raw)
        if not math.isfinite(num):
            return None
        return str(int(num))
    except (TypeError, ValueError, OverflowError):
        return None


def get_fase_config(
    codigo_key: str | None, fases_monitoradas: dict[str, FaseConfig]
) -> FaseConfig | None:
    if codigo_key is None:
        return None
    return fases_monitoradas.get(codigo_key)


def fmt_dias(dias: Any) -> str:
    if dias is None or isinstance(dias, bool):
        return "—"
    try:
        num = float(dias)
    except (TypeError, ValueError):
        return str(dias)
    except OverflowError:
        return "—"
    if not math.isfinite(num):
        return "—"
    return f"{num:.1f}".replace(".", ",")


def fmt_kg(kilos: Any) -> str:
    if kilos is None or isinstance(kilos, bool):
        return "—"
    try:
        num = float(kilos)
    except (TypeError, ValueError):
        return str(kilos)
    except OverflowError:
        return "—"
    if not math.isfinite(num):
        return "—"
    return f"{num:,.0f}".replace(",", ".")


def _phase_sort_key(codigo_fase: int, ordem: list[int]) -> int:
    return ordem.index(codigo_fase) if codigo_fase in ordem else len(ordem)


def group_obs_by_phase(
    filtradas: list[dict[str, Any]],
    phase_order: list[int],
) -> list[tuple[int, list[dict[str, Any]]]]:
    """Agrupa OBs filtradas por CODIGO_FASE e ordena fases/OBs por criticidade.

    Nao aplica nenhum teto de quantidade — cada script chamador aplica seu proprio
    limite (max_obs, altura de card, etc.) sobre o resultado, mas ambos partem do
    MESMO conjunto de fases. Antes desta funcao existir, format_message.py cortava
    max_obs GLOBALMENTE antes de agrupar (podendo excluir fases inteiras por
    saturacao de outra fase mais critica) enquanto generate_phase_cards.py agrupava
    por fase primeiro — a mesma execucao podia reportar conjuntos de fases
    diferentes na mensagem de texto e nos cards de imagem (achado de revisao
    OBP-04 Q1, mesma classe de bug que motivou a criacao deste modulo).
    """
    grupos: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ob in filtradas:
        codigo_key = _codigo_fase_key(ob)
        codigo = int(codigo_key) if codigo_key is not None else 0
        grupos[codigo].append(ob)
    grupos_ordenados = sorted(
        grupos.items(),
        key=lambda kv: (
            _phase_sort_key(kv[0], phase_order),
            -max(o["_dias_float"] for o in kv[1]),
        ),
    )
    for _, obs_fase in grupos_ordenados:
        obs_fase.sort(key=lambda o: o["_dias_float"], reverse=True)
    return grupos_ordenados


def _apply_phase_filter(
    ob: dict[str, Any], codigo_key: str | None, phase_filters: dict[str, Any]
) -> bool:
    """Retorna True se o OB deve ser ignorado (filtro não satisfeito)."""
    regras = phase_filters.get(codigo_key) if codigo_key is not None else None
    if not regras:
        return False
    for campo, valor_esperado in regras.items():
        raw = ob.get(campo)
        if isinstance(raw, bool):
            val: Any = raw
        elif isinstance(raw, int):
            val = raw
        elif isinstance(raw, (float, str)):
            try:
                num = float(raw.strip()) if isinstance(raw, str) else float(raw)
                val = int(num) if math.isfinite(num) and num.is_integer() else raw
            except (TypeError, ValueError, OverflowError):
                val = raw
        else:
            try:
                val = int(raw) if raw is not None else raw
            except (TypeError, ValueError, OverflowError):
                val = raw
        if isinstance(val, bool) != isinstance(valor_esperado, bool):
            return True
        if val != valor_esperado:
            return True
    return False


def _filter_obs(
    obs: list[dict[str, Any]],
    fases_monitoradas: dict[str, FaseConfig],
    phase_filters: dict[str, Any],
) -> list[dict[str, Any]]:
    filtradas: list[dict[str, Any]] = []
    for ob in obs:
        codigo_key = _codigo_fase_key(ob)
        cfg = get_fase_config(codigo_key, fases_monitoradas)
        if cfg is None or not cfg.ativo:
            continue
        dias_raw = ob.get("DIAS_PARADO")
        if isinstance(dias_raw, bool):
            continue
        try:
            dias = float(dias_raw or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if not math.isfinite(dias) or dias < cfg.threshold_dias:
            continue
        if _apply_phase_filter(ob, codigo_key, phase_filters):
            continue
        filtradas.append({**ob, "_threshold": cfg.threshold_dias, "_dias_float": dias})
    return filtradas


def _parse_threshold_dias(dados: dict[str, Any], codigo: Any) -> float:
    thr_raw = dados.get("threshold_dias", 1)
    if isinstance(thr_raw, bool):
        raise ValueError(
            f"threshold_dias invalido para fase {codigo}: bool nao permitido"
        )
    thr = float(thr_raw)
    if not math.isfinite(thr) or thr < 0:
        raise ValueError(
            f"threshold_dias invalido para fase {codigo}: deve ser finito e >= 0"
        )
    return thr


def _parse_int_estrito(val: Any, nome: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        raise ValueError(f"{nome} deve ser inteiro")
    return val


def _parse_filtros_fase(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("filtros_por_codigo_fase deve ser um objeto JSON")
    filtros: dict[str, Any] = {}
    for k, v in raw.items():
        if not isinstance(v, dict):
            raise ValueError(f"filtros_por_codigo_fase['{k}'] deve ser um objeto JSON")
        filtros[str(k)] = v
    return filtros


def _parse_phase_order(ordem_raw: Any) -> list[int]:
    if isinstance(ordem_raw, dict):
        return [_parse_int_estrito(int(k), "ordem_codigos_fase") for k in ordem_raw]
    if isinstance(ordem_raw, list):
        return [_parse_int_estrito(c, "ordem_codigos_fase") for c in ordem_raw]
    raise ValueError("ordem_codigos_fase deve ser uma lista ou objeto JSON")


def _parse_fases_monitoradas(
    cfg: dict[str, Any], contatos: dict[str, str]
) -> dict[str, FaseConfig]:
    if "fases_monitoradas" not in cfg:
        return _default_fases_monitoradas()
    fases_cfg = cfg["fases_monitoradas"]
    if not isinstance(fases_cfg, dict) or not fases_cfg:
        raise ValueError("fases_monitoradas deve ser um objeto JSON nao vazio")
    fases_monitoradas: dict[str, FaseConfig] = {}
    for codigo, dados in fases_cfg.items():
        if not isinstance(dados, dict):
            raise ValueError(f"fases_monitoradas['{codigo}'] deve ser um objeto JSON")
        ativo_raw = dados.get("ativo", True)
        if not isinstance(ativo_raw, bool):
            raise ValueError(f"fases_monitoradas['{codigo}'].ativo deve ser booleano")
        resp_ref = dados.get("responsavel", "")
        responsavel = (
            contatos[resp_ref]
            if isinstance(resp_ref, str) and resp_ref in contatos
            else _resolve_contato(resp_ref)
        )
        fases_monitoradas[str(codigo)] = FaseConfig(
            descricao=str(dados.get("descricao", "")),
            threshold_dias=_parse_threshold_dias(dados, codigo),
            responsavel=responsavel,
            ativo=ativo_raw,
        )
    return fases_monitoradas


def _load_config(
    config_file: str | os.PathLike[str],
) -> tuple[dict[str, FaseConfig], int, dict[str, Any], list[int]]:
    """Le config.json; falha explicita (sys.exit(1)) se o arquivo existir mas nao puder
    ser interpretado — configuracao invalida e erro real, nao caso a tolerar
    silenciosamente (achado de revisao OBP-04 Q3: os dois scripts chamadores tinham
    tratamento divergente para essa falha; ambos agora se comportam igual via este
    helper compartilhado)."""
    max_obs = DEFAULT_MAX_OBS
    phase_filters: dict[str, Any] = {}
    phase_order = list(DEFAULT_PHASE_ORDER)
    if not os.path.exists(config_file):
        return _default_fases_monitoradas(), max_obs, phase_filters, phase_order
    try:
        with open(config_file, encoding="utf-8-sig") as f:
            cfg = json.load(f)
        if not isinstance(cfg, dict):
            raise ValueError("config.json deve conter um objeto JSON")
        max_obs = _parse_int_estrito(
            cfg.get("max_obs_por_mensagem", DEFAULT_MAX_OBS), "max_obs_por_mensagem"
        )
        if max_obs < 1:
            raise ValueError("max_obs_por_mensagem deve ser >= 1")
        phase_filters = _parse_filtros_fase(cfg.get("filtros_por_codigo_fase", {}))
        phase_order = _parse_phase_order(
            cfg.get("ordem_codigos_fase", DEFAULT_PHASE_ORDER)
        )
        fases_monitoradas = _parse_fases_monitoradas(cfg, _load_contatos_from_env())
    except (OSError, ValueError, TypeError, AttributeError, OverflowError) as e:
        # Tipos do bloco acima: OSError (leitura), ValueError (JSON invalido, int/float
        # de texto ruim), TypeError (int/float de None ou de lista) e AttributeError
        # (.get/.items sobre valor de tipo errado no JSON) e OverflowError (int() de
        # Infinity/1e999, que o json aceita como float inf).
        # config.json existe mas nao pode ser interpretado: falhar explicitamente em vez de
        # degradar silenciosamente para defaults hardcoded, que podem estar desatualizados
        # em relacao ao config de producao (thresholds, fases ativas).
        print(
            f"[ERROR] config.json existe mas falhou ao processar: {e}. "
            "Corrija o arquivo antes de reexecutar; defaults hardcoded nao serao usados como fallback silencioso.",
            file=sys.stderr,
        )
        sys.exit(1)
    return fases_monitoradas, max_obs, phase_filters, phase_order
