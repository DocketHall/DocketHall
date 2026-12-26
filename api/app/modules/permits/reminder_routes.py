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
from fastapi import APIRouter, Depends, HTTPException, Request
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

@router.post("/contractors/send-reminders")
def send_contractor_renewal_reminders(
    request: Request,
    user: dict = Depends(require_licensing_staff),
):
    """Send renewal reminder emails to contractors whose license, insurance or bond is expired or expires within 30 days, or who have no insurance on record.

    A registration that waits for review gets none: nobody at the city has looked at it yet.
    A revoked one gets none either: sending documents would not restore it.
    """
    require_not_demo_mode("Sending contractor renewal reminders")

    if rate_limit.is_rate_limiting_enabled():
        tenant = (tenancy.get_current_tenant_slug() or "default").lower().strip()
        allowed, _, _ = rate_limit.rate_limiter.check("permits_contractor_reminders", tenant, 1, 300)
        if not allowed:
            raise HTTPException(
                status_code=429,
                detail="Contractor renewal reminders were recently sent. Please wait a few minutes before retrying.",
            )
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM contractor_licenses WHERE status NOT IN ('pending', 'revoked')").format(sql.SQL(_CONTRACTOR_COLS))
        ).fetchall()
    today = city_today()
    ctrs = [row_to_contractor(r, today) for r in rows]
    sent: list[str] = []
    skipped = 0
    unsent = 0
    for c in ctrs:
        if c["compliant"] and not c["expiring_soon"]:
            continue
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
            request=request,
        )
        if queued:
            sent.append(email)
        else:
            unsent += 1
    record_audit(user["username"], "permits.contractor_reminders", "contractor_licenses", "bulk", f"Sent {len(sent)} contractor reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "unsent_count": unsent, "recipients": sent}


@router.post("/compliance-programs/send-reminders")
def send_compliance_program_reminders(
    request: Request,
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
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE status IN ('active', 'non_compliant')").format(
                sql.SQL(_COMP_COLS)
            )
        ).fetchall()
    today = city_today()
    progs = [row_to_comp_program(r, today) for r in rows]
    sent: list[str] = []
    skipped = 0
    unsent = 0
    for p in progs:
        days = p["days_until_due"]
        if days is None or days > 30:
            continue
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
            f"is {'overdue' if days < 0 else 'due soon'} (Due Date: {in_words(p['next_inspection_date']) or 'not set'}).\n\n"
            f"Please contact City Hall to schedule your {kind}.",
            link_path="/directory",
            request=request,
        )
        if queued:
            sent.append(email)
        else:
            unsent += 1
    record_audit(user["username"], "permits.compliance_reminders", "recurring_compliance_programs", "bulk", f"Sent {len(sent)} compliance reminder(s)")
    return {"sent_count": len(sent), "skipped_count": skipped, "unsent_count": unsent, "recipients": sent}
