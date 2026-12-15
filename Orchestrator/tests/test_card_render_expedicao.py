"""Sistema comum dos cards da Expedição Tinturaria em ``lib/python/card_render.py``.

OFST-06, ORB-07 e MSQ-10 dividem estes formatadores (consenso de 12/12/2026):
mesmo campo, mesmo formato nos três cards e nas legendas.
"""

from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib" / "python"))

# pylint: disable=wrong-import-position,import-error
import card_render as cr  # noqa: E402


def test_fmt_artigo_padroniza_tres_digitos_so_para_numerico() -> None:
    assert cr.fmt_artigo("00489") == "489"
    assert cr.fmt_artigo("47") == "047"
    assert cr.fmt_artigo(47) == "047"
    assert cr.fmt_artigo("0A231") == "0A231"
    assert cr.fmt_artigo("١٢") == "١٢"
    assert cr.fmt_artigo(None) == "—"


def test_fmt_entrega_curta() -> None:
    assert cr.fmt_entrega_curta(" 2026-12-20T00:00:00 ") == "20/12"
    assert cr.fmt_entrega_curta("data-invalida") == "—"
    assert cr.fmt_entrega_curta(None) == "—"
    assert cr.fmt_entrega_curta("") == "—"


def test_unidades_no_singular_e_plural() -> None:
    assert cr.fmt_pcs(1) == "1 pç"
    assert cr.fmt_pcs(0) == "0 pçs"
    assert cr.fmt_pcs(82) == "82 pçs"
    assert cr.fmt_obs(1) == "1 OB"
    assert cr.fmt_obs(4) == "4 OBs"


def test_totais_cabecalho_tem_forma_fixa() -> None:
    assert cr.totais_cabecalho(4, None, "82 pçs", paginado=False) == "4 OBs · 82 pçs"
    assert (
        cr.totais_cabecalho(20, 21, "40 pçs", paginado=True) == "20 de 21 OBs · 40 pçs"
    )
    assert cr.totais_cabecalho(1, None, "", paginado=False) == "1 OB"


def test_rodape_tecnico_igual_nos_cards() -> None:
    quando = datetime(2026, 12, 12, 15, 45)
    assert cr.rodape_tecnico("OFST-06", None, quando) == ("OFST-06", "12/12/2026 15:45")
    assert cr.rodape_tecnico("MSQ-10", (2, 3), quando) == (
        "MSQ-10",
        "pág. 2/3 · 12/12/2026 15:45",
    )


def test_titulo_legenda_espelha_o_cabecalho() -> None:
    assert (
        cr.titulo_legenda(
            cr.EMOJI_ERRO, "Montagem 2ª qualidade", "CORRIGIR", "2 OBs", None
        )
        == "🟥 *CORRIGIR* · Montagem 2ª qualidade · 2 OBs"
    )
    assert cr.titulo_legenda(
        cr.EMOJI_ACAO, "Ramas · OBs", "MONTAR", "1 OB", (1, 2)
    ).endswith("_(pág. 1/2)_")


def test_natureza_azul_para_acao_e_vermelho_para_erro() -> None:
    assert cr.NATUREZA_ACAO == cr.LIGHT_BG_HEADER_BOX
    assert cr.NATUREZA_ERRO == (185, 28, 28)


def test_montar_legenda_enxuta_sem_sigla_ou_totais() -> None:
    assert (
        cr.montar_legenda_enxuta(
            cr.EMOJI_ACAO,
            "Montar • OBs Fluxo Sem Tingimento",
            ["• OB 1001 · Entr. 20/07"],
        )
        == "🟦 *Montar • OBs Fluxo Sem Tingimento*\n\n• OB 1001 · Entr. 20/07\n"
    )
    paginada = cr.montar_legenda_enxuta(
        cr.EMOJI_ACAO,
        "Montar • OBs C/Restrição BRANCO",
        ['• OB "1" · completa'],
        page_info=(1, 2),
    )
    assert paginada.startswith("🟦 *Montar • OBs C/Restrição BRANCO* _(pág. 1/2)_")
    assert '"' not in paginada
    assert cr.montar_legenda_enxuta(cr.EMOJI_ACAO, "Titulo", []) == "🟦 *Titulo*\n"
    sem_teto = cr.montar_legenda_enxuta(
        cr.EMOJI_ACAO, "Titulo", ["A" * 100], max_chars=None
    )
    assert "A" * 100 in sem_teto
