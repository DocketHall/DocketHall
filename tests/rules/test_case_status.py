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

"""One place says what else changes when a complaint gets a new status, so that a case ends the same way by every route."""

import re

from tests.support.paths import REPO

CASES = REPO / "api" / "app" / "modules" / "complaints"
_SETS_A_STATUS = re.compile(
    r"""UPDATE complaints SET[^;]*?\bstatus = |"status": "(?:resolved|dismissed|notice_of_violation)"|now_unless_set\("resolved_at"\)"""
)


def test_only_one_module_closes_or_reopens_a_case():
    found = {p.name for p in CASES.glob("*.py") if _SETS_A_STATUS.search(p.read_text(encoding="utf-8"))}
    assert found == {"case_status.py"}
