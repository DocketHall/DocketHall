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

`holding_back` is the only list. Staff are asked about it, automatic issue on payment waits for it, and no screen
repeats it.
"""

from fastapi import HTTPException

from ...ask_first import ask_first
from ...audit import record_audit
from ...money import format_cents
from ...rows import Conn
from .activity import log_activity
from .contractors import check_contractor_compliance
from .workflow import open_review_steps
from ...words import words_for


def _documents(permit: dict) -> list[str]:
    missing = ", ".join(permit["missing_documents"])
    return [f"Required documents are missing: {missing}."] if missing else []


def _review(permit: dict) -> list[str]:
    steps = ", ".join(s["step_name"] + (f" ({s['assigned_to']})" if s["assigned_to"] else "") for s in open_review_steps(permit))
    return [f"Review is not finished: {steps}."] if steps else []


def _prerequisites(permit: dict) -> list[str]:
    numbers = ", ".join(p["permit_number"] for p in permit["unmet_prerequisites"])
    return [f"A permit that must come first is not approved: {numbers}."] if numbers else []


def _escrow(permit: dict) -> list[str]:
    due = permit["fee_summary"]["escrow_due_cents"]
    return [f"An escrow deposit of {format_cents(due)} has not been received."] if due > 0 else []


def _contractor(conn: Conn, permit: dict) -> list[str]:
    check = check_contractor_compliance(conn, permit["contractor_license"], contractor_id=permit["contractor_id"])
    failed = check["matched"] and not check["compliant"]
    return [f"The contractor fails the compliance check: {'; '.join(check['issues'])}."] if failed else []


def _balance(permit: dict) -> list[str]:
    summary = permit["fee_summary"]
    # A denied permit's unpaid fees are due again once it is closed instead.
    due = summary["balance_due_cents"] + summary["not_collected_cents"]
    bill = permit["fee_on_bill"]
    return [f"A balance of {format_cents(due)} is unpaid."] * (due > 0) + ([bill["text"]] if bill and bill["owed_cents"] else [])


def holding_back(conn: Conn, permit: dict, new_status: str) -> list[str]:
    """Everything that stands in the way of `new_status`, in sentences. Nothing holds back the other statuses."""
    if new_status == "closed":
        return _balance(permit) + permit["closing_inspection_issues"]
    if new_status not in ("approved", "issued"):
        return []
    held = _documents(permit) + _review(permit)
    if new_status == "issued":
        held += _prerequisites(permit) + _escrow(permit) + _contractor(conn, permit)
        # An unpaid fee alone does not hold a permit: the applicant is told of it when the permit is issued.
        held += _balance(permit) if held else []
    return held


def unfinished_business(permit: dict) -> list[str]:
    """What a certificate does not wait for, but staff should know before they give one out."""
    return _documents(permit) + _balance(permit)


_VERBS = {"approved": "Approve", "issued": "Issue", "closed": "Close"}


def ask_to_go_past(conn: Conn, permit: dict, new_status: str, username: str) -> None:
    """Refuse the change until staff give a reason for going past what holds it, and keep that reason in both logs."""
    if new_status == "closed" and permit["requires_as_built"] and permit["as_built_status"] != "approved":
        raise HTTPException(status_code=400, detail="Waiting on approved As-Built drawing.")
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
