"""SQL belongs in a query module, not in a file with routes. Those that still mix them are listed, and may only improve."""

import ast

from tests.support.paths import REPO

APP = REPO / "api" / "app"
LISTED = REPO / "tests" / "rules" / "routes_with_sql.txt"


def queries_run_by_routes(text: str) -> int:
    """How many queries a file runs itself, or 0 if it has no routes."""
    calls = [node for node in ast.walk(ast.parse(text)) if isinstance(node, ast.Call)]
    if not any(ast.unparse(call.func).rpartition(".")[2] == "APIRouter" for call in calls):
        return 0
    return sum(isinstance(call.func, ast.Attribute) and call.func.attr in {"execute", "executemany"} for call in calls)


def _found() -> dict[str, int]:
    counts = {path.relative_to(APP).as_posix(): queries_run_by_routes(path.read_text(encoding="utf-8")) for path in APP.rglob("*.py")}
    return {path: count for path, count in counts.items() if count}


def _listed() -> dict[str, int]:
    lines = LISTED.read_text(encoding="utf-8").splitlines()
    return {path: int(count) for path, count in (line.split() for line in lines if line and line[0] != "#")}


def test_no_more_sql_in_route_files():
    listed = _listed()
    more = "".join(
        f"\n  {path}: {count} queries, limit {listed.get(path, 0)}" for path, count in sorted(_found().items()) if count > listed.get(path, 0)
    )
    assert not more, f"Move the new SQL to a query module beside it, as modules/spots/ does:{more}"


def test_the_list_of_route_files_with_sql_is_up_to_date():
    found = _found()
    fewer = "".join(f"\n  {path} {found.get(path, 0)}" for path, count in sorted(_listed().items()) if found.get(path, 0) < count)
    assert not fewer, f"These run fewer queries now. Lower the number in routes_with_sql.txt, or delete the line at 0:{fewer}"


def test_only_queries_beside_routes_count():
    assert queries_run_by_routes("router = APIRouter()\nconn.execute('SELECT 1')\ncur.executemany('SELECT 1', [])\n") == 2
    assert queries_run_by_routes("router = fastapi.APIRouter(prefix='/x')\nqueries.find(conn)\n") == 0
    assert queries_run_by_routes("conn.execute('SELECT 1')\n") == 0
