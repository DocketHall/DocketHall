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

A motion needs more ayes than nays, so a tie does not pass. The clerk can say that one needs more, such as four-fifths of
all members. Nobody is refused for recording that a motion failed.
"""
import re
from collections.abc import Callable
from typing import Any

from ...values.field_errors import field_error
from ...db.rows import Row
from ...text.words import counted, in_sentence
from .models import VOTES, VotePatch

# Both read text from `_plain`, so no pattern has to try many ways to skip spaces.
_PASSED = re.compile(r"(passed|approved|adopted|carried)\b", re.IGNORECASE)
_TALLY = re.compile(r"(\d{1,4}) ?[-–] ?(\d{1,4})")
SAME_PERSON = "The person who made the motion cannot also second it"
NOT_PASSED = "A motion passes only with more ayes than nays: a tie fails. Record another result, such as Failed"


def roll_call_words(roll_call: object) -> str:
    """Who voted how, such as "Aye: Lee, Ito; Nay: Kim". Members with no recorded vote are left out."""
    entries = [e for e in roll_call if isinstance(e, dict) and e.get("member")] if isinstance(roll_call, list) else []
    voted = {label: [str(e["member"]) for e in entries if e.get("vote") == vote] for vote, label in VOTES.items()}
    return "; ".join(f"{label}: {', '.join(members)}" for label, members in voted.items() if members)


# The share of the ayes that each needs, and whether it is a share of all members or of those who voted aye or nay.
_SHARES = {
    "two_thirds_voting": (2, 3, False),
    "two_thirds_members": (2, 3, True),
    "three_fourths_members": (3, 4, True),
    "four_fifths_members": (4, 5, True),
}


def _plain(text: str) -> str:
    """With one space between words, and none around them."""
    return " ".join(text.split())


def _now(body: VotePatch, saved: Row | dict, name: str) -> Any:
    """A field as it will be saved."""
    sent = getattr(body, name)
    return sent if sent is not None else saved[name] if saved else ""


def _count(body: VotePatch, saved: Row | dict) -> tuple[int, int, int] | None:
    """The ayes, the nays, and everyone named, as they will be saved: from the roll call, or else from the typed tally."""
    votes = [entry.get("vote") for entry in _now(body, saved, "minutes_roll_call") or []]
    if {"aye", "nay", "abstain"} & set(votes):
        return votes.count("aye"), votes.count("nay"), len(votes)
    tally = _TALLY.match(_plain(_now(body, saved, "minutes_vote")))
    return (int(tally[1]), int(tally[2]), int(tally[1]) + int(tally[2])) if tally else None


def ayes_needed(needed: str, voting: int, members: int) -> int:
    """The fewest ayes that pass a motion, apart from the rule that there are more ayes than nays."""
    if needed == "majority_members":
        return members // 2 + 1
    if needed not in _SHARES:
        return 1
    part, whole, of_all = _SHARES[needed]
    return -(-(members if of_all else voting) * part // whole)


def require_sound_vote(body: VotePatch, saved: Row | dict, seats: Callable[[], int]) -> None:
    """Check what a change would leave on a motion. A change that touches neither part is not checked.

    `saved` is empty for a new motion. `seats` counts the members the city has listed on the body. Where there are none,
    or more people voted, everyone who is named counts as a member.
    """
    if body.minutes_motion_by is not None or body.minutes_second_by is not None:
        mover, seconder = (_plain(_now(body, saved, name)).casefold() for name in ("minutes_motion_by", "minutes_second_by"))
        if mover and mover == seconder:
            raise field_error(SAME_PERSON, "minutes_second_by")
    if all(part is None for part in (body.minutes_action, body.minutes_vote, body.minutes_roll_call, body.minutes_vote_needed)):
        return
    if not _PASSED.match(_plain(_now(body, saved, "minutes_action"))) or not (count := _count(body, saved)):
        return
    ayes, nays, named = count
    if ayes <= nays:
        raise field_error(NOT_PASSED, "minutes_action")
    needed = _now(body, saved, "minutes_vote_needed")
    least = ayes_needed(needed, ayes + nays, max(seats(), named)) if needed else 0
    if ayes < least:
        raise field_error(
            f"This motion needs {in_sentence('vote_needed', needed)}: {counted(least, 'aye')}. It has {ayes}. "
            "Record another result, such as Failed", "minutes_action",
        )
