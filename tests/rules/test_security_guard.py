# Copyright 2026 Ryan Hankins
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as
# published by the Free Software Foundation, either version 3 of the
# License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

"""Security guard."""

from __future__ import annotations

import ast
import importlib.util
import io
import pathlib
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import pytest
import security_guard
import sql_text

from tests.support.paths import REPO

ROOT = REPO

def _load_security_guard():
    spec = importlib.util.spec_from_file_location("security_guard", ROOT / "scripts" / "security_guard.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod

API_APP = ROOT / "api" / "app"

API_ROOT = ROOT / "api"

API_APP_2 = API_ROOT / "app"


class SecurityGuardTests(unittest.TestCase):
    def test_security_guard_detects_unbounded_model_in_any_module(self) -> None:
        sample = "from pydantic import BaseModel\n\nclass DemoIn(BaseModel):\n    name: str\n    tags: list[str] = []\n"
        with tempfile.TemporaryDirectory(dir=ROOT / "api" / "app") as tmp:
            p = pathlib.Path(tmp) / "unlisted_module.py"
            p.write_text(sample, encoding="utf-8")
            findings = security_guard.check_file(p)
        self.assertTrue(any("DemoIn.name" in f for f in findings))
        self.assertTrue(any("DemoIn.tags" in f for f in findings))

    def test_security_guard_reads_typescript(self) -> None:
        sinks = "export function show(el: HTMLElement, url: string) {\n  el.innerHTML = url;\n  window.location.href = url;\n}\n"
        with tempfile.TemporaryDirectory(dir=ROOT / "web" / "src") as tmp:
            for name in ("Bad.ts", "Bad.tsx"):
                bad = pathlib.Path(tmp) / name
                bad.write_text(sinks, encoding="utf-8")
                self.assertEqual(len(security_guard.check_frontend_file(bad)), 2)
            allowed = pathlib.Path(tmp) / "safeUrl.ts"
            allowed.write_text(sinks, encoding="utf-8")
            self.assertEqual(security_guard.check_frontend_file(allowed), [])

    def test_security_guard_detects_unvalidated_location_href(self) -> None:
        bad_jsx = "export function pay(res) {\n  window.location.href = res.checkout_url;\n}\n"
        good_jsx = (
            "import { safeHttpUrl } from './safeUrl.js';\n"
            "export function pay(res) {\n"
            "  const safeUrl = safeHttpUrl(res?.checkout_url);\n"
            "  if (safeUrl) window.location.href = safeUrl;\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory(dir=ROOT / "web" / "src") as tmp:
            bad_p = pathlib.Path(tmp) / "BadPay.jsx"
            good_p = pathlib.Path(tmp) / "GoodPay.jsx"
            bad_p.write_text(bad_jsx, encoding="utf-8")
            good_p.write_text(good_jsx, encoding="utf-8")
            bad_findings = security_guard.check_frontend_file(bad_p)
            good_findings = security_guard.check_frontend_file(good_p)
        self.assertTrue(any("unvalidated location.href assignment" in f for f in bad_findings))
        self.assertEqual(good_findings, [])

    def test_security_guard_passes_repo(self) -> None:
        self.assertEqual(security_guard.main(), 0)

    def test_ci_security_guard_passes_and_is_wired_in_workflow(self):
        import security_guard

        self.assertEqual(security_guard.main(), 0, "security_guard.main() reported findings")

        ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        self.assertIn("python scripts/security_guard.py", ci_yml)

    def test_security_guard_passes_on_repository(self):
        sg = _load_security_guard()
        self.assertEqual(sg.main(), 0)

    def test_security_guard_catches_unbounded_input_and_unsafe_links(self):
        sg = _load_security_guard()
        # Checked in memory: a file written under api/app could vanish while another worker reads every file there.
        bad_py = (
            "import urllib.request\n"
            "from fastapi import Form\n"
            "def upload(title: str = Form('')):\n"
            "    with urllib.request.urlopen('https://example.com') as resp:\n"
            "        for line in resp:\n"
            "            pass\n"
        )
        findings = sg.check_source(sg.Source("api/app/bad_sample.py", bad_py, ast.parse(bad_py)))
        joined = "\n".join(findings)
        self.assertIn("unbounded Form(...) string", joined)
        self.assertIn("unbounded `for ... in resp:`", joined)

        with tempfile.TemporaryDirectory(dir=ROOT / "web" / "src") as tmpdir:
            bad_jsx = Path(tmpdir) / "BadComponent.jsx"
            bad_jsx.write_text(
                "export function C({ url }) { return /^https?:\\/\\//i.test(url) ? <a href={url}>x</a> : null; }\n",
                encoding="utf-8",
            )
            findings = sg.check_frontend_file(bad_jsx)
            self.assertTrue(any("safeHttpUrl" in f for f in findings))

    def test_invariant_no_duplicate_top_level_functions(self):
        """Catch accidentally shadowed top-level function definitions across api/app."""
        duplicates: list[str] = []
        for path in sorted(API_APP.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            seen: set[str] = set()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if node.name in seen:
                        duplicates.append(f"{path.relative_to(ROOT)}:{node.lineno} duplicate def {node.name}")
                    seen.add(node.name)
        self.assertEqual(duplicates, [], f"Duplicate top-level functions found: {duplicates}")

    def test_invariant_all_relative_imports_resolve_under_api_app(self):
        """Every relative import in api/app must resolve to a real module or package."""
        broken: list[str] = []
        for path in sorted(API_APP_2.rglob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                base = path.parent
                for _ in range(node.level - 1):
                    base = base.parent
                if node.module:
                    target = base.joinpath(*node.module.split("."))
                    exists = (
                        target.with_suffix(".py").is_file()
                        or (target / "__init__.py").is_file()
                    )
                    if not exists:
                        broken.append(
                            f"{path.relative_to(ROOT)}:{node.lineno}: "
                            f"from {'.' * node.level}{node.module} import ..."
                        )
        self.assertEqual(broken, [], f"Broken relative imports in api/app: {broken}")

    def test_security_guard_passes_repo_2(self):
        self.assertEqual(security_guard.main(), 0)

    def test_security_guard_recognizes_bounded_types_and_flags_raw_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp)
            sample = app_dir / "sample_mod.py"
            sample.write_text(
                "from pydantic import BaseModel\n"
                "from .bounded_types import ShortStr, BoundedStrList\n"
                "class GoodIn(BaseModel):\n"
                "    name: ShortStr\n"
                "    tags: BoundedStrList\n"
                "class BadIn(BaseModel):\n"
                "    raw_note: str\n"
                "def bad_fn():\n"
                "    return get_raw_storage_client()\n",
                encoding="utf-8",
            )
            orig_api_app = security_guard.API_APP
            try:
                security_guard.API_APP = app_dir
                findings = security_guard.check_file(sample)
            finally:
                security_guard.API_APP = orig_api_app

            joined = "\n".join(findings)
            self.assertNotIn("GoodIn.name", joined)
            self.assertNotIn("GoodIn.tags", joined)
            self.assertIn("BadIn.raw_note", joined)
            self.assertIn("get_raw_storage_client()", joined)

    def test_route_allowlist_split_is_disjoint(self):
        from tests.rules.test_routes import (
            INLINE_AUTH_ROUTES,
            PUBLIC_AND_INLINE_AUTH_ROUTES,
            PUBLIC_ROUTES,
        )

        self.assertGreater(len(PUBLIC_ROUTES), 0)
        self.assertGreater(len(INLINE_AUTH_ROUTES), 0)
        self.assertEqual(PUBLIC_ROUTES & INLINE_AUTH_ROUTES, set())
        self.assertEqual(PUBLIC_ROUTES | INLINE_AUTH_ROUTES, PUBLIC_AND_INLINE_AUTH_ROUTES)

    def test_read_bounded_bytes(self):
        from app.other_sites.external_search import read_bounded_bytes

        buf = io.BytesIO(b"hello world")
        self.assertEqual(read_bounded_bytes(buf, max_bytes=32), b"hello world")

        big = io.BytesIO(b"x" * 100)
        with self.assertRaises(ValueError):
            read_bounded_bytes(big, max_bytes=50)

    def test_bounded_types_enforce_max_length(self):
        try:
            from pydantic import BaseModel, ValidationError
        except ImportError:
            self.skipTest("pydantic not installed in host Python")

        from app.values.bounded_types import BoundedStrList, ShortStr

        class M(BaseModel):
            s: ShortStr
            items: BoundedStrList

        ok = M(s="ok", items=["a", "b"])
        self.assertEqual(ok.s, "ok")

        with self.assertRaises(ValidationError):
            M(s="x" * 200, items=[])

        with self.assertRaises(ValidationError):
            M(s="ok", items=["a"] * 101)

    def test_security_guard_frontend_catches_dom_sinks_and_location_calls(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "BadComponent.jsx"
            p.write_text(
                "el.outerHTML = x;\n"
                "el.insertAdjacentHTML('beforeend', x);\n"
                "document.write(x);\n"
                "location.replace(userNext);\n"
                "location.assign(userNext);\n"
                "location.replace('/app');\n"
                "location.assign(safeHttpUrl(userNext));\n",
                encoding="utf-8",
            )
            orig_root = security_guard.ROOT
            try:
                security_guard.ROOT = Path(tmpdir)
                findings = security_guard.check_frontend_file(p)
            finally:
                security_guard.ROOT = orig_root

            self.assertEqual(len(findings), 5, f"Unexpected findings: {findings}")

    def test_security_guard_knows_what_a_combined_with_does_before_the_connection(self) -> None:
        def findings(header: str) -> list[str]:
            text = f"with {header}:\n    pass\n"
            source = security_guard.Source("sample.py", text, ast.parse(text))
            return security_guard.check_io_inside_db_checkout(source)

        # What is listed ahead of the connection is entered before it is taken, and left after it is given back.
        self.assertEqual(findings("staged_object(c, b, k, d), pool.connection() as conn, conn.transaction()"), [])
        self.assertTrue(findings("pool.connection() as conn, staged_object(c, b, k, d)"))

    def test_security_guard_check26_includes_put(self) -> None:
        src = (ROOT / "scripts" / "security_guard.py").read_text(encoding="utf-8")
        self.assertIn('(".post(", ".patch(", ".put(")', src)

    def test_security_guard_looks_for_the_audit_entry_in_the_function_a_route_returns(self) -> None:
        route = '@router.post("")\ndef create(user=Depends(require_permission("x.manage"))):\n    return add(user)\n'
        with tempfile.TemporaryDirectory() as tmp, patch.object(security_guard, "API_APP", Path(tmp)):
            for work, missing in (("record_audit(user, 'x')", False), ("return user", True)):
                sample = Path(tmp) / "sample.py"
                sample.write_text(f"def add(user):\n    {work}\n\n\n{route}", encoding="utf-8")
                found = any("must call record_audit()" in f for f in security_guard.check_file(sample))
                self.assertEqual(found, missing, work)

    def test_security_guard_wants_an_audit_entry_whichever_way_staff_are_checked(self) -> None:
        for check in ('require_permission("x.manage")', 'require_all_permissions("x.manage", "y.manage")', "require_licensing_staff"):
            route = f'@router.post("")\ndef create(user=Depends({check})):\n    return None\n'
            source = security_guard.Source("sample.py", route, ast.parse(route))
            self.assertEqual(len(security_guard.check_audited_mutations(source)), 1, check)

    def test_security_guard_catches_unbounded_models_floats_and_queries(self) -> None:
        # Check 16: unbounded dict/list on BaseModel and same-file subclass
        bad_complex = (
            "from pydantic import BaseModel\n\n"
            "class BaseIn(BaseModel):\n"
            "    payload: dict = {}\n\n"
            "class ChildIn(BaseIn):\n"
            "    items: list[dict] = []\n"
        )
        # Check 17: float without allow_inf_nan=False
        bad_float = (
            "from pydantic import BaseModel, Field\n\n"
            "class CoordIn(BaseModel):\n"
            "    lat: float = Field(0.0, ge=-90.0, le=90.0)\n"
        )
        # Check 18: unbounded /public str query param
        bad_public_query = (
            "from fastapi import APIRouter, Query\n"
            "router = APIRouter()\n\n"
            '@router.get("/api/demo/public")\n'
            "def list_pub(category: str | None = Query(None)):\n"
            "    return []\n"
        )

        with tempfile.TemporaryDirectory(dir=ROOT / "api" / "app") as tmp:
            p1 = pathlib.Path(tmp) / "bad_complex.py"
            p2 = pathlib.Path(tmp) / "bad_float.py"
            p3 = pathlib.Path(tmp) / "bad_public_query.py"
            p1.write_text(bad_complex, encoding="utf-8")
            p2.write_text(bad_float, encoding="utf-8")
            p3.write_text(bad_public_query, encoding="utf-8")

            f1 = security_guard.check_file(p1)
            f2 = security_guard.check_file(p2)
            f3 = security_guard.check_file(p3)

        self.assertTrue(any("BaseIn.payload" in f for f in f1), f"Expected BaseIn.payload finding, got {f1}")
        self.assertTrue(any("ChildIn.items" in f for f in f1), f"Expected ChildIn.items finding, got {f1}")
        self.assertTrue(any("CoordIn.lat" in f and "allow_inf_nan=False" in f for f in f2), f"Got {f2}")
        self.assertTrue(any("list_pub" in f and "category" in f for f in f3), f"Got {f3}")

    def test_security_guard_passes_repo_3(self) -> None:
        self.assertEqual(security_guard.main(), 0)

    def test_security_guard_fails_when_a_checked_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            orig = security_guard.ROOT, security_guard.API_APP, security_guard.WEB_SRC
            try:
                security_guard.ROOT = Path(tmp)
                security_guard.API_APP = Path(tmp) / "api" / "app"
                security_guard.WEB_SRC = Path(tmp) / "web" / "src"
                findings = security_guard.check_missing_files()
                self.assertEqual(security_guard.main(), 1)
            finally:
                security_guard.ROOT, security_guard.API_APP, security_guard.WEB_SRC = orig
        joined = "\n".join(findings)
        for rel in ("api/app/main.py", "api/app/payments/late_fees.py", "web/nginx_server_common.conf", "web/src"):
            self.assertIn(f"{rel}: ", joined)


def sql_findings(**files):
    """What is reported for an app with these files, given as routes="..."."""
    sources = [sql_text.Parsed(f"{name}.py", ast.parse(code)) for name, code in files.items()]
    return [f"{p.function}: {p.text}" for p in sorted(sql_text.SqlTexts(sources).problems())]


# A helper module that every example below can use.
QUERIES = """
from psycopg import sql
COLUMNS = "id, name"
def change(conn, table, changes, returning="id"):
    sets = [sql.SQL("{} = {}").format(sql.Identifier(c), sql.Placeholder()) for c in changes]
    conn.execute(sql.SQL("UPDATE {} SET {} RETURNING {}").format(sql.Identifier(table), sql.SQL(", ").join(sets), sql.SQL(returning)))
def matching(name, mine):
    clauses, params = ["TRUE"], []
    if name:
        clauses.append("name = %s")
        params.append(name)
    return " AND ".join(clauses), params
def alike(column, text):
    return f"{column} ILIKE %s", [f"%{text}%"]
"""


@pytest.mark.parametrize("body", [
    'conn.execute("SELECT 1 " + ("WHERE a" if name else ""))',
    'conn.execute(f"SELECT {queries.COLUMNS} FROM t WHERE name = %s", (name,))',
    'conn.execute(f"SELECT {COLUMNS} FROM t")',
    'conn.execute("SELECT * FROM t ORDER BY " + ORDERS.get(name, "id"))',
    'conn.execute("SELECT * FROM t ORDER BY " + ORDERS[name])',
    'where, params = queries.matching(name, True)\n    conn.execute(f"SELECT * FROM t WHERE {where}", params)',
    'where, params = queries.alike("t.name", name)\n    conn.execute(f"SELECT * FROM t WHERE {where}", params)',
    'conn.execute(f"SELECT * FROM t WHERE a IN ({\', \'.join([\'%s\'] * len(name))})", name)',
    'conn.execute(f"SELECT * FROM t LIMIT {int(name)}")',
    'conn.execute(sql.SQL("SELECT {} FROM t").format(sql.Identifier(name)))',
    'conn.execute(sql.SQL("SELECT {}").format(sql.SQL(", ").join(map(sql.Identifier, name))))',
    'queries.change(conn, "t", {"name": name})',
    'queries.change(conn, "t", {"name": name, **name}, "id, " + COLUMNS)',
    'for column, value in (("a", name), ("b", name)):\n        conn.execute(f"UPDATE t SET {column} = %s", (value,))',
    'text = "SELECT 1"\n    text += " WHERE a"\n    conn.execute(text)',
])
def test_sql_made_of_fixed_text_is_accepted(body):
    routes = f"""
from psycopg import sql
from . import queries
from .queries import COLUMNS
ORDERS = {{"name": "name", "new": "id DESC"}}
def handler(conn, name):
    {body}
"""
    assert sql_findings(queries=QUERIES, routes=routes) == []


@pytest.mark.parametrize("body,reported", [
    ('conn.execute(f"SELECT * FROM t WHERE name = \'{body.name}\'")', "body.name"),
    ('conn.execute("SELECT * FROM t WHERE name = \'%s\'" % body.name)', "body.name"),
    ('conn.execute("SELECT * FROM {}".format(body.name))', "body.name"),
    ('conn.execute("SELECT * FROM t ORDER BY " + body.order)', "body.order"),
    ('conn.executemany(f"INSERT INTO {body.name} VALUES (%s)", [])', "body.name"),
    ('conn.execute(sql.SQL(body.name).format())', "body.name"),
    ('conn.execute(sql.SQL("{}").format(sql.SQL(f"a {body.name}")))', "body.name"),
    ('text = "SELECT 1"\n    text += body.name\n    conn.execute(text)', "body.name"),
    ('parts = ["a"]\n    parts.append(body.name)\n    conn.execute(" AND ".join(parts))', "body.name"),
    ('for column in body.columns:\n        conn.execute(f"UPDATE t SET {column} = 1")', "body.columns"),
    ('queries.change(conn, "t", {}, body.name)', "body.name"),
    ('queries.change(conn, "t", {}, returning=body.name)', "body.name"),
    ('queries.change(*body.all)', "body.all"),
    ('where, params = queries.alike(body.name, "x")\n    conn.execute(f"SELECT * FROM t WHERE {where}", params)', "body.name"),
    ('_, params = queries.matching(body.name, True)\n    conn.execute(params[0])', "body.name"),
    ('row = conn.execute("SELECT q FROM t").fetchone()\n    conn.execute(row["q"])', "conn.execute('SELECT q FROM t').fetchone()"),
    ('run(queries.change, body)', "queries.change"),
])
def test_sql_made_of_other_text_is_reported(body, reported):
    routes = f"""
from psycopg import sql
from . import queries
def handler(conn, body, run):
    {body}
"""
    assert sql_findings(queries=QUERIES, routes=routes) == [f"handler: {reported}"]


def test_what_a_visitor_sends_to_a_route_cannot_become_sql():
    routes = """
@router.get("/things")
def things(order: str):
    return find(order)
def find(order):
    return conn.execute(f"SELECT * FROM t ORDER BY {order}")
"""
    assert sql_findings(routes=routes) == ["things: order"]


def test_every_exception_for_sql_text_is_still_needed():
    app = API_APP
    sources = [sql_text.Parsed(p.relative_to(app).as_posix(), ast.parse(p.read_text(encoding="utf-8"))) for p in app.rglob("*.py")]
    used = {(p.rel, p.function) for p in sql_text.SqlTexts(sources).problems()}
    assert set(sql_text.SQL_TEXT_ALLOWLIST) <= used, "Take these out of SQL_TEXT_ALLOWLIST in scripts/sql_text.py"


@pytest.mark.parametrize("snippet,expect_flagged", [
    ('HTMLResponse("<h1>hi</h1>")', True),
    ('HTMLResponse("<h1>hi</h1>", headers={"X-Content-Type-Options": "nosniff"})', True),
    ('HTMLResponse("<h1>hi</h1>", headers={"Content-Security-Policy": "default-src \'none\'", "X-Content-Type-Options": "nosniff"})', False),
    ('HEADERS = {"Content-Security-Policy": "default-src \'none\'", "X-Content-Type-Options": "nosniff"}\ndef f():\n    return HTMLResponse("<h1>hi</h1>", headers=HEADERS)', False),
])
def test_html_response_requires_csp_and_nosniff_headers(snippet, expect_flagged):
    src = security_guard.Source("api/app/example.py", snippet, ast.parse(snippet))
    findings = security_guard.check_html_response_headers(src)
    assert bool(findings) is expect_flagged

