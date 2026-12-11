"""Testes da MSQ-10 (Montagem Segunda Qualidade).

Sem Oracle: parser da observação, regras de conferência, state de avisos
repetidos, card/legenda e contrato do manifesto. Os casos usam OBs reais da
amostra de 11/12/2026 (196923, 196935, 196870, 196922) e casos sintéticos para
os erros que não apareceram nela (2ª fora de -S, 1ª em -S, sem defeito).
"""

import json
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from carregadores_modulos import carregar_modulo_automacao as _load_module
from PIL import Image

ROOT = Path(__file__).parent.parent.parent
AUTOMATION_DIR = ROOT / "Montagem Segunda Qualidade"
_GENERIC_MODULE_NAMES = ("observacao", "conferencia", "format_message", "extract_msq")
EQUIV = {"FALHA DE PLATINA": "RISCO PLATINA"}


@pytest.fixture(scope="module", autouse=True)
def _isolar_modulos_genericos() -> Any:
    """Isola os nomes genéricos (``format_message``) das suítes de outras automações."""
    for nome in _GENERIC_MODULE_NAMES:
        sys.modules.pop(nome, None)
    sys.path.insert(0, str(AUTOMATION_DIR))
    yield
    for nome in _GENERIC_MODULE_NAMES:
        sys.modules.pop(nome, None)
    while str(AUTOMATION_DIR) in sys.path:
        sys.path.remove(str(AUTOMATION_DIR))


def _obs() -> ModuleType:
    modulo: ModuleType = _load_module("observacao", AUTOMATION_DIR / "observacao.py")
    return modulo


def _conf() -> ModuleType:
    modulo: ModuleType = _load_module("conferencia", AUTOMATION_DIR / "conferencia.py")
    return modulo


def _fmt() -> ModuleType:
    modulo: ModuleType = _load_module(
        "format_message", AUTOMATION_DIR / "format_message.py"
    )
    return modulo


def _extract() -> ModuleType:
    modulo: ModuleType = _load_module("extract_msq", AUTOMATION_DIR / "extract_msq.py")
    return modulo


def _pedido(texto: str) -> dict[str, int]:
    return {i.chave: i.quantidade for i in _obs().parse_observacao(texto, EQUIV)}


# ---------------------------------------------------------------- observação


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("2-FALHA ELASTANO ->VENDA LD", {"FALHA ELASTANO": 2}),
        (
            "2-FALHA DE AGULHA - 4-FIO DUPLO ->CR-SCCAPIBARIBE1/PE",
            {"FALHA AGULHA": 2, "FIO DUPLO": 4},
        ),
        ("9--FALHA DE AGULHA - ABRIR NA FALHA", {"FALHA AGULHA": 9}),
        ("15-FALHA DE AGULHA - ABRIR NA FALHA", {"FALHA AGULHA": 15}),
        (
            "2-FALHA DE PLATINA - 5-FIO DUPLO ->CR-SCCAPIBARIBE1/PE",
            {"RISCO PLATINA": 2, "FIO DUPLO": 5},
        ),
        (
            "1-BARRAMENTO - 5-FALHA ELASTANO ->VENDA LD",
            {"BARRAMENTO": 1, "FALHA ELASTANO": 5},
        ),
        ("2-FIO DUPLO - 3-FIO DUPLO", {"FIO DUPLO": 5}),
        (
            "2-FALHA ELASTANO + 1-FALHA AGULHA ->VENDA LD",
            {"FALHA ELASTANO": 2, "FALHA AGULHA": 1},
        ),
        ("1-FIO DUPLO;2-BARRAMENTO", {"FIO DUPLO": 1, "BARRAMENTO": 2}),
        ("1-FIO DUPLO, 2-BARRAMENTO", {"FIO DUPLO": 1, "BARRAMENTO": 2}),
        ("1-FIO DUPLO E 2-BARRAMENTO", {"FIO DUPLO": 1, "BARRAMENTO": 2}),
        ("3-FALHA DE ELASTANO E AGULHA", {"FALHA ELASTANO AGULHA": 3}),
        ("VENDA LD SEM DEFEITO", {}),
        ("", {}),
    ],
)
def test_parse_observacao_formatos_reais(texto: str, esperado: dict[str, int]) -> None:
    assert _pedido(texto) == esperado


def test_normalizar_defeito_ignora_acento_caixa_e_ligacao() -> None:
    norm = _obs().normalizar_defeito
    assert norm("FALHA ELASTANO") == norm("Falha de Elastano") == "FALHA ELASTANO"
    assert norm("Furação") == "FURACAO"
    assert norm("FALHA DE PLATINA", EQUIV) == norm("RISCO PLATINA") == "RISCO PLATINA"


def test_juntar_linhas_observacao_preenchimento_e_continuacao() -> None:
    juntar = _obs().juntar_linhas_observacao
    assert (
        juntar(["2-FALHA ELASTANO ->VENDA LD\r\n" + " " * 35])
        == "2-FALHA ELASTANO ->VENDA LD"
    )
    cheia = "1-FIO DUPLO - 2-FALHA DE AGULHA - 3-FALHA DE ELASTANO - 4-FALHA "
    assert len(cheia) == 64
    assert juntar([cheia, "DE LINGUETA ->VENDA LD\r\n   "]).endswith(
        "4-FALHA DE LINGUETA ->VENDA LD"
    )
    assert juntar([]) == ""


# ---------------------------------------------------------------- conferência


def _ob(obs: str, pecas: Sequence[tuple[int, int, str | None]], s: bool = True) -> Any:
    conf = _conf()
    return conf.OBMontada(
        numero_ob=196935,
        programacoes="2552-S" if s else "2560",
        programacao_s=s,
        artigo="00047",
        reduzido=48,
        observacao=obs,
        pecas=tuple(conf.Peca(i, q, d) for i, q, d in pecas),
        montada_em="2026-12-11T17:28:00",
    )


def test_ob_196923_correta() -> None:
    ob = _ob(
        "2-FALHA ELASTANO ->VENDA LD",
        [(14087860, 2, "FALHA DE ELASTANO"), (14087861, 2, "FALHA DE ELASTANO")],
    )
    assert _conf().conferir(ob, EQUIV) is None


def test_ob_196935_defeito_nao_pedido_e_faltando() -> None:
    ob = _ob(
        "3-FALHA ELASTANO ->VENDA LD",
        [
            (14052915, 2, "FALHA DE ELASTANO"),
            (14154222, 2, "FALHA DE ELASTANO"),
            (14158238, 2, "FALHA DE AGULHA"),
        ],
    )
    div = _conf().conferir(ob, EQUIV)
    assert div is not None
    assert div.erros == ["Defeito divergente"]
    assert div.pecas_erradas == [14158238]
    linhas = [(m.quantidade, m.rotulo, m.confere, m.falta) for m in div.montado]
    assert (2, "FALHA DE ELASTANO", True, False) in linhas
    assert (1, "FALHA DE AGULHA (não pedida)", False, False) in linhas
    assert (1, "FALHA ELASTANO", False, True) in linhas


def test_ob_196870_platina_equivalente_passa() -> None:
    pecas = [(i, 2, "FIO DUPLO") for i in range(1, 6)]
    pecas += [(10, 2, "RISCO PLATINA"), (11, 2, "RISCO PLATINA")]
    ob = _ob("2-FALHA DE PLATINA - 5-FIO DUPLO ->CR-SCCAPIBARIBE1/PE", pecas)
    assert _conf().conferir(ob, EQUIV) is None
    assert _conf().conferir(ob, {}) is not None


def test_quantidade_a_mais_do_mesmo_defeito() -> None:
    ob = _ob("1-FUROS", [(5, 2, "FUROS"), (3, 2, "FUROS")])
    div = _conf().conferir(ob, EQUIV)
    assert div is not None and div.erros == ["Defeito divergente"]
    assert div.pecas_erradas == [5]  # a de maior id é a excedente
    assert any(m.rotulo == "FUROS (a mais)" for m in div.montado)


def test_segunda_fora_de_s() -> None:
    ob = _ob("", [(1, 1, None), (2, 2, "FUROS"), (3, 2, "FUROS")], s=False)
    div = _conf().conferir(ob, EQUIV)
    assert div is not None and div.erros == ["2ª fora de -S"]
    assert div.pecas_erradas == [2, 3]


def test_ob_sem_s_so_com_primeira_nao_alerta() -> None:
    assert _conf().conferir(_ob("", [(1, 1, None)], s=False), EQUIV) is None


def test_primeira_em_s_tambem_acusa_faltando() -> None:
    ob = _ob(
        "4-FIO DUPLO",
        [(1, 2, "FIO DUPLO"), (2, 2, "FIO DUPLO"), (3, 2, "FIO DUPLO"), (9, 1, None)],
    )
    div = _conf().conferir(ob, EQUIV)
    assert div is not None
    assert div.erros == ["Defeito divergente", "1ª em -S"]
    assert div.pecas_erradas == [9]


def test_segunda_sem_defeito_registrado() -> None:
    ob = _ob("1-FUROS", [(1, 2, "FUROS"), (2, 2, None)])
    div = _conf().conferir(ob, EQUIV)
    assert div is not None and "Sem defeito registrado" in div.erros
    assert div.pecas_erradas == [2]


def test_observacao_ilegivel() -> None:
    div = _conf().conferir(_ob("VENDA LD", [(1, 2, "FUROS")]), EQUIV)
    assert div is not None and div.erros == ["Observação ilegível"]
    assert div.montado[0].rotulo == "FUROS"


def test_montar_obs_agrupa_linhas_do_sql() -> None:
    linhas = [
        {
            "NUMERO_OB": 196922,
            "CODIGO_REDUZIDO_CRU": 11315,
            "CODIGO_ARTIGO_CRU": "00012",
            "PROGRAMACOES": "2552-S",
            "PROGRAMACAO_S": 1,
            "OBSERVACAO": "1-FALHA DE ELASTANO - 2-FUROS ->VENDA LD\r\n   ",
            "IDPECASPRODUTO": pid,
            "PADRAO_QUALIDADE_SIN": 2,
            "DEFEITO": defeito,
        }
        for pid, defeito in ((1, "FUROS"), (2, "FUROS"), (3, "FALHA DE ELASTANO"))
    ]
    (ob,) = _conf().montar_obs(linhas)
    assert (
        ob.programacao_s and ob.observacao == "1-FALHA DE ELASTANO - 2-FUROS ->VENDA LD"
    )
    assert len(ob.pecas) == 3
    assert _conf().conferir(ob, EQUIV) is None


# ---------------------------------------------------------------- state


def test_state_repete_aviso_ate_resolver() -> None:
    ext = _extract()
    div = _conf().conferir(_ob("1-FUROS", [(1, 2, "FUROS"), (2, 2, "FUROS")]), EQUIV)
    t1, t2 = datetime(2026, 12, 11, 8, 30), datetime(2026, 12, 11, 9, 0)
    s1 = ext.proximo_state([div], {}, t1)
    assert (
        s1["196935"]["avisos"] == 1 and s1["196935"]["primeiro_aviso"] == t1.isoformat()
    )
    s2 = ext.proximo_state([div], s1, t2)
    assert (
        s2["196935"]["avisos"] == 2 and s2["196935"]["primeiro_aviso"] == t1.isoformat()
    )
    assert ext.proximo_state([], s2, t2) == {}


def test_ler_state_ilegivel_comeca_do_zero(tmp_path: Path) -> None:
    ext = _extract()
    caminho = tmp_path / "msq_state.json"
    caminho.write_text("{quebrado", encoding="utf-8")
    assert ext.ler_state(str(caminho)) == {}
    caminho.write_text(
        json.dumps({"notified": {"1": {"avisos": 3}, "2": "x"}}), encoding="utf-8"
    )
    assert ext.ler_state(str(caminho)) == {"1": {"avisos": 3}}


# ---------------------------------------------------------------- card e legenda


def _linha_resultado() -> dict[str, Any]:
    ext = _extract()
    div = _conf().conferir(
        _ob(
            "3-FALHA ELASTANO ->VENDA LD",
            [
                (1, 2, "FALHA DE ELASTANO"),
                (2, 2, "FALHA DE ELASTANO"),
                (3, 2, "FALHA DE AGULHA"),
            ],
        ),
        EQUIV,
    )
    linha: dict[str, Any] = ext.linha_resultado(
        div, {"primeiro_aviso": "2026-12-11T08:30:00", "avisos": 4}
    )
    return linha


def test_legenda_pesquisavel_por_ob() -> None:
    fm = _fmt()
    segunda = {**_linha_resultado(), "NUMERO_OB": 196939, "MONTADA_EM": None}
    msg = fm.build_message({"rows": [_linha_resultado(), segunda]})
    assert msg.splitlines() == [
        "*Montagem 2ª qualidade* — 2 OBs com erro",
        "",
        "OB 196935 · montada 11/12 17:28",
        "OB 196939",
    ]


def test_card_png_gerado(tmp_path: Path) -> None:
    fm = _fmt()
    destino = tmp_path / "card.png"
    fm.build_card_image({"rows": [_linha_resultado()] * 3}, str(destino))
    with Image.open(destino) as img:
        assert img.width == fm.CARD_W
        assert img.height == fm.altura_card([_linha_resultado()] * 3)


def test_paginacao_em_20_obs() -> None:
    fm = _fmt()
    from card_pagination import paginate_rows  # pylint: disable=import-outside-toplevel

    rows = []
    for i in range(21):
        linha = _linha_resultado()
        linha["NUMERO_OB"] = 200000 + i
        rows.append(linha)
    paginas = paginate_rows(
        rows,
        lambda r, pi, tot: fm.build_message(
            {"rows": r}, page_info=pi, total_batch_obs=tot
        ),
        per_page=fm.MAX_OBS_POR_CARD,
        max_chars=100_000,
    )
    assert fm.MAX_OBS_POR_CARD == 20
    assert [len(p) for p in paginas] == [20, 1]


def test_fmt_artigo_tres_digitos() -> None:
    fm = _fmt()
    assert fm.fmt_artigo("00047") == "047"
    assert fm.fmt_artigo("0A231") == "0A231"
    assert fm.fmt_artigo(None) == "—"


# ---------------------------------------------------------------- contrato


def test_manifesto_e_config() -> None:
    manifesto = json.loads(
        (AUTOMATION_DIR / "automation.manifest.json").read_text(encoding="utf-8")
    )
    assert manifesto["id"] == "MSQ-10"
    agenda = json.loads(manifesto["schedule"])
    assert agenda["cron_expression"] == ["*/30 5-22 * * *", "0 23 * * *"]
    config = json.loads((AUTOMATION_DIR / "config.json").read_text(encoding="utf-8"))
    assert config["max_obs_por_card"] == _fmt().MAX_OBS_POR_CARD
    wa = json.loads(
        (AUTOMATION_DIR / "whatsapp-config.json").read_text(encoding="utf-8")
    )
    assert wa["target"]["contactIdEnv"] == "OFST_WHATSAPP_TARGET"


def test_sql_so_tabelas_com_bind() -> None:
    sql = (AUTOMATION_DIR / "queries" / "montagem_segunda_qualidade.sql").read_text(
        encoding="utf-8"
    )
    corpo = sql.split("*/", 1)[1].upper()
    assert ":DIAS" in corpo and "SELECT *" not in corpo
    for proibido in ("SGTPRD.VW_", "PKG", "FNC_"):
        assert proibido not in corpo
