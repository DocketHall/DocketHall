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

"""The reader behind ``tests/platform/test_queries_fit_the_tables.py`` finds the text of a query however it is put together."""

from __future__ import annotations

import ast
import sys
from types import ModuleType

import pytest

from sql_text import Parsed
from tests.support.query_texts import QueryTexts

START = """
from psycopg import sql
from pydantic import BaseModel

COLUMNS = "id, name"
ORDERS = {"new": "id DESC", "name": "name"}

class ThingPatch(BaseModel):
    name: str | None = None
    size: int | None = None

"""


@pytest.fixture
def texts(monkeypatch):
    """The queries of some code, and the lines where a query could not be read."""

    def read(code: str, **given) -> tuple[set[str], int]:
        module = ModuleType("app.planted")
        exec(START + code, vars(module))  # noqa: S102 - the code is written in this file
        monkeypatch.setitem(sys.modules, "app.planted", module)
        found, unread = QueryTexts([Parsed("planted.py", ast.parse(START + code))], **given).queries()
        return {" ".join(query.text.split()) for query in found}, len(unread)

    return read


@pytest.mark.parametrize(("code", "expected"), [
    ("def f(conn):\n    conn.execute(f'SELECT {COLUMNS} FROM things')", {"SELECT id, name FROM things"}),
    (
        "def f(conn, lock):\n    conn.execute('SELECT 1 FROM things' + (' FOR UPDATE' if lock else ''))",
        {"SELECT 1 FROM things", "SELECT 1 FROM things FOR UPDATE"},
    ),
    (
        "def f(conn, name, size):\n    parts = ['TRUE']\n    if name:\n        parts.append('name = %s')\n"
        "    if size:\n        parts.append('size = %s')\n    conn.execute('SELECT 1 FROM things WHERE ' + ' AND '.join(parts), [name, size])",
        {f"SELECT 1 FROM things WHERE TRUE{a}{b}" for a in ("", " AND name = %s") for b in ("", " AND size = %s")},
    ),
    (
        "def f(conn, order):\n    conn.execute(f'SELECT 1 FROM things ORDER BY {ORDERS[order]}')",
        {"SELECT 1 FROM things ORDER BY id DESC", "SELECT 1 FROM things ORDER BY name"},
    ),
    (
        "def count(conn, table):\n    conn.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier(table)))\n"
        "def f(conn):\n    count(conn, 'things')\n    count(conn, table='people')",
        {'SELECT COUNT(*) FROM "things"', 'SELECT COUNT(*) FROM "people"'},
    ),
    (
        "def save(conn, changes):\n    conn.execute(sql.SQL('UPDATE things SET {}').format(sql.SQL(', ').join(\n"
        "        sql.SQL('{} = %s').format(sql.Identifier(c)) for c in changes)), list(changes.values()))\n"
        "def route(conn, body: ThingPatch):\n    save(conn, body.model_dump(exclude_none=True))",
        {'UPDATE things SET "name" = %s, "size" = %s'},
    ),
    (  # what is refused first cannot reach the query
        "def f(conn, a, b):\n    if not a and not b:\n        return\n    parts = []\n    if a:\n        parts.append('a = %s')\n"
        "    if b:\n        parts.append('b = %s')\n    conn.execute(f\"SELECT 1 FROM t WHERE {' OR '.join(parts)}\", [a, b])",
        {"SELECT 1 FROM t WHERE a = %s", "SELECT 1 FROM t WHERE b = %s", "SELECT 1 FROM t WHERE a = %s OR b = %s"},
    ),
], ids=["constant", "choice", "conditions", "looked up", "from the calls", "request model", "refused before"])
def test_it_finds_every_text(texts, code, expected):
    assert texts(code) == (expected, 0)


@pytest.mark.parametrize("code", [
    "def f(conn, request):\n    conn.execute(f'SELECT {request.query}')",
    "def f(conn):\n    row = conn.execute('SELECT 1').fetchone()\n    conn.execute(row[0])",
], ids=["from a request", "from the database"])
def test_it_says_when_it_cannot_tell(texts, code):
    assert texts(code)[1] == 1


def test_an_example_stands_in_for_calls_that_do_not_tell(texts):
    code = "def f(conn, table):\n    conn.execute(f'SELECT 1 FROM {table}')\ndef g(conn, request):\n    f(conn, request.table)"
    assert texts(code)[1] == 1
    assert texts(code, examples={("planted.py", "f"): [{"table": "things"}]}) == ({"SELECT 1 FROM things"}, 0)


def test_an_example_for_a_function_that_is_gone_is_refused(texts):
    with pytest.raises(ValueError, match="planted.py has no function gone"):
        texts("def f(conn):\n    pass", examples={("planted.py", "gone"): [{}]})
