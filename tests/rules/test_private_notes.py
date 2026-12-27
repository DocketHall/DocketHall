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

"""What staff write for each other never goes in a message to the public."""

import ast

from tests.support.paths import REPO

APP = REPO / "api" / "app"
_PRIVATE = {"staff_notes", "internal_notes"}
_SENDS = {"send_direct_email", "notify_topic_subscribers"}


def _names(node):
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)}


def test_messages_to_the_public_do_not_read_private_notes():
    """To tell somebody something, give it a field of its own, as `message_to_renter` is."""
    found, senders = [], 0
    for path in APP.rglob("*.py"):
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(function, ast.FunctionDef) or not _names(function) & _SENDS:
                continue
            senders += 1
            words = {n.value for n in ast.walk(function) if isinstance(n, ast.Constant) and isinstance(n.value, str)} | _names(function)
            if words & _PRIVATE:
                found.append(f"{path.relative_to(APP)}: {function.name}")
    assert senders > 20
    assert not found
