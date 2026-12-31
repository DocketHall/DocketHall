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

"""Which status a permit may go to from the one it has. `changes.move_permit` asks this before every change.

What a change needs besides, such as a reason or a fee that is paid, is asked by whoever makes it.
"""
from fastapi import HTTPException

from ....text.words import in_sentence

# A permit that was sent in. Staff may set any of these back, because they correct mistakes that way.
_SENT_IN = frozenset({"submitted", "under_review", "needs_info", "approved", "issued", "closed", "denied", "withdrawn"})

MAY_BECOME: dict[str, frozenset[str]] = {
    # Sent in by its applicant. A renewal that was only begun is denied when its license is revoked.
    "draft": frozenset({"submitted", "denied"}),
    "submitted": _SENT_IN | {"revoked"},
    "under_review": _SENT_IN | {"revoked"},
    "needs_info": _SENT_IN | {"revoked"},
    "approved": _SENT_IN | {"revoked"},
    "issued": _SENT_IN | {"revoked"},
    "closed": _SENT_IN | {"revoked"},
    "withdrawn": _SENT_IN | {"revoked"},
    # Nothing is left to withdraw, and the denial and its reason stay on record.
    "denied": (_SENT_IN - {"withdrawn"}) | {"revoked"},
    # Reinstated: back to what it was.
    "revoked": frozenset({"approved", "issued"}),
    # Only permits from past records have these.
    "expired": _SENT_IN | {"revoked"},
    "cancelled": _SENT_IN | {"revoked"},
}


def refuse_change(before: str, after: str) -> None:
    """Raise 409 when a permit with the status `before` cannot become `after`."""
    if after in MAY_BECOME[before]:
        return
    if (before, after) == ("denied", "withdrawn"):
        detail = "This application was denied, so there is nothing left to withdraw. The denial and its reason stay on record."
    elif before == "revoked":
        detail = "This permit is revoked. Its status changes only when it is reinstated, with a reason."
    elif before == "draft":
        detail = "The applicant has not submitted this application yet."
    else:
        detail = f"This permit is {in_sentence('permit_status', before)}, so it cannot become {in_sentence('permit_status', after)}."
    raise HTTPException(status_code=409, detail=detail)


def refuse_change_by_staff(before: str, after: str) -> None:
    """The same for a status that staff choose. A revoked permit is reinstated on its own, and a draft waits for its applicant."""
    refuse_change(before, "draft" if before in ("draft", "revoked") else after)
