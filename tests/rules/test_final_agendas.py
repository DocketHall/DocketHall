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

"""One place on the server and one in the browser say whether an agenda is final, and who may change approved minutes."""

import re

from tests.support.paths import REPO

SERVER = REPO / "api" / "app" / "modules" / "agendas"
BROWSER = REPO / "web" / "src" / "modules" / "agendas"
_BY_NAME = re.compile(r"""starts_?with\([^)\n]*['"]finalized|like 'finalized""", re.IGNORECASE)
_BY_MARK = re.compile(r"""\.find\([^\n]*warn_on_leave|\.some\([^\n]*warn_on_leave""")
_MINUTES = re.compile(r"""\["minutes_status"\][^\n]*== "approved"[^\n]*user""")


def _files_with(folder, pattern, *endings):
    files = [p for end in endings for p in folder.rglob(f"*{end}") if "__tests__" not in p.parts]
    assert len(files) > 20
    return {p.name for p in files if pattern.search(p.read_text(encoding="utf-8"))}


def test_what_makes_an_agenda_final_is_said_once():
    assert _files_with(SERVER, _BY_NAME, ".py") == {"finality.py"}
    assert _files_with(BROWSER, _BY_NAME, ".ts", ".tsx") == {"agendaRules.ts"}
    assert _files_with(BROWSER, _BY_MARK, ".ts", ".tsx") == {"agendaRules.ts"}


def test_who_may_change_approved_minutes_is_said_once():
    assert _files_with(SERVER, _MINUTES, ".py") == {"finality.py"}
