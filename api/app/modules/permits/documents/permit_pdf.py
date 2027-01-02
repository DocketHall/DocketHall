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

"""The printed permit."""
import re
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from fastapi.responses import Response

from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....values.civic_time import city_timezone
from ....db import pool
from ....pdf.file_names import named_for_title
from ....pdf.letterhead import letterhead_html
from ....pdf.lists import typed_html
from ....pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua
from ....tenancy import resolve_tenant_base_url
from ..inspections.certificates import qr_verification_html, verify_url
from ..access import check_permit_access
from ..catalog.custom_fields import questions_of
from ..loading import get_permit_or_404
from . import queries
from .printed import answer_text, contractor_text, noted_list_html, pair_text
from ....text.words import in_sentence, words_for
from ....values.dates import in_words, moment_in_words

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
router = APIRouter()

def _summary_rows(permit: dict, tz: ZoneInfo) -> list[tuple[str, str]]:
    return [
        ("Permit Type", permit["permit_type_name"]),
        ("Permit Use", permit["permit_use_name"]),
        ("Project Name", permit.get("project_name") or "Not given"),
        ("Applicant", permit["applicant_name"]),
        ("Email / Phone", pair_text(permit["applicant_email"], permit["applicant_phone"], ("Email", "Phone"), "not given")),
        ("Property Address", permit["property_address"]),
        ("Building / Suite", pair_text(permit["building_name"], permit["suite_name"], ("Building", "Suite"), "none listed")),
        ("Parcel ID / Owner", pair_text(permit["parcel_id"], permit["owner_name"], ("Parcel ID", "Owner"))),
        ("Contractor", contractor_text(permit["contractor_name"], permit["contractor_license"])),
        ("Estimated Value", permit["estimated_value"] or "Not given"),
        ("Fee / Payment", f"{permit['fee_amount']} ({permit['payment_text']})" if permit["fee_amount"] else permit["payment_text"]),
        ("Submitted", moment_in_words(permit["submitted_at"], tz) or "Not submitted yet"),
        ("Issued", moment_in_words(permit["issued_at"], tz) or "Not issued"),
        ("Expires", in_words(permit["expires_at"]) or "No expiration date"),
        ("Closed", moment_in_words(permit["closed_at"], tz) or "Not closed"),
    ]


def _custom_value_html(key: str, fdef: dict, val: object) -> list[str]:
    """One answer to a question of the city's own, in the way its kind of field is read."""
    lbl = fdef.get("label") or key.replace("_", " ").title()
    ftype = fdef.get("type") or "text"
    if ftype == "yes_no_explain" and isinstance(val, dict):
        ans = str(val.get("answer") or "").upper() or "Not given"
        exp = str(val.get("explanation") or "").strip()
        answer = [f"<p><strong>{esc(lbl)}:</strong> {esc(ans)}</p>"]
        if exp:
            answer.append(typed_html(exp))
        return answer
    if ftype == "impervious_table" and isinstance(val, dict) and (fdef.get("rows") or val):
        row_names = fdef.get("rows") or list(val.keys())
        t_rows = []
        for rname in row_names:
            entry = val.get(rname)
            rv = entry if isinstance(entry, dict) else {}
            t_rows.append([
                str(rname),
                answer_text(rv.get("existing")),
                answer_text(rv.get("proposed")),
                answer_text(rv.get("change")),
            ])
        return [f"<h3>{esc(lbl)}</h3>" + data_table_html(["Surface", "Existing (sq ft)", "Proposed (sq ft)", "Change (sq ft)"], t_rows)]
    return [typed_html(answer_text(None if val == {} else val), label=lbl)]


def _custom_data_parts(permit: dict) -> list[str]:
    custom_data = permit.get("custom_data") or {}
    if not custom_data:
        return []
    with pool.connection() as conn:
        cf_defs = questions_of(
            queries.custom_fields_of_type(conn, permit["permit_type_id"]), queries.custom_fields_of_use(conn, permit["permit_use_id"])
        )
    cf_by_key = {f.get("key"): f for f in cf_defs if isinstance(f, dict) and f.get("key")}
    ordered_keys = [f["key"] for f in cf_defs if isinstance(f, dict) and f.get("key") in custom_data]
    for k in custom_data:
        if k not in ordered_keys:
            ordered_keys.append(k)
    if not ordered_keys:
        return []
    parts = ["<h2>Supplemental Application Details</h2>"]
    for k in ordered_keys:
        parts.extend(_custom_value_html(k, cf_by_key.get(k, {}), custom_data.get(k)))
    return parts


def _approval_parts(permit: dict) -> list[str]:
    """The approvals of other agencies, with what each one sent."""
    lines = []
    for a in permit["agency_approvals"]:
        details = [words_for("agency_approval", a["state"])]
        if a["received_on"]:
            details = [f"{words_for('agency_approval', 'received')} {in_words(a['received_on'])}"]
        if a["approval_number"]:
            details.append(f"permit number {esc(a['approval_number'])}")
        if a["expires_on"]:
            details.append(f"{'expired' if a['state'] == 'expired' else 'expires'} {in_words(a['expires_on'])}")
        lines.append(f"<li>{esc(a['agency'])} ({', '.join(details)})</li>")
    return [f"<h2>Approvals of Other Agencies</h2><ul>{''.join(lines)}</ul>"] if lines else []


def _condition_parts(permit: dict) -> list[str]:
    """The conditions, and the documents to record, with what came of each."""
    lines = []
    for c in permit["conditions"]:
        done = "Recorded" if c["kind"] == "recording" else words_for("condition_state", "met")
        state = f"{done} {in_words(c['met_on'])}" if c["met_on"] else words_for("condition_state", c["state"])
        number = f", document {esc(c['document_number'])}" if c["document_number"] else ""
        label = f"{words_for('condition_kind', 'recording')}: " if c["kind"] == "recording" else ""
        lines.append(f"<li>{label}{esc(c['description'])} ({state}{number})</li>")
    return [f"<h2>Conditions</h2><ul>{''.join(lines)}</ul>"] if lines else []


def _history_parts(permit: dict) -> list[str]:
    """Linked permits, staff notes, workflow reviews and inspections."""
    parts: list[str] = []
    if permit.get("linked_permits"):
        li = "".join(
            f"<li>[{'Prerequisite' if lp['direction'] == 'prerequisite' else ('Enables' if lp['direction'] == 'enables' else 'Related')}] "
            f"{esc(lp['permit_number'])} — {esc(lp['permit_type_name'])} ({esc(in_sentence('permit_status', lp['status']))})</li>"
            for lp in permit["linked_permits"]
        )
        parts.append(f"<h2>Linked / Project Permits</h2><ul>{li}</ul>")
    if permit["review_notes"]:
        parts.append(f"<h2>Staff Review Notes</h2>{typed_html(permit['review_notes'])}")
    if permit.get("workflow_steps"):
        parts.append("<h2>Workflow Reviews</h2>" + noted_list_html([
            (f"{esc(w['step_name'] or '')} ({esc(w['department'] or 'General')}): {esc(in_sentence('review_step_status', w['status']))}", w["notes"] or "")
            for w in permit["workflow_steps"]
        ]))
    if permit.get("inspections"):
        parts.append("<h2>Inspections</h2>" + noted_list_html([
            (f"{esc(ins['inspection_type'] or '')} ({esc(in_words(ins['scheduled_date']) or 'unscheduled')}): {esc(ins["state_words"])}",
             ins["notes"] or "")
            for ins in permit["inspections"]
        ]))
    return parts


@router.get("/{permit_id}/pdf", response_class=Response)
def get_permit_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        check_permit_access(permit, user)
        letterhead = letterhead_html(conn)
        check_url = verify_url(conn, "permits", permit_id, resolve_tenant_base_url()) if permit["status"] != "draft" else ""
        tz = city_timezone(conn)

    parts = [
        letterhead,
        f"<h1>Permit {esc(permit['permit_number'] or '')}</h1>",
        f'<p class="meta">Status: <strong>{esc(words_for("permit_status", permit["status"]))}</strong></p>',
        kv_table_html(_summary_rows(permit, tz), caption="Permit Summary"),
    ]
    if permit["project_description"]:
        parts.append(f"<h2>Project Description</h2>{typed_html(permit['project_description'])}")
    parts.extend(_custom_data_parts(permit))
    parts.extend(_approval_parts(permit))
    parts.extend(_condition_parts(permit))
    parts.extend(_history_parts(permit))
    if check_url:
        parts.append(qr_verification_html(f"Permit {permit['permit_number']} ({words_for('permit_status', permit['status'])})", check_url, alt="QR code to verify this permit online"))
    pdf_bytes = render_pdf_ua(f"Permit {permit['permit_number'] or permit_id}", "".join(parts))
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, safe_pnum),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )
