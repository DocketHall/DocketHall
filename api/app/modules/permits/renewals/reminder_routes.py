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
from fastapi import APIRouter, Depends
from psycopg import sql

from ....saving.ask_first import ask_first
from ....audit import record_event
from ....auth.config import require_not_demo_mode
from ....values.civic_time import city_today
from ....db import pool
from ....messages.mail import send_direct_email
from ....messages import mail
from ..compliance.rows import row_to_comp_program
from ..contractors.licenses import _CONTRACTOR_COLS, row_to_contractor
from ..licensing_staff import require_licensing_staff
from ..notices import refuse_repeat
from ..queries import _COMP_COLS
from ....values.dates import in_words
from ....text.words import counted
from ..staff_answers import RemindersSentOut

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


def _send_reminders(reminders: list[tuple[str, str, str]], *, whom: str, limit: str, link_path: str) -> dict:
    """Email every reminder (address, subject, text) once whoever pressed the button has agreed to the number."""
    addressed = [(email.strip(), subject, text) for email, subject, text in reminders if email.strip()]
    skipped = len(reminders) - len(addressed)
    with pool.connection() as conn:
        email_is_on = mail.is_set_up(conn)
    if addressed and email_is_on:
        ask_first(
            limit, f"Email a reminder to {counted(len(addressed), whom)} now?",
            because=f"Due as well, but without an email address: {skipped}." if skipped else "", button="Send Reminders",
        )
        refuse_repeat(limit, "These reminders were")
    sent = [email for email, subject, text in addressed if send_direct_email([email], subject, text, link_path=link_path)]
    return {"sent_count": len(sent), "skipped_count": skipped, "unsent_count": len(addressed) - len(sent), "recipients": sent}


def _contractor_reminder(c: dict) -> tuple[str, str, str]:
    issues = "; ".join(c["compliance_issues"]) if c["compliance_issues"] else "Credential expiring within 30 days"
    return (
        c["email"] or "",
        f"Contractor License / COI Renewal Reminder ({c['license_number']})",
        f"Hello {c['contact_name'] or c['business_name']},\n\n"
        f"Our municipal licensing records show a missing, expired or soon to expire credential for {c['business_name']} ({c['license_number']}):\n"
        f"- Status: {issues}\n"
        f"- License Expiration: {in_words(c['license_expires_at']) or '—'}\n"
        f"- Insurance Expiration: {in_words(c['insurance_expires_at']) or '—'}\n\n"
        "Please submit updated documentation to City Hall to maintain permit eligibility.",
    )


def _program_reminder(p: dict) -> tuple[str, str, str]:
    kind = "reinspection" if p["status"] == "non_compliant" else "inspection"
    return (
        p["local_agent_email"] or "",
        f"{p['program_type']} {kind.capitalize()} Due — {p['property_address']}",
        f"Hello {p['local_agent_name'] or p['owner_name'] or 'Property Representative'},\n\n"
        f"This is a reminder that your {p['program_type']} compliance {kind} for {p['property_address']} "
        f"is {'overdue' if p['days_until_due'] < 0 else 'due soon'} (Due Date: {in_words(p['next_inspection_date']) or 'not set'}).\n\n"
        f"Please contact City Hall to schedule your {kind}.",
    )


@router.post("/contractors/send-reminders", response_model=RemindersSentOut, response_model_exclude_unset=True)
def send_contractor_renewal_reminders(
    user: dict = Depends(require_licensing_staff),
):
    """Send renewal reminder emails to the contractors that `_contractors_to_remind` names."""
    require_not_demo_mode("Sending contractor renewal reminders")
    done = _send_reminders(
        [_contractor_reminder(c) for c in _contractors_to_remind()],
        whom="contractor", limit="permits_contractor_reminders", link_path="/app/my-account/contractor",
    )
    record_event(user["username"], "permits.contractor_reminders", "contractor_licenses", "bulk", f"Sent {counted(done['sent_count'], 'contractor reminder')}")
    return done


@router.post("/compliance-programs/send-reminders", response_model=RemindersSentOut, response_model_exclude_unset=True)
def send_compliance_program_reminders(
    user: dict = Depends(require_licensing_staff),
):
    """Remind agents of inspections, and of reinspections after a failed one, that are overdue or due within 30 days."""
    require_not_demo_mode("Sending compliance program reminders")
    done = _send_reminders(
        [_program_reminder(p) for p in _programs_to_remind()],
        whom="local agent", limit="permits_compliance_reminders", link_path="/directory",
    )
    record_event(user["username"], "permits.compliance_reminders", "recurring_compliance_programs", "bulk", f"Sent {counted(done['sent_count'], 'compliance reminder')}")
    return done
