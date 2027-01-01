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

"""Subscribers hear of something new through `app/subscriptions/announcements.py`, which emails once and only after staff agreed."""

import ast
import re

from tests.support.paths import REPO

APP = REPO / "api" / "app"
# An agenda taken back, or changed after it was published, is no first publication. The City Code also tells of edits, as staff choose for each, and asks the
# owner which sections are new.
_OTHERS = {("modules/agendas/publishing.py", "withdraw_agenda"), ("modules/agendas/publishing.py", "tell_of_change")}
_EACH_CHANGE = "modules/codification/services.py"


def _callers(name):
    found = set()
    for path in APP.rglob("*.py"):
        file = path.relative_to(APP).as_posix()
        for function in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(function, ast.FunctionDef) and any(
                isinstance(n, ast.Call) and name in (getattr(n.func, "id", ""), getattr(n.func, "attr", "")) for n in ast.walk(function)
            ):
                found.add((file, function.name))
    return found


def test_only_the_owner_emails_the_subscribers_of_a_topic():
    outside = {c for c in _callers("notify_topic_subscribers") if c[0] != _EACH_CHANGE}
    assert outside == {("subscriptions/announcements.py", "announce"), *_OTHERS}


def test_only_the_owner_words_how_many_people_are_emailed():
    # The City Code only asks whether there is anybody to email, and shows no number of its own.
    assert {file for file, _ in _callers("count_recipients")} == {"subscriptions/announcements.py", "modules/codification/questions.py"}


def test_whether_one_person_is_emailed_is_worded_in_one_place():
    """`told.py`, for the question before and the answer after. The others say something else about an email."""
    own = {
        path.relative_to(APP).as_posix() for path in APP.rglob("*.py")
        if re.search(r"tell them yourself|\} (?:will be|was|is) emailed", path.read_text(encoding="utf-8"), re.IGNORECASE)
    }
    assert own == {"messages/told.py"}, "Use who_is_told or was_told."
