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

"""Whether a permit has a certificate of occupancy. The certificate routes and every permit sent to a screen ask here."""

from ....saving.ask_first import ask_first
from ....values.money import format_cents


def latest_inspections(inspections: list[dict]) -> list[dict]:
    """The latest inspection of each type. A cancelled one counts only when the type has no other: it was never done."""
    latest: dict[str, dict] = {}
    for idx, i in enumerate(inspections):
        kind = (i["inspection_type"] or "").strip().lower() or f"__row_{idx}"
        if i["result"] != "cancelled" or kind not in latest:
            latest[kind] = i
    return list(latest.values())


def missing_pass(inspections: list[dict]) -> str:
    """Why the inspections do not support a certificate, or ""."""
    results = {i["result"] for i in latest_inspections(inspections)}
    if "passed" not in results:
        return "At least one passed inspection is required before issuing Certificate of Occupancy / Completion."
    if results & {"failed", "scheduled", "partial"}:
        return "All active inspections must pass before issuing Certificate of Occupancy / Completion."
    if "cancelled" in results:
        return "An inspection was cancelled and not done again. It must pass before issuing Certificate of Occupancy / Completion."
    return ""


def has_certificate_status(status: str) -> bool:
    return status in ("issued", "closed")


def unpaid_costs(status: str, fee_summary: dict[str, int]) -> str:
    """Why consultant costs hold back the certificate of an open permit, or "". No reason goes past this: waive them instead.

    Closing already waits for them, so the certificate of a closed permit is not taken back for an invoice that comes late.
    """
    due = fee_summary["escrow_shortfall_due_cents"]
    if status != "issued" or due <= 0:
        return ""
    return f"Consultant costs of {format_cents(due)} are unpaid. The certificate is available once they are paid."


def certificate_state(
    status: str, inspections: list[dict], override_at: object, fee_summary: dict[str, int], *, inspections_on: bool,
) -> str:
    """What the screens may offer. "passed": the inspections support it. "override": staff issued it with a reason.
    "needs_reason": staff can issue it with a reason, and until then nobody can open it. "costs_unpaid": the inspections
    are settled, and consultant costs are not. "": there is none."""
    if not inspections_on or not has_certificate_status(status):
        return ""
    state = "override" if override_at else "needs_reason"
    if not missing_pass(inspections):
        state = "passed"
    return "costs_unpaid" if state != "needs_reason" and unpaid_costs(status, fee_summary) else state


def ask_to_issue_certificate(what: str, because: list[str]) -> str:
    """The reason for a certificate that the inspections do not support. The paper says that they do not."""
    return ask_first(
        "permits.certificate", f"Issue the certificate for {what} anyway?",
        because=[*because, "The certificate will say that it was issued without a pass. Your name and reason go in the audit log."],
        button="Issue Certificate", danger=True, reason="Reason for issuing it",
    )
