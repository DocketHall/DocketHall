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
"""The value lists in ``values.py`` are what the web app is told; the database must allow the same ones."""

import ast
import re

from tests.support.paths import REPO

APP = REPO / "api" / "app"

# Those below this line in a values.py are worked out when an answer is made, or checked by a request's model only.
NOT_STORED = "\n# No column holds these.\n"


def _allowed_by_the_database() -> set[frozenset[str]]:
    found = set()
    for path in APP.rglob("*.py"):
        text = re.sub(r'"\s*\n\s*"', "", path.read_text(encoding="utf-8"))
        for values in re.findall(r"CHECK \(\s*\w+ IN \(([^()]*)\)", text):
            found.add(frozenset(re.findall(r"'([^']*)'", values)))
    return found


def _lists(source: str) -> dict[str, frozenset[str]]:
    """Each list by its name. One may take in an earlier one: `Literal["", PermitStatus]`."""
    found: dict[str, frozenset[str]] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            given = node.value.slice
            parts = given.elts if isinstance(given, ast.Tuple) else [given]
            found[node.targets[0].id] = frozenset().union(*(found[p.id] if isinstance(p, ast.Name) else {p.value} for p in parts))
    return found


def test_the_database_allows_the_values_that_the_api_names():
    allowed = _allowed_by_the_database()
    files = {path: path.read_text(encoding="utf-8").partition(NOT_STORED) for path in APP.rglob("values.py")}
    stored = {(path.parent.name, name): values for path, (above, _, _) in files.items() for name, values in _lists(above).items()}
    assert len(stored) > 50
    wrong = [name for name, values in stored.items() if values not in allowed]
    assert not wrong, f"No CHECK in a schema has the same values as these. Put them below '{NOT_STORED.strip()}' if no column holds them: {wrong}"
    misplaced = [name for _, _, below in files.values() for name, values in _lists(below).items() if len(values) > 2 and values in allowed]
    assert not misplaced, f"A column holds these: {misplaced}"


def test_every_column_named_like_a_listed_value_has_a_check():
    """A column that a model fills from one of these lists refuses anything else, also from a script or a restored backup."""
    names = {path.parent: set(_lists(path.read_text(encoding="utf-8"))) for path in APP.rglob("values.py")}
    unchecked = []
    for folder, lists in names.items():
        sources = [path.read_text(encoding="utf-8") for path in folder.rglob("*.py")]
        fields = {field for text in sources for field, name in re.findall(r"^    (\w+): (?:Annotated\[)?(\w+)", text, re.M) if name in lists}
        everything = "\n".join(sources)
        for table, body in re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?(\w+) \((.*?)\n\);", everything, re.S):
            for column in fields & set(re.findall(r"^ +(\w+) +TEXT\b", body, re.M)):
                if not re.search(rf"CHECK \(\s*{column} IN", body) and f"{table}_{column}_allowed" not in everything:
                    unchecked.append(f"{table}.{column}")
    # An agenda's status is one of the city's own categories. The kind of a bill on these two is empty for a payment to no bill.
    assert set(unchecked) == {"agendas.status", "unapplied_payments.bill_type", "payment_reversals.bill_type"}
