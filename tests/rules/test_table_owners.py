"""Only the feature that owns a table writes to it.

The owner is the module or package whose code creates the table. Others call one of the owner's functions and pass
their own connection, so that everything is saved together. ``test_table_reads.py`` has the rule for reading.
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
    "integration_queries": "integrations",
    "module_queries": "registry",
    "webhook_delivery": "webhooks",
}
# These make or change the tables of every feature, because that is their job.
EXEMPT = {"migrations", "server_tables"}
# The tables of server_tables.py, and who writes to them.
SERVER_TABLES = {
    "platform_tenants": "tenancy", "rate_limit_hits": "rate_limit", "login_lockout_state": "rate_limit", "revoked_platform_tokens": "auth",
}

# Core code cannot import the site settings. Backups look for stored files in every table.
READS_SITE_SETTINGS = {"site_settings", "civic_time", "backup"}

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
    owners = {table: {feature} for table, feature in SERVER_TABLES.items()}
    for path, text in _strings():
        for table in CREATE.findall(text):
            if _feature(path) not in EXEMPT:
                owners.setdefault(table, set()).add(_feature(path))
    return owners


def _writes_to_others():
    owners = _owners()
    return {
        f"{'.'.join(path.relative_to(APP.parent).with_suffix('').parts)} -> {table}"
        for path, text in _strings()
        for table in WRITE.findall(text)
        if table in owners and _feature(path) not in owners[table] | EXEMPT
    }


def test_every_table_of_the_server_has_an_owner():
    source = (APP / "server_tables.py").read_text(encoding="utf-8")
    made = set(re.findall(r"CREATE (?:UNLOGGED )?TABLE IF NOT EXISTS public\.(\w+)", source))
    assert made - {"server_migrations"} == set(SERVER_TABLES)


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
        if re.search(r"\bFROM site_settings\b", text) and _feature(path) not in READS_SITE_SETTINGS
    }
    assert not direct, f"Use a function in site_settings/queries.py, such as load_city_title:{''.join(sorted(direct))}"
