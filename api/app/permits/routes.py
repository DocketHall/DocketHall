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
"""Core permit catalog, application, review, workflow, inspection, and message routes."""
from contextlib import contextmanager
from datetime import date
import io
import json
import logging
import re
import uuid

from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from ..env import settings as env_settings
from ..dates import parse_optional_date
from ..civic_time import CITY_TODAY_SQL, city_today
from ..storage import remove_storage_objects
from ..audit import record_audit
from ..auth.roles import effective_permissions, has_permission
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..mail import send_direct_email, send_notification_email
from ..registry import require_public_card_enabled
from .sold_permits import refuse_if_sold_by_module
from .loading import (
    _PERMIT_COLS,
    check_permit_access,
    clean_planning_data,
    get_permit_or_404,
    hydrate_permits,
    load_catalog,
    load_settings,
    link_counter_applications,
)
from .notices import (
    applicant_notice_allowed,
    build_payment_context,
    notify_permit_staff,
    resolve_applicant_email,
    send_permit_payment_request,
    escrow_notice,
    payment_request_text,
)
from .fees import (
    carry_draft_payment,
    normalize_valuation_brackets,
    override_assessed_fee,
    permit_payment_received,
    sync_permit_fee_totals,
    quoted_fee_for_submission,
)
from .contractors import check_contractor_compliance, next_contractor_link, resolve_contractor_link
from .workflow import (
    effective_workflow_template,
    maybe_trigger_as_built_pending,
    reopen_on_applicant_resubmission,
    require_as_built_approver,
    seed_permit_workflow_steps,
)
from .status_changes import maybe_auto_issue_permit, apply_permit_status_change, notify_permit_status_change
from .models import (
    AsBuiltReviewIn,
    PermitCreateIn,
    PermitDraftPatchIn,
    PermitLinkIn,
    PermitPatchIn,
    PermitTypeIn,
    PermitTypePatch,
    PermitUseIn,
    PermitUsePatch,
    PortalSettingsIn,
    _REQUIRED_FIELD_LABELS,
    clean_custom_data,
    clean_custom_fields,
    clean_required_fields,
    clean_workflow_template,
    validate_custom_data,
)
from .schema import (
    PAYMENT_STATUSES,
    PERMIT_STATUSES,
)

MAX_PERMIT_DOC_BYTES = env_settings.max_permit_doc_bytes
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .. import webhooks
from .documents import file_permit_surveys
from ..paging import PAGE_SIZE, Limit, Offset, cut_page
from .response_models import CatalogOut, PermitStatusOut
from ..rows import Conn, Row, returned_row

router = APIRouter()


# ------------------------------------------------------------------ catalog
@router.get("/catalog")
def get_authenticated_catalog(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    with pool.connection() as conn:
        catalog = load_catalog(conn, active_only=True)
    if has_permission(user, "permits.manage"):
        return catalog
    # Applicants see what the public catalog shows: no account codes or staff workflow steps.
    return CatalogOut.model_validate(catalog).model_dump(exclude_unset=True)


@router.get("/public/catalog", dependencies=[Depends(require_public_card_enabled("permits"))], response_model=CatalogOut, response_model_exclude_unset=True)
def get_public_catalog():
    with pool.connection() as conn:
        return load_catalog(conn, active_only=True)


@router.get("/public/lookup", dependencies=[Depends(require_public_card_enabled("permits"))], response_model=list[PermitStatusOut], response_model_exclude_unset=True)
def public_permit_lookup(q: str = Query("", max_length=120)):
    term = q.strip()
    if len(term) < 2:
        return []
    like = f"%{term}%"
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT permit_number, permit_type_name, permit_use_name, property_address, status, created_at, issued_at "
            "FROM permits "
            "WHERE status <> 'draft' AND (permit_number ILIKE %s OR property_address ILIKE %s) "
            "ORDER BY id DESC LIMIT 25",
            (like, like),
        ).fetchall()
    return [
        {
            "permit_number": r["permit_number"],
            "permit_type_name": r["permit_type_name"],
            "permit_use_name": r["permit_use_name"],
            "property_address": r["property_address"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "issued_at": r["issued_at"].isoformat() if r["issued_at"] else None,
        }
        for r in rows
    ]


# ------------------------------------------------------------------ applicant endpoints
@router.get("/mine")
def list_my_permits(
    response: Response, limit: Limit = PAGE_SIZE, offset: Offset = 0,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM permits "
                "WHERE applicant_user_id = %s ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_PERMIT_COLS)),
            (user["id"], limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        return hydrate_permits(conn, rows, include_internal=has_permission(user, "permits.manage"))


@router.get("/staff-users")
def list_permit_staff_users(_: dict = Depends(require_permission("permits.manage"))):
    """Return active staff users (with title, role, email, and permit permission flag) for review routing."""
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, username, role, title, email, permissions FROM users "
            "WHERE is_active = TRUE AND role NOT IN ('applicant', 'read_only') "
            "ORDER BY username"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "username": r["username"],
            "role": r["role"],
            "title": r["title"] or "",
            "email": r["email"] or "",
            "can_manage_permits": (
                "*" in effective_permissions(r["role"], list(r["permissions"]) if r["permissions"] else [])
                or "permits.manage" in effective_permissions(r["role"], list(r["permissions"]) if r["permissions"] else [])
            ),
        }
        for r in rows
    ]


# ------------------------------------------------------------------ parcel lookup


def validate_submission_fields(t_row: Row, payload: dict) -> dict:
    """Validate required fields and custom_data for submitting a permit."""
    if not payload.get("accepted_terms"):
        raise HTTPException(status_code=400, detail="You must accept the application terms")
    if not str(payload.get("applicant_name") or "").strip():
        raise HTTPException(status_code=400, detail="Applicant name is required")
    req_fields = list(t_row["required_fields"]) if isinstance(t_row["required_fields"], list) else ["property_address"]
    for fld in req_fields:
        val = str(payload.get(fld, "") or "").strip()
        if not val:
            lbl = _REQUIRED_FIELD_LABELS.get(fld, fld)
            raise HTTPException(status_code=400, detail=f"{lbl} is required for {t_row['name']}")
    custom_fields = list(t_row["custom_fields"]) if isinstance(t_row["custom_fields"], list) else []
    custom_data = clean_custom_data(payload.get("custom_data"))
    validate_custom_data(custom_fields, custom_data, t_row["name"])
    return custom_data


def finalize_permit_submission(
    conn: Conn,
    permit_id: int,
    t_row: Row,
    u_row: Row,
    user: dict,
    contractor_id: int | None = None,
    contractor_license: str = "",
) -> list[tuple[str, str]]:
    """Seed workflow steps, create upfront fee entries, log submission, and return reviewer emails."""
    permit_kind = t_row["kind"] or "construction"
    seed_permit_workflow_steps(conn, permit_id, t_row["workflow_template"], permit_kind)
    link_counter_applications(conn, permit_id=permit_id)
    pricing_mode = t_row["pricing_mode"] or "quote_required"
    use_fee_cents = u_row["upfront_fee_cents"]
    base_fee_cents = t_row["base_fee_cents"] if use_fee_cents is None else use_fee_cents
    surcharge_cents = int(t_row["state_surcharge_cents"] or 0)
    has_base_fee = (use_fee_cents is not None or pricing_mode in ("fixed_instant", "base_plus_review")) and (base_fee_cents or 0) > 0
    carry_draft_payment(conn, permit_id, user["username"], replaces_quote=has_base_fee)
    if has_base_fee:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, category, description, amount_cents, status, recorded_by) "
            "VALUES (%s, 'fee', 'base_permit', %s, %s, 'unpaid', %s)",
            (permit_id, f"{t_row['name']} Base Fee", int(base_fee_cents), user["username"]),
        )
        if surcharge_cents > 0:
            conn.execute(
                "INSERT INTO permit_fee_entries "
                "(permit_id, entry_type, category, description, amount_cents, status, recorded_by) "
                "VALUES (%s, 'fee', 'state_surcharge', 'State Building Permit Surcharge', %s, 'unpaid', %s)",
                (permit_id, surcharge_cents, user["username"]),
            )
        sync_permit_fee_totals(conn, permit_id)
    else:
        conn.execute(
            "UPDATE permits SET fee_amount = %s WHERE id = %s AND payment_status = 'unpaid' "
            "AND NOT EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id)",
            ("$0.00" if use_fee_cents == 0 else quoted_fee_for_submission(u_row["fee_amount"]), permit_id),
        )
    conn.execute("UPDATE permits SET escrow_required_cents = %s WHERE id = %s", (int(u_row["escrow_cents"] or 0), permit_id))
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Submitted', %s, %s)",
        (permit_id, user["username"], f"{t_row['name']} — {u_row['name']}"),
    )
    if contractor_id is not None or contractor_license:
        comp = check_contractor_compliance(conn, contractor_license, contractor_id=contractor_id)
        if comp["matched"] and not comp["compliant"]:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Contractor Compliance Warning', %s, %s)",
                (permit_id, user["username"], "; ".join(comp["issues"])),
            )
    initial_reviewer_emails: list[tuple[str, str]] = []
    wf_in_prog = conn.execute(
        "SELECT assigned_to, department, step_name FROM permit_workflow_steps "
        "WHERE permit_id = %s AND status = 'in_progress' AND assigned_to <> ''",
        (permit_id,),
    ).fetchall()
    for row in wf_in_prog:
        uname = row["assigned_to"]
        dept = row["department"]
        sname = row["step_name"]
        u_email_row = conn.execute(
            "SELECT email, title FROM users WHERE username = %s AND is_active = TRUE "
            "AND role NOT IN ('applicant', 'read_only')",
            (uname,),
        ).fetchone()
        if u_email_row and (u_email_row["email"] or "").strip():
            initial_reviewer_emails.append(
                ((u_email_row["email"] or "").strip(), (dept or "").strip() or (u_email_row["title"] or "").strip() or sname)
            )
    return initial_reviewer_emails


def _send_submission_emails(
    request: Request | None,
    permit_id: int,
    final_num: str,
    type_name: str,
    use_name: str,
    property_address: str,
    user: dict,
    result: dict,
    applicant_email: str,
    pay_ctx: dict,
    initial_reviewer_emails: list[tuple[str, str]],
    *,
    conn: Conn | None = None,
) -> None:
    for r_email, r_dept in initial_reviewer_emails:
        send_direct_email(
            [r_email],
            f"[DocketHall] Permit {final_num} — Review Requested",
            f"New permit {final_num} ({property_address}) was assigned to you ({r_dept}) for review.",
            link_path=f"/app#permits-review/{permit_id}",
            request=request,
            conn=conn,
        )
    send_notification_email(
        "permits_submitted",
        f"[DocketHall] New Permit Application {final_num}",
        f"Permit {final_num} ({type_name} — {use_name}) was submitted by {user['username']} for {property_address}.",
        link_path=f"/app#permits-review/{permit_id}",
        request=request,
        conn=conn,
    )
    webhooks.dispatch_webhook_event("permit.created", {"id": permit_id, "permit_number": final_num, "status": "submitted"}, conn=conn)
    if applicant_email and applicant_notice_allowed(applicant_email):
        email_body = (
            f"Your permit application {final_num} ({type_name} — {use_name}) for {property_address} "
            f"has been received and is now in 'submitted' status."
        )
        if pay_ctx["payable"]:
            email_body += f"\n\nFee Amount: {result['fee_amount']}"
            if pay_ctx["pay_url"] and not pay_ctx["stripe_enabled"]:
                email_body += f"\nPay online: {pay_ctx['pay_url']}"
        email_body += escrow_notice(result)
        if result.get("missing_documents"):
            email_body += f"\n\nStill needed: {', '.join(result['missing_documents'])}. Your application cannot be fully reviewed without them."
        if has_permission(user, "permits.manage") and result.get("applicant_user_id") == user["id"]:
            email_body += "\n\nTo follow this permit online, create a DocketHall account with this email address and verify it."
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Permit Application Received: {final_num}",
            email_body,
            link_path="/app#my-permits",
            request=request,
            conn=conn,
        )


_MAX_DRAFTS_PER_USER = env_settings.max_permit_drafts_per_user
_MAX_ACTIVE_PERMITS_PER_USER = env_settings.max_active_permits_per_user


def apply_for_permit(  # noqa: C901, PLR0912, PLR0915
    body: PermitCreateIn,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Save a draft or submit an application, within the limits for applicants."""
    # audit-exempt: applicant/staff permit creation logged in permit_activity_log
    is_draft = bool(body.save_as_draft)
    if not is_draft:
        if not body.accepted_terms:
            raise HTTPException(status_code=400, detail="You must accept the application terms")
        if not body.applicant_name.strip():
            raise HTTPException(status_code=400, detail="Applicant name is required")

    with pool.connection() as conn, conn.transaction():
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr:
            if is_draft:
                draft_row = conn.execute(
                    "SELECT COUNT(*) FROM permits WHERE applicant_user_id = %s AND status = 'draft'",
                    (user["id"],),
                ).fetchone()
                draft_count = draft_row[0] if draft_row else 0
                if isinstance(draft_count, int) and draft_count >= _MAX_DRAFTS_PER_USER:
                    raise HTTPException(
                        status_code=429,
                        detail=f"Maximum number of draft permits reached ({_MAX_DRAFTS_PER_USER})",
                    )
            active_row = conn.execute(
                "SELECT COUNT(*) FROM permits WHERE applicant_user_id = %s AND status NOT IN ('closed', 'withdrawn', 'expired', 'denied')",
                (user["id"],),
            ).fetchone()
            active_count = active_row[0] if active_row else 0
            if isinstance(active_count, int) and active_count >= _MAX_ACTIVE_PERMITS_PER_USER:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of active permits reached ({_MAX_ACTIVE_PERMITS_PER_USER})",
                )
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment "
            "FROM permit_types WHERE id = %s AND is_active = TRUE",
            (body.permit_type_id,),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type not found")
        permit_kind = t_row["kind"] or "construction"
        if is_draft:
            custom_data = clean_custom_data(body.custom_data)
        else:
            custom_data = validate_submission_fields(t_row, body.model_dump())

        refuse_if_sold_by_module(conn, t_row["id"])

        u_row = conn.execute(
            "SELECT id, name, fee_amount, upfront_fee_cents, escrow_cents FROM permit_uses "
            "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
            (body.permit_use_id, body.permit_type_id),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use not found")

        project_name = body.project_name.strip()
        resolved_cid, resolved_cname, resolved_clicense = resolve_contractor_link(
            conn, body.contractor_id, body.contractor_name, body.contractor_license
        )
        for ref_id in (body.prerequisite_permit_id, body.related_permit_id):
            if ref_id is not None:
                ref_row = conn.execute(
                    "SELECT id, applicant_user_id, project_name FROM permits WHERE id = %s",
                    (ref_id,),
                ).fetchone()
                if not ref_row:
                    raise HTTPException(status_code=400, detail="Linked permit not found")
                if not is_mgr and ref_row["applicant_user_id"] != user["id"]:
                    raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
                if not project_name and ref_row["project_name"]:
                    project_name = ref_row["project_name"]

        year = city_today(conn).year
        temp_num = f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}"
        init_status = "draft" if is_draft else "submitted"
        row = returned_row(conn.execute(
            "INSERT INTO permits "
            "(permit_number, applicant_user_id, applicant_username, "
            " permit_type_id, permit_use_id, permit_type_name, permit_use_name, "
            " applicant_name, applicant_email, applicant_phone, "
            " property_address, building_name, suite_name, parcel_id, owner_name, "
            " contractor_id, contractor_name, contractor_license, project_description, estimated_value, "
            " accepted_terms, status, fee_amount, permit_kind, project_name, custom_data, applicant_email_set_by) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s) "
            "RETURNING id",
            (
                temp_num,
                user["id"],
                user["username"],
                t_row["id"],
                u_row["id"],
                t_row["name"],
                u_row["name"],
                body.applicant_name.strip(),
                body.applicant_email.strip(),
                body.applicant_phone.strip(),
                body.property_address.strip(),
                body.building_name.strip(),
                body.suite_name.strip(),
                body.parcel_id.strip(),
                body.owner_name.strip(),
                resolved_cid,
                resolved_cname,
                resolved_clicense,
                body.project_description.strip(),
                body.estimated_value.strip(),
                bool(body.accepted_terms),
                init_status,
                u_row["fee_amount"] or "",
                permit_kind,
                project_name,
                json.dumps(custom_data),
                user["username"] if is_mgr and body.applicant_email.strip() else "",
            ),
        ))
        permit_id = row["id"]
        final_num = f"PRM-{year}-{permit_id:04d}"
        conn.execute(
            "UPDATE permits SET permit_number = %s WHERE id = %s",
            (final_num, permit_id),
        )
        if body.prerequisite_permit_id is not None and body.prerequisite_permit_id != permit_id:
            conn.execute(
                "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
                "VALUES (%s, %s, 'enables') ON CONFLICT DO NOTHING",
                (body.prerequisite_permit_id, permit_id),
            )
        if body.related_permit_id is not None and body.related_permit_id != permit_id and body.related_permit_id != body.prerequisite_permit_id:
            conn.execute(
                "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
                "VALUES (%s, %s, 'related') ON CONFLICT DO NOTHING",
                (body.related_permit_id, permit_id),
            )

        if is_draft:
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'Draft Saved', %s, %s)",
                (permit_id, user["username"], f"{t_row['name']} — {u_row['name']}"),
            )
            return get_permit_or_404(conn, permit_id, include_internal=is_mgr)

        initial_reviewer_emails = finalize_permit_submission(
            conn, permit_id, t_row, u_row, user, contractor_id=resolved_cid, contractor_license=resolved_clicense
        )
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        applicant_email = resolve_applicant_email(conn, result)
        pay_ctx = build_payment_context(conn, result)
        _send_submission_emails(
            request,
            permit_id,
            final_num,
            t_row["name"],
            u_row["name"],
            body.property_address.strip(),
            user,
            result,
            applicant_email,
            pay_ctx,
            initial_reviewer_emails,
            conn=conn,
        )
    return result


@router.post("", status_code=201)
def create_permit(
    body: PermitCreateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    return apply_for_permit(body, user, request=request)


_CORRECTABLE_FIELDS = (
    "applicant_name", "applicant_email", "applicant_phone", "property_address", "building_name", "suite_name",
    "parcel_id", "owner_name", "contractor_name", "contractor_license", "project_description", "estimated_value",
    "project_name", "custom_data",
)


def _record_application_corrections(conn: Conn, before: dict, after: dict, username: str) -> None:
    """Log what changed in a submitted application, so reviewers can see what differs from what they read."""
    def shown(value) -> str:
        text = json.dumps(value) if isinstance(value, dict) else str(value or "")
        return (text[:200] + "…" if len(text) > 200 else text) or "(blank)"

    changed = [f for f in _CORRECTABLE_FIELDS if (before.get(f) or "") != (after.get(f) or "")]
    if not changed:
        return
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) VALUES (%s, 'Application Corrected', %s, %s)",
        (after["id"], username, "\n".join(f"{f.replace('_', ' ').title()}: {shown(before.get(f))} -> {shown(after.get(f))}" for f in changed)),
    )
    if {"property_address", "parcel_id"} & set(changed):
        conn.execute("UPDATE permits SET parcel_verified_by = '' WHERE id = %s", (after["id"],))


def _change_draft_prerequisite(conn: Conn, permit_id: int, new_id: int | None, user: dict, is_mgr: bool) -> None:
    """Replace the draft's first prerequisite, the one its form shows. Applicants cannot replace a link to someone else's permit."""
    if new_id == permit_id:
        raise HTTPException(status_code=400, detail="A permit cannot be its own prerequisite")
    if new_id is not None:
        other = conn.execute("SELECT applicant_user_id FROM permits WHERE id = %s", (new_id,)).fetchone()
        if not other:
            raise HTTPException(status_code=400, detail="Linked permit not found")
        if not is_mgr and other["applicant_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
    first = conn.execute(
        "SELECT l.id, l.source_permit_id, p.applicant_user_id FROM permit_links l JOIN permits p ON p.id = l.source_permit_id "
        "WHERE l.target_permit_id = %s AND l.link_type = 'enables' ORDER BY l.id LIMIT 1",
        (permit_id,),
    ).fetchone()
    if first and first["source_permit_id"] == new_id:
        return
    if first:
        if not is_mgr and first["applicant_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="The city chose this prerequisite permit. Contact the city to change it.")
        conn.execute("DELETE FROM permit_links WHERE id = %s", (first["id"],))
    if new_id is not None:
        conn.execute(
            "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type) "
            "VALUES (%s, %s, 'enables') ON CONFLICT DO NOTHING",
            (new_id, permit_id),
        )


@router.patch("/{permit_id}/draft")
def update_draft_permit(  # noqa: C901
    permit_id: int,
    body: PermitDraftPatchIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    # audit-exempt: draft permit edits logged in permit_activity_log
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr and cur.get("applicant_user_id") != user["id"]:
            raise HTTPException(status_code=403, detail="You can only edit your own draft permits")
        correcting = cur["status"] == "needs_info"
        if cur["status"] != "draft" and not correcting:
            raise HTTPException(status_code=400, detail="Only drafts and applications the city has asked you to change can be edited")

        next_type_id = body.permit_type_id if body.permit_type_id is not None else cur.get("permit_type_id")
        next_use_id = body.permit_use_id if body.permit_use_id is not None else cur.get("permit_use_id")
        if correcting and (next_type_id, next_use_id) != (cur.get("permit_type_id"), cur.get("permit_use_id")):
            raise HTTPException(status_code=409, detail="The permit type and use cannot be changed after submission. Contact the city to correct them.")
        t_row = conn.execute(
            "SELECT id, name, kind FROM permit_types WHERE id = %s AND (is_active = TRUE OR %s)",
            (next_type_id, correcting),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type not found")
        u_row = conn.execute(
            "SELECT id, name, fee_amount FROM permit_uses WHERE id = %s AND permit_type_id = %s AND (is_active = TRUE OR %s)",
            (next_use_id, next_type_id, correcting),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use not found")

        next_fee = u_row["fee_amount"] or ""
        if permit_payment_received(conn, cur):
            if t_row["id"] != cur.get("permit_type_id") or u_row["id"] != cur.get("permit_use_id"):
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "A payment is already recorded on this application, so its permit type and use cannot be changed. "
                        "Contact the city to correct it."
                    ),
                )
            next_fee = cur.get("fee_amount") or ""
        if correcting:
            next_fee = cur.get("fee_amount") or ""  # already assessed; staff change it during review

        next_email = body.applicant_email.strip() if body.applicant_email is not None else None
        email_changed = next_email is not None and next_email != (cur.get("applicant_email") or "")

        next_cid, next_cname, next_clicense = next_contractor_link(conn, body, cur)
        next_custom = clean_custom_data(body.custom_data) if body.custom_data is not None else cur.get("custom_data") or {}
        conn.execute(
            "UPDATE permits SET "
            "permit_type_id = %s, permit_use_id = %s, permit_type_name = %s, permit_use_name = %s, "
            "permit_kind = %s, fee_amount = %s, "
            "applicant_name = COALESCE(%s, applicant_name), "
            "applicant_email = COALESCE(%s, applicant_email), "
            "applicant_email_set_by = CASE WHEN %s THEN %s ELSE applicant_email_set_by END, "
            "applicant_phone = COALESCE(%s, applicant_phone), "
            "property_address = COALESCE(%s, property_address), "
            "building_name = COALESCE(%s, building_name), "
            "suite_name = COALESCE(%s, suite_name), "
            "parcel_id = COALESCE(%s, parcel_id), "
            "owner_name = COALESCE(%s, owner_name), "
            "contractor_id = %s, contractor_name = %s, contractor_license = %s, "
            "project_description = COALESCE(%s, project_description), "
            "estimated_value = COALESCE(%s, estimated_value), "
            "project_name = COALESCE(%s, project_name), "
            "accepted_terms = COALESCE(%s, accepted_terms), "
            "custom_data = %s::jsonb, updated_at = now() "
            "WHERE id = %s",
            (
                t_row["id"], u_row["id"], t_row["name"], u_row["name"], t_row["kind"] or "construction", next_fee,
                body.applicant_name.strip() if body.applicant_name is not None else None,
                next_email,
                email_changed, user["username"] if is_mgr else "",
                body.applicant_phone.strip() if body.applicant_phone is not None else None,
                body.property_address.strip() if body.property_address is not None else None,
                body.building_name.strip() if body.building_name is not None else None,
                body.suite_name.strip() if body.suite_name is not None else None,
                body.parcel_id.strip() if body.parcel_id is not None else None,
                body.owner_name.strip() if body.owner_name is not None else None,
                next_cid, next_cname, next_clicense,
                body.project_description.strip() if body.project_description is not None else None,
                body.estimated_value.strip() if body.estimated_value is not None else None,
                body.project_name.strip() if body.project_name is not None else None,
                body.accepted_terms,
                json.dumps(next_custom),
                permit_id,
            ),
        )
        if "prerequisite_permit_id" in body.model_fields_set:
            if correcting:
                raise HTTPException(status_code=409, detail="The prerequisite permit cannot be changed after submission. Contact the city to correct it.")
            _change_draft_prerequisite(conn, permit_id, body.prerequisite_permit_id, user, is_mgr)
        if correcting:
            _record_application_corrections(conn, cur, get_permit_or_404(conn, permit_id), user["username"])
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.post("/{permit_id}/resubmit")
def resubmit_corrected_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """Send an application back to the city after correcting what it asked for."""
    # audit-exempt: resubmission logged in permit_activity_log
    with pool.connection() as conn, conn.transaction():
        if not conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone():
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr and cur.get("applicant_user_id") != user["id"]:
            raise HTTPException(status_code=403, detail="You can only send back your own applications")
        if cur["status"] != "needs_info":
            raise HTTPException(status_code=400, detail="The city has not asked for changes to this application")
        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields FROM permit_types WHERE id = %s",
            (cur.get("permit_type_id"),),
        ).fetchone()
        if t_row:
            validate_submission_fields(t_row, cur)
        reopen_on_applicant_resubmission(conn, permit_id, user["username"])
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        notify_permit_staff(
            "permits_activity",
            result,
            "Applicant Resubmitted",
            "The applicant sent the application back after the city asked for changes.",
            user["username"],
            request=request,
            conn=conn,
        )
    return result


@router.post("/{permit_id}/submit")
def submit_draft_permit(
    permit_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    # audit-exempt: permit submission logged in permit_activity_log
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr and cur.get("applicant_user_id") != user["id"]:
            raise HTTPException(status_code=403, detail="You can only submit your own draft permits")
        if cur["status"] != "draft":
            raise HTTPException(status_code=400, detail="Only draft permits can be submitted")

        refuse_if_sold_by_module(conn, cur.get("permit_type_id"))

        t_row = conn.execute(
            "SELECT id, name, kind, required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment "
            "FROM permit_types WHERE id = %s AND is_active = TRUE",
            (cur.get("permit_type_id"),),
        ).fetchone()
        if not t_row:
            raise HTTPException(status_code=400, detail="Selected permit type not found")
        u_row = conn.execute(
            "SELECT id, name, fee_amount, upfront_fee_cents, escrow_cents FROM permit_uses "
            "WHERE id = %s AND permit_type_id = %s AND is_active = TRUE",
            (cur.get("permit_use_id"), cur.get("permit_type_id")),
        ).fetchone()
        if not u_row:
            raise HTTPException(status_code=400, detail="Selected permit use not found")

        validate_submission_fields(t_row, cur)
        cid = cur.get("contractor_id")
        clicense = cur.get("contractor_license") or ""

        conn.execute(
            "UPDATE permits SET status = 'submitted', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
        initial_reviewer_emails = finalize_permit_submission(
            conn, permit_id, t_row, u_row, user, contractor_id=cid, contractor_license=clicense
        )
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        applicant_email = resolve_applicant_email(conn, result)
        pay_ctx = build_payment_context(conn, result)
        _send_submission_emails(
            request,
            permit_id,
            result["permit_number"],
            t_row["name"],
            u_row["name"],
            (cur.get("property_address") or "").strip(),
            user,
            result,
            applicant_email,
            pay_ctx,
            initial_reviewer_emails,
            conn=conn,
        )
    return result


_ACTIVE_STEP_SQL = (
    "EXISTS (SELECT 1 FROM permit_workflow_steps w WHERE w.permit_id = permits.id AND w.status = 'in_progress' AND {})"
)
# Review-queue filters that are not permit statuses; keep in step with PermitsReviewPage.jsx.
_QUEUE_FILTER_SQL = {
    "needs_action": "status IN ('submitted', 'under_review', 'approved')",
    "waiting_on_me": "(" + _ACTIVE_STEP_SQL.format("w.assigned_to = %s")
    + " OR (assigned_to = %s AND status NOT IN ('approved', 'issued', 'denied', 'closed')))",
    "outstanding_review": _ACTIVE_STEP_SQL.format("(w.department <> '' OR w.assigned_to <> '')"),
    "statutory_clock": "COALESCE(planning_data->>'complete_date', '') <> ''",
    "expiring": f"expires_at <= {CITY_TODAY_SQL} + 30",
    "annual_license": "permit_kind = 'annual_license'",
}


@router.get("/export.csv")
def export_permits_csv(
    status: str | None = Query(None, max_length=64),
    q: str = Query("", max_length=200),
    user: dict = Depends(require_permission("permits.manage")),
):
    clauses = []
    params: list = []
    queue_filter = _QUEUE_FILTER_SQL.get(status or "")
    if queue_filter:
        clauses.append(sql.SQL("status <> 'draft'"))
        clauses.append(sql.SQL(queue_filter))
        params.extend([user["username"]] * queue_filter.count("%s"))
    elif status and status != "all":
        clauses.append(sql.SQL("status = %s"))
        params.append(status)
    else:
        clauses.append(sql.SQL("status <> 'draft'"))
    ql = q.strip()
    if ql:
        like = f"%{ql}%"
        clauses.append(
            sql.SQL(
                "(permit_number ILIKE %s OR permit_type_name ILIKE %s OR permit_use_name ILIKE %s "
                "OR applicant_name ILIKE %s OR property_address ILIKE %s OR parcel_id ILIKE %s)"
            )
        )
        params.extend([like] * 6)
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT permit_number, status, permit_type_name, permit_use_name, "
                "       applicant_name, applicant_email, property_address, parcel_id, "
                "       fee_amount, payment_status, assigned_to, issued_at, expires_at, created_at "
                "FROM permits WHERE {} ORDER BY created_at DESC, id DESC LIMIT 10000"
            ).format(where_sql),
            params,
        ).fetchall()

    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow([
        "Permit Number", "Status", "Permit Type", "Permit Use",
        "Applicant Name", "Applicant Email", "Property Address", "Parcel ID",
        "Fee Amount", "Payment Status", "Assigned To", "Issued At", "Expires At", "Created At",
    ])
    for r in rows:
        w.writerow([
            r["permit_number"], r["status"], r["permit_type_name"], r["permit_use_name"],
            r["applicant_name"], r["applicant_email"], r["property_address"], r["parcel_id"],
            r["fee_amount"], r["payment_status"], r["assigned_to"],
            r["issued_at"].isoformat() if r["issued_at"] else "",
            r["expires_at"].isoformat() if r["expires_at"] else "",
            r["created_at"].isoformat() if r["created_at"] else "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="permits_export.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("")
def list_all_permits(response: Response, _: dict = Depends(require_permission("permits.manage")), limit: Limit = PAGE_SIZE, offset: Offset = 0):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM permits WHERE status <> 'draft' ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s").format(sql.SQL(_PERMIT_COLS)),
            (limit + 1, offset),
        ).fetchall()
        rows = cut_page(response, rows, limit, offset)
        return hydrate_permits(conn, rows)


def _expiry_assignment(expires_at: str | None) -> tuple[sql.Composable, tuple]:
    """The extra SET clause and value for a new expiration date, empty when none was sent."""
    if expires_at is None:
        return sql.SQL(""), ()
    exp_val = expires_at.strip()
    if exp_val == "":
        return sql.SQL(", expires_at = NULL"), ()
    try:
        date.fromisoformat(exp_val)
    except ValueError:
        raise HTTPException(status_code=400, detail="Expiration date must be YYYY-MM-DD") from None
    return sql.SQL(", expires_at = %s"), (exp_val,)


def _save_permit_fields(conn: Conn, permit_id: int, body: PermitPatchIn, cur: dict, user: dict) -> None:
    """Write the edited columns. The caller holds the permit's row lock."""
    next_cid, next_cname, next_clicense = next_contractor_link(conn, body, cur)
    exp_clause, exp_params = _expiry_assignment(body.expires_at)
    if body.assessment_final_date is not None:
        final_date = parse_optional_date(body.assessment_final_date, "Assessment final date must be YYYY-MM-DD")
        conn.execute("UPDATE permits SET assessment_final_date = %s WHERE id = %s", (final_date, permit_id))
    # Before the update below, so that a payment status sent with the new fee wins over the recomputed one.
    next_fee = body.fee_amount.strip() if body.fee_amount is not None else None
    if (
        next_fee is not None and next_fee != cur["fee_amount"]
        and override_assessed_fee(conn, permit_id, cur["status"], next_fee, user["username"])
    ):
        next_fee = None  # the ledger has set the formatted total
    conn.execute(
        sql.SQL(
            "UPDATE permits SET "
            "fee_amount = COALESCE(%s, fee_amount), "
            "payment_status = COALESCE(%s, payment_status), "
            "review_notes = COALESCE(%s, review_notes), "
            "assigned_to = COALESCE(%s, assigned_to), "
            "applicant_name = COALESCE(%s, applicant_name), "
            "applicant_email = COALESCE(%s, applicant_email), "
            "applicant_email_set_by = CASE WHEN %s THEN %s ELSE applicant_email_set_by END, "
            "applicant_phone = COALESCE(%s, applicant_phone), "
            "property_address = COALESCE(%s, property_address), "
            "building_name = COALESCE(%s, building_name), "
            "suite_name = COALESCE(%s, suite_name), "
            "parcel_id = COALESCE(%s, parcel_id), "
            "owner_name = COALESCE(%s, owner_name), "
            "contractor_id = %s, "
            "contractor_name = %s, "
            "contractor_license = %s, "
            "project_description = COALESCE(%s, project_description), "
            "estimated_value = COALESCE(%s, estimated_value), "
            "project_name = COALESCE(%s, project_name), "
            "custom_data = COALESCE(%s::jsonb, custom_data), "
            "planning_data = COALESCE(%s::jsonb, planning_data), "
            "reviewed_by = %s, "
            "updated_at = now(){} "
            "WHERE id = %s"
        ).format(exp_clause),
        (
            next_fee,
            body.payment_status,
            body.review_notes.strip() if body.review_notes is not None else None,
            body.assigned_to.strip() if body.assigned_to is not None else None,
            body.applicant_name.strip() if body.applicant_name is not None else None,
            body.applicant_email.strip() if body.applicant_email is not None else None,
            body.applicant_email is not None and body.applicant_email.strip() != (cur.get("applicant_email") or ""),
            user["username"],
            body.applicant_phone.strip() if body.applicant_phone is not None else None,
            body.property_address.strip() if body.property_address is not None else None,
            body.building_name.strip() if body.building_name is not None else None,
            body.suite_name.strip() if body.suite_name is not None else None,
            body.parcel_id.strip() if body.parcel_id is not None else None,
            body.owner_name.strip() if body.owner_name is not None else None,
            next_cid,
            next_cname,
            next_clicense,
            body.project_description.strip() if body.project_description is not None else None,
            body.estimated_value.strip() if body.estimated_value is not None else None,
            body.project_name.strip() if body.project_name is not None else None,
            json.dumps(clean_custom_data(body.custom_data)) if body.custom_data is not None else None,
            json.dumps(clean_planning_data(body.planning_data)) if body.planning_data is not None else None,
            user["username"],
            *exp_params,
            permit_id,
        ),
    )
    if body.applicant_email is not None and body.applicant_email.strip() != (cur.get("applicant_email") or ""):
        link_counter_applications(conn, permit_id=permit_id)


def _confirm_parcel(conn: Conn, permit_id: int, body: PermitPatchIn, cur: dict, user: dict) -> list[str]:
    """Record whether the parcel was confirmed, and describe the change."""
    changes: list[str] = []
    if body.parcel_verified is not None and body.parcel_verified != cur["parcel_verified"]:
        conn.execute(
            "UPDATE permits SET parcel_verified_by = %s WHERE id = %s",
            (user["username"] if body.parcel_verified else "", permit_id),
        )
        if body.parcel_verified:
            file_permit_surveys(conn, get_permit_or_404(conn, permit_id), user["username"])
        changes.append("Parcel Confirmed" if body.parcel_verified else "Parcel Not Confirmed")
    return changes


def _describe_decision_changes(body: PermitPatchIn, cur: dict, changes: list[str], email_changes: list[str]) -> None:
    """Status, money and assignment changes, for the activity log and the staff email."""
    if body.status is not None and body.status != cur["status"]:
        changes.append(f"Status -> {body.status}")
        email_changes.append(f"Status: {cur['status']} -> {body.status}")
    if body.payment_status is not None and body.payment_status != cur["payment_status"]:
        changes.append(f"Payment -> {body.payment_status}")
        email_changes.append(f"Payment Status: {cur['payment_status']} -> {body.payment_status}")
    if body.fee_amount is not None and body.fee_amount.strip() != cur["fee_amount"]:
        changes.append(f"Fee -> {body.fee_amount.strip()}")
        email_changes.append(f"Fee Amount: {body.fee_amount.strip()}")
    if body.assigned_to is not None and body.assigned_to.strip() != cur["assigned_to"]:
        changes.append(f"Assigned -> {body.assigned_to.strip()}")
        email_changes.append(f"Assigned To: {body.assigned_to.strip() or '(unassigned)'}")


def _describe_detail_changes(body: PermitPatchIn, cur: dict, changes: list[str], email_changes: list[str]) -> None:
    """Changes to the application's details."""
    changed_detail_fields = [
        fld for fld in (
            "applicant_name", "applicant_email", "applicant_phone", "property_address",
            "building_name", "suite_name", "parcel_id", "owner_name",
            "contractor_name", "contractor_license", "project_description", "estimated_value",
            "project_name",
        )
        if getattr(body, fld) is not None and getattr(body, fld).strip() != (cur.get(fld) or "")
    ]
    if changed_detail_fields:
        changes.append("Application Details Updated")
        email_changes.append("Updated Fields: " + ", ".join(f.replace("_", " ") for f in changed_detail_fields))
    if body.custom_data is not None:
        email_changes.append("Custom Application Fields updated")
    if body.planning_data is not None:
        email_changes.append("Planning & Zoning Data updated")
    if body.expires_at is not None:
        email_changes.append(f"Expiration Date: {body.expires_at.strip() or '(cleared)'}")
    if body.assessment_final_date is not None and body.assessment_final_date.strip() != (cur["assessment_final_date"] or ""):
        label = f"Assessment Final Date -> {body.assessment_final_date.strip() or '(cleared)'}"
        changes.append(label)
        email_changes.append(label)


def _log_permit_activity(
    conn: Conn, permit_id: int, body: PermitPatchIn, user: dict,
    changes: list[str], notes_changed: bool,
) -> None:
    if changes or notes_changed:
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (
                permit_id,
                ", ".join(changes) if changes else "Review Updated",
                user["username"],
                (body.review_notes or "").strip(),
            ),
        )


def _send_permit_update_notices(
    conn: Conn, request: Request, body: PermitPatchIn, cur: dict, user: dict, result: dict,
    status_change, next_status: str, applicant_email: str, email_changes: list[str],
) -> None:
    """Tell the applicant and the staff what changed."""
    status_changed = body.status is not None and body.status != cur["status"]
    fee_changed = body.fee_amount is not None and body.fee_amount.strip() != cur["fee_amount"]
    approved = bool(status_change) and next_status == "approved"
    pay_ctx = build_payment_context(conn, result) if fee_changed or approved else {"payable": False}
    if status_change:
        owed = f"{payment_request_text(result, pay_ctx)}{escrow_notice(result)}".strip() if approved else ""
        notify_permit_status_change(status_change, request=request, payment_text=owed, conn=conn)
    if fee_changed and not approved and pay_ctx["payable"] and applicant_email:
        send_permit_payment_request(applicant_email, result, pay_ctx, request=request, conn=conn)
    if email_changes:
        action_summary = f"Status: {body.status}" if status_changed else "Details Updated"
        notify_permit_staff(
            "permits_updated",
            result,
            action_summary,
            "\n".join(email_changes),
            user["username"],
            request=request,
            conn=conn,
        )


@router.patch("/{permit_id}")
def update_permit(
    permit_id: int,
    body: PermitPatchIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    if body.status is not None and body.status not in PERMIT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid permit status")
    if body.payment_status is not None and body.payment_status not in PAYMENT_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid payment status")

    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id)
        applicant_email = resolve_applicant_email(conn, cur)
        next_status = body.status if body.status is not None else cur["status"]
        _save_permit_fields(conn, permit_id, body, cur, user)
        status_change = None
        if next_status != cur["status"]:
            status_change = apply_permit_status_change(
                conn,
                permit_id,
                next_status,
                user,
                override_compliance=body.override_compliance,
                override_gates=body.override_gates,
                override_unpaid_balance=body.override_unpaid_balance,
                set_expiration=body.expires_at is None,
                log_activity=False,
            )
        changes = _confirm_parcel(conn, permit_id, body, cur, user)
        email_changes: list[str] = []
        _describe_decision_changes(body, cur, changes, email_changes)
        _describe_detail_changes(body, cur, changes, email_changes)
        notes_changed = body.review_notes is not None and body.review_notes.strip() != cur["review_notes"]
        if notes_changed:
            email_changes.append("Review Notes updated")
        if status_change and next_status == "closed" and body.override_unpaid_balance and int((cur.get("fee_summary") or {}).get("balance_due_cents") or 0) > 0:
            changes.append("Closed with Unpaid Balance Override")
            email_changes.append("Closed with unpaid balance override")
        if next_status == "issued":
            maybe_trigger_as_built_pending(conn, permit_id)
        if body.payment_status == "paid" and maybe_auto_issue_permit(conn, permit_id, user["username"]):
            changes.append("Auto-Issued on Payment")
            email_changes.append("Status: Auto-Issued upon payment confirmation")
        _log_permit_activity(conn, permit_id, body, user, changes, notes_changed)
        if (changes or notes_changed) and not status_change:  # a status change writes its own audit entry
            record_audit(
                user["username"], "permit.updated", "permits", cur["permit_number"],
                f"{cur['permit_number']}: {', '.join(changes) or 'Review notes updated'}", conn=conn,
            )
        result = get_permit_or_404(conn, permit_id, include_internal=has_permission(user, "permits.manage"))
        _send_permit_update_notices(
            conn, request, body, cur, user, result, status_change, next_status, applicant_email, email_changes
        )
    return result


@router.delete("/{permit_id}")
def delete_permit(permit_id: int, user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    require_not_demo_mode("Deleting permits")
    with pool.connection() as conn, conn.transaction():
        cur_row = conn.execute(
            "SELECT id, applicant_user_id, status, payment_status FROM permits WHERE id = %s FOR UPDATE",
            (permit_id,),
        ).fetchone()
        if not cur_row:
            raise HTTPException(status_code=404, detail="Permit not found")
        is_mgr = has_permission(user, "permits.manage")
        if not is_mgr:
            if cur_row["applicant_user_id"] != user["id"] or cur_row["status"] != "draft":
                raise HTTPException(status_code=403, detail="You can only delete your own draft permits")
            if permit_payment_received(conn, {"id": permit_id, "payment_status": cur_row["payment_status"]}):
                raise HTTPException(status_code=409, detail="A payment is recorded on this application. Contact the city to cancel it.")
        keys = [
            r["object_key"]
            for r in conn.execute(
                "SELECT object_key FROM permit_documents WHERE permit_id = %s", (permit_id,)
            ).fetchall()
        ]
        if is_mgr:
            row = conn.execute("DELETE FROM permits WHERE id = %s RETURNING id, permit_number", (permit_id,)).fetchone()
        else:
            row = conn.execute(
                "DELETE FROM permits WHERE id = %s AND status = 'draft' RETURNING id, permit_number",
                (permit_id,),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=409, detail="Permit could not be deleted in its current state")
    remove_storage_objects(keys)
    record_audit(user["username"], "permit.deleted", "permits", row["permit_number"], f"Deleted permit {row['permit_number']}")
    return {"deleted": True, "id": permit_id}


# ------------------------------------------------------------------ catalog & portal settings admin
@router.get("/admin/catalog")
def get_admin_catalog(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        return load_catalog(conn, active_only=False)


@router.put("/admin/settings")
def update_portal_settings(
    body: PortalSettingsIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Updating permit portal settings")
    raw_fee = body.fee_schedule_url or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_fee) or "\\" in raw_fee or "%5c" in raw_fee.lower():
        raise HTTPException(status_code=400, detail="Fee schedule URL contains invalid characters")
    fee_url = raw_fee.strip()
    if fee_url:
        parsed_fee = urlsplit(fee_url)
        is_safe_rel = fee_url.startswith("/") and not fee_url.startswith("//") and not parsed_fee.scheme and not parsed_fee.netloc
        is_safe_http = parsed_fee.scheme.lower() in ("http", "https") and bool(parsed_fee.netloc)
        if not (is_safe_rel or is_safe_http):
            raise HTTPException(status_code=400, detail="Fee schedule URL must be an http(s) URL or relative path")
    raw_pay = body.payment_url or ""
    if any(ord(c) < 32 or c == "\x7f" for c in raw_pay) or "\\" in raw_pay or "%5c" in raw_pay.lower():
        raise HTTPException(status_code=400, detail="Payment URL contains invalid characters")
    pay_url = raw_pay.strip()
    if pay_url:
        parsed_pay = urlsplit(pay_url)
        if parsed_pay.scheme.lower() not in ("http", "https") or not parsed_pay.netloc:
            raise HTTPException(status_code=400, detail="Payment URL must start with http:// or https://")
    brackets_json: str | None = None
    if body.valuation_brackets is not None:
        if sum(1 for b in body.valuation_brackets if b.max_valuation is None) > 1:
            raise HTTPException(status_code=400, detail="Only one valuation bracket may have an open-ended upper limit")
        normalized_brackets = normalize_valuation_brackets([b.model_dump() for b in body.valuation_brackets])
        brackets_json = json.dumps(normalized_brackets)
    with pool.connection() as conn:
        if brackets_json is not None:
            conn.execute(
                "INSERT INTO permit_portal_settings "
                "(id, general_instructions, required_documents_note, fee_schedule_url, "
                " fee_schedule_label, payment_instructions, payment_url, valuation_brackets, updated_at) "
                "VALUES (1, %s, %s, %s, %s, %s, %s, %s::jsonb, now()) "
                "ON CONFLICT (id) DO UPDATE SET "
                "general_instructions = EXCLUDED.general_instructions, "
                "required_documents_note = EXCLUDED.required_documents_note, "
                "fee_schedule_url = EXCLUDED.fee_schedule_url, "
                "fee_schedule_label = EXCLUDED.fee_schedule_label, "
                "payment_instructions = EXCLUDED.payment_instructions, "
                "payment_url = EXCLUDED.payment_url, "
                "valuation_brackets = EXCLUDED.valuation_brackets, "
                "updated_at = now()",
                (
                    body.general_instructions.strip(),
                    body.required_documents_note.strip(),
                    fee_url,
                    body.fee_schedule_label.strip(),
                    body.payment_instructions.strip(),
                    pay_url,
                    brackets_json,
                ),
            )
        else:
            conn.execute(
                "INSERT INTO permit_portal_settings "
                "(id, general_instructions, required_documents_note, fee_schedule_url, "
                " fee_schedule_label, payment_instructions, payment_url, updated_at) "
                "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
                "ON CONFLICT (id) DO UPDATE SET "
                "general_instructions = EXCLUDED.general_instructions, "
                "required_documents_note = EXCLUDED.required_documents_note, "
                "fee_schedule_url = EXCLUDED.fee_schedule_url, "
                "fee_schedule_label = EXCLUDED.fee_schedule_label, "
                "payment_instructions = EXCLUDED.payment_instructions, "
                "payment_url = EXCLUDED.payment_url, "
                "updated_at = now()",
                (
                    body.general_instructions.strip(),
                    body.required_documents_note.strip(),
                    fee_url,
                    body.fee_schedule_label.strip(),
                    body.payment_instructions.strip(),
                    pay_url,
                ),
            )
        record_audit(user["username"], "permits.portal_settings_updated", "permit_portal_settings", "1", "Updated permit portal settings", conn=conn)
        return load_settings(conn)


_MAX_LINKS_PER_PERMIT = env_settings.max_links_per_permit


@router.post("/{permit_id}/links")
def add_permit_link(
    permit_id: int,
    body: PermitLinkIn,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    if body.related_permit_id == permit_id:
        raise HTTPException(status_code=400, detail="Cannot link a permit to itself")
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,))
        cur = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        check_permit_access(cur, user)
        if not is_mgr:
            if cur["status"] in ("denied", "withdrawn", "expired", "closed"):
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot link permits on a {cur['status']} permit",
                )
            if body.relationship in ("enables", "enabled_by") and cur["status"] != "draft":
                raise HTTPException(
                    status_code=403,
                    detail="Prerequisite permit links can only be added by staff after submission",
                )
            link_row = conn.execute(
                "SELECT COUNT(*) FROM permit_links WHERE source_permit_id = %s OR target_permit_id = %s",
                (permit_id, permit_id),
            ).fetchone()
            link_count = link_row[0] if link_row else 0
            if isinstance(link_count, int) and link_count >= _MAX_LINKS_PER_PERMIT:
                raise HTTPException(
                    status_code=429,
                    detail=f"Maximum number of linked permits reached ({_MAX_LINKS_PER_PERMIT})",
                )
        other = conn.execute(
            "SELECT id, applicant_user_id, permit_number FROM permits WHERE id = %s",
            (body.related_permit_id,),
        ).fetchone()
        if not other:
            raise HTTPException(status_code=404, detail="Related permit not found")
        if not is_mgr and other["applicant_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
        if body.relationship == "enabled_by":
            src_id, tgt_id, ltype = body.related_permit_id, permit_id, "enables"
        elif body.relationship == "enables":
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "enables"
        else:
            src_id, tgt_id, ltype = permit_id, body.related_permit_id, "related"
        conn.execute(
            "INSERT INTO permit_links (source_permit_id, target_permit_id, link_type, notes) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT (source_permit_id, target_permit_id, link_type) DO NOTHING",
            (src_id, tgt_id, ltype, body.notes.strip()),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Linked Permit', %s, %s)",
            (permit_id, user["username"], f"{body.relationship} -> {other['permit_number']}"),
        )
        record_audit(
            user["username"],
            "permits.link_added",
            "permits",
            str(permit_id),
            f"{body.relationship} -> {other['permit_number']}",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.delete("/{permit_id}/links/{link_id}")
def delete_permit_link(
    permit_id: int,
    link_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    require_not_demo_mode("Deleting permit links")
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn, conn.transaction():
        cur = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        check_permit_access(cur, user)
        link = conn.execute(
            "SELECT id, source_permit_id, target_permit_id, link_type "
            "FROM permit_links WHERE id = %s AND (source_permit_id = %s OR target_permit_id = %s)",
            (link_id, permit_id, permit_id),
        ).fetchone()
        if not link:
            raise HTTPException(status_code=404, detail="Permit link not found")
        if not is_mgr:
            if cur["status"] != "draft":
                raise HTTPException(status_code=403, detail="Only staff can remove permit links after submission")
            if (link["link_type"] or "").lower() == "enables":
                raise HTTPException(status_code=403, detail="Prerequisite permit links can only be removed by staff")
            other_id = link["target_permit_id"] if link["source_permit_id"] == permit_id else link["source_permit_id"]
            other = conn.execute(
                "SELECT applicant_user_id FROM permits WHERE id = %s",
                (other_id,),
            ).fetchone()
            if not other or other["applicant_user_id"] != user["id"]:
                raise HTTPException(status_code=403, detail="Cannot remove a link to another applicant's permit")
        conn.execute("DELETE FROM permit_links WHERE id = %s", (link_id,))
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Unlinked Permit', %s, %s)",
            (permit_id, user["username"], f"Removed {link['link_type']} link #{link_id}"),
        )
        record_audit(
            user["username"],
            "permits.link_deleted",
            "permit_links",
            link_id,
            f"Removed {link['link_type']} link #{link_id} from permit #{permit_id}",
            conn=conn,
        )
        return get_permit_or_404(conn, permit_id, include_internal=is_mgr)


@router.post("/{permit_id}/as-built/review")
def review_as_built(
    permit_id: int,
    body: AsBuiltReviewIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn, conn.transaction():
        locked = conn.execute("SELECT id FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
        if not locked:
            raise HTTPException(status_code=404, detail="Permit not found")
        cur = get_permit_or_404(conn, permit_id, include_internal=True)
        require_as_built_approver(conn, cur, user)
        notes_txt = body.notes.strip()
        if body.action == "approve":
            conn.execute(
                "UPDATE permits SET as_built_status = 'approved', "
                "as_built_approved_by = %s, as_built_approved_at = now(), updated_at = now() "
                "WHERE id = %s",
                (user["username"], permit_id),
            )
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'As-Built Approved', %s, %s)",
                (permit_id, user["username"], notes_txt or "As-built drawing approved."),
            )
            record_audit(user["username"], "permits.as_built_approve", "permits", permit_id, f"Approved As-Built for {cur['permit_number']}", conn=conn)
        else:
            conn.execute(
                "UPDATE permits SET as_built_status = 'revision_requested', "
                "as_built_approved_by = '', as_built_approved_at = NULL, updated_at = now() "
                "WHERE id = %s",
                (permit_id,),
            )
            conn.execute(
                "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
                "VALUES (%s, 'As-Built Revisions Requested', %s, %s)",
                (permit_id, user["username"], notes_txt or "Revisions requested on as-built drawing."),
            )
            record_audit(user["username"], "permits.as_built_revision", "permits", permit_id, f"Requested As-Built revisions for {cur['permit_number']}", conn=conn)
        updated = get_permit_or_404(conn, permit_id, include_internal=True)
        applicant_email = resolve_applicant_email(conn, updated)
        if applicant_email:
            subj_action = "As-Built Approved" if body.action == "approve" else "As-Built Revisions Requested"
            send_direct_email(
                [applicant_email],
                f"[DocketHall] {subj_action} — Permit {updated['permit_number']}",
                f"Your As-Built drawing for permit {updated['permit_number']} ({updated['property_address']}) status is now: {updated['as_built_status'].replace('_', ' ')}.\n\n{notes_txt}",
                link_path=f"/app#my-permits/{permit_id}",
                request=request,
                conn=conn,
            )
    return updated


@contextmanager
def _saving_catalog_entry(kind: str):
    try:
        yield
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail=f"A permit {kind} with this name already exists") from exc
    except ForeignKeyViolation as exc:
        raise HTTPException(status_code=404, detail="Permit type not found") from exc


@router.post("/admin/types", status_code=201)
def create_permit_type(body: PermitTypeIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Permit type name is required")
    req_fields = clean_required_fields(body.required_fields) or []
    c_fields = clean_custom_fields(body.custom_fields) or []
    wf_steps = clean_workflow_template(body.workflow_template) or []
    with _saving_catalog_entry("type"), pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO permit_types "
            "(name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            " pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            " requires_as_built, as_built_requirements_text, as_built_approver_role) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            "          pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "          requires_as_built, as_built_requirements_text, as_built_approver_role",
            (
                name,
                body.description.strip(),
                body.sort_order,
                body.is_active,
                body.kind,
                body.expiration_rule,
                json.dumps(req_fields),
                json.dumps(c_fields),
                json.dumps(wf_steps),
                body.pricing_mode,
                body.base_fee_cents,
                max(0, int(body.state_surcharge_cents or 0)),
                bool(body.auto_issue_on_payment),
                bool(body.requires_as_built),
                body.as_built_requirements_text.strip(),
                body.as_built_approver_role,
            ),
        ))
        record_audit(user["username"], "permits.type_created", "permit_types", row["id"], f"Created permit type '{row['name']}'", conn=conn)
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "sort_order": row["sort_order"],
        "is_active": bool(row["is_active"]),
        "kind": row["kind"],
        "expiration_rule": row["expiration_rule"],
        "required_fields": list(row["required_fields"]) if isinstance(row["required_fields"], list) else [],
        "custom_fields": list(row["custom_fields"]) if isinstance(row["custom_fields"], list) else [],
        "workflow_template": effective_workflow_template(row["workflow_template"], row["kind"] or "construction"),
        "pricing_mode": row["pricing_mode"] or "quote_required",
        "base_fee_cents": row["base_fee_cents"],
        "state_surcharge_cents": int(row["state_surcharge_cents"] or 0),
        "auto_issue_on_payment": bool(row["auto_issue_on_payment"]),
        "requires_as_built": bool(row["requires_as_built"]),
        "as_built_requirements_text": row["as_built_requirements_text"] or "",
        "as_built_approver_role": row["as_built_approver_role"] or "city_engineer",
    }


@router.patch("/admin/types/{type_id}")
def update_permit_type(type_id: int, body: PermitTypePatch, user: dict = Depends(require_permission("permits.manage"))):
    clean_req = clean_required_fields(body.required_fields)
    clean_custom = clean_custom_fields(body.custom_fields)
    clean_wf = clean_workflow_template(body.workflow_template)
    base_fee_set = "base_fee_cents" in body.model_fields_set
    with _saving_catalog_entry("type"), pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_types SET "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_active = COALESCE(%s, is_active), "
            "kind = COALESCE(%s, kind), "
            "expiration_rule = COALESCE(%s, expiration_rule), "
            "required_fields = COALESCE(%s::jsonb, required_fields), "
            "custom_fields = COALESCE(%s::jsonb, custom_fields), "
            "workflow_template = COALESCE(%s::jsonb, workflow_template), "
            "pricing_mode = COALESCE(%s, pricing_mode), "
            "base_fee_cents = CASE WHEN %s THEN %s ELSE base_fee_cents END, "
            "state_surcharge_cents = COALESCE(%s, state_surcharge_cents), "
            "auto_issue_on_payment = COALESCE(%s, auto_issue_on_payment), "
            "requires_as_built = COALESCE(%s, requires_as_built), "
            "as_built_requirements_text = COALESCE(%s, as_built_requirements_text), "
            "as_built_approver_role = COALESCE(%s, as_built_approver_role) "
            "WHERE id = %s RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            "                        pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "                        requires_as_built, as_built_requirements_text, as_built_approver_role",
            (
                body.name.strip() if body.name is not None else None,
                body.description.strip() if body.description is not None else None,
                body.sort_order,
                body.is_active,
                body.kind,
                body.expiration_rule,
                json.dumps(clean_req) if clean_req is not None else None,
                json.dumps(clean_custom) if clean_custom is not None else None,
                json.dumps(clean_wf) if clean_wf is not None else None,
                body.pricing_mode,
                base_fee_set,
                body.base_fee_cents,
                max(0, int(body.state_surcharge_cents)) if body.state_surcharge_cents is not None else None,
                body.auto_issue_on_payment,
                body.requires_as_built,
                body.as_built_requirements_text.strip() if body.as_built_requirements_text is not None else None,
                body.as_built_approver_role,
                type_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
        record_audit(user["username"], "permits.type_updated", "permit_types", row["id"], f"Updated permit type '{row['name']}'", conn=conn)
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "sort_order": row["sort_order"],
        "is_active": bool(row["is_active"]),
        "kind": row["kind"],
        "expiration_rule": row["expiration_rule"],
        "required_fields": list(row["required_fields"]) if isinstance(row["required_fields"], list) else [],
        "custom_fields": list(row["custom_fields"]) if isinstance(row["custom_fields"], list) else [],
        "workflow_template": effective_workflow_template(row["workflow_template"], row["kind"] or "construction"),
        "pricing_mode": row["pricing_mode"] or "quote_required",
        "base_fee_cents": row["base_fee_cents"],
        "state_surcharge_cents": int(row["state_surcharge_cents"] or 0),
        "auto_issue_on_payment": bool(row["auto_issue_on_payment"]),
        "requires_as_built": bool(row["requires_as_built"]),
        "as_built_requirements_text": row["as_built_requirements_text"] or "",
        "as_built_approver_role": row["as_built_approver_role"] or "city_engineer",
    }


@router.delete("/admin/types/{type_id}")
def delete_permit_type(type_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit types")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_types WHERE id = %s RETURNING id, name", (type_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
        record_audit(user["username"], "permits.type_deleted", "permit_types", type_id, f"Deleted permit type '{row['name']}'", conn=conn)
    return {"deleted": True, "id": type_id}


@router.post("/admin/uses", status_code=201)
def create_permit_use(body: PermitUseIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Permit use name is required")
    with _saving_catalog_entry("use"), pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO permit_uses "
            "(permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents",
            (
                body.permit_type_id,
                name,
                body.description.strip(),
                body.fee_amount.strip(),
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip(),
                body.upfront_fee_cents,
                body.escrow_cents,
            ),
        ))
        record_audit(user["username"], "permits.use_created", "permit_uses", row["id"], f"Created permit use '{row['name']}'", conn=conn)
    return {
        "id": row["id"], "permit_type_id": row["permit_type_id"], "name": row["name"], "description": row["description"],
        "fee_amount": row["fee_amount"], "requires_plans": bool(row["requires_plans"]), "requires_coi": bool(row["requires_coi"]),
        "requires_survey": bool(row["requires_survey"]), "sort_order": row["sort_order"], "is_active": bool(row["is_active"]),
        "gl_account_code": row["gl_account_code"],
        "upfront_fee_cents": row["upfront_fee_cents"],
        "escrow_cents": int(row["escrow_cents"] or 0),
    }


@router.patch("/admin/uses/{use_id}")
def update_permit_use(use_id: int, body: PermitUsePatch, user: dict = Depends(require_permission("permits.manage"))):
    with _saving_catalog_entry("use"), pool.connection() as conn:
        row = conn.execute(
            "UPDATE permit_uses SET "
            "permit_type_id = COALESCE(%s, permit_type_id), "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "fee_amount = COALESCE(%s, fee_amount), "
            "requires_plans = COALESCE(%s, requires_plans), "
            "requires_coi = COALESCE(%s, requires_coi), "
            "requires_survey = COALESCE(%s, requires_survey), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_active = COALESCE(%s, is_active), "
            "gl_account_code = COALESCE(%s, gl_account_code), "
            "upfront_fee_cents = CASE WHEN %s THEN %s ELSE upfront_fee_cents END, "
            "escrow_cents = COALESCE(%s, escrow_cents) "
            "WHERE id = %s "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents",
            (
                body.permit_type_id,
                body.name.strip() if body.name is not None else None,
                body.description.strip() if body.description is not None else None,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip() if body.gl_account_code is not None else None,
                "upfront_fee_cents" in body.model_fields_set,
                body.upfront_fee_cents,
                body.escrow_cents,
                use_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
        record_audit(user["username"], "permits.use_updated", "permit_uses", row["id"], f"Updated permit use '{row['name']}'", conn=conn)
    return {
        "id": row["id"], "permit_type_id": row["permit_type_id"], "name": row["name"], "description": row["description"],
        "fee_amount": row["fee_amount"], "requires_plans": bool(row["requires_plans"]), "requires_coi": bool(row["requires_coi"]),
        "requires_survey": bool(row["requires_survey"]), "sort_order": row["sort_order"], "is_active": bool(row["is_active"]),
        "gl_account_code": row["gl_account_code"],
        "upfront_fee_cents": row["upfront_fee_cents"],
        "escrow_cents": int(row["escrow_cents"] or 0),
    }


@router.delete("/admin/uses/{use_id}")
def delete_permit_use(use_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit uses")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_uses WHERE id = %s RETURNING id, name", (use_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
        record_audit(user["username"], "permits.use_deleted", "permit_uses", use_id, f"Deleted permit use '{row['name']}'", conn=conn)
    return {"deleted": True, "id": use_id}
