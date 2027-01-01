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
"""Action items have one list, read in one way, with two severities."""

import ast

from app.accounts.notifications import _KEY_RE
from tests.support.paths import REPO
from tests.support.web_source import source_files

APP = REPO / "api" / "app"


def _items():
    """Where each action item is made, with its parts."""
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Dict):
                entry = {k.value: v for k, v in zip(node.keys, node.values, strict=True) if isinstance(k, ast.Constant)}
                if {"key", "badge", "severity", "route"} <= entry.keys():
                    yield f"{path.relative_to(APP)}:{node.lineno}", entry


def test_an_action_item_is_urgent_or_standard():
    """The screens ask only whether an item is urgent. A third word was once counted by one filter and shown by none."""
    wrong, seen = [], 0
    for place, entry in _items():
        value = entry["severity"]
        if not isinstance(value, ast.Constant | ast.IfExp):
            continue
        seen += 1
        for word in ([value] if isinstance(value, ast.Constant) else [value.body, value.orelse]):
            if not isinstance(word, ast.Constant) or word.value not in ("urgent", "standard"):
                wrong.append(place)
    assert not wrong
    assert seen > 20


def test_every_action_item_can_be_resolved():
    """A list of the known kinds left one out: its items could not be resolved, and one of them stopped Resolve All."""
    keys = {}
    for place, entry in _items():
        parts = entry["key"].values if isinstance(entry["key"], ast.JoinedStr) else [entry["key"]]
        keys[place] = "".join(p.value if isinstance(p, ast.Constant) else "1" for p in parts)
    assert [place for place, key in keys.items() if not _KEY_RE.fullmatch(key)] == []
    assert len(keys) > 20
    # A key names its kind, so that resolving one item does not hide another.
    kinds = [key.rstrip("1") for key in keys.values()]
    assert sorted(kinds) == sorted(set(kinds))


def test_only_the_shared_store_reads_action_items():
    web = REPO / "web" / "src"
    readers = [
        str(p.relative_to(web)) for p in source_files()
        if "__tests__" not in p.parts and "'/api/notifications/pending" in p.read_text(encoding="utf-8")
    ]
    assert readers == ["core/actionItems.ts"], "Use useActionItems(), so that the page and the header agree."
