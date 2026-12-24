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

"""Which code reads another module's tables, so that each module can be taken out.

A module is a feature a city can turn off, whatever folders its code is in today (``MADE_OF``). All other code is
shared, and each package of it counts by its own name.

- A module's tables are read only by that module. Others call one of its functions, or ask it through a field of
  ``CivicModule``.
- Every module may read the shared tables in ``ANYONE_MAY_READ``. For the others, such as sessions and the settings of
  outside services, it calls the owner's function.
- Shared code may read any shared table, since none of it can be taken out.
- The site's settings have a rule of their own in ``test_table_owners.py``.

``table_reads.txt`` beside this file lists the reads that break this, as ``reader -> table``. ``table_references.txt``
lists the tables with a foreign key to another module's table, which cannot be made without that module. Each line ends
with the reason. Delete a line when you fix it; never add one. Moving a file within its module changes neither list.

The check reads SQL in string constants, joined strings, f-strings and ``sql.SQL(...).format(...)``. Keywords must be in
upper case, which is how SQL is told from English. Where a table's name is filled in while running, every table named
in that file counts, and every table named in a call to that function from another file. A name that arrives in any
other way, such as in a field of ``CivicModule``, is not seen.
"""

import ast
import re
from functools import cache

import pytest

from app import constraints
from tests.rules.test_import_boundaries import LAYERS
from tests.rules.test_module_names import _module_ids
from tests.rules.test_table_owners import APP, CREATE, EXEMPT, _feature, _owners, _strings
from tests.support.paths import REPO

RULES = REPO / "tests" / "rules"

# The parts of each module that are not yet in a folder of its own.
MADE_OF = {
    "agendas": "agendas agenda_pdf",
    # The Calendar and Reservations & Rentals share a package.
    "calendar": "city_calendar reservations",
    "codification": "codification codification_parser",
    "communications": """
        blog directory directory_models directory_queries form_queries forms forms_models notice_categories notices
        notices_answers page_queries pages pages_models
    """,
    "complaints": "complaints",
    # Licensing has no tables of its own.
    "permits": "permits licensing",
    # Its folder also has code here, which the assistant and agendas use.
    "records": "records record_queries",
}
MODULE_OF = {part: module for module, parts in MADE_OF.items() for part in parts.split()}
SHARED_FEATURES = {"branding", "branding_models", "docs", "docs_models", "payments", "pdf_accessibility", "sla"}

# Who is signed in, what was done, which modules are on, and what is owed: every feature is about these.
ANYONE_MAY_READ = {"users", "core_audit_log", "core_modules", "municipal_bills"}

# Made by a migration, so the startup SQL does not say whose they are.
MADE_LATER = {"agenda_packet_queue": "agendas", "core_outbox": "outbox", "schema_migrations": "migrations"}

TABLE = r"(?:ONLY\s+)?(?:public\.)?(?:\w+|\{\})(?:(?:\s+AS)?\s+\w+)?"
READ = re.compile(rf"\b(?:FROM|JOIN|USING)\s+({TABLE}(?:\s*,\s*{TABLE})*)")
NAME = re.compile(r"\s*(?:ONLY\s+)?(?:public\.)?(\w+|\{\})")
NOT_A_READ = re.compile(r"\bDELETE\s+FROM\b|\bEXTRACT\s*\(\s*\w+\s+FROM\b")
DEFINES = re.compile(
    r"\b(?:CREATE TABLE(?: IF NOT EXISTS)?|ALTER TABLE(?: IF EXISTS)?(?: ONLY)?)\s+(?:public\.)?(\w+)"
    r"|\bREFERENCES\s+(?:public\.)?(\w+)"
)
FILLED_IN = "{}"


def _reader(path):
    """The module or shared package that a file belongs to."""
    parts = path.relative_to(APP).parts
    if parts[0] == "modules" and len(parts) == 2:
        name = re.sub(r"(_module|_parts|_tools|_handlers|_reviews)?\.py$", "", parts[1])
    else:
        name = _feature(path).removeprefix("modules/")
    return MODULE_OF.get(name, name)


@cache
def _owner_of():
    """The module or shared package that each table belongs to."""
    owners = {table: next(iter(names)).removeprefix("modules/") for table, names in _owners().items()} | MADE_LATER
    return {table: MODULE_OF.get(name, name) for table, name in owners.items()}


def _is_call(node, names):
    return isinstance(node, ast.Call) and getattr(node.func, "attr", getattr(node.func, "id", "")) in names


def _text(node):
    """The SQL a string expression makes, with ``{}`` for what is only known while running. None if it is no string."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(_text(part) or FILLED_IN for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left), _text(node.right)
        return None if left is None and right is None else (left or FILLED_IN) + (right or FILLED_IN)
    if _is_call(node, {"SQL", "Identifier"}) and node.args:
        return _text(node.args[-1])
    if _is_call(node, {"format"}) and isinstance(node.func, ast.Attribute):
        return _formatted(node)
    return None


def _formatted(call):
    text = _text(call.func.value)
    if text is None:
        return None
    values, named = iter(call.args), {word.arg: word.value for word in call.keywords}

    def fill(match):
        value = named.get(match[1]) if match[1] else next(values, None)
        return (_text(value) if value is not None else None) or FILLED_IN

    return re.sub(r"\{(\w*)\}", fill, text)


def _texts(node, function=""):
    """(text, enclosing function) for each whole string expression in ``node``, leaving out docstrings."""
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        return
    text = _text(node)
    if text is not None:
        yield text, function
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        function = node.name
    for child in ast.iter_child_nodes(node):
        # The pieces of a string are part of what was read above, but what is put into it can hold more SQL.
        if text is None or _text(child) is None:
            yield from _texts(child, function)


def _tables_read(text):
    """Each name in a FROM, JOIN or USING; ``{}`` for one that is filled in while running."""
    return {NAME.match(name)[1] for names in READ.findall(NOT_A_READ.sub(" ", text)) for name in names.split(",")}


def _named_in(nodes, tables):
    nodes = list(nodes)
    # A name that is only compared with another does not reach a query.
    compared = {id(part) for n in nodes if isinstance(n, ast.Compare) for part in ast.walk(n)}
    return {n.value for n in nodes if isinstance(n, ast.Constant) and n.value in tables and id(n) not in compared}


def _reads(trees):
    """(path, table) for each read in ``trees``, the syntax tree of each file."""
    tables = _owner_of()
    found, functions = set(), set()
    for path, tree in trees.items():
        fills_in = set()
        for text, function in _texts(tree):
            names = _tables_read(text)
            found |= {(path, name) for name in names if name in tables}
            if FILLED_IN in names:
                fills_in.add(function)
        if fills_in:
            found |= {(path, table) for table in _named_in(ast.walk(tree), tables)}
        # The functions in writes.py read only the row they change, which test_table_owners.py looks at.
        if _feature(path) != "writes":
            functions |= fills_in
    for path, tree in trees.items():
        for node in ast.walk(tree):
            if _is_call(node, functions - {""}):
                given = [*node.args, *(word.value for word in node.keywords)]
                found |= {(path, table) for table in _named_in(given, tables)}
    return found


def _is_allowed(reader, table):
    owner, modules = _owner_of()[table], _module_ids()
    if reader == owner or owner == "site_settings" or reader in EXEMPT:
        return True
    return owner not in modules and (reader not in modules or table in ANYONE_MAY_READ)


def _reads_of_others(trees):
    """``reader -> table`` for each read that breaks the rule, with the files that do it."""
    found = {}
    for path, table in _reads(trees):
        if not _is_allowed(_reader(path), table):
            found.setdefault(f"{_reader(path)} -> {table}", set()).add(str(path.relative_to(APP)))
    return found


def _references_to_others():
    """``table -> table`` for each foreign key to another module's table, with the two owners."""
    pairs = {(reference.table, reference.parent) for reference in constraints.REFERENCES}
    for _, text in _strings():
        defined = ""
        for table, parent in DEFINES.findall(text):
            defined = table or defined
            if parent:
                pairs.add((defined, parent))
    owners, modules = _owner_of(), _module_ids()
    return {
        f"{table} -> {parent}": {f"{owners[table]} needs {owners[parent]}"}
        for table, parent in pairs
        if table in owners and owners.get(parent) in modules and owners[table] != owners[parent]
    }


def _compare(found, baseline, problem):
    lines = [line for line in (RULES / baseline).read_text(encoding="utf-8").split("\n") if line]
    unexplained = [line for line in lines if not line.partition("  # ")[2]]
    assert not unexplained, f"Say why, after two spaces and '# ', in tests/rules/{baseline}: {unexplained}"
    listed = {line.partition("  # ")[0] for line in lines}
    new = "".join(f"\n  {line} ({', '.join(sorted(found[line]))})" for line in sorted(found.keys() - listed))
    assert not new, f"{problem}{new}"
    fixed = "".join(f"\n  {line}" for line in sorted(listed - found.keys()))
    assert not fixed, f"No longer true, so delete from tests/rules/{baseline}:{fixed}"


def _app():
    return {path: ast.parse(path.read_text(encoding="utf-8")) for path in APP.rglob("*.py")}


def test_the_check_knows_whose_each_table_and_feature_is():
    unknown = {table for _, text in _strings() for table in CREATE.findall(text)} - _owner_of().keys()
    assert not unknown, f"Add to MADE_LATER: {sorted(unknown)}"
    gone = {part for part in MODULE_OF if not (APP / part).is_dir() and not (APP / f"{part}.py").is_file()}
    # These have only their files in modules/.
    assert gone <= {"licensing", "reservations"}, f"No longer there, so delete from MADE_OF: {sorted(gone)}"
    unknown = set(LAYERS["features"].split()) - MODULE_OF.keys() - SHARED_FEATURES
    assert not unknown, f"Add to MADE_OF, or to SHARED_FEATURES if no city can turn it off: {sorted(unknown)}"


def test_no_new_reads_of_another_modules_tables():
    _compare(
        _reads_of_others(_app()),
        "table_reads.txt",
        "These read another module's table, or a shared one that is private to its owner. Call one of the owner's "
        "functions, or let the module supply it through CivicModule:",
    )


def test_no_new_foreign_keys_to_another_modules_tables():
    _compare(
        _references_to_others(),
        "table_references.txt",
        "These tables cannot be made without another module's table. Keep the id without a foreign key:",
    )


@pytest.mark.parametrize(
    "code",
    [
        'conn.execute("SELECT 1 FROM complaints")',
        'conn.execute("SELECT 1 " "FROM users u " "LEFT JOIN " "complaints c ON c.id = u.id")',
        'conn.execute("SELECT 1 FROM " + "complaints WHERE id = %s")',
        'conn.execute("""SELECT 1\n  FROM users u,\n       public.complaints c""")',
        'conn.execute(f"SELECT {column} FROM complaints WHERE {where}")',
        'conn.execute("DELETE FROM permits USING complaints c WHERE c.id = permits.id")',
        'conn.execute("INSERT INTO permits (title) SELECT title FROM complaints")',
        'conn.execute(sql.SQL("SELECT {} FROM {}").format(columns, sql.Identifier("complaints")))',
        'conn.execute(sql.SQL("SELECT 1 FROM {t}").format(t=sql.Identifier("public", "complaints")))',
        'for table in ("permits", "complaints"):\n    conn.execute(f"SELECT 1 FROM {table}")',
        'conn.execute(sql.SQL(" AND ").join([sql.SQL("id IN (SELECT id FROM complaints)")]))',
        'conn.execute(f"SELECT 1 {tail(\'FROM complaints\')}")',
    ],
)
def test_a_read_is_found_however_it_is_written(code):
    planted = {APP / "permits" / "planted.py": ast.parse(code)}
    assert _reads_of_others(planted) == {"permits -> complaints": {"permits/planted.py"}}


def test_a_table_named_in_a_call_from_another_file_is_found():
    planted = {
        APP / "rows.py": ast.parse('def count(conn, table):\n    return conn.execute(f"SELECT COUNT(*) FROM {table}")'),
        APP / "permits" / "planted.py": ast.parse('count(conn, "complaints")'),
    }
    assert _reads_of_others(planted) == {"permits -> complaints": {"permits/planted.py"}}


@pytest.mark.parametrize(
    "code",
    [
        '"""Copies the address FROM complaints."""',
        'message = "Choose one from complaints, or join complaints together"',
        'conn.execute("SELECT EXTRACT(YEAR FROM complaints) FROM permits")',
        'conn.execute("SELECT 1 FROM complaints_archive")',
        'conn.execute("DELETE FROM complaints")',  # a write, which test_table_owners.py finds
        'conn.execute("SELECT 1 FROM users JOIN municipal_bills ON TRUE JOIN core_modules ON TRUE")',
        'record_audit(conn, "complaints", 1)',
    ],
)
def test_other_text_is_not_taken_for_a_read(code):
    assert _reads_of_others({APP / "permits" / "planted.py": ast.parse(code)}) == {}


@pytest.mark.parametrize(
    ("reader", "table", "allowed"),
    [
        ("permits", "permit_types", True),
        ("permits", "users", True),
        ("permits", "sessions", False),
        ("permits", "core_integrations", False),
        ("payments", "core_integrations", True),
        ("payments", "permits", False),
        ("ai_assistant", "permits", False),
    ],
)
def test_who_may_read_what(reader, table, allowed):
    assert _is_allowed(reader, table) is allowed
