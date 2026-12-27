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

"""Motions and votes that cannot be right as recorded.

A motion needs more ayes than nays, so a tie does not pass. Some bodies need more than that for some
motions, so a result is never filled in or refused for failing.
"""
import re

from ...field_errors import field_error
from ...rows import Row
from .models import ItemPatch

_PASSED = re.compile(r"\s*(passed|approved|adopted|carried)\b", re.IGNORECASE)
_TALLY = re.compile(r"\s*(\d+)\s*[-–]\s*(\d+)")
SAME_PERSON = "The person who made the motion cannot also second it"
NOT_PASSED = "A motion passes only with more ayes than nays: a tie fails. Record another result, such as Failed"


_VOTES = {"aye": "Aye", "nay": "Nay", "abstain": "Abstain", "absent": "Absent"}


def roll_call_words(roll_call: object) -> str:
    """Who voted how, such as "Aye: Lee, Ito; Nay: Kim". Members with no recorded vote are left out."""
    entries = [e for e in roll_call if isinstance(e, dict) and e.get("member")] if isinstance(roll_call, list) else []
    voted = {label: [str(e["member"]) for e in entries if e.get("vote") == vote] for vote, label in _VOTES.items()}
    return "; ".join(f"{label}: {', '.join(members)}" for label, members in voted.items() if members)


def _count(body: ItemPatch, saved: Row) -> tuple[int, int] | None:
    """The ayes and nays as they will be saved: from the roll call, or else from the typed tally."""
    roll_call = saved["minutes_roll_call"] if body.minutes_roll_call is None else body.minutes_roll_call
    votes = [entry.get("vote") for entry in roll_call or []]
    if {"aye", "nay", "abstain"} & set(votes):
        return votes.count("aye"), votes.count("nay")
    tally = _TALLY.match(saved["minutes_vote"] if body.minutes_vote is None else body.minutes_vote)
    return (int(tally[1]), int(tally[2])) if tally else None


def require_sound_vote(body: ItemPatch, saved: Row) -> None:
    """Check what a change would leave on the item. A change that touches neither part is not checked."""
    if body.minutes_motion_by is not None or body.minutes_second_by is not None:
        mover, seconder = (
            " ".join((saved[name] if sent is None else sent).split()).casefold()
            for name, sent in (
                ("minutes_motion_by", body.minutes_motion_by), ("minutes_second_by", body.minutes_second_by),
            )
        )
        if mover and mover == seconder:
            raise field_error(SAME_PERSON, "minutes_second_by")
    if body.minutes_action is None and body.minutes_vote is None and body.minutes_roll_call is None:
        return
    if not _PASSED.match(saved["minutes_action"] if body.minutes_action is None else body.minutes_action):
        return
    count = _count(body, saved)
    if count and count[0] <= count[1]:
        raise field_error(NOT_PASSED, "minutes_action")
