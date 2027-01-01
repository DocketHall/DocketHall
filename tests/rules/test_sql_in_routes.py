"""SQL belongs in a query module, not in a file with routes."""

import ast

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def queries_run_by_routes(text: str) -> int:
    """How many queries a file runs itself, or 0 if it has no routes."""
    calls = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call)]
    if not any(ast.unparse(call.func).rpartition(".")[2] == "APIRouter" for call in calls):
        return 0
    return sum(isinstance(call.func, ast.Attribute) and call.func.attr in {"execute", "executemany"} for call in calls)


def test_a_file_with_routes_runs_no_sql():
    counts = {path.relative_to(APP).as_posix(): queries_run_by_routes(path.read_text(encoding="utf-8")) for path in APP.rglob("*.py")}
    found = "".join(f"\n  {path}: {count}" for path, count in sorted(counts.items()) if count)
    assert not found, f"Move these queries to a query module beside it, as modules/spots/ does:{found}"


def test_only_queries_beside_routes_count():
    assert queries_run_by_routes("router = APIRouter()\nconn.execute('SELECT 1')\ncur.executemany('SELECT 1', [])\n") == 2
    assert queries_run_by_routes("router = fastapi.APIRouter(prefix='/x')\nqueries.find(conn)\n") == 0
    assert queries_run_by_routes("conn.execute('SELECT 1')\n") == 0
