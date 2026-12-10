"""CLI de consulta ao catalogo local do schema Oracle SGTPRD.

Le `docs/oracle-schema/schema.db` (gerado por `Tools/oracle/build_oracle_catalog.py`)
para responder "qual tabela / qual coluna / qual join" sem gastar tokens de
sessao e sem ir ao Oracle a cada pergunta.

Subcomandos offline (so leem o catalogo local):
    table <NOME>              Ficha completa da tabela/view
    cols <TABELA> [--like P]  Colunas que casam com um padrao
    find <TEXTO>              Busca textual (FTS) em objetos/colunas/comentarios
    path <DE> <PARA>          Menor caminho de FK entre duas tabelas
    neighbors <TABELA>        Vizinhanca de FK de uma tabela
    view <NOME>               Fonte SQL de uma view
    usage                     Cruza os .sql do repo com o catalogo (drift)

Subcomandos online (abrem 1 conexao Oracle; todo SQL passa pelo guard_sql canonico,
fail-closed, e os comandos tem LIMIT obrigatorio, timeout e retry. Nao escrevem no banco):
    distinct <TABELA> <COLUNA>   Valores distintos de uma coluna de codigo
    sample <TABELA>              Amostra de ate 100 linhas
    check <ARQUIVO.sql>          Valida sintaxe/nomes sem executar
    explain <ARQUIVO.sql>        Plano de execucao sem executar

Uso:
    .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py table OB
    .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py find "receita bloqueada"
    .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py path OB ITENSPEDIDOGRADE
    .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py distinct CLASSIFICACAO_COR CODIGO --with-desc
    .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py check meu_arquivo.sql
"""

from __future__ import annotations

import argparse
import contextlib
import importlib
import json
import re
import sqlite3
import sys
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import oracledb
    from dotenv import load_dotenv
    from oracle_extract import (
        connect_from_creds,
        init_thick_mode,
        resolve_oracle_credentials,
    )
    from oracle_queue import OracleQueueTransientError
    from oracle_queue_tools import (
        ERROS_FILA,
        QUEUE_MODE_SENTINEL,
        executar_consulta_fila,
        explicar_plano_fila,
        usar_fila_oracle,
        verificar_objetos_fila,
    )
    from oracle_session import is_session_drop, run_with_cancel
except ImportError as exc:
    print(f"[ERRO] Nao foi possivel importar dependencias: {exc}")
    print(
        "       Rode com o venv do projeto: .venv\\Scripts\\python Tools\\oracle\\oracle_catalog.py"
    )
    sys.exit(1)

CATALOG_PATH = ROOT / "docs" / "oracle-schema" / "schema.db"
CORE_GRAPH_PATH = ROOT / "docs" / "oracle-schema" / "core-graph.json"
QUERIES_CATALOG_PATH = (
    ROOT / "docs" / "oracle-schema" / "consultas" / "CATALOGO_QUERIES.md"
)
MAX_SAMPLE_ROWS = 100
DEFAULT_SAMPLE_ROWS = 20
DEFAULT_DISTINCT_ROWS = 50
DEFAULT_TIMEOUT_SECONDS = 20
EXEC_ID = "oracle-catalog-cli"

_FORBIDDEN_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|MERGE|DROP|ALTER|CREATE|TRUNCATE|GRANT|REVOKE|EXEC|CALL)\b",
    re.IGNORECASE,
)
_DESC_COLUMN_HINTS = ("DESCRICAO", "DESCRIC", "NOME", "DESC")


class GuardError(ValueError):
    """SQL rejeitado pelos guardrails (nao e SELECT/WITH, tem DML/DDL, etc.)."""


def _connect_catalog() -> sqlite3.Connection:
    if not CATALOG_PATH.exists():
        print(f"[ERRO] Catalogo nao encontrado em {CATALOG_PATH}.")
        print(
            "       Rode antes: .venv\\Scripts\\python Tools\\oracle\\build_oracle_catalog.py"
        )
        sys.exit(1)
    conn = sqlite3.connect(f"file:{CATALOG_PATH}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _catalog_owner(conn: sqlite3.Connection) -> str:
    row = conn.execute("SELECT value FROM meta WHERE key = 'owner'").fetchone()
    return str(row["value"]) if row else "SGTPRD"


# ─────────────────────────── table ────────────────────────────────────────────


def _print_table_columns(conn: sqlite3.Connection, table: str) -> None:
    rows = conn.execute(
        "SELECT column_name, data_type, data_length, data_precision, data_scale, nullable, "
        "is_virtual, comment FROM columns WHERE table_name = ? ORDER BY position",
        (table,),
    ).fetchall()
    print(f"\nColunas ({len(rows)}):")
    for row in rows:
        tipo = row["data_type"]
        if row["data_precision"] is not None:
            tipo += f"({row['data_precision']},{row['data_scale'] or 0})"
        elif row["data_length"] is not None and tipo in (
            "VARCHAR2",
            "CHAR",
            "NVARCHAR2",
        ):
            tipo += f"({row['data_length']})"
        flags = []
        if not row["nullable"]:
            flags.append("NOT NULL")
        if row["is_virtual"]:
            flags.append("VIRTUAL")
        flag_txt = f" [{', '.join(flags)}]" if flags else ""
        comment_txt = f" -- {row['comment']}" if row["comment"] else ""
        print(f"  {row['column_name']:<32} {tipo:<20}{flag_txt}{comment_txt}")


def _print_table_constraints(conn: sqlite3.Connection, table: str) -> None:
    cons = conn.execute(
        "SELECT constraint_name, constraint_type, ref_table FROM constraints WHERE table_name = ?",
        (table,),
    ).fetchall()
    for kind, label in (("P", "Chave primaria"), ("U", "Unique")):
        names = [c["constraint_name"] for c in cons if c["constraint_type"] == kind]
        for name in names:
            cols = conn.execute(
                "SELECT column_name FROM constraint_columns WHERE constraint_name = ? ORDER BY position",
                (name,),
            ).fetchall()
            col_list = ", ".join(c["column_name"] for c in cols)
            print(f"\n{label}: {name} ({col_list})")

    fks_out = [c for c in cons if c["constraint_type"] == "R"]
    if fks_out:
        print(f"\nFKs de saida ({len(fks_out)}):")
        for fk in fks_out:
            cols = conn.execute(
                "SELECT column_name FROM constraint_columns WHERE constraint_name = ? ORDER BY position",
                (fk["constraint_name"],),
            ).fetchall()
            col_list = ", ".join(c["column_name"] for c in cols)
            print(
                f"  {table}.({col_list}) -> {fk['ref_table']}  [{fk['constraint_name']}]"
            )

    fks_in = conn.execute(
        "SELECT table_name, constraint_name FROM constraints WHERE ref_table = ? AND constraint_type = 'R'",
        (table,),
    ).fetchall()
    if fks_in:
        print(f"\nReferenciada por ({len(fks_in)}):")
        for fk in fks_in:
            print(f"  {fk['table_name']}  [{fk['constraint_name']}]")


def _load_core_graph() -> dict[str, Any]:
    """Carrega `docs/oracle-schema/core-graph.json` (retorna dict vazio se ausente)."""
    if not CORE_GRAPH_PATH.is_file():
        return {}
    try:
        data = json.loads(CORE_GRAPH_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _print_core_graph_header(name: str) -> None:
    """Imprime cabeçalho compacto (2 linhas) de contexto do `core-graph.json` para `table`."""
    graph = _load_core_graph()
    nodes = graph.get("nodes", [])
    node = next((n for n in nodes if str(n.get("id", "")).upper() == name), None)
    if node is None:
        return
    domain = node.get("domain", "outros")
    tier = node.get("volume_tier", "?")
    usage = node.get("usage_count", 0)
    card = node.get("domain_card") or "—"
    print(f"  Contexto: domain={domain} | tier={tier} | usage={usage} | card={card}")
    logical_parts: list[str] = []
    for ledge in graph.get("logical_edges", []):
        src = str(ledge.get("from", "")).upper()
        dst = str(ledge.get("to", "")).upper()
        if src == name:
            logical_parts.append(f"->{dst}({','.join(ledge.get('from_columns', []))})")
        elif dst == name:
            logical_parts.append(f"<-{src}({','.join(ledge.get('to_columns', []))})")
    if logical_parts:
        print(f"  Logical joins: {', '.join(logical_parts)}")


def cmd_table(args: argparse.Namespace) -> int:
    name = args.name.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        obj = conn.execute(
            "SELECT * FROM objects WHERE object_name = ?", (name,)
        ).fetchone()
        if obj is None:
            print(f"[ERRO] Objeto '{name}' nao encontrado no catalogo.")
            return 1

        print(f"{obj['object_name']} ({obj['object_type']}, {obj['status']})")
        if obj["comment"]:
            print(f"  {obj['comment']}")
        if obj["num_rows"] is not None:
            print(
                f"  Linhas (estimativa do dicionario): {obj['num_rows']:,}".replace(
                    ",", "."
                )
            )
        _print_core_graph_header(name)

        _print_table_columns(conn, name)
        _print_table_constraints(conn, name)

        idx = conn.execute(
            "SELECT index_name, uniqueness FROM indexes WHERE table_name = ?", (name,)
        ).fetchall()
        if idx:
            print(f"\nIndices ({len(idx)}):")
            for i in idx:
                cols = conn.execute(
                    "SELECT column_name FROM index_columns WHERE index_name = ? ORDER BY position",
                    (i["index_name"],),
                ).fetchall()
                col_list = ", ".join(c["column_name"] for c in cols)
                unique_txt = "UNIQUE " if i["uniqueness"] == "UNIQUE" else ""
                print(f"  {unique_txt}{i['index_name']} ({col_list})")

    return 0


# ─────────────────────────── cols ─────────────────────────────────────────────


def cmd_cols(args: argparse.Namespace) -> int:
    table = args.table.upper()
    pattern = f"%{args.like.upper()}%" if args.like else "%"
    with contextlib.closing(_connect_catalog()) as conn:
        rows = conn.execute(
            "SELECT column_name, data_type, nullable, comment FROM columns "
            "WHERE table_name = ? AND column_name LIKE ? ORDER BY position",
            (table, pattern),
        ).fetchall()
    if not rows:
        print(
            f"[AVISO] Nenhuma coluna encontrada em {table} para o padrao '{args.like}'."
        )
        return 1
    for row in rows:
        nn = "" if row["nullable"] else " NOT NULL"
        comment_txt = f" -- {row['comment']}" if row["comment"] else ""
        print(f"{row['column_name']:<32} {row['data_type']:<15}{nn}{comment_txt}")
    return 0


# ─────────────────────────── find ─────────────────────────────────────────────


def _sanitize_fts_query(text: str) -> str:
    # FTS5 trata alguns caracteres (- * : ^) como operadores; mantemos so
    # letras/numeros/acentos/espaco para evitar erro de sintaxe da query.
    cleaned = re.sub(r"[^\w\sáéíóúâêôãõçÁÉÍÓÚÂÊÔÃÕÇ]", " ", text, flags=re.UNICODE)
    # Cada termo vai entre aspas: sem isso, um token como AND/OR/NOT/NEAR e
    # interpretado como operador do FTS5 (nao como palavra de busca) e quebra
    # a query com sqlite3.OperationalError.
    tokens = cleaned.split()
    return " ".join(f'"{t}"' for t in tokens)


def cmd_find(args: argparse.Namespace) -> int:
    query = _sanitize_fts_query(args.text)
    if not query:
        print("[ERRO] Termo de busca vazio apos sanitizacao.")
        return 1
    with contextlib.closing(_connect_catalog()) as conn:
        rows = conn.execute(
            "SELECT object_name, column_name, comment FROM search_idx WHERE search_idx MATCH ? LIMIT ?",
            (query, args.limit),
        ).fetchall()
    if not rows:
        print(f"[AVISO] Nada encontrado para '{args.text}'.")
        return 1
    for row in rows:
        alvo = (
            row["object_name"]
            if not row["column_name"]
            else f"{row['object_name']}.{row['column_name']}"
        )
        comment_txt = f" -- {row['comment']}" if row["comment"] else ""
        print(f"{alvo:<48}{comment_txt}")
    return 0


# ─────────────────────────── path / neighbors (grafo FK + logical_edges) ─────


def _load_fk_edges(conn: sqlite3.Connection) -> list[tuple[str, str, str]]:
    """Retorna (tabela_origem, tabela_destino, constraint_name) para toda FK valida."""
    rows = conn.execute(
        "SELECT table_name, ref_table, constraint_name FROM constraints "
        "WHERE constraint_type = 'R' AND ref_table IS NOT NULL"
    ).fetchall()
    return [(r["table_name"], r["ref_table"], r["constraint_name"]) for r in rows]


def _load_logical_edges() -> list[dict[str, Any]]:
    """Carrega `logical_edges` de `core-graph.json` (joins canônicos não-FK)."""
    edges = _load_core_graph().get("logical_edges", [])
    return edges if isinstance(edges, list) else []


def cmd_domains(_args: argparse.Namespace) -> int:
    """Lista os domínios SGTPRD, contagem de objetos, cartão e top âncoras do core-graph."""
    graph = _load_core_graph()
    nodes = graph.get("nodes", [])
    if not nodes:
        print(
            f"[ERRO] core-graph.json ausente ou vazio em {CORE_GRAPH_PATH}. "
            "Rode Tools\\oracle\\gerar_core_graph.py."
        )
        return 1
    by_domain: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        by_domain.setdefault(str(node.get("domain", "outros")), []).append(node)
    print(f"Dominios SGTPRD ({len(by_domain)} grupos, {len(nodes)} objetos core):")
    for dom, items in sorted(
        by_domain.items(), key=lambda kv: (kv[0] == "outros", -len(kv[1]), kv[0])
    ):
        cards = sorted({str(i["domain_card"]) for i in items if i.get("domain_card")})
        card_txt = ", ".join(Path(c).name for c in cards) if cards else "—"
        anchors = [
            str(i["id"])
            for i in sorted(
                items, key=lambda n: (-int(n.get("usage_count", 0)), str(n["id"]))
            )[:4]
        ]
        print(
            f"  {dom:<24} ({len(items):>2} objs) | card: {card_txt:<38} | top: {', '.join(anchors)}"
        )
    return 0


def _build_adjacency(
    edges: list[tuple[str, str, str]],
    logical_edges: list[dict[str, Any]] | None = None,
) -> dict[str, list[tuple[str, str, str, dict[str, Any] | None]]]:
    adjacency: dict[str, list[tuple[str, str, str, dict[str, Any] | None]]] = {}
    for src, dst, cons_name in edges:
        adjacency.setdefault(src, []).append((dst, cons_name, "fk", None))
        adjacency.setdefault(dst, []).append((src, cons_name, "fk", None))
    for ledge in logical_edges or []:
        src = str(ledge.get("from", "")).upper()
        dst = str(ledge.get("to", "")).upper()
        name = str(ledge.get("name", "logical_join"))
        if src and dst:
            adjacency.setdefault(src, []).append((dst, name, "logical", ledge))
            adjacency.setdefault(dst, []).append((src, name, "logical", ledge))
    return adjacency


def _bfs_path(
    adjacency: dict[str, list[tuple[str, str, str, dict[str, Any] | None]]],
    start: str,
    end: str,
    max_depth: int,
) -> list[tuple[str, str, str, str, dict[str, Any] | None]] | None:
    """BFS: retorna a lista de (de, para, nome, kind, meta) do caminho, ou None."""
    if start == end:
        return []
    visited = {start}
    queue: deque[tuple[str, list[tuple[str, str, str, str, dict[str, Any] | None]]]] = (
        deque([(start, [])])
    )
    while queue:
        node, trail = queue.popleft()
        if len(trail) >= max_depth:
            continue
        for neighbor, edge_name, kind, meta in adjacency.get(node, []):
            if neighbor in visited:
                continue
            new_trail = trail + [(node, neighbor, edge_name, kind, meta)]
            if neighbor == end:
                return new_trail
            visited.add(neighbor)
            queue.append((neighbor, new_trail))
    return None


def _format_logical_on(meta: dict[str, Any], src: str, dst: str) -> str:
    f_tbl = str(meta.get("from", "")).upper()
    t_tbl = str(meta.get("to", "")).upper()
    f_cols = list(meta.get("from_columns") or [])
    t_cols = list(meta.get("to_columns") or [])
    if len(f_cols) != len(t_cols):
        return "? (logical_edge com listas de colunas de tamanhos diferentes)"
    pairs = []
    for fc, tc in zip(f_cols, t_cols, strict=True):
        if src == f_tbl and dst == t_tbl:
            pairs.append(f"{src}.{fc} = {dst}.{tc}")
        else:
            pairs.append(f"{src}.{tc} = {dst}.{fc}")
    return " AND ".join(pairs) if pairs else "?"


def cmd_path(args: argparse.Namespace) -> int:
    start, end = args.de.upper(), args.para.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        adjacency = _build_adjacency(_load_fk_edges(conn), _load_logical_edges())
        trail = _bfs_path(adjacency, start, end, args.max_depth)
        if trail is None:
            print(
                f"[AVISO] Nenhum caminho (FK/logical) entre {start} e {end} em ate {args.max_depth} saltos."
            )
            return 1
        if not trail:
            print(f"{start} == {end}")
            return 0
        print(f"Caminho ({len(trail)} salto(s)):")
        for src, dst, edge_name, kind, meta in trail:
            if kind == "logical" and meta is not None:
                cond = _format_logical_on(meta, src, dst)
                print(f"  JOIN {dst} ON ({cond}) -- [logical] via {edge_name}")
            else:
                cols = conn.execute(
                    "SELECT column_name FROM constraint_columns WHERE constraint_name = ? ORDER BY position",
                    (edge_name,),
                ).fetchall()
                col_list = ", ".join(c["column_name"] for c in cols)
                print(
                    f"  JOIN {dst} ON ({col_list}) -- [fk] via {edge_name} (a partir de {src})"
                )
    return 0


def cmd_neighbors(args: argparse.Namespace) -> int:
    table = args.table.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        adjacency = _build_adjacency(_load_fk_edges(conn), _load_logical_edges())
    visited = {table: 0}
    queue: deque[tuple[str, int]] = deque([(table, 0)])
    result: list[tuple[str, int, str, str]] = []
    while queue:
        node, depth = queue.popleft()
        if depth >= args.depth:
            continue
        for neighbor, edge_name, kind, _meta in adjacency.get(node, []):
            if neighbor in visited:
                continue
            visited[neighbor] = depth + 1
            result.append((neighbor, depth + 1, edge_name, kind))
            queue.append((neighbor, depth + 1))
    if not result:
        print(
            f"[AVISO] {table} nao tem FKs ou logical_edges no catalogo (ou nao existe)."
        )
        return 1
    for neighbor, depth, edge_name, kind in sorted(result, key=lambda r: (r[1], r[0])):
        print(
            f"  {'  ' * (depth - 1)}{neighbor}  (profundidade {depth}, [{kind}] via {edge_name})"
        )
    return 0


# ─────────────────────────── view ─────────────────────────────────────────────


def cmd_view(args: argparse.Namespace) -> int:
    name = args.name.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        row = conn.execute(
            "SELECT text FROM view_source WHERE view_name = ?", (name,)
        ).fetchone()
        if row is None:
            exists = conn.execute(
                "SELECT 1 FROM objects WHERE object_name = ? AND object_type = 'VIEW'",
                (name,),
            ).fetchone()
            if exists:
                print(
                    f"[AVISO] '{name}' e uma view, mas o catalogo foi gerado com --skip-view-source."
                )
            else:
                print(f"[ERRO] View '{name}' nao encontrada no catalogo.")
            return 1
    print(row["text"])
    return 0


# ─────────────────────────── usage (drift entre .sql do repo e o catalogo) ───

_SCHEMA_PREFIX_RE = re.compile(r"\bSGTPRD\.([A-Za-z_][A-Za-z0-9_]*)\b", re.IGNORECASE)


def cmd_queries(args: argparse.Namespace) -> int:
    """Busca consultas no catalogo gerado CATALOGO_QUERIES.md (offline)."""
    if not QUERIES_CATALOG_PATH.is_file():
        print(f"[ERRO] Catalogo de queries nao encontrado: {QUERIES_CATALOG_PATH}")
        return 1
    pasta_atual = ""
    termo = (args.termo or "").strip().lower()
    filtro_pasta = (args.pasta or "").strip().lower()
    filtro_bind = (args.bind or "").strip().lower().lstrip(":")
    encontrados: list[str] = []

    for line in QUERIES_CATALOG_PATH.read_text(encoding="utf-8").splitlines():
        if line.startswith("### "):
            pasta_atual = line[4:].split(" (", 1)[0].strip()
            continue
        if not line.startswith("| `"):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) < 5:
            continue
        arquivo = parts[0].strip("`")
        objetivo, categoria, binds, status = parts[1], parts[2], parts[3], parts[4]
        if filtro_pasta and filtro_pasta not in pasta_atual.lower():
            continue
        if filtro_bind and filtro_bind not in binds.lower():
            continue
        haystack = f"{pasta_atual} {arquivo} {objetivo} {categoria} {binds}".lower()
        if termo and termo not in haystack:
            continue
        encontrados.append(
            f"- {pasta_atual}/{arquivo} [{status}] | binds: {binds} | {objetivo}"
        )

    print(f"Consultas encontradas: {len(encontrados)}")
    for item in encontrados[: max(1, args.limit)]:
        print(item)
    return 0


def cmd_usage(_args: argparse.Namespace) -> int:
    with contextlib.closing(_connect_catalog()) as conn:
        known = {
            r["object_name"] for r in conn.execute("SELECT object_name FROM objects")
        }
    sql_files = sorted(ROOT.glob("**/*.sql"))
    sql_files = [
        f for f in sql_files if ".venv" not in f.parts and "node_modules" not in f.parts
    ]

    any_drift = False
    for path in sql_files:
        text = path.read_text(encoding="utf-8", errors="replace")
        refs = {m.upper() for m in _SCHEMA_PREFIX_RE.findall(text)}
        if not refs:
            continue
        missing = sorted(refs - known)
        rel = path.relative_to(ROOT)
        print(f"{rel}: {len(refs)} objeto(s) referenciado(s)")
        if missing:
            any_drift = True
            print(f"  [DRIFT] nao encontrados no catalogo: {', '.join(missing)}")

    if any_drift:
        print(
            "\n[AVISO] Ha drift entre .sql do repo e o catalogo (objeto renomeado/removido, ou catalogo desatualizado)."
        )
        return 1
    print("\nSem drift detectado.")
    return 0


# ─────────────────────────── guardrails para comandos online ────────────────


def _skip_comment(sql: str, i: int) -> tuple[int, str]:
    """Consome o comentario que comeca em `i`; devolve (proximo indice, texto a
    manter no SQL executavel). Hints `/*+ ... */` sao mantidos: remove-los muda
    o plano e o `check` passaria a medir outra consulta."""
    if sql.startswith("--", i):
        end = sql.find("\n", i)
        return (len(sql) if end == -1 else end), " "
    end = sql.find("*/", i + 2)
    if end == -1:
        raise GuardError("Comentario /* sem fechamento.")
    kept = sql[i : end + 2] if sql.startswith("/*+", i) else " "
    return end + 2, kept


def _skip_quoted(sql: str, i: int) -> int:
    """Consome o literal ('...', com '' como escape) ou identificador ("...")
    que comeca em `i` e devolve o indice logo apos o fechamento."""
    quote = sql[i]
    j = i + 1
    while True:
        j = sql.find(quote, j)
        if j == -1:
            raise GuardError("Literal ou identificador entre aspas sem fechamento.")
        if quote == "'" and sql.startswith("''", j):
            j += 2
            continue
        return j + 1


_Q_CLOSERS = {"[": "]", "{": "}", "(": ")", "<": ">"}


def _q_quote_end(sql: str, i: int) -> int | None:
    """Se em `i` comeca um literal alternativo (`q'[..]'`, `Q'X..X'`, `nq'..'`),
    devolve o indice logo apos o fechamento; `None` se nao for q-quote.

    Literal q-quote sem fechamento levanta `GuardError`: tratar como fim do
    texto esconderia o resto do SQL (inclusive um `;` ou DML) da guarda.
    """
    if i > 0 and (sql[i - 1].isalnum() or sql[i - 1] in "_$#\"'"):
        return None
    start = i
    if sql[start] in "nN" and start + 1 < len(sql) and sql[start + 1] in "qQ":
        start += 1
    if sql[start] not in "qQ" or not sql.startswith("'", start + 1):
        return None
    delim_pos = start + 2
    if delim_pos >= len(sql):
        raise GuardError("Literal q'...' sem fechamento.")
    delim = sql[delim_pos]
    if delim.isspace():
        return None
    closer = _Q_CLOSERS.get(delim, delim) + "'"
    end = sql.find(closer, delim_pos + 1)
    if end == -1:
        raise GuardError("Literal q'...' sem fechamento.")
    return end + len(closer)


def _split_sql(sql: str) -> tuple[str, str]:
    """Devolve (executavel, guarda).

    - executavel: comentarios removidos, hints e literais preservados;
    - guarda: comentarios/hints removidos e literais trocados por '' — assim
      `';'` e palavras-chave dentro de literais nao disparam falso bloqueio,
      e DML escondido em comentario nao escapa da checagem.
    """
    executable: list[str] = []
    guard: list[str] = []
    i = 0
    while i < len(sql):
        q_end = _q_quote_end(sql, i) if sql[i] in "qQnN" else None
        if q_end is not None:
            executable.append(sql[i:q_end])
            guard.append("''")
            i = q_end
        elif sql.startswith(("--", "/*"), i):
            i, kept = _skip_comment(sql, i)
            executable.append(kept)
            guard.append(" ")
        elif sql[i] in "'\"":
            end = _skip_quoted(sql, i)
            executable.append(sql[i:end])
            guard.append("''" if sql[i] == "'" else sql[i:end])
            i = end
        else:
            executable.append(sql[i])
            guard.append(sql[i])
            i += 1
    return "".join(executable), "".join(guard)


def strip_sql_comments(sql: str) -> str:
    """Remove comentarios respeitando literais/identificadores; preserva hints.

    Reutilizado por `validar_sql_oracle.py`. Levanta `GuardError` em comentario
    ou literal sem fechamento.
    """
    return _split_sql(sql)[0]


def sql_guard_text(sql: str) -> str:
    """Texto de guarda: sem comentarios/hints e com literais trocados por ''.

    Util para achar `;` e `:bind` fora de literais. Levanta `GuardError` em
    comentario ou literal sem fechamento.
    """
    return _split_sql(sql)[1]


_cache_canonico: dict[str, tuple[Any, Any]] = {}


def _carregar_guard() -> Any:
    """Modulo do guard SQL do acervo (wrapper versionado). Ausente = fail-closed."""
    try:
        return importlib.import_module("guard_sql")
    except Exception as exc:
        raise GuardError(
            f"guard_sql indisponivel ({type(exc).__name__}: {exc}); "
            "consulta bloqueada por seguranca (fail-closed)."
        ) from exc


def _canonico_do_guard(guard: Any) -> Any:
    entrada = _cache_canonico.get("entrada")
    if entrada is not None and entrada[0] is guard:
        return entrada[1]
    canon = guard.patch_canonical(guard.load_canonical())
    _cache_canonico["entrada"] = (guard, canon)
    return canon


def _validar_guard_canonico(sql: str, permitir_funcoes: bool = False) -> str | None:
    """Mesma autoridade de leitura do MCP: so passa o que o guard classifica como leitura.

    Pega o que a lista de palavras-chave nao pega, como chamada de funcao de pacote
    (`SGTPRD.PKG_X.FN(...)`) com efeito colateral. Levanta GuardError (fail-closed).
    Devolve a `consulta_verificacao` do guard, que quem executa o SQL precisa rodar
    antes (`guard_sql.verificar_objetos`), falhando fechado acima do limite de nomes.
    """
    guard = _carregar_guard()
    try:
        canon = _canonico_do_guard(guard)
        classificacao = canon.classificar(sql, exigir_limite=False)
    # Qualquer falha do guard vira GuardError (fail-closed).
    except Exception as exc:
        raise GuardError(f"guard_sql falhou ao validar (fail-closed): {exc}") from exc
    if (
        not classificacao.get("permitido", False)
        or classificacao.get("classe") != "leitura"
    ):
        # `check`/`explain` só fazem parse ou EXPLAIN PLAN, sem executar: chamada de
        # função é o nível "só parse" do guard (exit 3), não bloqueio. A regra é a
        # mesma do validar_sql_oracle (fonte única em guard_sql).
        if permitir_funcoes and guard.so_chamada_de_funcao(classificacao):
            return None
        motivos = (
            ", ".join(classificacao.get("motivos", []))
            or "classificada como mutacao/DDL"
        )
        raise GuardError(f"Bloqueado pelo guard_sql: {motivos}")
    try:
        consulta: str | None = guard.extrair_consulta_verificacao(classificacao)
    except ValueError as exc:
        raise GuardError(f"Bloqueado pelo guard_sql: {exc}") from exc
    return consulta


def _validar_e_preparar(
    sql: str, permitir_funcoes: bool = False
) -> tuple[str, str | None]:
    executable, guard = _split_sql(sql)
    stripped = guard.strip().rstrip(";").strip()
    if not stripped:
        raise GuardError("SQL vazio.")
    if ";" in stripped:
        raise GuardError(
            "Multiplos statements nao sao permitidos (';' no meio do SQL)."
        )
    if not re.match(r"^(SELECT|WITH)\b", stripped, re.IGNORECASE):
        raise GuardError("Somente SELECT/WITH sao permitidos neste comando.")
    # `TRUNCATE` também é uma cláusula de leitura do LISTAGG
    # (`ON OVERFLOW TRUNCATE`), não uma instrução DDL nesse contexto.
    # Removemos apenas essa ocorrência estrutural antes de procurar DDL/DML,
    # mantendo o bloqueio para `TRUNCATE TABLE` e demais usos mutáveis.
    guard_text = re.sub(
        r"\bON\s+OVERFLOW\s+TRUNCATE\b", "ON OVERFLOW", stripped, flags=re.IGNORECASE
    )
    forbidden = _FORBIDDEN_KEYWORDS.search(guard_text)
    if forbidden:
        raise GuardError(f"Palavra-chave nao permitida: {forbidden.group(0).upper()}.")
    executavel = executable.strip().rstrip(";").rstrip()
    return executavel, _validar_guard_canonico(executavel, permitir_funcoes)


def _preparar_para_execucao(sql: str) -> tuple[str, str | None]:
    """`_ensure_select_only` mais a `consulta_verificacao`, para quem executa o SQL."""
    return _validar_e_preparar(sql, permitir_funcoes=False)


def _sem_funcao_no_catalogo(cursor: Any, consulta: str | None) -> None:
    """Roda a `consulta_verificacao` antes do SQL; GuardError se algum nome for função."""
    motivo = _carregar_guard().verificar_objetos(cursor, consulta)
    if motivo is not None:
        raise GuardError(f"Bloqueado: {motivo}")


def _ensure_select_only(sql: str, permitir_funcoes: bool = False) -> str:
    """Valida `sql` e retorna a versao pronta para execucao (sem ';' final).

    Duas camadas: a estrutural (um statement, SELECT/WITH, lista de palavras-chave)
    e o guard_sql canonico, que e a autoridade de leitura. A validacao roda sobre o
    texto de guarda de `_split_sql` (sem comentarios nem conteudo de literais). O
    texto retornado preserva hints e literais e descarta apenas comentarios,
    inclusive os que vem depois do `;` final, que o driver rejeitaria.
    """
    return _validar_e_preparar(sql, permitir_funcoes)[0]


def log_avisos_stderr(msg: str, level: str = "INFO", _exec_id: str = "") -> None:
    """ERROR e WARN de credencial e driver vão para stderr, sem DSN, usuário ou dados.

    INFO fica fora do stderr para não poluir a saída. Fonte única do logger das
    ferramentas de `Tools/oracle` (validar_sql_oracle e validar_partes_oracle).
    """
    if level in ("ERROR", "WARN", "WARNING"):
        print(f"[{level}] {msg}", file=sys.stderr)


def _resolve_online_creds() -> Any:
    load_dotenv(ROOT / ".env")
    if usar_fila_oracle():
        return QUEUE_MODE_SENTINEL
    creds = resolve_oracle_credentials(log_avisos_stderr, EXEC_ID)
    if creds is None:
        print("[ERRO] Credenciais Oracle ausentes ou invalidas. Verifique .env.")
        sys.exit(1)
    init_thick_mode(creds, lambda *a, **k: None, EXEC_ID)
    return creds


def _run_with_timeout(
    fn: Any, timeout_seconds: int, holder: dict[str, Any] | None = None
) -> Any:
    """Executa `fn()` com um watchdog: cancela a conexao se estourar o prazo.

    E um watchdog de tempo TOTAL: `connection.call_timeout` limita so cada
    round-trip, entao o orcamento da consulta inteira segue emulado por thread +
    `connection.cancel()`, em qualquer modo do driver.
    `fn` deve gravar a conexao aberta em `holder["connection"]` assim que
    conectar, para que o watchdog tenha o que cancelar.
    """
    expired = threading.Event()
    if holder is not None:
        holder["expired"] = expired
    outcome = run_with_cancel(
        fn,
        lambda: (holder or {}).get("connection"),
        timeout_seconds,
        owns_connection=True,
        abandoned_event=expired,
    )
    if outcome.timed_out:
        raise TimeoutError(f"Consulta excedeu {timeout_seconds}s e foi cancelada.")
    if outcome.error is not None:
        raise outcome.error
    return outcome.value


def _raise_if_expired(holder: dict[str, Any]) -> None:
    """Conexao que chegou depois do prazo nao executa: ninguem mais a vigia."""
    expired = holder.get("expired")
    if expired is not None and expired.is_set():
        raise TimeoutError("Conexao chegou depois do prazo; consulta nao executada.")


# Mesmo padrao dos 6 extratores de dominio e de `build_oracle_catalog.py`: a rede
# ate o Oracle desta maquina derruba conexoes continuas (ORA-00028/ORA-03113) com
# frequencia suficiente para exigir retry em toda chamada online.
# Retry so em queda de sessao (`is_session_drop`, fonte unica): erro de SQL
# falha na hora, e DPY-1001 (InterfaceError) tambem e repetido.
_MAX_ATTEMPTS = 3
# Queda de sessão chega como oracledb.Error (ORA-/DPY-) ou OSError (rede): só isso repete.
_ERROS_DE_SESSAO: tuple[type[Exception], ...] = (oracledb.Error, OSError)
# Falhas de um subcomando online: driver, rede, prazo, guard (ValueError) e fila SMB.
ERROS_SUBCOMANDO: tuple[type[Exception], ...] = (
    oracledb.Error,
    TimeoutError,
    *ERROS_FILA,
)


def _run_guarded(fn: Any, timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS) -> Any:
    """Roda `fn(holder)` sob timeout/retry. `fn` grava a conexao em
    `holder["connection"]` assim que conectar, para o watchdog cancelar."""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        holder: dict[str, Any] = {}
        try:
            return _run_with_timeout(
                lambda h=holder: fn(h), timeout_seconds, holder=holder
            )
        except _ERROS_DE_SESSAO as exc:
            if attempt >= _MAX_ATTEMPTS or not is_session_drop(exc):
                raise
    raise AssertionError("inalcancavel")


# ─────────────────────────── distinct [online] ────────────────────────────────


def _find_description_column(
    conn: sqlite3.Connection, table: str, skip: str
) -> str | None:
    for hint in _DESC_COLUMN_HINTS:
        row = conn.execute(
            "SELECT column_name FROM columns WHERE table_name = ? AND column_name != ? "
            "AND column_name LIKE ? ORDER BY position LIMIT 1",
            (table, skip, f"%{hint}%"),
        ).fetchone()
        if row:
            return str(row["column_name"])
    return None


def _run_queue_guarded[T](fn: Callable[[], T]) -> T:
    """Repete chamada à fila SMB apenas em `OracleQueueTransientError`."""
    for attempt in range(1, _MAX_ATTEMPTS + 1):
        try:
            return fn()
        except OracleQueueTransientError:
            if attempt >= _MAX_ATTEMPTS:
                raise
    raise AssertionError("inalcancavel")


def _run_catalog_queue_query(
    sql: str,
    consulta: str | None,
    guard_exec_id: str,
    exec_id: str,
) -> tuple[list[str], list[tuple[Any, ...]]]:
    motivo = _run_queue_guarded(
        lambda: verificar_objetos_fila(
            consulta, timeout=DEFAULT_TIMEOUT_SECONDS, exec_id=guard_exec_id
        )
    )
    if motivo is not None:
        raise GuardError(f"Bloqueado: {motivo}")
    res = _run_queue_guarded(
        lambda: executar_consulta_fila(
            sql, timeout=DEFAULT_TIMEOUT_SECONDS, meta={"exec_id": exec_id}
        )
    )
    return list(res.columns), list(res.rows)


def cmd_distinct(args: argparse.Namespace) -> int:
    table, column = args.table.upper(), args.column.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        if not conn.execute(
            "SELECT 1 FROM columns WHERE table_name = ? AND column_name = ?",
            (table, column),
        ).fetchone():
            print(
                f"[ERRO] {table}.{column} nao existe no catalogo. Rode 'cols {table}' para conferir."
            )
            return 1

        desc_col = (
            _find_description_column(conn, table, column) if args.with_desc else None
        )
        select_cols = f"{column}, {desc_col}" if desc_col else column
        limit = max(1, min(args.limit, DEFAULT_DISTINCT_ROWS * 4))
        sql = (
            f"SELECT DISTINCT {select_cols} FROM {_catalog_owner(conn)}.{table} "  # nosec B608 - identificadores validados contra o catalogo, nunca texto livre do usuario
            f"WHERE {column} IS NOT NULL ORDER BY 1 FETCH FIRST {limit} ROWS ONLY"
        )
    try:
        sql, consulta = _preparar_para_execucao(sql)
        creds = _resolve_online_creds()
        if creds is QUEUE_MODE_SENTINEL:
            _, rows = _run_catalog_queue_query(
                sql, consulta, "CAT_DISTINCT_G", "CAT_DISTINCT"
            )
        else:

            def _run(holder: dict[str, Any]) -> list[tuple[Any, ...]]:
                connection = connect_from_creds(creds)
                holder["connection"] = connection
                _raise_if_expired(holder)
                cursor = connection.cursor()
                try:
                    _sem_funcao_no_catalogo(cursor, consulta)
                    cursor.execute(sql)
                    return list(cursor.fetchall())
                finally:
                    if hasattr(cursor, "close"):
                        with contextlib.suppress(oracledb.Error):
                            cursor.close()

            rows = _run_guarded(_run)
    except ERROS_SUBCOMANDO as exc:
        print(f"[ERRO] {exc}")
        return 1
    for row in rows:
        print(" | ".join(str(v) for v in row))
    return 0


# ─────────────────────────── sample [online] ──────────────────────────────────


def _resolve_sample_select_cols(
    conn: sqlite3.Connection, table: str, columns_arg: str | None
) -> str | None:
    """Retorna a clausula SELECT validada, ou None se alguma coluna pedida nao existir."""
    known_cols = {
        r["column_name"]
        for r in conn.execute(
            "SELECT column_name FROM columns WHERE table_name = ?", (table,)
        )
    }
    if not known_cols:
        return None
    if not columns_arg:
        return "*"
    requested = [c.strip().upper() for c in columns_arg.split(",")]
    invalid = [c for c in requested if c not in known_cols]
    if invalid:
        print(f"[ERRO] Colunas inexistentes em {table}: {', '.join(invalid)}")
        return None
    return ", ".join(requested)


def _resolve_sample_where_clause(where_arg: str | None) -> tuple[str | None, bool]:
    """Retorna (clausula ' WHERE ...' ou '', ok). ok=False se o guardrail rejeitou."""
    if not where_arg:
        return "", True
    if "--" in where_arg or "/*" in where_arg or "*/" in where_arg:
        # where_arg e concatenado antes do FETCH FIRST no SQL real (nao so na
        # sonda de validacao abaixo); um comentario aqui comentaria o FETCH
        # FIRST junto e anularia o limite obrigatorio de linhas.
        print(
            "[ERRO] --where rejeitado: comentarios SQL ('--', '/*', '*/') nao sao permitidos."
        )
        return None, False
    probe_sql = f"SELECT 1 FROM DUAL WHERE {where_arg}"  # nosec B608 - usado so para validacao, nunca executado
    try:
        _ensure_select_only(probe_sql)
    except GuardError as exc:
        print(f"[ERRO] --where rejeitado pelo guardrail: {exc}")
        return None, False
    return f" WHERE {where_arg}", True


def cmd_sample(args: argparse.Namespace) -> int:
    table = args.table.upper()
    with contextlib.closing(_connect_catalog()) as conn:
        select_cols = _resolve_sample_select_cols(conn, table, args.columns)
        if select_cols is None:
            print(
                f"[ERRO] Tabela '{table}' nao existe no catalogo (ou colunas invalidas)."
            )
            return 1
        where_clause, ok = _resolve_sample_where_clause(args.where)
        if not ok:
            return 1

        max_rows = max(1, min(args.max_rows, MAX_SAMPLE_ROWS))
        sql = (
            f"SELECT {select_cols} FROM {_catalog_owner(conn)}.{table}{where_clause} "  # nosec B608 - tabela/colunas validadas contra o catalogo; --where validado pelo guard_sql
            f"FETCH FIRST {max_rows} ROWS ONLY"
        )
    try:
        sql, consulta = _preparar_para_execucao(sql)
        creds = _resolve_online_creds()
        if creds is QUEUE_MODE_SENTINEL:
            cols, rows = _run_catalog_queue_query(
                sql, consulta, "CAT_SAMPLE_G", "CAT_SAMPLE"
            )
        else:

            def _run(holder: dict[str, Any]) -> tuple[list[str], list[tuple[Any, ...]]]:
                connection = connect_from_creds(creds)
                holder["connection"] = connection
                _raise_if_expired(holder)
                cursor = connection.cursor()
                try:
                    _sem_funcao_no_catalogo(cursor, consulta)
                    cursor.execute(sql)
                    return [d[0] for d in (cursor.description or [])], list(
                        cursor.fetchall()
                    )
                finally:
                    if hasattr(cursor, "close"):
                        with contextlib.suppress(oracledb.Error):
                            cursor.close()

            cols, rows = _run_guarded(_run)
    except ERROS_SUBCOMANDO as exc:
        print(f"[ERRO] {exc}")
        return 1
    print(" | ".join(cols))
    for row in rows:
        print(" | ".join(str(v) for v in row))
    return 0


# ─────────────────────────── check / explain [online] ────────────────────────


def _read_sql_file(path_str: str) -> str | None:
    path = Path(path_str)
    if not path.exists():
        print(f"[ERRO] Arquivo nao encontrado: {path}")
        return None
    return path.read_text(encoding="utf-8")


def cmd_check(args: argparse.Namespace) -> int:
    raw_sql = _read_sql_file(args.arquivo)
    if raw_sql is None:
        return 1
    try:
        sql = _ensure_select_only(raw_sql, permitir_funcoes=True)  # sem execução
    except GuardError as exc:
        print(f"[ERRO] {exc}")
        return 1

    creds = _resolve_online_creds()
    if creds is QUEUE_MODE_SENTINEL:
        try:
            _run_queue_guarded(
                lambda: explicar_plano_fila(
                    sql, timeout=DEFAULT_TIMEOUT_SECONDS, exec_id="CAT_CHECK"
                )
            )
        except ERROS_FILA as exc:
            print(f"[INVALIDO] {exc}")
            return 1
        print("[OK] SQL parseado com sucesso (nomes e sintaxe validos).")
        return 0

    def _run(holder: dict[str, Any]) -> None:
        # Fechada por `run_with_cancel` (owns_connection), nunca aqui.
        connection = connect_from_creds(creds)
        holder["connection"] = connection
        _raise_if_expired(holder)
        cursor = connection.cursor()
        try:
            cursor.parse(sql)
        finally:
            if hasattr(cursor, "close"):
                with contextlib.suppress(oracledb.Error):
                    cursor.close()

    try:
        _run_guarded(_run)
    except ERROS_SUBCOMANDO as exc:
        print(f"[INVALIDO] {exc}")
        return 1
    print("[OK] SQL parseado com sucesso (nomes e sintaxe validos).")
    return 0


def cmd_explain(args: argparse.Namespace) -> int:
    raw_sql = _read_sql_file(args.arquivo)
    if raw_sql is None:
        return 1
    try:
        sql = _ensure_select_only(raw_sql, permitir_funcoes=True)  # sem execução
    except GuardError as exc:
        print(f"[ERRO] {exc}")
        return 1

    creds = _resolve_online_creds()
    if creds is QUEUE_MODE_SENTINEL:
        try:
            linhas, _ = _run_queue_guarded(
                lambda: explicar_plano_fila(
                    sql, timeout=DEFAULT_TIMEOUT_SECONDS, exec_id="CAT_EXPLAIN"
                )
            )
        except ERROS_FILA as exc:
            print(f"[ERRO] Nao foi possivel gerar o plano: {exc}")
            return 1
        for linha in linhas:
            print(linha)
        return 0

    def _run(holder: dict[str, Any]) -> list[str]:
        # Fechada por `run_with_cancel` (owns_connection), nunca aqui.
        connection = connect_from_creds(creds)
        holder["connection"] = connection
        _raise_if_expired(holder)
        cursor = connection.cursor()
        try:
            cursor.execute(f"EXPLAIN PLAN FOR {sql}")
            cursor.execute("SELECT plan_table_output FROM TABLE(DBMS_XPLAN.DISPLAY())")
            return [row[0] for row in cursor.fetchall()]
        finally:
            if hasattr(cursor, "close"):
                with contextlib.suppress(oracledb.Error):
                    cursor.close()

    try:
        linhas = _run_guarded(_run)
    except ERROS_SUBCOMANDO as exc:
        print(f"[ERRO] Nao foi possivel gerar o plano: {exc}")
        return 1
    for linha in linhas:
        print(linha)
    return 0


# ────────────────────────────── Main ──────────────────────────────────────────


def _add_offline_subparsers(sub: Any) -> None:
    p_table = sub.add_parser("table", help="Ficha completa de uma tabela/view")
    p_table.add_argument("name")
    p_table.set_defaults(func=cmd_table)

    p_cols = sub.add_parser("cols", help="Colunas que casam com um padrao")
    p_cols.add_argument("table")
    p_cols.add_argument("--like", default=None)
    p_cols.set_defaults(func=cmd_cols)

    p_find = sub.add_parser("find", help="Busca textual em objetos/colunas/comentarios")
    p_find.add_argument("text")
    p_find.add_argument("--limit", type=int, default=20)
    p_find.set_defaults(func=cmd_find)

    p_path = sub.add_parser("path", help="Menor caminho de FK entre duas tabelas")
    p_path.add_argument("de")
    p_path.add_argument("para")
    p_path.add_argument("--max-depth", type=int, default=6)
    p_path.set_defaults(func=cmd_path)

    p_neighbors = sub.add_parser("neighbors", help="Vizinhanca de FK de uma tabela")
    p_neighbors.add_argument("table")
    p_neighbors.add_argument("--depth", type=int, default=1)
    p_neighbors.set_defaults(func=cmd_neighbors)

    p_view = sub.add_parser("view", help="Fonte SQL de uma view")
    p_view.add_argument("name")
    p_view.set_defaults(func=cmd_view)

    p_usage = sub.add_parser(
        "usage", help="Cruza os .sql do repo com o catalogo (drift)"
    )
    p_usage.set_defaults(func=cmd_usage)

    p_queries = sub.add_parser(
        "queries", help="Busca consultas catalogadas em CATALOGO_QUERIES.md"
    )
    p_queries.add_argument("termo", nargs="?", default=None)
    p_queries.add_argument("--pasta", default=None)
    p_queries.add_argument("--bind", default=None)
    p_queries.add_argument("--limit", type=int, default=25)
    p_queries.set_defaults(func=cmd_queries)

    p_domains = sub.add_parser(
        "domains",
        help="Lista dominios SGTPRD, cartoes de referencia e top tabelas do core-graph.json",
    )
    p_domains.set_defaults(func=cmd_domains)


def _add_online_subparsers(sub: Any) -> None:
    p_distinct = sub.add_parser(
        "distinct", help="[online] Valores distintos de uma coluna"
    )
    p_distinct.add_argument("table")
    p_distinct.add_argument("column")
    p_distinct.add_argument("--with-desc", action="store_true")
    p_distinct.add_argument("--limit", type=int, default=DEFAULT_DISTINCT_ROWS)
    p_distinct.set_defaults(func=cmd_distinct)

    p_sample = sub.add_parser("sample", help="[online] Amostra de ate 100 linhas")
    p_sample.add_argument("table")
    p_sample.add_argument(
        "--where",
        default=None,
        help="Condicao SQL opcional; validada pelo guard_sql (sem comentarios)",
    )
    p_sample.add_argument("--columns", default=None, help="Lista separada por virgula")
    p_sample.add_argument("--max-rows", type=int, default=DEFAULT_SAMPLE_ROWS)
    p_sample.set_defaults(func=cmd_sample)

    p_check = sub.add_parser("check", help="[online] Valida sintaxe/nomes sem executar")
    p_check.add_argument("arquivo")
    p_check.set_defaults(func=cmd_check)

    p_explain = sub.add_parser(
        "explain", help="[online] Plano de execucao sem executar"
    )
    p_explain.add_argument("arquivo")
    p_explain.set_defaults(func=cmd_explain)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Consulta o catalogo local do schema Oracle SGTPRD"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    _add_offline_subparsers(sub)
    _add_online_subparsers(sub)

    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
