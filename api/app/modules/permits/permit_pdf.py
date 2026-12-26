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

from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...civic_time import city_timezone
from ...db import pool
from ...pdf.file_names import named_for_title
from ...pdf.letterhead import letterhead_html
from ...pdf.lists import typed_html
from ...pdf.ua import data_table_html, esc, kv_table_html, render_pdf_ua
from ...tenancy import resolve_tenant_base_url
from .certificates import qr_verification_html, verify_url
from .loading import check_permit_access, get_permit_or_404
from .printed import after_dash, answer_text, code_words, contractor_text, day_text, moment_text, pair_text, payment_text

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
        ("Fee / Payment", f"{permit['fee_amount'] or 'TBD'} ({payment_text(permit)})"),
        ("Submitted", moment_text(permit["created_at"], tz) or "Not recorded"),
        ("Issued", moment_text(permit["issued_at"], tz) or "Not issued"),
        ("Expires", day_text(permit["expires_at"]) or "No expiration date"),
        ("Closed", moment_text(permit["closed_at"], tz) or "Not closed"),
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
        cf_row = conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (permit["permit_type_id"],)).fetchone()
    cf_defs = list(cf_row["custom_fields"]) if cf_row and isinstance(cf_row["custom_fields"], list) else []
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


def _result_words(inspection: dict) -> str:
    """A visit staff have not confirmed is still a request, not a scheduled one."""
    if inspection["result"] == "scheduled" and inspection["awaiting_confirmation"]:
        return "requested, awaiting staff"
    return code_words(inspection["result"])


def _history_parts(permit: dict) -> list[str]:
    """Linked permits, staff notes, workflow reviews and inspections."""
    parts: list[str] = []
    if permit.get("linked_permits"):
        li = "".join(
            f"<li>[{'Prerequisite' if lp['direction'] == 'prerequisite' else ('Enables' if lp['direction'] == 'enables' else 'Related')}] "
            f"{esc(lp['permit_number'])} — {esc(lp['permit_type_name'])} ({esc(code_words(lp['status']))})</li>"
            for lp in permit["linked_permits"]
        )
        parts.append(f"<h2>Linked / Project Permits</h2><ul>{li}</ul>")
    if permit["review_notes"]:
        parts.append(f"<h2>Staff Review Notes</h2>{typed_html(permit['review_notes'])}")
    if permit.get("workflow_steps"):
        li = "".join(
            f"<li>{esc(w['step_name'] or '')} ({esc(w['department'] or 'General')}): {esc(code_words(w['status']))}"
            f"{' — ' + after_dash(w['notes']) if w['notes'] else ''}</li>"
            for w in permit["workflow_steps"]
        )
        parts.append(f"<h2>Workflow Reviews</h2><ul>{li}</ul>")
    if permit.get("inspections"):
        li = "".join(
            f"<li>{esc(ins['inspection_type'] or '')} ({esc(day_text(ins['scheduled_date']) or 'unscheduled')}): {esc(_result_words(ins))}"
            f"{' — ' + after_dash(ins['notes']) if ins['notes'] else ''}</li>"
            for ins in permit["inspections"]
        )
        parts.append(f"<h2>Inspections</h2><ul>{li}</ul>")
    return parts


@router.get("/{permit_id}/pdf")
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
        f'<p class="meta">Status: <strong>{esc(str(permit['status'] or "").replace("_", " ").title())}</strong></p>',
        kv_table_html(_summary_rows(permit, tz), caption="Permit Summary"),
    ]
    if permit["project_description"]:
        parts.append(f"<h2>Project Description</h2>{typed_html(permit['project_description'])}")
    parts.extend(_custom_data_parts(permit))
    parts.extend(_history_parts(permit))
    if check_url:
        parts.append(qr_verification_html(f"Permit {permit['permit_number']} ({permit['status'].replace('_', ' ').title()})", check_url, alt="QR code to verify this permit online"))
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
