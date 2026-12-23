"""Only the feature that owns a table writes to it.

The owner is the module or package whose code creates the table. Others call one of the owner's functions and pass
their own connection, so that everything is saved together. Reading another feature's table is allowed.
``table_writes.txt`` beside this file lists the writes that still break the rule. Delete a line when you fix it;
never add one.

The check reads SQL in string constants. A table name put together while running is not seen, except as the
first argument of the functions in ``writes.py``.
"""

import ast
import re
from functools import cache

from tests.support.paths import REPO

APP = REPO / "api" / "app"
LISTED = REPO / "tests" / "rules" / "table_writes.txt"

# A feature's shared queries live in a module of their own when lower layers use them too.
PART_OF = {
    "auth": "auth",
    "user_queries": "auth",
    "directory_queries": "directory",
    "form_queries": "forms",
    "integration_queries": "integrations",
    "module_queries": "registry",
    "page_queries": "pages",
    "record_queries": "modules/records",
    "records": "modules/records",
    "webhook_delivery": "webhooks",
}
# The first is created with the agenda tables, before the site's own settings were a feature.
# The other is made by a migration, because the assistant had it first.
OWNED_ELSEWHERE = {"agenda_preferences": "site_settings", "permit_ai_reviews": "permits"}
# These change every feature's tables, because that is their job.
EXEMPT = {"migrations", "constraints"}

# The agenda settings share the site's table. Core code cannot import the feature. Backups copy whole tables.
READS_SITE_SETTINGS = {"site_settings", "agendas", "civic_time", "backup", *EXEMPT}

CREATE = re.compile(r"CREATE TABLE (?:IF NOT EXISTS )?(?:public\.)?(\w+)")
WRITE = re.compile(r"\b(?:INSERT INTO|UPDATE|DELETE FROM)\s+(?:ONLY\s+)?(?:public\.)?(\w+)")
HELPERS = {"insert_row", "insert_row_if_new", "upsert_row", "update_row"}


def _feature(path):
    parts = path.relative_to(APP).parts
    if parts[0] == "modules" and len(parts) > 2:  # a module with a folder of its own
        return f"modules/{parts[1]}"
    name = parts[0].removesuffix(".py")
    return PART_OF.get(name, name)


@cache
def _strings():
    """(path, text) for each string constant, and the table named in each call of a ``writes.py`` function."""
    found = []
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                found.append((path, node.value))
            elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in HELPERS and len(node.args) > 1:
                table = node.args[1]
                if isinstance(table, ast.Constant):
                    found.append((path, f"UPDATE {table.value}"))
    return found


@cache
def _owners():
    owners = {}
    for path, text in _strings():
        for table in CREATE.findall(text):
            if _feature(path) not in EXEMPT:
                owners.setdefault(table, set()).add(_feature(path))
    return {**owners, **{table: {owner} for table, owner in OWNED_ELSEWHERE.items()}}


def _writes_to_others():
    owners = _owners()
    return {
        f"{'.'.join(path.relative_to(APP.parent).with_suffix('').parts)} -> {table}"
        for path, text in _strings()
        for table in WRITE.findall(text)
        if table in owners and _feature(path) not in owners[table] | EXEMPT
    }


def test_every_table_has_one_owner():
    assert len(_owners()) > 90, "The check no longer finds the tables"
    shared = {table: sorted(names) for table, names in _owners().items() if len(names) > 1}
    assert not shared, f"Created in more than one feature: {shared}"


def test_only_the_owner_writes_to_a_table():
    found = _writes_to_others()
    listed = set(LISTED.read_text(encoding="utf-8").split("\n")) - {""}
    new = "".join(f"\n  {line} (owned by {', '.join(_owners()[line.split()[-1]])})" for line in sorted(found - listed))
    assert not new, f"These write to another feature's table. Call one of the owner's functions with your connection:{new}"
    fixed = "".join(f"\n  {line}" for line in sorted(listed - found))
    assert not fixed, f"No longer true, so delete from tests/rules/table_writes.txt:{fixed}"


def test_site_settings_are_read_through_their_functions():
    direct = {
        f"\n  {path.relative_to(REPO)}"
        for path, text in _strings()
        if re.search(r"\bFROM agenda_preferences\b", text) and _feature(path) not in READS_SITE_SETTINGS
    }
    assert not direct, f"Use a function in site_settings/queries.py, such as load_city_title:{''.join(sorted(direct))}"
