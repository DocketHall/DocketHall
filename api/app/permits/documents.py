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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Recurring compliance programs, operational/DOLI reports, digests, and reminders."""
from datetime import date
import hashlib
import io
import logging
import os
import re
import uuid
from xml.sax.saxutils import escape as _xml_escape

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..agendas import _bucket, _remove_storage_objects, _storage
from ..auth import has_permission, require_permission
from ..db import pool
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _check_permit_access,
    _get_permit_or_404,
    _notify_permit_staff,
    _reopen_on_applicant_resubmission,
)

router = APIRouter()

# ------------------------------------------------------------------ recurring compliance / rental & fire programs

_COMP_COLS = (
    "id, program_type, property_address, parcel_id, unit_count, owner_name, "
    "local_agent_name, local_agent_phone, local_agent_email, cycle_months, "
    "last_inspected_date, next_inspection_date, last_result, inspector, "
    "certificate_number, status, notes, created_at, updated_at"
)


from .compliance import _qr_verification_block

@router.get("/{permit_id}")
def get_permit(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _check_permit_access(permit, user)
    return permit


@router.post("/{permit_id}/documents", status_code=201)
async def upload_permit_document(
    permit_id: int,
    request: Request,
    file: UploadFile = File(...),
    doc_category: str = Form("Other"),
    title: str = Form(""),
    inspection_id: int | None = Form(None),
    revision_round: int = Form(1),
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    raw = await file.read(MAX_PERMIT_DOC_BYTES + 1)
    if len(raw) > MAX_PERMIT_DOC_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 50 MB limit")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    orig_name = (file.filename or "document").strip() or "document"
    safe_name = _SAFE_FILENAME_RE.sub("_", orig_name).strip("._") or "document"
    obj_key = tenant_object_key(f"permits/{permit_id}/{uuid.uuid4().hex[:12]}_{safe_name}")
    sha = hashlib.sha256(raw).hexdigest()
    ctype = file.content_type or "application/octet-stream"
    clean_title = title.strip() or orig_name
    clean_cat = doc_category.strip() or "Other"

    _storage().put_object(
        _bucket(),
        obj_key,
        io.BytesIO(raw),
        length=len(raw),
        content_type=ctype,
    )

    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO permit_documents "
            "(permit_id, doc_category, title, filename, content_type, size_bytes, sha256, object_key, uploaded_by, inspection_id, revision_round) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (permit_id, clean_cat, clean_title, orig_name, ctype, len(raw), sha, obj_key, user["username"], inspection_id, max(1, revision_round)),
        )
        conn.execute("UPDATE permits SET updated_at = now() WHERE id = %s", (permit_id,))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Document Uploaded', %s, %s)",
            (permit_id, user["username"], f"{clean_cat}: {orig_name}"),
        )
        if not has_permission(user, "permits.manage"):
            _reopen_on_applicant_resubmission(conn, permit_id, user["username"])
        is_as_built_doc = clean_cat.strip().lower() in ("as-built", "as_built", "as-built drawing")
        approver_emails: list[str] = []
        if is_as_built_doc and permit.get("requires_as_built"):
            conn.execute(
                "UPDATE permits SET as_built_status = 'under_review', updated_at = now() WHERE id = %s",
                (permit_id,),
            )
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'As-Built Submitted', %s, %s)",
                (permit_id, user["username"], f"As-built drawing uploaded ({orig_name}); awaiting review."),
            )
            approver_role = (permit.get("as_built_approver_role") or "city_engineer").replace("_", " ").strip()
            approver_rows = conn.execute(
                "SELECT email FROM users WHERE is_active = TRUE AND email <> '' "
                "AND (LOWER(title) LIKE %s OR (%s = 'clerk' AND role IN ('admin', 'admin_staff')))",
                (f"%{approver_role.lower()}%", (permit.get("as_built_approver_role") or "").lower()),
            ).fetchall()
            approver_emails = [r[0].strip() for r in approver_rows if r[0] and r[0].strip()]
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    if approver_emails:
        send_direct_email(
            approver_emails,
            f"[DocketHall] As-Built Drawing Submitted — Permit {updated['permit_number']}",
            f"An As-Built drawing ({orig_name}) was uploaded for permit {updated['permit_number']} ({updated['property_address']}) and is ready for review.",
            link_path=f"/app#permits-review/{permit_id}",
            request=request,
        )
    _notify_permit_staff(
        "permits_documents",
        updated,
        "Document Uploaded",
        f"Category: {clean_cat}\nFile: {clean_title} ({orig_name}, Round {max(1, revision_round)})",
        user["username"],
        request=request,
    )
    return updated


@router.get("/{permit_id}/documents/{doc_id}/download")
def download_permit_document(
    permit_id: int,
    doc_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        row = conn.execute(
            "SELECT filename, content_type, object_key FROM permit_documents "
            "WHERE id = %s AND permit_id = %s",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")

    from ..storage import get_object_or_404
    obj = get_object_or_404(_bucket(), row[2], detail="Document file not found in storage")
    try:
        data = obj.read()
    finally:
        obj.close()
        obj.release_conn()

    safe_fn = _SAFE_FILENAME_RE.sub("_", row[0] or "document").strip("._") or "document"
    raw_ctype = (row[1] or "application/octet-stream").split(";")[0].strip().lower()
    safe_inline = raw_ctype in {"application/pdf", "image/png", "image/jpeg", "image/webp", "image/gif", "text/plain"}
    disp = "inline" if safe_inline else "attachment"
    return Response(
        content=data,
        media_type=raw_ctype if safe_inline else "application/octet-stream",
        headers={
            "Content-Disposition": f'{disp}; filename="{safe_fn}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/{permit_id}/documents/{doc_id}/supersede")
def toggle_supersede_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_documents SET is_superseded = NOT is_superseded "
            "WHERE id = %s AND permit_id = %s RETURNING id, title, filename, is_superseded",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
    state_label = "Marked Superseded" if row[3] else "Restored from Superseded"
    _notify_permit_staff(
        "permits_documents",
        updated,
        f"Document {state_label}",
        f"File: {row[1]} ({row[2]})",
        user["username"],
        request=request,
    )
    return updated


@router.delete("/{permit_id}/documents/{doc_id}")
def delete_permit_document(
    permit_id: int,
    doc_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        _check_permit_access(permit, user)
        if not has_permission(user, "permits.manage") and permit["status"] not in ("submitted", "needs_info"):
            raise HTTPException(status_code=400, detail="Documents cannot be removed after review approval")
        row = conn.execute(
            "DELETE FROM permit_documents WHERE id = %s AND permit_id = %s "
            "RETURNING object_key, doc_category, title, filename",
            (doc_id, permit_id),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document not found")
        _remove_storage_objects([row[0]])
        updated = _get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
    _notify_permit_staff(
        "permits_documents",
        updated,
        "Document Removed",
        f"Category: {row[1]}\nFile: {row[2]} ({row[3]})",
        user["username"],
        request=request,
    )
    return updated


@router.get("/{permit_id}/pdf")
def get_permit_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>PERMIT {_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Title"]),
        Paragraph(f"Status: <b>{_xml_escape(str(permit['status'] or '').replace('_', ' ').title())}</b>", styles["Normal"]),
        Spacer(1, 12),
    ]
    rows = [
        ["Permit Type", permit["permit_type_name"]],
        ["Permit Use", permit["permit_use_name"]],
        ["Project Name", permit.get("project_name") or "—"],
        ["Applicant", permit["applicant_name"]],
        ["Email / Phone", f"{permit['applicant_email'] or '—'} / {permit['applicant_phone'] or '—'}"],
        ["Property Address", permit["property_address"]],
        ["Building / Suite", f"{permit['building_name'] or '—'} / {permit['suite_name'] or '—'}"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Estimated Value", permit["estimated_value"] or "—"],
        ["Fee / Payment", f"{permit['fee_amount'] or 'TBD'} ({permit['payment_status']})"],
        ["Submitted", permit["created_at"] or "—"],
        ["Issued / Closed", f"{permit['issued_at'] or '—'} / {permit['closed_at'] or '—'}"],
    ]
    tbl = Table(rows, colWidths=[140, 360])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)
    if permit["project_description"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Project Description</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["project_description"])), styles["Normal"])])
    custom_data = permit.get("custom_data") or {}
    if custom_data:
        with pool.connection() as conn:
            cf_row = conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (permit["permit_type_id"],)).fetchone()
        cf_defs = list(cf_row[0]) if cf_row and isinstance(cf_row[0], list) else []
        cf_by_key = {f.get("key"): f for f in cf_defs if isinstance(f, dict) and f.get("key")}
        ordered_keys = [f["key"] for f in cf_defs if isinstance(f, dict) and f.get("key") in custom_data]
        for k in custom_data:
            if k not in ordered_keys:
                ordered_keys.append(k)
        if ordered_keys:
            story.extend([Spacer(1, 12), Paragraph("<b>Supplemental Application Details</b>", styles["Heading3"])])
            for k in ordered_keys:
                fdef = cf_by_key.get(k, {})
                lbl = fdef.get("label") or k.replace("_", " ").title()
                ftype = fdef.get("type") or "text"
                val = custom_data.get(k)
                if ftype == "yes_no_explain" and isinstance(val, dict):
                    ans = str(val.get("answer") or "—").upper()
                    exp = str(val.get("explanation") or "").strip()
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(ans)}", styles["Normal"]))
                    if exp:
                        story.append(Paragraph(_xml_escape(exp), styles["Normal"]))
                    story.append(Spacer(1, 4))
                elif ftype == "impervious_table" and isinstance(val, dict):
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}</b>", styles["Normal"]))
                    row_names = fdef.get("rows") or list(val.keys())
                    t_rows = [["Surface", "Existing (sq ft)", "Proposed (sq ft)", "Change (sq ft)"]]
                    for rname in row_names:
                        rv = val.get(rname) if isinstance(val.get(rname), dict) else {}
                        t_rows.append([
                            str(rname),
                            str(rv.get("existing") or "—"),
                            str(rv.get("proposed") or "—"),
                            str(rv.get("change") or "—"),
                        ])
                    ct = Table(t_rows, colWidths=[200, 100, 100, 100])
                    ct.setStyle(TableStyle([
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f1f5f9")),
                        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]))
                    story.append(ct)
                    story.append(Spacer(1, 6))
                else:
                    story.append(Paragraph(f"<b>{_xml_escape(lbl)}:</b> {_xml_escape(str(val or '—'))}", styles["Normal"]))
                    story.append(Spacer(1, 4))
    if permit.get("linked_permits"):
        story.extend([Spacer(1, 12), Paragraph("<b>Linked / Project Permits</b>", styles["Heading3"])])
        for lp in permit["linked_permits"]:
            rel_lbl = "Prerequisite" if lp["direction"] == "prerequisite" else ("Enables" if lp["direction"] == "enables" else "Related")
            story.append(Paragraph(
                f"• [{rel_lbl}] {_xml_escape(str(lp['permit_number']))} — {_xml_escape(str(lp['permit_type_name']))} ({_xml_escape(str(lp['status']))})",
                styles["Normal"],
            ))
    if permit["review_notes"]:
        story.extend([Spacer(1, 12), Paragraph("<b>Staff Review Notes</b>", styles["Heading3"]), Paragraph(_xml_escape(str(permit["review_notes"])), styles["Normal"])])
    if permit.get("workflow_steps"):
        story.extend([Spacer(1, 12), Paragraph("<b>Workflow Reviews</b>", styles["Heading3"])])
        for w in permit["workflow_steps"]:
            notes_part = f" — {_xml_escape(str(w['notes']))}" if w["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(w['step_name'] or ''))} ({_xml_escape(str(w['department'] or 'General'))}): {_xml_escape(str(w['status'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    if permit.get("inspections"):
        story.extend([Spacer(1, 12), Paragraph("<b>Inspections</b>", styles["Heading3"])])
        for ins in permit["inspections"]:
            notes_part = f" — {_xml_escape(str(ins['notes']))}" if ins["notes"] else ""
            story.append(Paragraph(
                f"• {_xml_escape(str(ins['inspection_type'] or ''))} ({_xml_escape(str(ins['scheduled_date'] or 'unscheduled'))}): {_xml_escape(str(ins['result'] or ''))}{notes_part}",
                styles["Normal"],
            ))
    base_url = (os.environ.get("APP_BASE_URL") or "").strip().rstrip("/")
    verify_url = f"{base_url}/app/my-permits/{permit['id']}" if base_url else f"/app/my-permits/{permit['id']}"
    story.extend(_qr_verification_block(f"Permit {permit['permit_number']} ({permit['status'].replace('_', ' ').title()})", verify_url, styles))
    doc.build(story)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{permit["permit_number"]}.pdf"'},
    )


@router.get("/{permit_id}/certificate-of-occupancy")
def get_certificate_of_occupancy(
    permit_id: int,
    force: bool = False,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)
    if permit["status"] not in ("issued", "closed"):
        raise HTTPException(
            status_code=400,
            detail="Certificate of Occupancy / Completion is only available after a permit is Issued or Closed.",
        )
    insps = permit.get("inspections") or []
    is_mgr = has_permission(user, "permits.manage")
    latest_by_type: dict[str, dict] = {}
    for idx, i in enumerate(insps):
        if i.get("result") == "cancelled":
            continue
        key = (i.get("inspection_type") or "").strip().lower() or f"__row_{idx}"
        latest_by_type[key] = i
    open_or_failed = [
        i for i in latest_by_type.values()
        if i.get("result") in ("failed", "scheduled", "partial")
    ]
    if open_or_failed and not (is_mgr and force):
        raise HTTPException(
            status_code=400,
            detail="All active inspections must pass before issuing Certificate of Occupancy / Completion.",
        )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=54, rightMargin=54, topMargin=54, bottomMargin=54)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("<b>CERTIFICATE OF OCCUPANCY &amp; COMPLETION</b>", styles["Title"]),
        Paragraph(f"Permit Number: <b>{_xml_escape(str(permit['permit_number'] or ''))}</b>", styles["Normal"]),
        Spacer(1, 10),
        Paragraph(
            "This certifies that the work described under the permit below has been inspected and found to be in "
            "substantial compliance with applicable municipal ordinances and building codes.",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]
    rows = [
        ["Property Address", permit["property_address"] or "—"],
        ["Parcel ID / Owner", f"{permit['parcel_id'] or '—'} / {permit['owner_name'] or '—'}"],
        ["Applicant", permit["applicant_name"] or "—"],
        ["Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"],
        ["Contractor", f"{permit['contractor_name'] or '—'} (Lic: {permit['contractor_license'] or '—'})"],
        ["Permit Issued", (permit["issued_at"] or "")[:10] or "—"],
        ["Certificate Date", date.today().isoformat()],
    ]
    tbl = Table(rows, colWidths=[145, 355])
    tbl.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef2f6")),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.extend([tbl, Spacer(1, 14)])

    passed = [i for i in insps if i["result"] == "passed"]
    if passed:
        story.append(Paragraph("<b>Completed &amp; Passed Inspections</b>", styles["Heading2"]))
        insp_tbl_rows = [["Inspection Type", "Date", "Inspector", "Notes"]]
        for i in passed:
            insp_tbl_rows.append([
                i["inspection_type"],
                (i["completed_at"] or i["scheduled_date"] or "—")[:10],
                i["inspector"] or "—",
                i["notes"] or "Passed",
            ])
        itbl = Table(insp_tbl_rows, colWidths=[150, 85, 110, 155])
        itbl.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a5f")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ]))
        story.extend([itbl, Spacer(1, 18)])

    story.append(Paragraph("Authorized Municipal Official: _______________________________   Date: _______________", styles["Normal"]))
    doc.build(story)
    return Response(
        content=buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{permit["permit_number"]}-certificate.pdf"'},
    )


