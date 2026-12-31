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

"""What must be true of an inspection before its result is saved, and before its permit is closed."""

from fastapi import HTTPException

from ...saving.ask_first import ask_first
from ...values.field_errors import field_error
from ...db.rows import Row
from .certificate_rule import latest_inspections
from .inspection_checklists import inspects_permitted_work
from ...text.words import in_sentence, counted

# Put before what an applicant wrote, so that it is never taken for an inspector's words.
APPLICANT_NOTE = "From the applicant: "

# A permit revoked, closed or expired since may still get the result of a visit made while it was in force.
_ONCE_ISSUED = ("issued", "closed", "expired", "revoked")


def visits_cancelled(permit: dict) -> str:
    """The line of a question before a change that cancels every visit still to come, or ""."""
    visits = sum(1 for visit in permit["inspections"] if visit["result"] == "scheduled")
    return f"{counted(visits, 'inspection')} still to come will be cancelled." if visits else ""


def visit_state(visit: Row | dict) -> str:
    """What an inspection is now, in one word. Scheduled means that the city has agreed to a day."""
    if visit["result"] != "scheduled":
        return visit["result"]
    if visit["awaiting_confirmation"]:
        return "requested"
    return "scheduled" if visit["scheduled_date"] else "planned"


def state_words(visit: Row | dict) -> str:
    """The same, as lists and papers say it."""
    state = visit_state(visit)
    return {"requested": "requested, not confirmed", "planned": "planned, no date yet"}.get(state) or in_sentence("inspection_result", state)


# Visits still to be made, by `visit_state`.
STATES_TO_COME = ("requested", "planned", "scheduled")


def inspector_words(notes: str) -> str:
    """The notes without what the applicant wrote when asking for the visit, which is kept after the inspector's words."""
    return notes.split(APPLICANT_NOTE)[0].strip()


def require_reason(result: str, checklist: list[dict], notes: str) -> None:
    """A visit that did not pass says what must be corrected: in the notes, or by a checklist item marked Fail."""
    if result not in ("failed", "partial") or inspector_words(notes):
        return
    if not any(c.get("status") == "fail" for c in checklist):
        raise field_error("Write in the notes what must be corrected, or mark the checklist items that failed.", "notes")


def ask_about_open_items(inspection_type: str, result: str, checklist: list[dict]) -> None:
    """A visit passes with items nobody marked Pass or N/A only when the person says so."""
    if result != "passed" or not (unmarked := open_items(checklist)):
        return
    ask_first(
        "permits.open_items",
        f"Pass {inspection_type} with checklist items open?",
        because=f"{unmarked} of {len(checklist)} checklist items are not marked Pass or N/A.",
        button="Mark Passed Anyway",
        danger=True,
    )


def open_items(checklist: list[dict]) -> int:
    return sum(1 for c in checklist if c.get("status") not in ("pass", "na"))


def require_issued_for_pass(permit: dict, inspection_type: str, result: str) -> None:
    """Work cannot pass before a permit allows it. A visit to the site itself, such as a setback check, may come first."""
    if result != "passed" or permit["status"] in _ONCE_ISSUED or not inspects_permitted_work(inspection_type):
        return
    raise HTTPException(
        status_code=409,
        detail=f"This permit is not issued, so {inspection_type} cannot pass yet. Issue the permit first, "
        "then record the result.",
    )


_NOT_DONE = {
    "failed": "did not pass", "partial": "passed only in part", "scheduled": "has not been made yet",
    "cancelled": "was cancelled and not done again",
}


def closing_issues(inspections: list[dict]) -> list[str]:
    """What is unfinished about a permit's inspections, in sentences. A permit that never had one needs none."""
    latest = latest_inspections(inspections)
    if not latest:
        return []
    issues = [f"{i['inspection_type']} {_NOT_DONE[i['result']]}." for i in latest if i["result"] in _NOT_DONE]
    if not any("final" in i["inspection_type"].lower() for i in latest):
        issues.append("No final inspection is recorded.")
    return issues
