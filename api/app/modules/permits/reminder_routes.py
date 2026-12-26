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

"""Reminder email to contractors and to the agents of compliance programs."""
from fastapi import APIRouter, Depends, HTTPException
from psycopg import sql

from ... import rate_limit, tenancy
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...db import pool
from ...mail import send_direct_email
from .compliance_rows import row_to_comp_program
from .contractors import _CONTRACTOR_COLS, row_to_contractor
from .licensing_staff import require_licensing_staff
from .queries import _COMP_COLS
from ...dates import in_words

router = APIRouter()


def _contractors_to_remind() -> list[dict]:
    """Contractors whose license, insurance or bond is expired or expires within 30 days, or who have no insurance on record.

    A registration that waits for review is left out: nobody at the city has looked at it yet.
    So is a revoked one: sending documents would not restore it.
    """
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE status NOT IN ('pending', 'revoked')").format(sql.SQL(_CONTRACTOR_COLS))
        ).fetchall()
        today = city_today(conn)
    return [c for c in (row_to_contractor(r, today) for r in rows) if not c["compliant"] or c["expiring_soon"]]


def _programs_to_remind() -> list[dict]:
    """Programs with an inspection, or a reinspection after a failed one, that is overdue or due within 30 days."""
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE status IN ('active', 'non_compliant')").format(
                sql.SQL(_COMP_COLS)
            )
        ).fetchall()
        today = city_today(conn)
    return [
        p for p in (row_to_comp_program(r, today) for r in rows)
        if p["days_until_due"] is not None and p["days_until_due"] <= 30
    ]


def _counted(emails: list[str]) -> dict:
    """How many reminders would go out, and how many are due but have no address, for staff to see before they send."""
    with_address = sum(1 for email in emails if email.strip())
    return {"to_email": with_address, "without_email": len(emails) - with_address}


@router.get("/contractors/reminders-due")
def count_contractor_reminders(_: dict = Depends(require_licensing_staff)):
    return _counted([c["email"] or "" for c in _contractors_to_remind()])


@router.get("/compliance-programs/reminders-due")
def count_compliance_reminders(_: dict = Depends(require_licensing_staff)):
    return _counted([p["local_agent_email"] or "" for p in _programs_to_remind()])


@router.post("/contractors/send-reminders")
def send_contractor_renewal_reminders(
    user: dict = Depends(require_licensing_staff),
):
    """Send renewal reminder emails to the contractors that `_contractors_to_remind` names."""
    require_not_demo_mode("Sending contractor renewal reminders")

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_contractor_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Contractor renewal reminders were recently sent. Please wait a few minutes before retrying.",
            )
    sent: list[str] = []
    skipped = 0
    unsent = 0
    for c in _contractors_to_remind():
        email = (c.get("email") or "").strip()
        if not email:
            skipped += 1
            continue
        issues_txt = "; ".join(c["compliance_issues"]) if c["compliance_issues"] else "Credential expiring within 30 days"
        queued = send_direct_email(
            [email],
            f"[DocketHall] Contractor License / COI Renewal Reminder ({c['license_number']})",
            f"Hello {c['contact_name'] or c['business_name']},\n\n"
            f"Our municipal licensing records show a missing, expired or soon to expire credential for {c['business_name']} ({c['license_number']}):\n"
            f"- Status: {issues_txt}\n"
            f"- License Expiration: {in_words(c['license_expires_at']) or '—'}\n"
            f"- Insurance Expiration: {in_words(c['insurance_expires_at']) or '—'}\n\n"
            "Please submit updated documentation to City Hall to maintain permit eligibility.",
            link_path="/app/my-account/contractor",
        )
        if queued:
            sent.append(email)
        else:
            unsent += 1
    record_audit(user["username"], "permits.contractor_reminders", "contractor_licenses", "bulk", f"Sent {len(sent)} contractor reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "unsent_count": unsent, "recipients": sent}


@router.post("/compliance-programs/send-reminders")
def send_compliance_program_reminders(
    user: dict = Depends(require_licensing_staff),
):
    """Remind agents of inspections, and of reinspections after a failed one, that are overdue or due within 30 days."""
    require_not_demo_mode("Sending compliance program reminders")

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_compliance_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Compliance program reminders were recently sent. Please wait a few minutes before retrying.",
            )
    sent: list[str] = []
    skipped = 0
    unsent = 0
    for p in _programs_to_remind():
        kind = "reinspection" if p["status"] == "non_compliant" else "inspection"
        email = (p.get("local_agent_email") or "").strip()
        if not email:
            skipped += 1
            continue
        queued = send_direct_email(
            [email],
            f"[DocketHall] {p['program_type']} {kind.capitalize()} Due — {p['property_address']}",
            f"Hello {p['local_agent_name'] or p['owner_name'] or 'Property Representative'},\n\n"
            f"This is a reminder that your {p['program_type']} compliance {kind} for {p['property_address']} "
            f"is {'overdue' if p['days_until_due'] < 0 else 'due soon'} (Due Date: {in_words(p['next_inspection_date']) or 'not set'}).\n\n"
            f"Please contact City Hall to schedule your {kind}.",
            link_path="/directory",
        )
        if queued:
            sent.append(email)
        else:
            unsent += 1
    record_audit(user["username"], "permits.compliance_reminders", "recurring_compliance_programs", "bulk", f"Sent {len(sent)} compliance reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "unsent_count": unsent, "recipients": sent}
