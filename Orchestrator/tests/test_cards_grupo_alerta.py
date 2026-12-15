"""Verificador dos cards do grupo de alertas das automações (consenso de 12/12/2026).

Roda o card e a legenda de cada consulta promovida real (``promocao.json`` do
repositório) contra linhas sintéticas e confere as regras do design comum:
legenda enxuta, manchete com o emoji da natureza, nada de ``COLUNA: valor``
cru, card claro de 980 px com aspecto que o WhatsApp não corta, cabeçalho na
cor da natureza e com o mesmo verbo e assunto da legenda.
"""

from __future__ import annotations

import json
import math
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import card_render
import pytest
from card_resumo import (
    ResumoAlerta,
    cor_natureza,
    fmt_data,
    fmt_hora,
    fmt_horas,
    fmt_kg,
    fmt_moeda,
    fmt_pct,
    fmt_prazo_dias,
    fmt_quantidade,
    nota_sombra,
)
from PIL import Image
from promovidas import card as card_mod
from promovidas.apresentacao import (
    ColunaEfetiva,
    colunas_efetivas,
    formatar_valor,
    ordenar_itens,
    separar_constantes,
    texto_novidades,
)
from promovidas.card import (
    CARD_W,
    FICHA_PAD,
    MIN_H,
    PAD,
    gerar_artefatos_whatsapp,
    montar_pagina,
    paginar,
)
from promovidas.config import ConfigExcecao, ConfigPromocao, carregar_config
from promovidas.esquema_card import Ordenacao

_REPO = Path(__file__).resolve().parents[2]
_SLUGS = sorted(
    p.parent.name for p in (_REPO / "Consultas Promovidas").glob("*/promocao.json")
)
_COLUNA_CRUA_RE = re.compile(r"\b[A-Z][A-Z_]{3,}:")
_EMOJIS = {"erro": "🟥", "prazo": "🟧", "acao": "🟦"}
_PLACEHOLDER_RE = re.compile(r"\{([A-Z0-9_]+)(?:\|[a-z_]+)?\}")


def _valor_sintetico(tipo: str, i: int) -> Any:
    valores: dict[str, Any] = {
        "id": 100000 + i,
        "texto": f"TEXTO EXEMPLO {i}",
        "status": "ALERTA" if i % 2 else "CRITICO",
        "numero": i,
        "quantidade": 12.5 * i,
        "kg": 10.5 * i,
        "pecas": i,
        "horas": 1.5 * i,
        "dias": i,
        "prazo_dias": -i,
        "moeda": 0.01,
        "data": f"2026-12-{10 + i % 9:02d}T00:00:00",
        "hora": f"06:{i % 60:02d}:00",
    }
    return valores.get(tipo, i)


def _linhas(cfg: ConfigPromocao, n: int) -> list[dict[str, Any]]:
    exc = cfg.excecao
    assert exc is not None
    tipos = {c.col: c.tipo for c in exc.colunas_card}
    extras = (
        {r.coluna for r in exc.severidade}
        | {o.coluna for o in exc.ordenar_por}
        | {k.agg.split(":", 1)[1] for k in exc.kpis_card if ":" in k.agg}
        | set(_PLACEHOLDER_RE.findall(exc.legenda_destaque or ""))
        | set(cfg.chave)
    )
    linhas = []
    for i in range(1, n + 1):
        row: dict[str, Any] = {col: _valor_sintetico(t, i) for col, t in tipos.items()}
        for col in extras - set(row):
            row[col] = i
        row[exc.coluna_unidade] = "KG"
        linhas.append(row)
    return linhas


def _cfg(slug: str) -> ConfigPromocao:
    return carregar_config(_REPO / "Consultas Promovidas" / slug / "promocao.json")


def _verificar_legenda(cfg: ConfigPromocao, legenda: str) -> None:
    exc = cfg.excecao
    assert exc is not None
    linhas = legenda.rstrip("\n").splitlines()
    assert len(linhas) <= 6, legenda
    assert len(legenda) <= 600, legenda
    assert linhas[0].startswith(f"{_EMOJIS[exc.natureza]} *{exc.verbo}* · "), linhas[0]
    assert exc.assunto in linhas[0]
    assert not _COLUNA_CRUA_RE.search(legenda), legenda
    for proibido in ("Exibindo", "no alerta", "Modo sombra", "|"):
        assert proibido not in legenda, (proibido, legenda)


def _verificar_png(cfg: ConfigPromocao, png: Path) -> None:
    exc = cfg.excecao
    assert exc is not None
    with Image.open(png) as img:
        largura, altura = img.size
        # Render em 2x reduzido com LANCZOS: o PNG final tem a largura lógica.
        assert largura == CARD_W
        assert largura / altura <= card_render.WHATSAPP_MAX_ASPECT + 0.01
        rgb = img.convert("RGB")
        assert rgb.getpixel((2, 2)) == card_render.LIGHT_BG_CANVAS
        meio_cabecalho = (PAD + 60, PAD + 6)
        assert rgb.getpixel(meio_cabecalho) == cor_natureza(exc.natureza)


@pytest.mark.unitario
@pytest.mark.parametrize("n", [1, 5, 17])
@pytest.mark.parametrize("slug", _SLUGS)
def test_card_e_legenda_seguem_o_design_comum(
    slug: str, n: int, tmp_path: Path
) -> None:
    cfg = _cfg(slug)
    img_path, msg_path, manifest_path = gerar_artefatos_whatsapp(
        cfg, _linhas(cfg, n), tmp_path, novas=1
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert img_path.is_file()
    if len(manifest) == 1:
        assert msg_path is not None and msg_path.is_file()
    else:
        assert msg_path is None
        assert not (tmp_path / "message.txt").exists()
    assert sum(len(m["ob_ids"]) for m in manifest) == n
    tamanhos = [len(m["ob_ids"]) for m in manifest]
    assert max(tamanhos) - min(tamanhos) <= 1, f"página desequilibrada: {tamanhos}"
    for entrada in manifest:
        _verificar_legenda(cfg, entrada["caption"])
        _verificar_png(cfg, tmp_path / entrada["image_path"])


@pytest.mark.unitario
@pytest.mark.parametrize("slug", _SLUGS)
def test_cabecalho_do_card_usa_verbo_assunto_e_totais_da_legenda(slug: str) -> None:
    cfg = _cfg(slug)
    linhas = _linhas(cfg, 4)
    pagina = montar_pagina(cfg, linhas, linhas, None)
    exc = cfg.excecao
    assert exc is not None
    assert pagina.resumo.titulo_card() == f"{exc.verbo} · {exc.assunto}"
    manchete = pagina.resumo.legenda().splitlines()[0]
    assert pagina.resumo.totais in manchete
    assert pagina.rodape[0].startswith(cfg.sigla)
    if cfg.modo == "sombra":
        assert "sombra" in pagina.rodape[0]
    else:
        assert "sombra" not in pagina.rodape[0]
    assert pagina.ficha is False


@pytest.mark.unitario
def test_ficha_ate_tres_itens_e_tabela_a_partir_de_quatro() -> None:
    cfg = _cfg("rama-risco-atraso")
    tres = _linhas(cfg, 3)
    assert montar_pagina(cfg, tres, tres, None).ficha is True
    quatro = _linhas(cfg, 4)
    assert montar_pagina(cfg, quatro, quatro, None).ficha is False


@pytest.mark.unitario
def test_paginacao_equilibrada_sem_pagina_orfa() -> None:
    cfg = _cfg("rama-risco-atraso")
    assert cfg.excecao is not None
    assert [len(p) for p in paginar(cfg.excecao, _linhas(cfg, 16))] == [8, 8]
    assert [len(p) for p in paginar(cfg.excecao, _linhas(cfg, 31))] == [11, 10, 10]
    assert not paginar(cfg.excecao, [])


@pytest.mark.unitario
def test_severidade_ordena_vermelho_ambar_neutro() -> None:
    cfg = _cfg("rama-pulmao-autonomia")
    assert cfg.excecao is not None
    rows = [
        {"RAMA": "A", "AUTONOMIA_HORAS": 7.0},
        {"RAMA": "B", "AUTONOMIA_HORAS": 4.0},
        {"RAMA": "C", "AUTONOMIA_HORAS": 1.0},
        {"RAMA": "D", "AUTONOMIA_HORAS": 2.5},
    ]
    assert [r["RAMA"] for r in ordenar_itens(cfg.excecao, rows)] == ["C", "D", "B", "A"]


@pytest.mark.unitario
def test_coluna_constante_sai_da_tabela_para_o_subtitulo() -> None:
    cfg = _cfg("rama-risco-atraso")
    assert cfg.excecao is not None
    rows = [dict(r, CLIENTE="LOJA UNICA") for r in _linhas(cfg, 4)]
    tabela, constantes = separar_constantes(
        colunas_efetivas(cfg.excecao, rows), rows, cfg.excecao.coluna_unidade
    )
    assert "CLIENTE" not in {c.col for c in tabela}
    assert constantes == ["Cliente: LOJA UNICA"]
    pagina = montar_pagina(cfg, rows, rows, None)
    assert "Cliente: LOJA UNICA" in pagina.subtitulo


@pytest.mark.unitario
def test_novidades_e_selo_de_sombra() -> None:
    assert texto_novidades(None, 5) == ""
    assert texto_novidades(5, 5) == ""
    assert texto_novidades(0, 5) == "lembrete"
    assert texto_novidades(1, 5) == "1 nova"
    assert texto_novidades(3, 5) == "3 novas"
    assert nota_sombra("sombra", "PCP") == "_sombra → PCP_"
    assert nota_sombra("producao", "PCP") == ""


@pytest.mark.unitario
def test_resumo_alerta_monta_manchete_destaques_e_restantes() -> None:
    resumo = ResumoAlerta(
        natureza="prazo",
        verbo="EXPEDIR",
        assunto="Ramas · OBs vencidas",
        totais="15 OBs · 3.443 kg",
        destaques=("192259 · RM02 · 31 d atraso · 480 kg",),
        restantes=14,
        novidades="2 novas",
        page_info=(1, 2),
        nota="_sombra → PCP_",
    )
    assert resumo.legenda() == (
        "🟧 *EXPEDIR* · Ramas · OBs vencidas · 15 OBs · 3.443 kg · 2 novas _(pág. 1/2)_\n"
        "• 192259 · RM02 · 31 d atraso · 480 kg\n"
        "_+14 no card_\n"
        "_sombra → PCP_\n"
    )
    assert resumo.cor == card_render.NATUREZA_PRAZO
    assert resumo.titulo_card() == "EXPEDIR · Ramas · OBs vencidas"


@pytest.mark.unitario
@pytest.mark.parametrize(
    ("fn", "entrada", "esperado"),
    [
        (fmt_kg, 3443.2, "3.443 kg"),
        (fmt_kg, 19.44, "19,4 kg"),
        (fmt_kg, 61.0, "61 kg"),
        (fmt_quantidade, 143.5, "143,5"),
        (fmt_horas, 1.5, "1,5 h"),
        (fmt_horas, 357.0, "357 h (~15 d)"),
        (fmt_prazo_dias, -31, "31 d atraso"),
        (fmt_prazo_dias, 0, "hoje"),
        (fmt_prazo_dias, 3, "em 3 d"),
        (fmt_moeda, 0.01, "R$ 0,01"),
        (fmt_moeda, 1234.5, "R$ 1.234,50"),
        (fmt_moeda, 0.0, "R$ 0,00"),
        (fmt_moeda, -0.0, "R$ 0,00"),
        (fmt_moeda, -0.001, "R$ 0,00"),
        (fmt_moeda, -1234.5, "-R$ 1.234,50"),
        (fmt_pct, 0.004, "<1%"),
        (fmt_pct, 0.0, "0%"),
        (fmt_pct, 0.224, "22%"),
        (fmt_hora, "06:06:00", "06:06"),
        (fmt_data, "2026-12-13T19:38:00", "13/12 19:38"),
        (fmt_data, "2026-11-11T00:00:00", "11/11"),
        (fmt_data, None, "—"),
    ],
)
def test_formatadores_comuns(fn: Any, entrada: Any, esperado: str) -> None:
    assert fn(entrada) == esperado


@pytest.mark.unitario
def test_altura_minima_respeita_aspecto_do_whatsapp() -> None:
    assert math.isclose(MIN_H, math.ceil(CARD_W / card_render.WHATSAPP_MAX_ASPECT))


@pytest.mark.unitario
def test_ordenar_itens_decrescente_nao_numerico_e_nulos_no_fim() -> None:
    cfg = _cfg("qualidade-separacao-montagem")
    assert cfg.excecao is not None
    rows: list[dict[str, Any]] = [
        {"NUMERO_OB": "1", "HORARIO_CONFIRMADO": "06:06:00"},
        {"NUMERO_OB": "2", "HORARIO_CONFIRMADO": None},
        {"NUMERO_OB": "3", "HORARIO_CONFIRMADO": "18:30:00"},
        {"NUMERO_OB": "4", "HORARIO_CONFIRMADO": "12:15:00"},
        {"NUMERO_OB": "5", "HORARIO_CONFIRMADO": ""},
    ]
    assert [r["NUMERO_OB"] for r in ordenar_itens(cfg.excecao, rows)] == [
        "3",
        "4",
        "1",
        "2",
        "5",
    ]

    exc_data = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="Teste",
        ordenar_por=(Ordenacao(coluna="DATA", desc=True),),
    )
    rows_data: list[dict[str, Any]] = [
        {"ID": "a", "DATA": "2026-12-01"},
        {"ID": "b", "DATA": None},
        {"ID": "c", "DATA": "2026-12-15"},
        {"ID": "d", "DATA": "2026-12-05"},
    ]
    assert [r["ID"] for r in ordenar_itens(exc_data, rows_data)] == ["c", "d", "a", "b"]

    exc_txt_asc = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="Teste",
        ordenar_por=(Ordenacao(coluna="NOME", desc=False),),
    )
    rows_txt: list[dict[str, Any]] = [
        {"ID": "1", "NOME": "gamma"},
        {"ID": "2", "NOME": None},
        {"ID": "3", "NOME": "alpha"},
        {"ID": "4", "NOME": "beta"},
    ]
    assert [r["ID"] for r in ordenar_itens(exc_txt_asc, rows_txt)] == [
        "3",
        "4",
        "1",
        "2",
    ]


@pytest.mark.unitario
def test_separar_constantes_preserva_minimo_de_colunas_e_limita_subtitulo() -> None:
    colunas = [
        ColunaEfetiva("OB", "OB", "id", None),
        ColunaEfetiva("ARTIGO", "Artigo", "texto", None),
        ColunaEfetiva("STATUS", "Situação", "status", None),
        ColunaEfetiva("SETOR", "Setor", "texto", None),
        ColunaEfetiva("FASE", "Fase", "texto", None),
        ColunaEfetiva("TURNO", "Turno", "texto", None),
    ]
    rows = [
        {
            "OB": str(i),
            "ARTIGO": "MALHA",
            "STATUS": "CRITICO",
            "SETOR": "TIN",
            "FASE": "40",
            "TURNO": "A",
        }
        for i in range(1, 5)
    ]
    tabela, constantes = separar_constantes(colunas, rows, "UNIDADE")
    assert len(tabela) >= 2
    assert len(constantes) <= 3
    assert [c.col for c in tabela] == ["OB", "FASE", "TURNO"]

    colunas_min = colunas[:3]
    tabela_min, const_min = separar_constantes(colunas_min, rows, "UNIDADE")
    assert len(tabela_min) == 2
    assert len(const_min) == 1


@pytest.mark.unitario
def test_formatar_valor_id_preserva_zeros_e_inteiros_grandes() -> None:
    assert formatar_valor("id", "00489", {}, "UNIDADE") == "00489"
    assert (
        formatar_valor("id", 123456789012345678, {}, "UNIDADE") == "123456789012345678"
    )
    assert (
        formatar_valor("id", Decimal("123456789012345678.00"), {}, "UNIDADE")
        == "123456789012345678"
    )
    assert formatar_valor("id", 196935.0, {}, "UNIDADE") == "196935"


@pytest.mark.unitario
def test_ficha_com_duas_colunas_status_e_largura_sublinhas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cfg = _cfg("qualidade-separacao-montagem")
    assert cfg.excecao is not None
    colunas = [
        ColunaEfetiva("NUMERO_OB", "OB", "id", None),
        ColunaEfetiva("ARTIGO", "Artigo", "texto", None),
        ColunaEfetiva("ST_PRIMARIO", "Situação", "status", None),
        ColunaEfetiva("ST_SECUNDARIO", "Etapa", "status", None),
    ]
    rows = [
        {
            "NUMERO_OB": "196935",
            "ARTIGO": "RIBANA",
            "ST_PRIMARIO": "CRITICO",
            "ST_SECUNDARIO": "BLOQUEADO",
            "DETALHE": "12345 · CORANTE X (12,5 kg)",
        }
    ]
    exc = ConfigExcecao(
        condicoes=(),
        renotificar_apos_horas=24.0,
        colunas_card=(),
        titulo_alerta="Teste",
        natureza=cfg.excecao.natureza,
        verbo=cfg.excecao.verbo,
        assunto=cfg.excecao.assunto,
        sublinha_coluna="DETALHE",
    )
    pagina = card_mod.PaginaCard(
        exc=exc,
        resumo=ResumoAlerta(
            natureza="erro",
            verbo="CORRIGIR",
            assunto="Teste",
            totais="1 OB",
        ),
        rows=rows,
        colunas=colunas,
        specs=(),
        subtitulo="",
        rodape=("CP-05", "14/12/2026 08:00"),
        ficha=True,
    )
    campos = card_mod._campos_ficha(pagina)  # pylint: disable=protected-access
    assert [c.col for c in campos] == ["ST_SECUNDARIO"]

    larguras_sub: list[int] = []
    orig_sub = card_mod._desenhar_sublinhas  # pylint: disable=protected-access

    def _spy_sub(draw: Any, linhas: Any, pos: tuple[int, int, int], fonte: Any) -> None:
        larguras_sub.append(pos[2])
        orig_sub(draw, linhas, pos, fonte)

    monkeypatch.setattr(card_mod, "_desenhar_sublinhas", _spy_sub)
    out = tmp_path / "ficha_2status.png"
    card_mod.renderizar_pagina(pagina, out)
    assert out.is_file()
    assert larguras_sub == [CARD_W - 2 * PAD - 2 * FICHA_PAD - 8]


@pytest.mark.unitario
def test_cp04_quimicos_mantem_padrao_legado(tmp_path: Path) -> None:
    """CQ-11 mantém cabeçalho azul #4472C4, layout legado e legenda curta."""
    cfg = carregar_config(_REPO / "Controle de Quimicos" / "config.json")
    linhas = [
        {
            "CHAVE_GRUPO": f"ID:{1000 + i}",
            "CD_REDUZIDO": 1000 + i,
            "DESCRICAO": f"QUIMICO EXEMPLO {i}",
            "SITUACAO_ALERTA": "CRITICO" if i == 1 else "ALERTA",
            "ESTOQUE_DISPONIVEL_KG": 100.0 * i,
            "DEMANDA_OBS_KG": 250.0 * i,
            "FALTA_KG": 150.0 * i,
            "HORARIO_FALTA": None if i == 1 else f"2026-12-{13 + i:02d}T19:38:00",
            "ENTRADA_FUTURA_KG": 200.0 * i,
            "UNIDADE_ESTOQUE": "KG",
            "DETALHE_CONTRATIPOS": None,
        }
        for i in range(1, 5)
    ]
    assert cfg.excecao is not None and cfg.excecao.layout == "legado"
    img_path, msg_path, manifest_path = gerar_artefatos_whatsapp(
        cfg, linhas, tmp_path, novas=1
    )
    assert img_path.is_file()
    assert msg_path is not None
    assert (
        msg_path.read_text(encoding="utf-8") == "*Controle de Químicos* — 4 item(ns)\n"
    )
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(manifest) == 1
    assert manifest[0]["caption"] == "*Controle de Químicos* — 4 item(ns)\n"
    with Image.open(img_path) as im:
        assert im.width == CARD_W
        cor_header = im.getpixel((CARD_W // 2, PAD + 6))
        assert isinstance(cor_header, tuple)
        assert cor_header[:3] == (0x44, 0x72, 0xC4)
