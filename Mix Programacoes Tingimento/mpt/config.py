"""Configuração tipada e validada da automação Mix Programações Tingimento (MPT-09)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

ThemeName = Literal["dark", "light"]
_VALID_THEMES: frozenset[str] = frozenset({"dark", "light"})


@dataclass(frozen=True)
class MptConfig:
    """Parâmetros de apresentação e layout da automação MPT-09."""

    theme: ThemeName = "light"
    max_programacoes_per_col: int = 20

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> MptConfig:
        """Valida um dicionário JSON e devolve ``MptConfig``."""
        if not isinstance(raw, dict):
            raise ValueError("config.json deve conter um objeto JSON")

        theme_raw = str(raw.get("theme", "light")).strip().lower()
        if theme_raw not in _VALID_THEMES:
            raise ValueError(
                f"theme inválido: {theme_raw!r} (esperado 'dark' ou 'light')"
            )
        theme: ThemeName = "dark" if theme_raw == "dark" else "light"

        max_cols_raw = raw.get("max_programacoes_per_col", 20)
        if isinstance(max_cols_raw, bool) or not isinstance(max_cols_raw, int):
            raise ValueError("max_programacoes_per_col deve ser inteiro")
        if max_cols_raw < 1:
            raise ValueError("max_programacoes_per_col deve ser >= 1")

        return cls(theme=theme, max_programacoes_per_col=max_cols_raw)

    @classmethod
    def from_file(cls, path: Path) -> MptConfig:
        """Lê ``config.json`` (UTF-8) e devolve ``MptConfig`` validado."""
        raw: Any = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(raw, dict):
            raise ValueError("config.json deve conter um objeto JSON")
        return cls.from_dict(raw)
