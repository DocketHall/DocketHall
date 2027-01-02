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

"""What an ordinance still needs: readings, a hearing with enough notice, a vote, publication, and its place in the city code.

Everything is worked out from the dates that staff enter and the votes in the minutes, so no status can contradict them.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from ...text.words import counted
from ...values.dates import day_text, in_words


def hearing_notice_due(hearing_on: date | None, notice_days: int) -> date | None:
    """The last day the newspaper can print the notice. None without a hearing, or when the city gives no such notice."""
    return hearing_on - timedelta(days=notice_days) if hearing_on and notice_days > 0 else None


def hearing_notice_problem(hearing_on: date | None, notice_on: date | None, notice_days: int, today: date) -> str:
    """Why a hearing does not have the notice it needs, or ""."""
    due = hearing_notice_due(hearing_on, notice_days)
    if not due or not hearing_on:
        return ""
    if notice_on and notice_on > due:
        given = (hearing_on - notice_on).days
        told = f"{counted(given, 'day')} before the hearing" if given > 0 else "too late for the hearing"
        return f"The hearing notice was published {told} on {in_words(hearing_on)}. The city gives {counted(notice_days, 'day')}."
    if not notice_on and today > due:
        return (
            f"No hearing notice is recorded. It had to be published by {in_words(due)} for the hearing on {in_words(hearing_on)}."
        )
    return ""


def steps(o: Mapping[str, Any], notice_days: int, today: date, code_days: int = 0) -> list[dict]:
    """What has to happen, in order. A step that does not apply to this ordinance is left out.

    The city code follows within `code_days` of the adoption. 0: the city has no such rule.
    """
    effective_on = o.get("effective_on")
    in_effect = effective_on if effective_on and effective_on <= today else None
    code_due = o["adopted_on"] + timedelta(days=code_days) if o["adopted_on"] and code_days > 0 else None
    notice_due = hearing_notice_due(o["hearing_on"], notice_days)
    held = o["hearing_on"] if o["hearing_on"] and o["hearing_on"] <= today else None
    wanted = (
        (o["first_reading_on"], "First reading", o["first_reading_on"], None),
        (notice_due, "Publish the hearing notice", o["hearing_notice_on"], notice_due),
        (notice_due, "File the proof of the hearing notice", o["hearing_proof_on"], None),
        (o["hearing_on"], "Hold the public hearing", held, o["hearing_on"]),
        (True, "Adopt the ordinance", o["adopted_on"], None),
        (o["publish_as"] == "summary", "Approve publishing a summary", o["summary_approved_on"], None),
        (True, "Publish the summary" if o["publish_as"] == "summary" else "Publish the ordinance", o["published_on"], None),
        (True, "File the proof of publication", o["publication_proof_on"], None),
        (effective_on, "Take effect", in_effect, effective_on),
        (o["code_section"], "Update the city code", o["code_updated_on"], code_due),
    )
    return [
        {"label": label, "done_on": day_text(done), "due_on": day_text(due), "late": bool(due and not done and due < today)}
        for applies, label, done, due in wanted if applies
    ]


def problems(o: Mapping[str, Any], passed_on: list[date], notice_days: int, today: date) -> list[str]:
    """What does not fit together. `passed_on` are the meetings whose minutes record that it passed."""
    if o["outcome"]:
        return []
    votes = [day for day in passed_on if day != o["first_reading_on"]]
    days = " and ".join(in_words(day) for day in votes)
    found = [hearing_notice_problem(o["hearing_on"], o["hearing_notice_on"], notice_days, today)]
    if votes and not o["adopted_on"]:
        found.append(f"The minutes record a passing vote on {days}. Enter the day it was adopted.")
    elif votes and o["adopted_on"] not in votes:
        found.append(f"It is entered as adopted on {in_words(o['adopted_on'])}, but the minutes record the passing vote on {days}.")
    effective_on, published_on = o.get("effective_on"), o.get("published_on")
    if effective_on and o["adopted_on"] and effective_on <= today and not published_on:
        found.append(f"It was to take effect on {in_words(effective_on)}, but no publication is recorded.")
    elif effective_on and published_on and published_on > effective_on:
        found.append(f"It was published on {in_words(published_on)}, after the day it was to take effect, {in_words(effective_on)}.")
    return [problem for problem in found if problem]
