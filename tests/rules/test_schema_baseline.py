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

"""The tables a city starts with are frozen: every city has recorded them as version 0000 and never makes them again."""

import ast
import hashlib

from tests.support.paths import REPO

APP = REPO / "api" / "app"
RECORDED = REPO / "tests" / "rules" / "schema_baseline.txt"


def _starting_tables() -> dict[str, str]:
    """A hash of the ``TABLES`` of each file."""
    found = {}
    for path in APP.rglob("*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)):
                continue
            if any(getattr(target, "id", "") == "TABLES" for target in node.targets):
                digest = hashlib.sha256(node.value.value.encode("utf-8")).hexdigest()
                found[path.relative_to(APP).as_posix()] = digest
    return found


def test_the_starting_tables_have_not_changed():
    """Only folding old migrations changes them, in the commit that lists those as folded (docs/RELEASE_PROCESS.md).

    That commit also changes the hash. tests/platform/test_release_upgrades.py then compares a new city's tables with
    those of cities upgraded from each supported release, so a mistake in folding is found there.
    """
    recorded = dict(line.split(" ") for line in RECORDED.read_text(encoding="utf-8").splitlines())
    found = _starting_tables()
    changed = sorted(name for name in recorded if found.get(name) != recorded[name])
    assert not changed, (
        f"Cities already have the tables of {', '.join(changed)}, so a change there never reaches them. "
        "Put TABLES back as it was, and add a migration (see docs/ARCHITECTURE.md)."
    )
    new = sorted(found.keys() - recorded.keys())
    assert not new, (
        f"For a new module, add to tests/rules/schema_baseline.txt: {[f'{name} {found[name]}' for name in new]}. "
        "For a new table of an existing feature, add a migration instead."
    )


def test_every_table_is_in_the_starting_tables_or_a_migration():
    """``CREATE TABLE`` anywhere else would be missing from the cities that do not run that code."""
    # Kept in the public schema for the whole server, and made at each start.
    whole_server = {"tenancy.py", "rate_limit.py", "auth/platform_support.py"}
    found = set()
    for path in APP.rglob("*.py"):
        if "CREATE TABLE" in path.read_text(encoding="utf-8"):
            found.add(path.relative_to(APP).as_posix())
    allowed = _starting_tables().keys() | whole_server | {"migrations.py"}
    assert {name for name in found - allowed if not name.endswith("/migrations.py")} == set()
