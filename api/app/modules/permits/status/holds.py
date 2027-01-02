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

"""What stands between a permit and being approved, issued or closed, and going past it with a written reason.

`_holds` is the only list. Staff see it on the permit (`what_is_left`) and are asked about it, automatic issue on
payment waits for it, and no screen makes its own.
"""

from dataclasses import dataclass


from ....refusals import Refusal
from ....registry import is_feature_enabled
from ....saving.ask_first import ask_first
from ....audit import record_audit
from ....values.money import format_cents
from ....db.rows import Conn
from ..activity import log_activity
from ..contractors.licenses import check_contractor_compliance
from ..review.workflow import OPEN_STEP_STATUSES, open_review_steps
from ....text.words import words_for

AS_BUILT_NEEDED = "Waiting on approved As-Built drawing."


@dataclass(frozen=True)
class Hold:
    """One thing in the way, in a sentence, and the tab of the permit where it is settled."""

    text: str
    tab: str


def _documents(permit: dict) -> list[Hold]:
    missing = ", ".join(permit["missing_documents"])
    return [Hold(f"Required documents are missing: {missing}.", "documents")] if missing else []


def _review(permit: dict) -> list[Hold]:
    steps = ", ".join(s["step_name"] + (f" ({s['assigned_to']})" if s["assigned_to"] else "") for s in open_review_steps(permit))
    return [Hold(f"Review is not finished: {steps}.", "workflow")] if steps else []


def _prerequisites(permit: dict) -> list[Hold]:
    numbers = ", ".join(p["permit_number"] for p in permit["unmet_prerequisites"])
    return [Hold(f"A permit that must come first is not approved: {numbers}.", "overview")] if numbers else []


def _agencies(permit: dict) -> list[Hold]:
    names = ", ".join(permit["outstanding_agencies"])
    return [Hold(f"Approvals of other agencies have not been received: {names}.", "approvals")] if names else []


def _conditions(unmet: list[str]) -> list[Hold]:
    return [Hold(f"Conditions are not met: {'; '.join(unmet)}.", "approvals")] if unmet else []


def _escrow(permit: dict) -> list[Hold]:
    due = permit["fee_summary"]["escrow_due_cents"]
    return [Hold(f"An escrow deposit of {format_cents(due)} has not been received.", "fees")] if due > 0 else []


def _contractor(conn: Conn, permit: dict) -> list[Hold]:
    check = check_contractor_compliance(conn, permit["contractor_license"], contractor_id=permit["contractor_id"])
    failed = check["matched"] and not check["compliant"]
    if failed:
        return [Hold(f"The contractor fails the compliance check: {'; '.join(check['issues'])}.", "overview")]
    # Without the registry nobody could register.
    if permit["contractor_registration"] != "required" or permit["contractor_standing"] != "not_registered" or not is_feature_enabled("permits", "contractors"):
        return []
    name = permit["contractor_name"] or permit["contractor_license"]
    return [Hold(f"The contractor is not registered with the city: {name}." if name else "No contractor is named.", "overview")]


def _balance(permit: dict) -> list[Hold]:
    summary = permit["fee_summary"]
    # A denied permit's unpaid fees are due again once it is closed instead.
    due = summary["balance_due_cents"] + summary["not_collected_cents"]
    costs, bill = summary["escrow_shortfall_due_cents"], permit["fee_on_bill"]
    of_it = f", of which {format_cents(costs)} is consultant costs that the escrow does not cover" if costs else ""
    return (
        [Hold(f"A balance of {format_cents(due)} is unpaid{of_it}.", "fees")] * (due > 0)
        + ([Hold(bill["text"], "fees")] if bill and bill["owed_cents"] else [])
    )


def _as_built(permit: dict) -> list[Hold]:
    if not permit["requires_as_built"] or permit["as_built_status"] == "approved":
        return []
    return [Hold(AS_BUILT_NEEDED, "documents")]


def _as_built_decision(permit: dict) -> list[Hold]:
    return [Hold("It is not decided whether the project needs an as-built drawing.", "approvals")] if permit["as_built_undecided"] else []


def _holds(conn: Conn, permit: dict, new_status: str) -> list[Hold]:
    if new_status == "closed":
        return _balance(permit) + _conditions(permit["conditions_before_closing"]) + _as_built_decision(permit) + [Hold(issue, "inspections") for issue in permit["closing_inspection_issues"]]
    if new_status not in ("approved", "issued"):
        return []
    held = _documents(permit) + _review(permit)
    if new_status == "issued":
        held += _prerequisites(permit) + _agencies(permit) + _conditions(permit["conditions_before_issue"]) + _as_built_decision(permit) + _escrow(permit) + _contractor(conn, permit)
        # An unpaid fee alone does not hold a permit: the applicant is told of it when the permit is issued.
        held += _balance(permit) if held else []
    return held


def holding_back(conn: Conn, permit: dict, new_status: str) -> list[str]:
    """Everything that stands in the way of `new_status`, in sentences. Nothing holds back the other statuses."""
    return [hold.text for hold in _holds(conn, permit, new_status)]


# The status that staff move a permit to next.
_NEXT_STATUS = {"submitted": "approved", "under_review": "approved", "needs_info": "approved", "approved": "issued", "issued": "closed"}


def what_is_left(conn: Conn, permit: dict) -> dict:
    """The next status of a permit, and everything that stands before it, each with where it is settled.

    For the screen, before anybody presses the button; `ask_to_go_past` asks about the same things after.
    """
    target = _NEXT_STATUS.get(permit["status"], "")
    # A license is not closed when the work is done: it runs out.
    if target == "closed" and permit["permit_kind"] == "annual_license":
        target = ""
    held = _holds(conn, permit, target) + (_as_built(permit) if target == "closed" else [])
    if target == "approved" and sum(s["status"] in OPEN_STEP_STATUSES for s in permit["workflow_steps"]) == 1:
        # Approving finishes the last step (`approves_step`), so that step is not in the way.
        held = [hold for hold in held if hold not in _review(permit)]
    return {"target": target, "left": [{"text": hold.text, "tab": hold.tab} for hold in held]}


def unfinished_business(permit: dict) -> list[str]:
    """What a certificate does not wait for, but staff should know before they give one out."""
    return [hold.text for hold in _documents(permit) + _balance(permit) + _conditions(permit["conditions_before_closing"])]


_VERBS = {"approved": "Approve", "issued": "Issue", "closed": "Close"}


def ask_to_go_past(conn: Conn, permit: dict, new_status: str, username: str) -> None:
    """Refuse the change until staff give a reason for going past what holds it, and keep that reason in both logs."""
    if new_status == "closed" and _as_built(permit):
        raise Refusal(AS_BUILT_NEEDED)
    held = holding_back(conn, permit, new_status)
    if not held:
        return
    verb, number = _VERBS[new_status], permit["permit_number"]
    reason = ask_first(
        "permits.go_past", f"{verb} permit {number} anyway?", because=held,
        button=f"{verb} Anyway", danger=True, reason="Reason (staff can read it, the applicant cannot)",
    )
    past = " ".join(held)
    record_audit(
        username, "permits.override", "permits", str(permit["id"]),
        f"{words_for('permit_status', new_status)} {number} although: {past} Reason: {reason}", conn=conn,
    )
    log_activity(conn, permit["id"], f"{words_for('permit_status', new_status)} With Override", username, f"{reason} (Overrode: {past})")
