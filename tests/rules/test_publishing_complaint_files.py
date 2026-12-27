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

"""A file on a complaint becomes public only after the one question about it."""

import ast

from tests.support.paths import REPO

COMPLAINTS = REPO / "api" / "app" / "modules" / "complaints"
# What saves who may see a file, and the only function that may use it. The last two ask first.
_SAVES = {"insert_document": "_record", "_record": "add_document", "review_document": "set_visibility"}


def test_every_way_to_publish_a_complaint_file_asks_first():
    users, asks = {}, set()
    for path in COMPLAINTS.glob("*.py"):
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(function, ast.FunctionDef):
                continue
            calls = [n.func for n in ast.walk(function) if isinstance(n, ast.Call)]
            names = {f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "") for f in calls}
            for saves in names & (_SAVES.keys() if path.name == "documents.py" else {"insert_document", "review_document"}):
                users.setdefault(saves, []).append(function.name)
            if "_ask_to_publish" in names:
                asks.add(function.name)
    assert users == {saves: [user] for saves, user in _SAVES.items()}
    assert asks == {"add_document", "set_visibility"}
