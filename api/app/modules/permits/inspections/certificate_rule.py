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


def certificate_state(status: str, inspections: list[dict], override_at: object, *, inspections_on: bool) -> str:
    """What the screens may offer. "passed": the inspections support it. "override": staff issued it with a reason.
    "needs_reason": staff can issue it with a reason, and until then nobody can open it. "": there is none."""
    if not inspections_on or not has_certificate_status(status):
        return ""
    if not missing_pass(inspections):
        return "passed"
    return "override" if override_at else "needs_reason"


def ask_to_issue_certificate(what: str, because: list[str]) -> str:
    """The reason for a certificate that the inspections do not support. The paper says that they do not."""
    return ask_first(
        "permits.certificate", f"Issue the certificate for {what} anyway?",
        because=[*because, "The certificate will say that it was issued without a pass. Your name and reason go in the audit log."],
        button="Issue Certificate", danger=True, reason="Reason for issuing it",
    )
