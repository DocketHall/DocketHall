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

from tests.support.paths import REPO

APP = REPO / "api" / "app"


def test_an_action_item_is_urgent_or_standard():
    """The screens ask only whether an item is urgent. A third word was once counted by one filter and shown by none."""
    wrong, seen = [], 0
    for path in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Dict):
                continue
            entry = {k.value: v for k, v in zip(node.keys, node.values, strict=True) if isinstance(k, ast.Constant)}
            if not {"badge", "severity", "route"} <= entry.keys() or not isinstance(entry["severity"], ast.Constant | ast.IfExp):
                continue
            seen += 1
            value = entry["severity"]
            for word in ([value] if isinstance(value, ast.Constant) else [value.body, value.orelse]):
                if not isinstance(word, ast.Constant) or word.value not in ("urgent", "standard"):
                    wrong.append(f"{path.relative_to(APP)}:{node.lineno}")
    assert not wrong
    assert seen > 20


def test_only_the_shared_store_reads_action_items():
    web = REPO / "web" / "src"
    readers = [
        str(p.relative_to(web)) for p in web.rglob("*.ts*")
        if "__tests__" not in p.parts and "'/api/notifications/pending" in p.read_text(encoding="utf-8")
    ]
    assert readers == ["core/actionItems.ts"], "Use useActionItems(), so that the page and the header agree."
