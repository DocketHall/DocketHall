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

"""What applicants may end themselves: an application until its permit is issued, and a visit until its day has come.

Each function answers why not, or "" when they may. The browser is sent only that yes or no with the permit
(`can_withdraw`, and `can_cancel` of a visit). Staff who manage permits have their own ways to do both.
"""
from __future__ import annotations

from datetime import date

from ....text.words import in_sentence
from ..schema import WITHDRAWABLE_PERMIT_STATUSES
from ..inspections.visit_rules import STATES_TO_COME


def why_not_withdraw(status: str, purchased: bool) -> str:
    if purchased:
        return "This permit came with a purchase. Contact City Hall to cancel that."
    if status == "draft":
        return "This application was not sent in yet. Delete the draft instead."
    if status not in WITHDRAWABLE_PERMIT_STATUSES:
        return f"This permit is {in_sentence('permit_status', status)}, so its application cannot be withdrawn. Contact City Hall if you need help."
    return ""


def why_not_cancel(state: str, day: date | None, today: date) -> str:
    """`state` is the `visit_state`, and `day` the date asked for or set, if any."""
    if state not in STATES_TO_COME:
        return f"This inspection is {in_sentence('inspection_result', state)}, so there is no visit to cancel."
    if day and day <= today:
        return "The day of this inspection has come, so you cannot cancel it here. Contact City Hall."
    return ""
