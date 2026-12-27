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

"""The Certificate of Compliance of a recurring program, and leave to print one without a pass."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from psycopg import sql

from ... import tenancy
from ...audit import record_audit
from ...auth.sessions import require_admin
from ...civic_time import city_today
from ...db import pool
from ...pdf.file_names import named_for_title
from ...pdf.letterhead import letterhead_html
from ...pdf.ua import esc, kv_table_html, render_pdf_ua
from ...pdf_accessibility.status import other_format_html
from ...rows import Row
from .certificate_rule import ask_to_issue_certificate
from .certificates import qr_verification_html, verify_url
from .compliance_rows import row_to_comp_program
from .licensing_staff import require_licensing_staff
from .printed import agent_text, day_text, last_inspection_text, overdue_text
from .queries import _COMP_COLS

router = APIRouter()

_NOT_PASSED_TEXT = (
    "The city issued this certificate although the property does not have a passing result from its latest inspection. "
    "It does not say that the property passed inspection or meets municipal ordinances."
)


def new_number(year: int, prog_id: int) -> str:
    """The number of a program's first certificate. It keeps it, also one from when numbers began like a complaint's."""
    return f"COC-{year}-{prog_id:04d}"


def _has_passed(p: dict | Row) -> bool:
    return p["last_result"] == "passed" and p["status"] != "non_compliant"


def _warnings(p: dict, today: date) -> str:
    """What has stopped holding since the property passed."""
    due = date.fromisoformat(p["next_inspection_date"]) if p["next_inspection_date"] else None
    text = overdue_text(due, today)
    if p["status"] in ("suspended", "inactive"):
        text += f" The city's inspection program for this property is {p['status']}."
    return f"<p><strong>{esc(text.strip())}</strong></p>" if text else ""


def _render_certificate_pdf(p: dict, letterhead: str, check_url: str, today: date, other_format: str = "") -> bytes:
    """Build the tagged PDF certificate for one compliance program row."""
    cert_num = p["certificate_number"] or f"PROG-{p['id']}"
    tbl_rows = [
        ("Program Type", p["program_type"]),
        ("Property Address", p["property_address"]),
        ("Parcel ID / Units", f"{p['parcel_id'] or 'Not recorded'} / {p['unit_count']} unit(s)"),
        ("Property Owner", p["owner_name"] or "Not recorded"),
        ("Local Agent", agent_text(p["local_agent_name"], p["local_agent_phone"])),
        ("Last Inspection", last_inspection_text(day_text(p["last_inspected_date"]), p["last_result"])),
        ("Inspector", p["inspector"] or "Not recorded"),
        ("Next Inspection Due", day_text(p["next_inspection_date"]) or "No date set"),
        ("Status", p["status"].replace("_", " ").title()),
    ]
    verify_label = f"Compliance Certificate {cert_num} — {p['property_address']}"
    body = (
        f"{letterhead}<h1>Certificate of Compliance — {esc(p['program_type'].upper())}</h1>"
        f'<p class="meta">Certificate Number: <strong>{esc(cert_num)}</strong></p>'
        f"{'' if _has_passed(p) else f'<p>{esc(_NOT_PASSED_TEXT)}</p>'}{_warnings(p, today)}"
        f"{kv_table_html(tbl_rows, caption='Compliance Program Details')}"
        f"{qr_verification_html(verify_label, check_url, alt="QR code to verify this certificate online") if check_url else ''}{other_format}"
    )
    return render_pdf_ua(f"Compliance Certificate {cert_num}", body)


@router.post("/compliance-programs/{prog_id}/certificate")
def issue_compliance_certificate_without_passing(
    prog_id: int, admin: dict = Depends(require_admin),
):
    """Let the certificate be printed although the property has not passed. The reason goes in the audit log."""
    with pool.connection() as conn:
        cur = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s FOR UPDATE").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        if _has_passed(cur):
            raise HTTPException(status_code=409, detail="This property has passed. Open the certificate; no reason is needed.")
        reason = ask_to_issue_certificate(cur["property_address"], ["The property has not passed its latest inspection."])
        number = cur["certificate_number"] or new_number(city_today(conn).year, prog_id)
        row = conn.execute(
            "UPDATE recurring_compliance_programs SET certificate_number = %s, certificate_override_reason = %s, "
            "certificate_override_by = %s, certificate_override_at = now(), updated_at = now() "
            f"WHERE id = %s RETURNING {_COMP_COLS}",
            (number, reason, admin["username"], prog_id),
        ).fetchone()
        record_audit(
            admin["username"], "permits.compliance_certificate_override", "recurring_compliance_programs", str(prog_id),
            f"Issued compliance certificate {number} for {cur['property_address']} without a passed inspection. Reason: {reason}",
            conn=conn,
        )
        return row_to_comp_program(row, city_today(conn))


@router.get("/compliance-programs/{prog_id}/certificate")
def get_compliance_certificate_pdf(
    prog_id: int,
    _: dict = Depends(require_licensing_staff),
):

    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL("SELECT {} FROM recurring_compliance_programs WHERE id = %s").format(sql.SQL(_COMP_COLS)),
            (prog_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Compliance program not found")
        if not _has_passed(row) and not row["certificate_override_at"]:
            raise HTTPException(
                status_code=400,
                detail="The property must pass its inspection before it gets a Certificate of Compliance. An administrator can issue one with a reason.",
            )
        letterhead, other_format = letterhead_html(conn), other_format_html(conn)
        check_url = verify_url(conn, "recurring_compliance_programs", prog_id, tenancy.resolve_tenant_base_url())
        today = city_today(conn)
    pdf_bytes = _render_certificate_pdf(row_to_comp_program(row, today), letterhead, check_url, today, other_format)
    return Response(
        content=pdf_bytes, media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"compliance-{prog_id}"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
