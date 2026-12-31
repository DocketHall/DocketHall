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

"""What else changes when a case gets a new status, whichever screen gives it: its stage, when it closed, how it ended."""
from typing import Any

from ...db.rows import Row
from ...text.words import in_sentence
from .queries import now_unless_set

CLOSED = frozenset({"resolved", "dismissed"})

Changes = dict[str, Any]


def _stage_after(status: str, stage: str) -> str:
    """The enforcement stage that goes with a new status: the two never say different things."""
    if status in CLOSED:
        return "closed"
    if status == "notice_of_violation" and stage in ("intake", "courtesy_warning", "closed"):
        return "formal_nov"
    return "intake" if stage == "closed" else stage


def reopens(prev: Row, status: str) -> bool:
    return prev["status"] in CLOSED and status not in CLOSED


def status_changes(prev: Row, status: str) -> Changes:
    """The columns to save with a status. `prev` is the case before, as `queries.lock_before_change` reads it.

    Opening a closed case again clears how it ended, which is no longer true and which the public log shows. The
    history keeps the old resolution; see ``reopening_note``.
    """
    changes: Changes = {"status": status}
    if status != prev["status"]:
        changes["enforcement_stage"] = _stage_after(status, prev["enforcement_stage"])
    if status in CLOSED:
        changes["resolved_at"] = now_unless_set("resolved_at")
    elif reopens(prev, status):
        changes |= {"final_resolution": "", "resolved_at": None}
    return changes


def reopening_note(prev: Row) -> str:
    """For the public history, which showed the resolution while the case was closed."""
    was = (prev["final_resolution"] or "").strip()
    return f"Case reopened. It was {in_sentence('complaint_status', prev['status'])} before" + (f": {was}" if was else "")
