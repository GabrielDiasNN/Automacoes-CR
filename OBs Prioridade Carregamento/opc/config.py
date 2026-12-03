# {
#   "version": "2.0.0",
#   "description": "Configuracao validada por bloco (geral, filiais, clientes) da OPC-08"
# }
"""Configuracao tipada e validada da automacao OBs Prioridade Carregamento (OPC-08)."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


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
    raw: dict[str, Any], chave: str, default: tuple[int, ...] | list[int]
) -> tuple[int, ...]:
    fases_raw = raw.get(chave, list(default))
    if not isinstance(fases_raw, (list, tuple)) or any(
        isinstance(x, bool) or not isinstance(x, int) or x < 0 for x in fases_raw
    ):
        raise ValueError(f"{chave} deve ser uma lista de inteiros >= 0")
    return tuple(fases_raw)


@dataclass(frozen=True)
class PerfilClassificacaoConfig:  # pylint: disable=too-many-instance-attributes
    """Parametros operacionais especificos de um perfil de destino (filiais ou clientes)."""

    habilitado: bool = True
    hora_virada_dia: int = 6
    fases_pre_tin_d1: tuple[int, ...] = (10,)
    fases_pre_tin_parada_d1: tuple[int, ...] = (20,)
    horas_parado_pre_tin_d1: float = 4.0
    horas_parado_pos_tin_d1: float = 12.0
    horas_parado_tin_d1: float = 24.0
    excluir_expedicao_d1: bool = True
    alertar_nc_cq_d1: bool = True
    ocultar_d1_com_dia_atual: bool = True
    silenciar_madrugada_so_d1: bool = True
    so_d1_enviar_se_mudanca: bool = True

    @classmethod
    def from_dict(
        cls,
        raw: dict[str, Any],
        *,
        defaults: PerfilClassificacaoConfig | None = None,
    ) -> PerfilClassificacaoConfig:
        """Valida um dicionario de perfil usando ``defaults`` como valores padrao."""
        if not isinstance(raw, dict):
            raise ValueError("Perfil de configuracao deve ser um objeto JSON")
        base = defaults or cls()
        return cls(
            habilitado=_validar_bool(raw, "habilitado", base.habilitado),
            hora_virada_dia=_validar_int_min(
                raw, "hora_virada_dia", base.hora_virada_dia, 0, 23
            ),
            fases_pre_tin_d1=_validar_lista_int_nonneg(
                raw, "fases_pre_tin_d1", base.fases_pre_tin_d1
            ),
            fases_pre_tin_parada_d1=_validar_lista_int_nonneg(
                raw, "fases_pre_tin_parada_d1", base.fases_pre_tin_parada_d1
            ),
            horas_parado_pre_tin_d1=_validar_float_nonneg(
                raw, "horas_parado_pre_tin_d1", base.horas_parado_pre_tin_d1
            ),
            horas_parado_pos_tin_d1=_validar_float_nonneg(
                raw, "horas_parado_pos_tin_d1", base.horas_parado_pos_tin_d1
            ),
            horas_parado_tin_d1=_validar_float_nonneg(
                raw, "horas_parado_tin_d1", base.horas_parado_tin_d1
            ),
            excluir_expedicao_d1=_validar_bool(
                raw, "excluir_expedicao_d1", base.excluir_expedicao_d1
            ),
            alertar_nc_cq_d1=_validar_bool(
                raw, "alertar_nc_cq_d1", base.alertar_nc_cq_d1
            ),
            ocultar_d1_com_dia_atual=_validar_bool(
                raw, "ocultar_d1_com_dia_atual", base.ocultar_d1_com_dia_atual
            ),
            silenciar_madrugada_so_d1=_validar_bool(
                raw, "silenciar_madrugada_so_d1", base.silenciar_madrugada_so_d1
            ),
            so_d1_enviar_se_mudanca=_validar_bool(
                raw, "so_d1_enviar_se_mudanca", base.so_d1_enviar_se_mudanca
            ),
        )


def _default_perfil_filiais() -> PerfilClassificacaoConfig:
    return PerfilClassificacaoConfig(
        habilitado=True,
        hora_virada_dia=6,
        fases_pre_tin_d1=(10,),
        fases_pre_tin_parada_d1=(20,),
        horas_parado_pre_tin_d1=4.0,
        horas_parado_pos_tin_d1=12.0,
        horas_parado_tin_d1=24.0,
    )


def _default_perfil_clientes() -> PerfilClassificacaoConfig:
    return PerfilClassificacaoConfig(
        habilitado=True,
        hora_virada_dia=0,
        fases_pre_tin_d1=(10,),
        fases_pre_tin_parada_d1=(20,),
        horas_parado_pre_tin_d1=2.0,
        horas_parado_pos_tin_d1=6.0,
        horas_parado_tin_d1=12.0,
    )


@dataclass(frozen=True)
class OpcConfig:  # pylint: disable=too-many-instance-attributes
    """Parametros de negocio carregados de config.json em 3 blocos (geral, filiais, clientes)."""

    janela_atraso_dias: int = 7
    hora_fim_madrugada: int = 6
    fase_tingimento: int = 40
    fase_expedicao: int = 150
    fase_cq: int = 160
    horas_parado_expedicao_150: float = 0.0
    max_obs_por_card: int = 20
    filiais: PerfilClassificacaoConfig = field(default_factory=_default_perfil_filiais)
    clientes: PerfilClassificacaoConfig = field(
        default_factory=_default_perfil_clientes
    )

    def perfil_para(self, tipo_destino: str) -> PerfilClassificacaoConfig:
        """Retorna o perfil de regras correspondente a ``FILIAL`` ou ``CLIENTE``."""
        chave = str(tipo_destino or "").strip().upper()
        if chave in ("FILIAL", "FILIAIS"):
            return self.filiais
        if chave in ("CLIENTE", "CLIENTES"):
            return self.clientes
        raise ValueError(f"tipo_destino invalido: {tipo_destino!r}")

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> OpcConfig:
        """Valida um dicionario de configuracao e devolve ``OpcConfig``."""
        if not isinstance(raw, dict):
            raise ValueError("config.json deve conter um objeto JSON")

        usa_blocos = any(bloco in raw for bloco in ("geral", "filiais", "clientes"))
        if usa_blocos:
            geral_raw = raw.get("geral", {})
            filiais_raw = raw.get("filiais", {})
            clientes_raw = raw.get("clientes", {})
        else:
            geral_raw = raw
            filiais_raw = raw
            clientes_raw = {}

        if not isinstance(geral_raw, dict):
            raise ValueError("geral deve ser um objeto JSON")
        if not isinstance(filiais_raw, dict):
            raise ValueError("filiais deve ser um objeto JSON")
        if not isinstance(clientes_raw, dict):
            raise ValueError("clientes deve ser um objeto JSON")

        return cls(
            janela_atraso_dias=_validar_int_min(
                geral_raw, "janela_atraso_dias", 7, 0, 3650
            ),
            hora_fim_madrugada=_validar_int_min(
                geral_raw, "hora_fim_madrugada", 6, 0, 23
            ),
            fase_tingimento=_validar_int_min(geral_raw, "fase_tingimento", 40, 0),
            fase_expedicao=_validar_int_min(geral_raw, "fase_expedicao", 150, 0),
            fase_cq=_validar_int_min(geral_raw, "fase_cq", 160, 0),
            horas_parado_expedicao_150=_validar_float_nonneg(
                geral_raw, "horas_parado_expedicao_150", 0.0
            ),
            max_obs_por_card=_validar_int_min(geral_raw, "max_obs_por_card", 20, 1),
            filiais=PerfilClassificacaoConfig.from_dict(
                filiais_raw, defaults=_default_perfil_filiais()
            ),
            clientes=PerfilClassificacaoConfig.from_dict(
                clientes_raw, defaults=_default_perfil_clientes()
            ),
        )

    @classmethod
    def from_file(cls, path: Path) -> OpcConfig:
        """Le config.json e devolve ``OpcConfig`` validado."""
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(raw)
