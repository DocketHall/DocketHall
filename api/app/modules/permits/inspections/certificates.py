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

"""The certificate of occupancy, and the page where anyone can check a printed permit or certificate."""
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse, Response
from psycopg import sql

from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_timezone, city_today
from ....messages.confirm_pages import email_link_page
from ....db import pool
from ....pdf.letterhead import letterhead_html
from ....pdf.ua import blank, data_table_html, esc, kv_table_html, qr_img_html, render_pdf_ua
from ....pdf_accessibility.status import other_format_html
from ....db.rows import Conn, Row
from ..activity import log_activity
from .certificate_rule import ask_to_issue_certificate, has_certificate_status, latest_inspections, missing_pass
from ..status.holds import unfinished_business
from .visits import require_inspections_enabled
from .visit_rules import APPLICANT_NOTE
from ..access import check_permit_access
from ..loading import get_permit_or_404
from ..documents.printed import contractor_text, last_inspection_text, overdue_text, pair_text
from ....pdf.file_names import named_for_title
from ....text.words import words_for
from ....values.dates import day_in_words, in_words
from ..staff_answers import PermitDetailOut

router = APIRouter()
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")

_PASSED_TEXT = (
    "This certifies that the work described under the permit below has been inspected and found to be in "
    "substantial compliance with applicable municipal ordinances and building codes."
)
_OVERRIDE_TEXT = (
    "The city issued this certificate although not every inspection of the work has a passing result. It does not "
    "say that the work passed inspection or meets municipal ordinances and building codes."
)


def _require_issued(permit: dict) -> None:
    if not has_certificate_status(permit["status"]):
        raise HTTPException(
            status_code=400,
            detail="Certificate of Occupancy / Completion is only available after a permit is Issued or Closed.",
        )


@router.post("/{permit_id}/certificate-of-occupancy", response_model=PermitDetailOut, response_model_exclude_unset=True)
def issue_certificate_without_passing(
    permit_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Issue the certificate although an inspection failed or is missing. The reason goes in the audit log."""
    require_inspections_enabled()
    with pool.connection() as conn:
        conn.execute("SELECT 1 FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        permit = get_permit_or_404(conn, permit_id)
        _require_issued(permit)
        missing = missing_pass(permit["inspections"])
        if not missing:
            raise HTTPException(status_code=409, detail="Every inspection has passed. Open the certificate; no reason is needed.")
        reason = ask_to_issue_certificate(f"permit {permit['permit_number']}", [missing, *unfinished_business(permit)])
        conn.execute(
            "UPDATE permits SET certificate_override_reason = %s, certificate_override_by = %s, "
            "certificate_override_at = now(), updated_at = now() WHERE id = %s",
            (reason, user["username"], permit_id),
        )
        log_activity(conn, permit_id, "Certificate Issued Without Passing Inspections", user["username"], reason)
        record_audit(
            user["username"], "permits.certificate_override", "permits", str(permit_id),
            f"Issued the certificate of occupancy for {permit['permit_number']} without passing inspections. Reason: {reason}",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id)


@router.get("/{permit_id}/certificate-of-occupancy", response_class=Response)
def get_certificate_of_occupancy(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_inspections_enabled()
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        check_permit_access(permit, user)
        _require_issued(permit)
        missing = missing_pass(permit["inspections"])
        if missing and not permit["certificate_override_at"]:
            raise HTTPException(status_code=400, detail=missing)
        body = letterhead_html(conn) + _certificate_html(conn, permit, passed=not missing)
    pdf_bytes = render_pdf_ua(f"{permit['certificate_name']} — {permit['permit_number'] or permit_id}", body)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"{safe_pnum}-certificate"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _certificate_html(conn: Conn, permit: dict, *, passed: bool) -> str:
    """The certificate. Without ``passed`` it lists every latest result and never says that the work passed."""
    tz = city_timezone(conn)
    issued_on = in_words(city_today(conn)) if passed else day_in_words(permit["certificate_override_at"], tz)
    rows = [
        ("Property Address", permit["property_address"] or "Not recorded"),
        ("Parcel ID / Owner", pair_text(permit["parcel_id"], permit["owner_name"], ("Parcel ID", "Owner"))),
        ("Applicant", permit["applicant_name"] or "Not recorded"),
        ("Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"),
        ("Contractor", contractor_text(permit["contractor_name"], permit["contractor_license"])),
        ("Permit Issued", day_in_words(permit["issued_at"], tz) or "Not recorded"),
        ("Certificate Date", issued_on),
    ]

    def when(i: dict) -> str:
        return day_in_words(i["completed_at"], tz) or in_words(i["scheduled_date"]) or "Not recorded"

    def inspector_note(i: dict) -> str:
        return "Passed" if i["notes"].startswith(APPLICANT_NOTE) else i["notes"] or "Passed"

    if passed:
        occupancy = permit["certificate_name"] == "Certificate of Occupancy"
        title, text = "Certificate of Occupancy & Completion" if occupancy else permit["certificate_name"], _PASSED_TEXT
        inspections = "<h2>Completed &amp; Passed Inspections</h2>" + data_table_html(
            ["Inspection Type", "Date", "Inspector", "Notes"],
            [[i["inspection_type"], when(i), i["inspector"] or "Not recorded", inspector_note(i)]
             for i in permit["inspections"] if i["result"] == "passed"],
        )
    else:
        title, text = permit["certificate_name"], _OVERRIDE_TEXT
        latest = [
            [i["inspection_type"], when(i), i["inspector"] or "Not recorded", words_for("inspection_result", i["result"]) or "Not recorded"]
            for i in latest_inspections(permit["inspections"])
        ]
        inspections = "<h2>Latest Inspection Results</h2>" + (
            data_table_html(["Inspection Type", "Date", "Inspector", "Result"], latest)
            if latest else "<p>No inspection is on record.</p>"
        )
    return (
        f"<h1>{esc(title)}</h1>"
        f'<p class="meta">Permit Number: <strong>{esc(permit['permit_number'] or "")}</strong></p>'
        f"<p>{esc(text)}</p>"
        f"{kv_table_html(rows, caption='Certificate Details')}"
        f"{inspections}"
        f'<p class="signature">Authorized Municipal Official: {blank("16em", "Signature")} &nbsp;&nbsp; Date: {blank("8em", "Date")}</p>'
        f"{other_format_html(conn)}"
    )


# ------------------------------------------------------------------ checking a printed permit or certificate


def verify_url(conn: Conn, table: str, record_id: int, base_url: str) -> str:
    """The public address that shows whether this paper is real, or "" while the site's own address is not known."""
    if not base_url:
        return ""
    row = conn.execute(
        sql.SQL("SELECT verify_code FROM {} WHERE id = %s").format(sql.Identifier(table)), (record_id,)
    ).fetchone()
    return f"{base_url}/api/permits/public/verify?code={row['verify_code']}" if row else ""


def qr_verification_html(label: str, verify_url: str, *, alt: str) -> str:
    """Box with a QR code that opens the public page about this record. Flex, not a table, so it is not announced as a data table."""

    qr_img = qr_img_html(verify_url, alt)  # the address is printed beside it, so the description leaves it out
    return (
        '<div style="margin:16pt 0 8pt;background:#f8fafc;border:0.5pt solid #cbd5e1;padding:6pt 8pt;'
        'display:flex;justify-content:space-between;align-items:center;gap:12pt;">'
        '<div style="font-size:8.5pt;min-width:0;overflow-wrap:anywhere;">'
        '<h2 style="margin:0;border:none;padding:0;font-size:8.5pt;color:inherit;">Official Verification</h2>'
        f'<div data-tag="P">{esc(label)}<br/>'
        f"Authorized Official: {blank('14em', 'Signature')}<br/>"
        f"Verify: {esc(verify_url)}</div>"
        "</div>"
        f"{qr_img}"
        "</div>"
    )


def _printed_record(conn: Conn, code: str) -> Row | None:
    return conn.execute(
        "SELECT 'Permit ' || permit_number AS name, property_address, status, "
        "NULL AS last_result, NULL::date AS last_inspected_date, NULL::date AS next_inspection_date FROM permits "
        "WHERE verify_code = %(code)s AND status <> 'draft' "
        "UNION ALL "
        "SELECT 'Compliance certificate ' || COALESCE(NULLIF(certificate_number, ''), 'PROG-' || id), property_address, status, "
        "last_result, last_inspected_date, next_inspection_date "
        "FROM recurring_compliance_programs WHERE verify_code = %(code)s",
        {"code": code},
    ).fetchone()


@router.get("/public/verify", response_class=HTMLResponse)
def verify_printed_record(code: str = Query("", max_length=64)):
    """What the QR code on a printed permit opens: its number, address and status now, and nothing else."""
    with pool.reading() as conn:
        found = _printed_record(conn, code.strip()) if code.strip() else None
        today = city_today(conn)
    if not found:
        return email_link_page(
            "Not Found",
            "No permit or certificate in the city's records has this code. Check the whole address under the QR code, or ask the city.",
            status_code=404,
        )
    status = words_for("permit_status", found["status"])
    text = f"This is in the city's records. Address: {found['property_address'] or 'none given'}. Status now: {status}."
    if found["last_result"]:  # a compliance certificate, which can stop holding while its program stays active
        text += f" Last inspection: {last_inspection_text(in_words(found['last_inspected_date']), found['last_result'])}."
        text += overdue_text(found["next_inspection_date"], today)
    return email_link_page(found["name"], text)
