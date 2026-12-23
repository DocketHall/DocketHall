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

"""The startup SQL is frozen: a city that has recorded the baseline never runs it again."""

import ast
import hashlib

from tests.support.paths import REPO

# Kept in the public schema for the whole server, so it is not part of a city's baseline.
SHARED = {"SHARED_SCHEMA", "PLATFORM_REVOCATION_SCHEMA"}
RECORDED = REPO / "tests" / "rules" / "schema_baseline.txt"


def _baseline() -> list[str]:
    found = []
    for path in sorted((REPO / "api" / "app").rglob("*.py")):
        name_in_app = path.relative_to(REPO / "api" / "app").as_posix()
        if name_in_app == "tenancy.py":
            continue
        for node in ast.parse(path.read_text(encoding="utf-8")).body:
            if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)):
                continue
            for target in node.targets:
                name = getattr(target, "id", "")
                if name.endswith("SCHEMA") and name not in SHARED and isinstance(node.value.value, str):
                    digest = hashlib.sha256(node.value.value.encode("utf-8")).hexdigest()
                    found.append(f"{name_in_app}:{name} {digest}")
    return found


def test_the_startup_sql_has_not_changed():
    assert _baseline() == RECORDED.read_text(encoding="utf-8").split("\n")[:-1], (
        "Change the schema with a new migration (see docs/ARCHITECTURE.md), not the startup SQL."
    )
