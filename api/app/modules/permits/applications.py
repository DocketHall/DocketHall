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
from collections.abc import Callable
from dataclasses import dataclass

from fastapi import HTTPException, Request

from ...env import settings as env_settings
from ...civic_time import city_today
from ...auth.roles import has_permission
from ...db import pool
from ...email_addresses import validate_optional_email
from ...field_errors import field_error
from ...mail import send_direct_email, send_notification_email
from . import application_queries as queries
from .sold_permits import refuse_if_sold_by_module
from .loading import get_permit_or_404, link_counter_applications
from .notices import applicant_notice_allowed, build_payment_context, resolve_applicant_email, escrow_notice
from .fees import remove_quoted_fee_entry, sync_permit_fee_totals, quoted_fee_for_submission
from .value_fees import VALUATION_MODE, charge_by_value
from .contractors import check_contractor_compliance, refuse_expired_insurance, resolve_contractor_link
from .workflow import seed_permit_workflow_steps
from .custom_fields import REQUIRED_FIELD_LABELS, clean_custom_data, validate_custom_data
from .models import PermitCreateIn
from ... import webhooks
from ...phone_numbers import validate_optional_phone
from ...rows import Conn, Row

_MAX_DRAFTS_PER_USER = env_settings.max_permit_drafts_per_user
_MAX_ACTIVE_PERMITS_PER_USER = env_settings.max_active_permits_per_user


# ------------------------------------------------------------------ what an application needs


def _require_terms_and_name(accepted_terms: bool, applicant_name: str) -> None:
    if not accepted_terms:
        raise field_error("You must accept the application terms", "accepted_terms")
    if not applicant_name.strip():
        raise field_error("Applicant name is required", "applicant_name")


def _is_usable(value: str, check: Callable[[str], str]) -> bool:
    try:
        return bool(check(value))
    except ValueError:
        return False


def require_reply_contact(payload: dict, user: dict) -> None:
    """Refuse an applicant's request the city could not answer. The email of their account is enough.

    Staff may enter an application for somebody who gave neither: a paper form brought to the counter.
    """
    if has_permission(user, "permits.manage"):
        return
    emails = (payload.get("applicant_email"), user.get("email"))
    if any(_is_usable(e or "", validate_optional_email) for e in emails):
        return
    if not _is_usable(payload.get("applicant_phone") or "", validate_optional_phone):
        raise field_error("Enter an email or a phone number, so the city can reply to you", "applicant_email", "applicant_phone")


def validate_submission_fields(t_row: Row, payload: dict) -> dict:
    """Validate required fields and custom_data for submitting a permit."""
    _require_terms_and_name(bool(payload.get("accepted_terms")), str(payload.get("applicant_name") or ""))
    req_fields = list(t_row["required_fields"]) if isinstance(t_row["required_fields"], list) else ["property_address"]
    if t_row["pricing_mode"] == VALUATION_MODE and "estimated_value" not in req_fields:
        req_fields.append("estimated_value")  # the fee is worked out from it
    for fld in req_fields:
        val = str(payload.get(fld, "") or "").strip()
        if not val:
            lbl = REQUIRED_FIELD_LABELS.get(fld, fld)
            raise field_error(f"{lbl} is required for {t_row['name']}", fld)
    custom_fields = list(t_row["custom_fields"]) if isinstance(t_row["custom_fields"], list) else []
    custom_data = clean_custom_data(payload.get("custom_data"))
    validate_custom_data(custom_fields, custom_data, t_row["name"])
    return custom_data


# ------------------------------------------------------------------ what happens when it is sent in


def _charge_submission_fees(conn: Conn, permit_id: int, t_row: Row, u_row: Row, username: str) -> None:
    """Put the fees due on applying in the ledger, or show the listed fee when staff must quote one."""
    pricing_mode = t_row["pricing_mode"] or "quote_required"
    use_fee_cents = u_row["upfront_fee_cents"]
    base_fee_cents = t_row["base_fee_cents"] if use_fee_cents is None else use_fee_cents
    surcharge_cents = int(t_row["state_surcharge_cents"] or 0)
    has_base_fee = (use_fee_cents is not None or pricing_mode in ("fixed_instant", "base_plus_review")) and (base_fee_cents or 0) > 0
    # A use with its own amount, charged now or listed, is not priced by value.
    by_value = (
        pricing_mode == VALUATION_MODE
        and use_fee_cents is None
        and not quoted_fee_for_submission(u_row["fee_amount"])
        and charge_by_value(conn, permit_id, username)
    )
    if has_base_fee or by_value:
        if has_base_fee:
            remove_quoted_fee_entry(conn, permit_id)
            queries.insert_unpaid_fee(conn, permit_id, "base_permit", f"{t_row['name']} Base Fee", int(base_fee_cents), username)
        if surcharge_cents > 0:
            queries.insert_unpaid_fee(conn, permit_id, "state_surcharge", "State Building Permit Surcharge", surcharge_cents, username)
        sync_permit_fee_totals(conn, permit_id)
    else:
        queries.set_quoted_fee(conn, permit_id, "$0.00" if use_fee_cents == 0 else quoted_fee_for_submission(u_row["fee_amount"]))
    queries.set_escrow_required(conn, permit_id, int(u_row["escrow_cents"] or 0))


def _note_contractor_problems(conn: Conn, permit_id: int, contractor_id: int | None, contractor_license: str, username: str) -> None:
    if contractor_id is None and not contractor_license:
        return
    found = check_contractor_compliance(conn, contractor_license, contractor_id=contractor_id)
    if found["matched"] and not found["compliant"]:
        queries.log_activity(conn, permit_id, "Contractor Compliance Warning", username, "; ".join(found["issues"]))


def _first_reviewers(conn: Conn, permit_id: int) -> list[tuple[str, str]]:
    """The address of each staff member named on a step in progress, and what they review for."""
    reviewers: list[tuple[str, str]] = []
    for step in queries.assigned_steps_in_progress(conn, permit_id):
        member = queries.active_staff_member(conn, step["assigned_to"])
        email = (member["email"] or "").strip() if member else ""
        if member and email:
            reviewers.append((email, (step["department"] or "").strip() or (member["title"] or "").strip() or step["step_name"]))
    return reviewers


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
    seed_permit_workflow_steps(conn, permit_id, t_row["workflow_template"], t_row["kind"] or "construction")
    link_counter_applications(conn, permit_id=permit_id)
    _charge_submission_fees(conn, permit_id, t_row, u_row, user["username"])
    queries.log_activity(conn, permit_id, "Submitted", user["username"], f"{t_row['name']} — {u_row['name']}")
    _note_contractor_problems(conn, permit_id, contractor_id, contractor_license, user["username"])
    return _first_reviewers(conn, permit_id)


def _receipt_text(final_num: str, what: str, property_address: str, user: dict, result: dict, pay_ctx: dict) -> str:
    """What the applicant is told about the application the city has received."""
    text = (
        f"Your permit application {final_num} ({what}) for {property_address} "
        f"has been received and is waiting for review."
    )
    if pay_ctx["payable"]:
        text += f"\n\nFee Amount: {result['fee_amount']}"
        if pay_ctx["pay_url"] and not pay_ctx["stripe_enabled"]:
            text += f"\nPay online: {pay_ctx['pay_url']}"
    text += escrow_notice(result)
    if result.get("missing_documents"):
        text += f"\n\nStill needed: {', '.join(result['missing_documents'])}. Your application cannot be fully reviewed without them."
    if has_permission(user, "permits.manage") and result.get("applicant_user_id") == user["id"]:
        text += "\n\nTo follow this permit online, create an account with this email address and verify it."
    return text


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
    """One message to each member of staff: the first reviewers', or else the one for new applications."""
    own = (user.get("email") or "").strip()
    documents = "".join(f"\n- {d['doc_category']}: {d['filename']}" for d in result["documents"])
    about = (
        f"Permit {final_num} ({type_name} — {use_name}) was submitted by {user['username']} for {property_address}."
        + (f"\n\nDocuments:{documents}" if documents else "\n\nNo documents were attached.")
    )
    for r_email, r_dept in initial_reviewer_emails:
        if r_email.lower() == own.lower():
            continue
        send_direct_email(
            [r_email],
            f"[DocketHall] Permit {final_num} — Review Requested",
            f"New permit {final_num} ({property_address}) was assigned to you ({r_dept}) for review.\n\n{about}",
            link_path=f"/app#permits-review/{permit_id}",
            request=request,
            conn=conn,
        )
    send_notification_email(
        "permits_submitted",
        f"[DocketHall] New Permit Application {final_num}",
        about,
        link_path=f"/app#permits-review/{permit_id}",
        request=request,
        conn=conn,
        not_to=(own, *(address for address, _ in initial_reviewer_emails)),
    )
    webhooks.dispatch_webhook_event("permit.created", {"id": permit_id, "permit_number": final_num, "status": "submitted"}, conn=conn)
    if applicant_email and applicant_notice_allowed(applicant_email):
        send_direct_email(
            [applicant_email],
            f"[DocketHall] Permit Application Received: {final_num}",
            _receipt_text(final_num, f"{type_name} — {use_name}", property_address, user, result, pay_ctx),
            link_path=f"/app#my-permits/{permit_id}",
            request=request,
            conn=conn,
        )


# ------------------------------------------------------------------ applying


@dataclass(frozen=True)
class _Checked:
    """An application that may be saved, with what the city has on file for it."""

    ptype: Row
    use: Row
    contractor: tuple[int | None, str, str]  # registration, name, license
    project_name: str
    custom_data: dict

    @property
    def title(self) -> str:
        return f"{self.ptype['name']} — {self.use['name']}"


def _refuse_over_limit(conn: Conn, user_id: int, *, is_draft: bool) -> None:
    if is_draft and queries.count_drafts(conn, user_id) >= _MAX_DRAFTS_PER_USER:
        raise HTTPException(status_code=429, detail=f"Maximum number of draft permits reached ({_MAX_DRAFTS_PER_USER})")
    if queries.count_active(conn, user_id) >= _MAX_ACTIVE_PERMITS_PER_USER:
        raise HTTPException(status_code=429, detail=f"Maximum number of active permits reached ({_MAX_ACTIVE_PERMITS_PER_USER})")


def _linkable_permit(conn: Conn, permit_id: int, user: dict, is_mgr: bool) -> Row:
    """The permit an application names. Applicants can only name their own."""
    row = queries.owner_and_project(conn, permit_id)
    if not row:
        raise HTTPException(status_code=400, detail="Linked permit not found")
    if not is_mgr and row["applicant_user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Cannot link to another applicant's permit")
    return row


def _project_name(conn: Conn, body: PermitCreateIn, user: dict, is_mgr: bool) -> str:
    """The name typed, or that of the first linked permit that has one. Checks both links."""
    name = body.project_name.strip()
    for linked_id in (body.prerequisite_permit_id, body.related_permit_id):
        if linked_id is not None:
            linked = _linkable_permit(conn, linked_id, user, is_mgr)
            name = name or linked["project_name"] or ""
    return name


def _check_application(conn: Conn, body: PermitCreateIn, user: dict, is_mgr: bool) -> _Checked:
    ptype = queries.active_type(conn, body.permit_type_id)
    if not ptype:
        raise HTTPException(status_code=400, detail="Selected permit type not found")
    if body.save_as_draft:
        custom_data = clean_custom_data(body.custom_data)
    else:
        custom_data = validate_submission_fields(ptype, body.model_dump())
        require_reply_contact(body.model_dump(), user)
    refuse_if_sold_by_module(conn, ptype["id"])
    use = queries.active_use(conn, body.permit_use_id, body.permit_type_id)
    if not use:
        raise HTTPException(status_code=400, detail="Selected permit use not found")
    contractor = resolve_contractor_link(
        conn, body.contractor_id, body.contractor_name, body.contractor_license, chosen_by=user
    )
    # Staff may still record who is doing the work: issuing the permit has its own check.
    if not body.save_as_draft and not is_mgr:
        refuse_expired_insurance(conn, contractor[0])
    return _Checked(ptype, use, contractor, _project_name(conn, body, user, is_mgr), custom_data)


def _save_application(conn: Conn, body: PermitCreateIn, checked: _Checked, user: dict, is_mgr: bool) -> tuple[int, str]:
    """Save the permit and its links. Returns its id and number."""
    year = city_today(conn).year
    contractor_id, contractor_name, contractor_license = checked.contractor
    permit_id = queries.insert_permit(conn, {
        "permit_number": f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}",  # until the id is known
        "applicant_user_id": user["id"],
        "applicant_username": user["username"],
        "permit_type_id": checked.ptype["id"],
        "permit_use_id": checked.use["id"],
        "permit_type_name": checked.ptype["name"],
        "permit_use_name": checked.use["name"],
        "applicant_name": body.applicant_name.strip(),
        "applicant_email": body.applicant_email.strip(),
        "applicant_phone": body.applicant_phone.strip(),
        "property_address": body.property_address.strip(),
        "building_name": body.building_name.strip(),
        "suite_name": body.suite_name.strip(),
        "parcel_id": body.parcel_id.strip(),
        "owner_name": body.owner_name.strip(),
        "contractor_id": contractor_id,
        "contractor_name": contractor_name,
        "contractor_license": contractor_license,
        "project_description": body.project_description.strip(),
        "estimated_value": body.estimated_value.strip(),
        "accepted_terms": body.accepted_terms,
        "status": "draft" if body.save_as_draft else "submitted",
        "fee_amount": checked.use["fee_amount"] or "",
        "permit_kind": checked.ptype["kind"] or "construction",
        "project_name": checked.project_name,
        "custom_data": json.dumps(checked.custom_data),
        "applicant_email_set_by": user["username"] if is_mgr and body.applicant_email.strip() else "",
    })
    number = f"PRM-{year}-{permit_id:04d}"
    queries.set_number(conn, permit_id, number)
    if body.prerequisite_permit_id is not None:
        queries.link_permits(conn, body.prerequisite_permit_id, permit_id, "enables")
    if body.related_permit_id is not None and body.related_permit_id != body.prerequisite_permit_id:
        queries.link_permits(conn, body.related_permit_id, permit_id, "related")
    return permit_id, number


def apply_for_permit(
    body: PermitCreateIn,
    user: dict,
    *,
    request: Request | None = None,
) -> dict:
    """Save a draft or submit an application, within the limits for applicants."""
    # audit-exempt: applicant/staff permit creation logged in permit_activity_log
    if not body.save_as_draft:
        _require_terms_and_name(body.accepted_terms, body.applicant_name)
    is_mgr = has_permission(user, "permits.manage")
    with pool.connection() as conn, conn.transaction():
        if not is_mgr:
            _refuse_over_limit(conn, user["id"], is_draft=body.save_as_draft)
        checked = _check_application(conn, body, user, is_mgr)
        permit_id, number = _save_application(conn, body, checked, user, is_mgr)
        if body.save_as_draft:
            queries.log_activity(conn, permit_id, "Draft Saved", user["username"], checked.title)
            return get_permit_or_404(conn, permit_id, include_internal=is_mgr)

        contractor_id, _, contractor_license = checked.contractor
        reviewers = finalize_permit_submission(
            conn, permit_id, checked.ptype, checked.use, user, contractor_id=contractor_id, contractor_license=contractor_license
        )
        result = get_permit_or_404(conn, permit_id, include_internal=is_mgr)
        send_submission_emails(
            request,
            permit_id,
            number,
            checked.ptype["name"],
            checked.use["name"],
            body.property_address.strip(),
            user,
            result,
            resolve_applicant_email(conn, result),
            build_payment_context(conn, result),
            reviewers,
            conn=conn,
        )
    return result


# ------------------------------------------------------------------ changing it before it is reviewed


_CORRECTABLE_FIELDS = (
    "applicant_name", "applicant_email", "applicant_phone", "property_address", "building_name", "suite_name",
    "parcel_id", "owner_name", "contractor_name", "contractor_license", "project_description", "estimated_value",
    "project_name", "custom_data",
)


def refuse_unchanged_resubmission(conn: Conn, permit: dict, user: dict) -> None:
    """An application goes back to the city only once its applicant has answered what the city asked."""
    if queries.answered_since_sent_back(conn, permit["id"], user["username"]):
        return
    needed = [n for n in (permit["review_notes"].strip(), ", ".join(permit["missing_documents"])) if n]
    raise HTTPException(
        status_code=409,
        detail=(
            "Nothing has changed since the city asked for changes."
            + (f" Still needed: {'; '.join(needed)}" if needed else "")
            + "\nEdit the application, add a document, or send the city a message. Then send it back."
        ),
    )


def record_application_corrections(conn: Conn, before: dict, after: dict, username: str) -> None:
    """Log what changed in a submitted application, so reviewers can see what differs from what they read."""
    def shown(value) -> str:
        text = json.dumps(value) if isinstance(value, dict) else str(value or "")
        return (text[:200] + "…" if len(text) > 200 else text) or "(blank)"

    changed = [f for f in _CORRECTABLE_FIELDS if (before.get(f) or "") != (after.get(f) or "")]
    if not changed:
        return
    queries.log_activity(
        conn, after["id"], "Application Corrected", username,
        "\n".join(f"{f.replace('_', ' ').title()}: {shown(before.get(f))} -> {shown(after.get(f))}" for f in changed),
    )
    if {"property_address", "parcel_id"} & set(changed):
        queries.forget_parcel_check(conn, after["id"])


def change_draft_prerequisite(conn: Conn, permit_id: int, new_id: int | None, user: dict, is_mgr: bool) -> None:
    """Replace the draft's first prerequisite, the one its form shows. Applicants cannot replace a link to someone else's permit."""
    if new_id == permit_id:
        raise HTTPException(status_code=400, detail="A permit cannot be its own prerequisite")
    if new_id is not None:
        _linkable_permit(conn, new_id, user, is_mgr)
    first = queries.first_prerequisite(conn, permit_id)
    if first and first["source_permit_id"] == new_id:
        return
    if first:
        if not is_mgr and first["applicant_user_id"] != user["id"]:
            raise HTTPException(status_code=403, detail="The city chose this prerequisite permit. Contact the city to change it.")
        queries.delete_link(conn, first["id"])
    if new_id is not None:
        queries.link_permits(conn, new_id, permit_id, "enables")
