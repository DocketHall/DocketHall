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

"""Telling a customer that a bill has been issued to them."""
"""What an applicant is told about each status of a permit: a headline, a plain sentence and what to do next."""

from ....values.dates import shown_date
from ....values.money import format_cents
from ..inspections.certificate_rule import latest_inspections
from ..schema import REVIEW_PERMIT_STATUSES

_NOTHING_TO_DO = "You do not need to do anything now. We will email you when its status changes."
_ASK = "Contact City Hall if you have questions."

# status: (headline, what follows "Your permit application PRM-1 (1 Main St)", what to do next)
_NEWS = {
    "draft": ("Not Sent In", "is a draft again.", "Open it under My Permits, finish it and submit it."),
    "submitted": ("Waiting for Review", "is waiting for review.", _NOTHING_TO_DO),
    "under_review": ("Under Review", "is being reviewed by city staff.", _NOTHING_TO_DO),
    "needs_info": (
        "Changes Needed", "needs changes before the city can continue.",
        "Open the application under My Permits to correct it, add documents and send it back.",
    ),
    "approved": ("Approved", "was approved.", "The permit is not issued yet. We will email you when it is."),
    "issued": ("Issued", "was approved, and the permit is issued.", ""),  # the lines about an issued permit follow
    "denied": ("Denied", "was denied.", _ASK),
    "closed": ("Closed", "is closed.", f"You do not need to do anything more. {_ASK}"),
    "withdrawn": ("Withdrawn", "was withdrawn, and the city will not review it.", "To go ahead later, submit a new application."),
    "revoked": ("Revoked", "was approved before, but the city has revoked the permit.", _ASK),
    "expired": ("Expired", "has expired.", _ASK),
    "cancelled": ("Cancelled", "was cancelled.", _ASK),
}


def status_news(status: str, previous: str, which: str, step: str = "") -> tuple[str, str, str]:
    """The headline, what happened and what to do next. `which` is the permit's number and address.

    `step` is the review step that asked for changes, if one did.
    """
    headline, happened, next_step = _NEWS[status]
    if previous == "revoked":
        return "Reinstated", f"The city has withdrawn the revocation of your permit {which}. It is {status} again.", next_step
    if step:
        return "Revisions Required", f"Your permit application {which} requires revisions on step '{step}' before review can continue.", next_step
    return headline, f"Your permit application {which} {happened}", next_step


def _city_has_until(clock: dict) -> str:
    """Said only once staff have found the application complete: until then the day can still change."""
    if not clock["started"] or clock["counted_from"] != "complete" or clock["urgency"] not in ("ok", "warning"):
        return ""
    return f" The city has until {shown_date(clock['deadline_date'])} to decide."


def _ask_agencies(permit: dict) -> str:
    names = ", ".join(permit["outstanding_agencies"])
    return f"Get the approval of these agencies and send it to the city: {names}." if names else ""


def _before_issue(permit: dict) -> list[str]:
    conditions = "; ".join(permit["conditions_before_issue"])
    return [step for step in (_ask_agencies(permit), f"Meet these conditions: {conditions}." if conditions else "") if step]


def _while_reviewed(permit: dict) -> str:
    if missing := ", ".join(permit["missing_documents"]):
        return f"Add these on the Documents tab: {missing}. The city needs them to decide. {' '.join(_before_issue(permit))}".strip()
    if steps := _before_issue(permit):
        return f"{' '.join(steps)} The permit cannot be issued before that.{_city_has_until(permit['statutory_clock'])}"
    return _NOTHING_TO_DO + _city_has_until(permit["statutory_clock"])


def _once_approved(permit: dict) -> str:
    summary = permit["fee_summary"]
    due = summary["balance_due_cents"] + summary["escrow_due_cents"]
    steps = _before_issue(permit) + ([f"Pay the {format_cents(due)} that is due."] if due > 0 else [])
    return " ".join([*steps, "The city then issues your permit."]) if steps else _NEWS["approved"][2]


def _pay_costs(permit: dict) -> str:
    """Consultant costs above the escrow are billed after the permit is issued, so the applicant is not waiting for them."""
    summary = permit["fee_summary"]
    return f"Pay the {format_cents(summary['balance_due_cents'])} that is due." if summary["escrow_shortfall_due_cents"] > 0 else ""


def _once_issued(permit: dict, inspections_on: bool) -> str:
    pay = _pay_costs(permit)
    if permit["permit_kind"] == "annual_license":
        return pay or "You do not need to do anything now."
    return f"{pay} {_work_left(permit, inspections_on)}".strip()


def _work_left(permit: dict, inspections_on: bool) -> str:
    if permit["requires_as_built"] and permit["as_built_status"] in ("pending_submission", "revision_requested"):
        return "When the work is done, add your as-built drawing on the Documents tab. The city needs it to close the permit."
    if not inspections_on:
        return "You can do the work. The city closes the permit when it is done."
    latest = latest_inspections(permit["inspections"])
    if any(visit["result"] in ("failed", "partial") for visit in latest):
        return "An inspection did not pass. Make the corrections, then ask for a new one on the Inspections tab."
    if any(visit["result"] == "scheduled" for visit in latest):
        return "An inspection is still to be made. Its day is on the Inspections tab."
    if permit["certificate_of_occupancy"] == "costs_unpaid":
        return "The city then closes the permit."  # follows what there is to pay
    if latest and permit["certificate_of_occupancy"] == "passed":
        return "Every inspection has passed. The city closes the permit."
    return "Do the work, and ask for its inspections on the Inspections tab."


def what_next(permit: dict, inspections_on: bool) -> str:
    """What the applicant does next, for the permit's own page. The emails say the same about a status that just changed."""
    status = permit["status"]
    if status in REVIEW_PERMIT_STATUSES:
        return _while_reviewed(permit)
    if status == "approved":
        return _once_approved(permit)
    if status == "issued":
        conditions = "; ".join(permit["conditions_before_closing"]) if permit["permit_kind"] != "annual_license" else ""
        more = f" Before the city closes the permit, meet these conditions: {conditions}." if conditions else ""
        return _once_issued(permit, inspections_on) + more
    return _NEWS[status][2]
