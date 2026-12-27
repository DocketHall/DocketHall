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
"""The permit catalog: types, uses and the portal settings around them."""

from contextlib import contextmanager
import json
from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import ForeignKeyViolation, UniqueViolation

from ...web_addresses import web_address
from ...ask_first import ask_to_delete, goes_too
from ...audit import record_audit
from ...auth.roles import has_permission
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...registry import require_public_card_enabled
from .loading import load_catalog, load_settings
from .fees import check_bracket_order, normalize_valuation_brackets
from .reviewers import require_reviewers
from .workflow import effective_workflow_template
from .custom_fields import clean_custom_fields, clean_required_fields, clean_workflow_template
from .models import PermitTypeIn, PermitTypePatch, PermitUseIn, PermitUsePatch, PortalSettingsIn
from .response_models import CatalogOut
from ...rows import Conn, returned_row
from ...two_editors import ask_before_overwriting

router = APIRouter()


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
    fee_url = web_address(body.fee_schedule_url, "fee_schedule_url", or_page=True)
    pay_url = web_address(body.payment_url, "payment_url")
    brackets_json: str | None = None
    if body.valuation_brackets is not None:
        if sum(1 for b in body.valuation_brackets if b.max_valuation is None) > 1:
            raise HTTPException(status_code=400, detail="Only one valuation bracket may have an open-ended upper limit")
        check_bracket_order([b.max_valuation for b in body.valuation_brackets])
        normalized_brackets = normalize_valuation_brackets([b.model_dump() for b in body.valuation_brackets])
        brackets_json = json.dumps(normalized_brackets)
    with pool.connection() as conn:
        ask_before_overwriting(conn, "permit_portal_settings", body.model_dump(exclude_none=True), {"id": 1})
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


@contextmanager
def _saving_catalog_entry(kind: str):
    try:
        yield
    except UniqueViolation as exc:
        raise HTTPException(status_code=409, detail=f"A permit {kind} with this name already exists") from exc
    except ForeignKeyViolation as exc:
        raise HTTPException(status_code=404, detail="Permit type not found") from exc


def _check_new_reviewers(conn: Conn, type_id: int, steps: list[dict]) -> None:
    """A reviewer who has left does not stop staff from saving the other steps."""
    row = conn.execute("SELECT workflow_template FROM permit_types WHERE id = %s", (type_id,)).fetchone()
    saved = {s["assigned_to"] for s in effective_workflow_template(row["workflow_template"])} if row else set()
    require_reviewers(conn, *(s["assigned_to"] for s in steps if s["assigned_to"] not in saved))


@router.post("/admin/types", status_code=201)
def create_permit_type(body: PermitTypeIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name
    req_fields = clean_required_fields(body.required_fields) or []
    c_fields = clean_custom_fields(body.custom_fields) or []
    wf_steps = clean_workflow_template(body.workflow_template) or []
    with _saving_catalog_entry("type"), pool.connection() as conn:
        require_reviewers(conn, *(s["assigned_to"] for s in wf_steps))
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
        "workflow_template": effective_workflow_template(row["workflow_template"]),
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
        ask_before_overwriting(conn, "permit_types", body.model_dump(exclude_none=True), {"id": type_id})
        _check_new_reviewers(conn, type_id, clean_wf or [])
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
                body.name,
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
        "workflow_template": effective_workflow_template(row["workflow_template"]),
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
        found = conn.execute(
            "SELECT name, (SELECT COUNT(*) FROM permit_uses WHERE permit_type_id = t.id) AS items FROM permit_types t WHERE id = %s", (type_id,)
        ).fetchone()
        if found:
            ask_to_delete(f"the category {found['name']}", because=[
                goes_too((found["items"], "item")),
                "Permits already applied for stay, but cannot be renewed.",
            ])
        row = conn.execute("DELETE FROM permit_types WHERE id = %s RETURNING id, name", (type_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
        record_audit(user["username"], "permits.type_deleted", "permit_types", type_id, f"Deleted permit type '{row['name']}'", conn=conn)
    return {"deleted": True, "id": type_id}


@router.post("/admin/uses", status_code=201)
def create_permit_use(body: PermitUseIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name
    with _saving_catalog_entry("use"), pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO permit_uses "
            "(permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents",
            (
                body.permit_type_id,
                name,
                body.description.strip(),
                body.fee_amount.strip(),
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.gives_occupancy,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip(),
                body.upfront_fee_cents,
                body.escrow_cents,
                json.dumps([d.model_dump() for d in body.extra_documents]),
            ),
        ))
        record_audit(user["username"], "permits.use_created", "permit_uses", row["id"], f"Created permit use '{row['name']}'", conn=conn)
    return {
        "id": row["id"], "permit_type_id": row["permit_type_id"], "name": row["name"], "description": row["description"],
        "fee_amount": row["fee_amount"], "requires_plans": bool(row["requires_plans"]), "requires_coi": bool(row["requires_coi"]),
        "requires_survey": bool(row["requires_survey"]), "gives_occupancy": bool(row["gives_occupancy"]), "sort_order": row["sort_order"], "is_active": bool(row["is_active"]),
        "gl_account_code": row["gl_account_code"],
        "upfront_fee_cents": row["upfront_fee_cents"],
        "escrow_cents": int(row["escrow_cents"] or 0),
        "extra_documents": row["extra_documents"],
    }


@router.patch("/admin/uses/{use_id}")
def update_permit_use(use_id: int, body: PermitUsePatch, user: dict = Depends(require_permission("permits.manage"))):
    with _saving_catalog_entry("use"), pool.connection() as conn:
        ask_before_overwriting(conn, "permit_uses", body.model_dump(exclude_none=True), {"id": use_id})
        row = conn.execute(
            "UPDATE permit_uses SET "
            "permit_type_id = COALESCE(%s, permit_type_id), "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "fee_amount = COALESCE(%s, fee_amount), "
            "requires_plans = COALESCE(%s, requires_plans), "
            "requires_coi = COALESCE(%s, requires_coi), "
            "requires_survey = COALESCE(%s, requires_survey), "
            "gives_occupancy = COALESCE(%s, gives_occupancy), "
            "sort_order = COALESCE(%s, sort_order), "
            "is_active = COALESCE(%s, is_active), "
            "gl_account_code = COALESCE(%s, gl_account_code), "
            "upfront_fee_cents = CASE WHEN %s THEN %s ELSE upfront_fee_cents END, "
            "escrow_cents = COALESCE(%s, escrow_cents), "
            "extra_documents = COALESCE(%s::jsonb, extra_documents) "
            "WHERE id = %s "
            "RETURNING id, permit_type_id, name, description, fee_amount, requires_plans, requires_coi, requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents",
            (
                body.permit_type_id,
                body.name,
                body.description.strip() if body.description is not None else None,
                body.fee_amount.strip() if body.fee_amount is not None else None,
                body.requires_plans,
                body.requires_coi,
                body.requires_survey,
                body.gives_occupancy,
                body.sort_order,
                body.is_active,
                body.gl_account_code.strip() if body.gl_account_code is not None else None,
                "upfront_fee_cents" in body.model_fields_set,
                body.upfront_fee_cents,
                body.escrow_cents,
                json.dumps([d.model_dump() for d in body.extra_documents]) if body.extra_documents is not None else None,
                use_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
        record_audit(user["username"], "permits.use_updated", "permit_uses", row["id"], f"Updated permit use '{row['name']}'", conn=conn)
    return {
        "id": row["id"], "permit_type_id": row["permit_type_id"], "name": row["name"], "description": row["description"],
        "fee_amount": row["fee_amount"], "requires_plans": bool(row["requires_plans"]), "requires_coi": bool(row["requires_coi"]),
        "requires_survey": bool(row["requires_survey"]), "gives_occupancy": bool(row["gives_occupancy"]), "sort_order": row["sort_order"], "is_active": bool(row["is_active"]),
        "gl_account_code": row["gl_account_code"],
        "upfront_fee_cents": row["upfront_fee_cents"],
        "escrow_cents": int(row["escrow_cents"] or 0),
        "extra_documents": row["extra_documents"],
    }


@router.delete("/admin/uses/{use_id}")
def delete_permit_use(use_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit uses")
    with pool.connection() as conn:
        row = conn.execute("DELETE FROM permit_uses WHERE id = %s RETURNING id, name", (use_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
        # A no, or no answer yet, takes the delete back.
        ask_to_delete(f"the item {row['name']}", because=["Permits already applied for stay, but cannot be renewed."])
        record_audit(user["username"], "permits.use_deleted", "permit_uses", use_id, f"Deleted permit use '{row['name']}'", conn=conn)
    return {"deleted": True, "id": use_id}
