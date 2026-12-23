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
"""Applying for a permit: what an application needs, its limits, and what happens when it is submitted."""

import json
import uuid
from fastapi import HTTPException, Request

from ..env import settings as env_settings
from ..civic_time import city_today
from ..auth.roles import has_permission
from ..db import pool
from ..mail import send_direct_email, send_notification_email
from .sold_permits import refuse_if_sold_by_module
from .loading import get_permit_or_404, link_counter_applications
from .notices import applicant_notice_allowed, build_payment_context, resolve_applicant_email, escrow_notice
from .fees import carry_draft_payment, sync_permit_fee_totals, quoted_fee_for_submission
from .contractors import check_contractor_compliance, resolve_contractor_link
from .workflow import seed_permit_workflow_steps
from .models import PermitCreateIn, _REQUIRED_FIELD_LABELS, clean_custom_data, validate_custom_data
from .. import webhooks
from ..rows import Conn, Row, returned_row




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


def send_submission_emails(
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
            conn, body.contractor_id, body.contractor_name, body.contractor_license, chosen_by=user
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
        send_submission_emails(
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


_CORRECTABLE_FIELDS = (
    "applicant_name", "applicant_email", "applicant_phone", "property_address", "building_name", "suite_name",
    "parcel_id", "owner_name", "contractor_name", "contractor_license", "project_description", "estimated_value",
    "project_name", "custom_data",
)


def record_application_corrections(conn: Conn, before: dict, after: dict, username: str) -> None:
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


def change_draft_prerequisite(conn: Conn, permit_id: int, new_id: int | None, user: dict, is_mgr: bool) -> None:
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
