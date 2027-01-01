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

"""PostgreSQL reads every query in the app against the real tables, also those that no other test runs.

It finds names of tables and columns that do not exist, mistakes in the SQL, and most types that do not go together.
Nothing is run. ``tests/support/query_texts.py`` works out the text of the queries that are put together from parts.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Callable
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
import pytest

from sql_text import Parsed
from tests.support.paths import REPO
from tests.support.query_texts import OneOf, Place, Query, QueryTexts

APP = REPO / "api" / "app"

# Queries that cannot be read against the finished tables, by file and function, and why.
EXEMPT = {
    ("payments/migrations.py", "_split_bills"): "part of a migration, which every new city runs",
    ("db/__init__.py", "_prepare_app_role_once"): "makes the login; the commands come from PostgreSQL itself, and every start runs them",
    ("schema_changes/migration.py", "apply"): "a migration is for the tables as they were then; every new city runs all of them",
    ("modules/permits/migrations.py", "_add_references"): "part of a migration, which every new city runs",
    ("setup/new_city.py", "bring_up_to_date"): "makes the tables, which every new city does",
    ("db/__init__.py", "inside_schema"): "names the tables of one city; an update of a city runs it",
    ("schema_changes/text_to_cents.py", "filled_in"): "part of a migration: the columns are text until it has run",
    ("schema_changes/text_to_cents.py", "_change"): "part of a migration: the columns are text until it has run",
    ("schema_changes/text_to_cents.py", "make_way"): "part of a migration: the columns are text until it has run",
    ("schema_changes/text_to_dates.py", "_filled_in"): "part of a migration: the columns are text until it has run",
    ("schema_changes/text_to_dates.py", "_change"): "part of a migration: the columns are text until it has run",
    ("schema_changes/text_to_dates.py", "make_way"): "part of a migration: the columns are text until it has run",
    ("schema_changes/unique_names.py", "_keep_one_of_each"): "part of a migration, for names that a later version makes unique",
    ("schema_changes/unique_names.py", "make_way"): "part of a migration, for names that a later version makes unique",
    ("modules/reservations/migrations.py", "_booked_fees"): "part of a migration: it takes away the columns it reads",
    ("modules/reservations/migrations.py", "apply"): "part of a migration: it takes away the columns it reads",
}


def _examples() -> dict[tuple[str, str], list[dict]]:
    """Values for functions whose tables and columns come from lists that the modules declare."""
    from app import registry
    from app.backup.tables import get_export_tables
    from app.registry.offers import ArchivedFile, BacklogItem

    stored = [{"self": kind.stored_in} for _, kind in registry.stored_pdf_kinds()]
    return {
        ("backup/restore.py", "_restore_table"): [{"tname": table[0], "cols": table[1], "has_serial": table[3]} for table in get_export_tables()],
        ("backup/export.py", "_default_fetch_table"): [{"table": table[0], "cols": table[1]} for table in get_export_tables()],
        ("modules/agendas/services.py", "add_backlog_item"): [{"values": dict.fromkeys(BacklogItem._fields, "")}],
        **{("registry/module_parts.py", name): stored for name in ("files", "find", "stored_at", "filename", "replace")},
        ("registry/module_parts.py", "key"): [{**kind, "lock": lock} for kind in stored for lock in ("", "FOR SHARE", "FOR UPDATE")],
        ("modules/records/queries.py", "insert_record_file"): [
            {"values": dict.fromkeys((*ArchivedFile._fields, "document_id", "uploaded_by"), "")}
        ],
        ("setup/new_city.py", "_link"): [{"link": link} for m in registry.get_all_registered_modules() for link in m.table_links],
    }


def _answers() -> dict[tuple[str, str], Callable[[dict], Any]]:
    """What these functions return, for the queries made with it."""
    from app.ai_assistant.catalog import all_tools

    return {
        ("ai_assistant/catalog.py", "find_tool"): lambda _: OneOf(("", tool) for tool in all_tools() if tool.changes or tool.new_title),
        ("values/civic_time.py", "city_timezone"): lambda _: ZoneInfo("America/Chicago"),
        ("tenancy/__init__.py", "validate_tenant_slug"): lambda _: "sample",
        ("db/tenant_state.py", "get_current_tenant_schema"): lambda _: "public",
        ("saving/two_editors.py", "ask_before_overwriting"): lambda given: given["changes"],
        ("modules/reservations/booking_fees.py", "require_prices"): lambda given: dict.fromkeys(given["readers"], ""),
    }


@pytest.fixture(scope="module")
def queries() -> tuple[set[Query], dict[Place, set[Place]]]:
    sources = [
        Parsed(path.relative_to(APP).as_posix(), ast.parse(path.read_text(encoding="utf-8"))) for path in sorted(APP.rglob("*.py"))
    ]
    return QueryTexts(sources, _examples(), _answers()).queries()


@pytest.fixture(scope="module")
def refused(queries, _baseline) -> dict[Query, str]:
    """What PostgreSQL says about each query that it cannot read."""
    from app.db import conninfo

    with psycopg.connect(conninfo(), autocommit=True) as conn:
        found = {query: _refusal(conn, query) for query in sorted(queries[0])}
    return {query: why for query, why in found.items() if why}


# The type of a value is known only when the query runs. PostgreSQL works it out from what is around it, and where it
# cannot, or takes `now() - %s` for a difference of two times, the query is read again with a value of each of these.
_TYPES = ("interval", "date", "timestamptz", "bigint", "text", "jsonb", "text[]", "bigint[]")
_NEEDS_A_TYPE = {"42P18", "42725", "42883"}  # not known, more than one possible, no such operator or function


def _refusal(conn: psycopg.Connection, query: Query) -> str:
    text, values = _numbered(query.text) if query.has_values else (query.text, 0)
    result = conn.pgconn.prepare(b"", text.encode())
    if result.status == psycopg.pq.ExecStatus.COMMAND_OK:
        return ""
    if _field(result, psycopg.pq.DiagnosticField.SQLSTATE) in _NEEDS_A_TYPE:
        for place in range(values):
            for name in _TYPES:
                info = conn.adapters.types[name.removesuffix("[]")]
                oid = info.array_oid if name.endswith("[]") else info.oid
                again = conn.pgconn.prepare(b"", text.encode(), [0] * place + [oid])
                if again.status == psycopg.pq.ExecStatus.COMMAND_OK:
                    return ""
    return _field(result, psycopg.pq.DiagnosticField.MESSAGE_PRIMARY)


def _field(result: psycopg.pq.abc.PGresult, field: psycopg.pq.DiagnosticField) -> str:
    return (result.error_field(field) or b"").decode()


def _numbered(text: str) -> tuple[str, int]:
    """The query as psycopg sends it: ``$1`` for ``%s``, and one number for each name in ``%(name)s``."""
    names: list[str] = []

    def number(match: re.Match[str]) -> str:
        if match[0] == "%%":
            return "%"
        name = match["name"] or f"%{len(names)}"
        if name not in names:
            names.append(name)
        return f"${names.index(name) + 1}"

    return re.sub(r"%(?:%|\((?P<name>\w+)\)[sbt]|[sbt])", number, text), len(names)


def _is_exempt(place: Place) -> bool:
    return (place.file, place.function) in EXEMPT


def test_postgresql_can_read_every_query(refused):
    problems: dict[tuple[Place, str], str] = {}
    for query, why in refused.items():
        if not _is_exempt(query.place):
            problems.setdefault((query.place, why), " ".join(query.text.split())[:300])
    assert not problems, "PostgreSQL cannot read these queries:\n" + "\n".join(
        f"api/app/{place.file}:{place.line} in {place.function}(): {why}\n    {text}" for (place, why), text in sorted(problems.items())
    )


def test_the_text_of_every_query_can_be_worked_out(queries):
    unread = {place: sources for place, sources in queries[1].items() if not _is_exempt(place)}
    assert not unread, (
        "The text of these queries depends on something that only a running app has. Give an example of it in _examples(), "
        "or the reason that they need no check in EXEMPT:\n"
    ) + "\n".join(
        f"api/app/{place.file}:{place.line} in {place.function}(), from {', '.join(f'{s.file}:{s.line}' for s in sorted(sources)[:3])}"
        for place, sources in sorted(unread.items())
    )


def test_every_exemption_is_still_needed(queries, refused):
    needed = {(place.file, place.function) for place in (*queries[1], *(query.place for query in refused))}
    assert not EXEMPT.keys() - needed, "These queries can be checked now, so remove them from EXEMPT"
