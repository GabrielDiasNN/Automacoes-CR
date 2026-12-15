"""Testes da MSQ-10 (Montagem Segunda Qualidade).

Sem Oracle: parser da observação, regras de conferência, state de avisos
repetidos, card/legenda e contrato do manifesto. Os casos usam OBs reais da
amostra de 11/12/2026 (196923, 196935, 196870, 196922) e casos sintéticos para
os erros que não apareceram nela (2ª fora de -S, 1ª em -S, sem defeito).
"""

import json
import os
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import dotenv
import pytest
from carregadores_modulos import (
    acessar_privado,
    carregar_modulo_automacao as _load_module,
)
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
        ("1 - FUROS", {"FUROS": 1}),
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
    obs = _obs()
    norm = obs.normalizar_defeito
    assert norm("FALHA ELASTANO") == norm("Falha de Elastano") == "FALHA ELASTANO"
    assert norm("Furação") == "FURACAO"
    assert norm("FALHA DE PLATINA", EQUIV) == norm("RISCO PLATINA") == "RISCO PLATINA"
    assert obs.compilar_equivalencias(EQUIV) is obs.compilar_equivalencias(dict(EQUIV))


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
        "🟥 *Corrigir • Montagem 2ª Qualidade*",
        "",
        "OB 196935 · montada 11/12 17:28",
        "OB 196939",
    ]
    header = acessar_privado(fm, "_header")([_linha_resultado(), segunda], None, None)
    assert header.title == "Corrigir • Montagem 2ª Qualidade"
    assert header.subtitle == "O aviso repete até a OB ficar certa"


def test_ajuste_separa_o_que_tirar_do_que_por() -> None:
    """O "faltando" sai da coluna Montado e vira "pôr" na coluna Ajuste."""
    fm = _fmt()
    linha = _linha_resultado()
    assert fm.linhas_ajuste(linha) == [
        "tirar 1 FALHA DE AGULHA",
        "pôr 1 FALHA ELASTANO",
    ]
    presentes = [i["rotulo"] for i in acessar_privado(fm, "_montado_presente")(linha)]
    assert "FALHA ELASTANO" not in presentes
    assert "FALHA DE AGULHA (não pedida)" in presentes


def test_ajuste_nao_inventa_acao_para_divergencia_sem_regra() -> None:
    """Sem sufixo conhecido (ex.: peça de 2ª sem defeito) o Ajuste não manda tirar."""
    fm = _fmt()
    linha = {
        "MONTADO": [
            {"qtd": 2, "rotulo": "peça de 2ª sem defeito registrado", "confere": False},
            {"qtd": 1, "rotulo": "FIO DUPLO (a mais)", "confere": False},
        ]
    }
    assert fm.linhas_ajuste(linha) == ["tirar 1 FIO DUPLO"]


def test_ajuste_emite_remocao_para_primeira_em_s_e_segunda_fora_de_s() -> None:
    conf = _conf()
    ext = _extract()
    fm = _fmt()

    div_1a = conf.conferir(
        _ob(
            "4-FIO DUPLO",
            [
                (1, 2, "FIO DUPLO"),
                (2, 2, "FIO DUPLO"),
                (3, 2, "FIO DUPLO"),
                (9, 1, None),
            ],
        ),
        EQUIV,
    )
    assert div_1a is not None
    linha_1a = ext.linha_resultado(
        div_1a, {"primeiro_aviso": "2026-12-14T08:00:00", "avisos": 1}
    )
    assert fm.linhas_ajuste(linha_1a) == [
        "tirar 1 peça de 1ª qualidade",
        "pôr 1 FIO DUPLO",
    ]
    assert fm.linhas_ajuste(
        {"MONTADO": [{"qtd": 2, "rotulo": "peças de 1ª qualidade", "confere": False}]}
    ) == ["tirar 2 peças de 1ª qualidade"]

    div_2a = conf.conferir(
        _ob(
            "", [(1, 1, None), (2, 2, "FUROS"), (3, 2, "FUROS"), (4, 2, None)], s=False
        ),
        EQUIV,
    )
    assert div_2a is not None
    linha_2a = ext.linha_resultado(
        div_2a, {"primeiro_aviso": "2026-12-14T08:00:00", "avisos": 1}
    )
    assert fm.linhas_ajuste(linha_2a) == ["tirar 2 FUROS", "tirar 1 peça de 2ª"]


def test_ajuste_substitui_conferir_no_card_por_instrucao_util() -> None:
    conf = _conf()
    ext = _extract()
    fm = _fmt()
    linhas_ajuste_fn = acessar_privado(fm, "_linhas_ajuste")

    div_ilegivel = conf.conferir(_ob("VENDA LD", [(1, 2, "FUROS")]), EQUIV)
    assert div_ilegivel is not None
    linha_ilegivel = ext.linha_resultado(
        div_ilegivel, {"primeiro_aviso": "2026-12-14T08:00:00", "avisos": 1}
    )
    assert fm.linhas_ajuste(linha_ilegivel) == []
    assert linhas_ajuste_fn(linha_ilegivel) == [
        ("revisar observação", fm.LIGHT_TEXT_SECONDARY)
    ]

    div_sem_def = conf.conferir(_ob("1-FUROS", [(1, 2, "FUROS"), (2, 2, None)]), EQUIV)
    assert div_sem_def is not None
    linha_sem_def = ext.linha_resultado(
        div_sem_def, {"primeiro_aviso": "2026-12-14T08:00:00", "avisos": 1}
    )
    assert fm.linhas_ajuste(linha_sem_def) == []
    assert linhas_ajuste_fn(linha_sem_def) == [
        ("registrar defeito da peça", fm.LIGHT_TEXT_SECONDARY)
    ]


def test_selo_de_aviso_escurece_com_a_repeticao() -> None:
    fm = _fmt()
    assert fm.estilo_aviso(1) == fm.cr.TINT_GHOST_LIGHT
    assert fm.estilo_aviso(2) == fm.LIGHT_SEV_RED_PILL
    assert fm.estilo_aviso(3) == fm.AVISO_SOLIDO
    assert fm.estilo_aviso(9) == fm.AVISO_SOLIDO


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
    fm = _fmt()
    assert not isinstance(config["max_obs_por_card"], bool)
    assert isinstance(config["max_obs_por_card"], int)
    assert config["max_obs_por_card"] >= 1
    assert fm.ler_max_obs_por_card() == config["max_obs_por_card"]
    wa = json.loads(
        (AUTOMATION_DIR / "whatsapp-config.json").read_text(encoding="utf-8")
    )
    assert wa["target"]["contactIdEnv"] == "OFST_WHATSAPP_TARGET"
    bat = (AUTOMATION_DIR / "RunWhatsApp.bat").read_text(encoding="utf-8")
    assert 'cd /d "%~dp0"' in bat
    assert "Import-HubEnv" in bat
    assert r"%~dp0..\lib\Lib-Config.psm1" in bat
    assert r"%~dp0..\lib\Send-WhatsApp.ps1" in bat
    assert "-Mode AUTO" in bat and "-Mode BATCH" in bat
    run_ps1 = (AUTOMATION_DIR / "run.ps1").read_text(encoding="utf-8-sig")
    assert "TEMPLATE:" not in run_ps1
    assert r'"Montagem Segunda Qualidade\run.ps1"' in run_ps1


@pytest.mark.parametrize(
    "conteudo",
    [
        None,
        "{quebrado",
        "[1, 2, 3]",
        "{}",
        json.dumps({"max_obs_por_card": None}),
        json.dumps({"max_obs_por_card": 0}),
        json.dumps({"max_obs_por_card": -5}),
        json.dumps({"max_obs_por_card": True}),
        json.dumps({"max_obs_por_card": False}),
        json.dumps({"max_obs_por_card": "10"}),
        json.dumps({"max_obs_por_card": 2.5}),
    ],
)
def test_ler_max_obs_por_card_fallback(tmp_path: Path, conteudo: str | None) -> None:
    fm = _fmt()
    cfg = tmp_path / "config.json"
    if conteudo is not None:
        cfg.write_text(conteudo, encoding="utf-8")
    assert fm.ler_max_obs_por_card(cfg) == fm.MAX_OBS_POR_CARD == 20


def test_ler_max_obs_por_card_e_main_dinamico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fm = _fmt()
    base = _linha_resultado()

    def _rodar_main(
        subpasta: str,
        max_obs: Any,
        qtd_rows: int,
    ) -> tuple[Path, list[dict[str, Any]]]:
        pasta = tmp_path / subpasta
        pasta.mkdir()
        cfg = pasta / "config.json"
        cfg.write_text(json.dumps({"max_obs_por_card": max_obs}), encoding="utf-8")
        rows = [{**base, "NUMERO_OB": 210000 + i} for i in range(qtd_rows)]
        res = pasta / "msq_result.json"
        res.write_text(json.dumps({"rows": rows}), encoding="utf-8")

        monkeypatch.setattr(fm, "CONFIG_FILE", str(cfg))
        monkeypatch.setattr(fm, "RESULT_FILE", str(res))
        monkeypatch.setattr(fm, "CARD_FILE", str(pasta / "card.png"))
        monkeypatch.setattr(fm, "MESSAGE_FILE", str(pasta / "message.txt"))
        monkeypatch.setattr(
            fm, "CARDS_MANIFEST_FILE", str(pasta / "cards_manifest.json")
        )
        monkeypatch.setattr(fm.sys, "argv", ["format_message.py", "TESTE-CFG"])

        with pytest.raises(SystemExit) as exc:
            fm.main()
        assert exc.value.code == 0
        manifest: list[dict[str, Any]] = json.loads(
            (pasta / "cards_manifest.json").read_text(encoding="utf-8")
        )
        return pasta, manifest

    pasta_ok, manifest_ok = _rodar_main("dinamico", 2, 3)
    assert [len(item["ob_ids"]) for item in manifest_ok] == [2, 1]
    assert (pasta_ok / "card_01.png").exists()
    assert (pasta_ok / "card_02.png").exists()

    pasta_fb, manifest_fb = _rodar_main("fallback", 0, 16)
    assert [len(item["ob_ids"]) for item in manifest_fb] == [16]
    assert (pasta_fb / "card.png").exists()


def test_sql_so_tabelas_com_bind() -> None:
    sql = (AUTOMATION_DIR / "queries" / "montagem_segunda_qualidade.sql").read_text(
        encoding="utf-8"
    )
    corpo = " ".join(sql.split("*/", 1)[1].upper().split())
    assert ":DIAS" in corpo and "SELECT *" not in corpo
    assert corpo.count("ON OVERFLOW TRUNCATE '' WITHOUT COUNT") == 2
    assert "KEEP (DENSE_RANK LAST ORDER BY UPP.DATA_HORA_FINAL NULLS FIRST)" in corpo
    assert "FROM PROG_DISTINTA P" in corpo
    assert (
        "SELECT DISTINCT NUMERO_OB, OBMONTADA, PROGRAMACAO FROM PROG_DISTINTA"
        not in corpo
    )
    for proibido in ("SGTPRD.VW_", "PKG", "FNC_"):
        assert proibido not in corpo


def test_equivalencia_f_elastano_config() -> None:
    config = json.loads((AUTOMATION_DIR / "config.json").read_text(encoding="utf-8"))
    obs = _obs()
    equiv = config["equivalencias_defeito"]
    assert obs.normalizar_defeito("F. ELASTANO", equiv) == obs.normalizar_defeito(
        "FALHA DE ELASTANO", equiv
    )


def test_operador_no_card_sem_aparecer_na_legenda(tmp_path: Path) -> None:
    conf = _conf()
    ext = _extract()
    fm = _fmt()
    obs = conf.montar_obs(
        [
            {
                "NUMERO_OB": 196880,
                "PROGRAMACOES": "2551-S",
                "PROGRAMACAO_S": 1,
                "CODIGO_ARTIGO_CRU": "00047",
                "CODIGO_REDUZIDO_CRU": 48,
                "OBSERVACAO": "1-FALHA DE AGULHA",
                "MONTADA_EM": "2026-12-14T16:43:00",
                "OPERADOR": "JARLEYSON LIMA DO CARMO",
                "IDPECASPRODUTO": 14070222,
                "PADRAO_QUALIDADE_SIN": 2,
                "DEFEITO": "FIO DUPLO",
            }
        ]
    )
    div = conf.conferir(obs[0], EQUIV)
    assert div is not None
    linha = ext.linha_resultado(
        div, {"primeiro_aviso": "2026-12-14T17:00:00", "avisos": 1}
    )
    assert linha["OPERADOR"] == "JARLEYSON LIMA DO CARMO"
    assert fm.fmt_operador(linha["OPERADOR"]) == "Jarleyson Lima do Carmo"
    assert "Jarleyson" not in fm.build_message({"rows": [linha]})

    sem_pecas = {**linha, "PECAS_ERRADAS": []}
    assert fm.altura_bloco(sem_pecas) == fm.altura_bloco(linha)

    out = tmp_path / "card_op.png"
    fm.build_card_image({"rows": [linha, sem_pecas]}, str(out))
    with Image.open(out) as im:
        assert im.size[0] == fm.CARD_W


def test_extract_load_dotenv_apenas_em_extract_sem_sobrescrever(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas_import: list[tuple[Any, Any]] = []
    with monkeypatch.context() as mp:
        mp.setattr(
            dotenv, "load_dotenv", lambda *a, **kw: chamadas_import.append((a, kw))
        )
        sys.modules.pop("extract_msq_import_check", None)
        try:
            _load_module("extract_msq_import_check", AUTOMATION_DIR / "extract_msq.py")
        finally:
            sys.modules.pop("extract_msq_import_check", None)
    assert not chamadas_import

    ext = _extract()
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MSQ_TEST_DOTENV=carregado\nMSQ_TEST_PRESET=sobrescrito\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("MSQ_TEST_DOTENV", raising=False)
    monkeypatch.setenv("MSQ_TEST_PRESET", "do_orchestrator")
    monkeypatch.setattr(ext, "ENV_FILE", str(env_file))
    monkeypatch.setattr(ext, "resolve_oracle_credentials", lambda *_a, **_k: None)

    try:
        with pytest.raises(SystemExit) as exc:
            ext.extract()
        assert exc.value.code == 1
        assert os.environ["MSQ_TEST_DOTENV"] == "carregado"
        assert os.environ["MSQ_TEST_PRESET"] == "do_orchestrator"
    finally:
        os.environ.pop("MSQ_TEST_DOTENV", None)


def test_conferir_ciclo_preserva_observacao_com_espacos_iniciais(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = _extract()
    linha1 = "   1-FUROS - 2-BARRAMENTO - 3-FALHA DE AGULHA - 1-FALHA DE ELAST"
    linha2 = "ANO ->VENDA LD\r\n   "
    assert len(linha1) == 64
    obs_bruta = f"{linha1}{_conf().SEPARADOR_LINHAS_SQL}{linha2}"

    colunas = [
        "NUMERO_OB",
        "PROGRAMACOES",
        "PROGRAMACAO_S",
        "CODIGO_ARTIGO_CRU",
        "CODIGO_REDUZIDO_CRU",
        "OBSERVACAO",
        "MONTADA_EM",
        "OPERADOR",
        "IDPECASPRODUTO",
        "PADRAO_QUALIDADE_SIN",
        "DEFEITO",
    ]
    defeitos = (
        "FUROS",
        "BARRAMENTO",
        "BARRAMENTO",
        "FALHA DE AGULHA",
        "FALHA DE AGULHA",
        "FALHA DE AGULHA",
        "FALHA DE ELASTANO",
    )
    linhas = [
        (
            197001,
            "2555-S",
            1,
            "00047",
            48,
            obs_bruta,
            "2026-12-14T16:43:00",
            " OPERADOR TESTE ",
            100 + idx,
            2,
            f" {defeito} ",
        )
        for idx, defeito in enumerate(defeitos)
    ]

    monkeypatch.setattr(ext, "_fetch", lambda *_a, **_k: (colunas, linhas))
    divergencias, conferidas, _dias = acessar_privado(ext, "_conferir_ciclo")(
        object(), "TESTE-OBS"
    )
    assert conferidas == 1
    assert not divergencias


def test_conferir_ciclo_aceita_janela_dias_zero_e_rejeita_invalido(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ext = _extract()
    params_vistos: list[dict[str, Any]] = []

    def fake_fetch(
        _creds: Any, _sql: str, _exec_id: str, params: dict[str, Any]
    ) -> tuple[list[str], list[Any]]:
        params_vistos.append(params)
        return ["NUMERO_OB", "IDPECASPRODUTO"], []

    monkeypatch.setattr(ext, "_fetch", fake_fetch)
    monkeypatch.setattr(ext, "carregar_config", lambda: {"janela_dias": 0})
    _div, _conf_n, dias = acessar_privado(ext, "_conferir_ciclo")(
        object(), "TESTE-JANELA"
    )
    assert dias == 0
    assert params_vistos == [{"dias": 0}]

    ler_janela = acessar_privado(ext, "_ler_janela_dias")
    assert ler_janela({}) == ext.JANELA_PADRAO_DIAS
    for invalido in (-1, True, False, "10"):
        with pytest.raises(ValueError):
            ler_janela({"janela_dias": invalido})
