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
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from psycopg import sql
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.types.json import Jsonb

from ....values.web_addresses import web_address
from ....saving.ask_first import ask_to_delete, goes_too
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....registry import require_public_card_enabled
from ..catalog.reading import ITEM_COLUMNS, catalog_item, load_catalog, load_settings, permit_type_dict
from .decision_deadline import DecisionDays, ask_before_moving_deadlines, require_longer_extension, type_days
from ..fees.totals import check_bracket_order, normalize_valuation_brackets, require_listed_fee
from ..review.reviewers import require_reviewers
from ..fees.value_fees import price_text
from ..review.workflow import effective_workflow_template
from .custom_fields import clean_custom_fields, clean_required_fields, clean_workflow_template
from ..models import PermitTypeIn, PermitTypePatch, PermitUseIn, PermitUsePatch, PortalSettingsIn
from ..response_models import CatalogOut
from ....db.rows import Conn, returned_row
from ....saving.two_editors import ask_before_overwriting
from ....saving.writes import NOW, upsert_row
from ....answers import DeletedOut
from ..response_models import PortalSettingsOut
from ..staff_answers import StaffCatalogOut, StaffPermitTypeOut, StaffPermitUseOut, UsePriceOut

router = APIRouter()


@router.get("/catalog", response_model=StaffCatalogOut, response_model_exclude_unset=True)
def get_authenticated_catalog(user: dict = Depends(require_permission("permits.submit", "permits.manage"))):
    with pool.connection() as conn:
        catalog = load_catalog(conn, active_only=True)
    if has_permission(user, "permits.manage"):
        return catalog
    # Applicants see what the public catalog shows: no account codes or staff workflow steps.
    return CatalogOut.model_validate(catalog).model_dump(exclude_unset=True)


@router.get("/uses/{use_id}/price", response_model=UsePriceOut, response_model_exclude_unset=True)
def get_price(
    use_id: int, estimated_value: Annotated[str, Query(max_length=64)],
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    """The fee for a typed project value, before the application is sent."""
    with pool.connection() as conn:
        return {"fee_text": price_text(conn, use_id, estimated_value, for_staff=has_permission(user, "permits.manage"))}


@router.get("/public/catalog", dependencies=[Depends(require_public_card_enabled("permits"))], response_model=CatalogOut, response_model_exclude_unset=True)
def get_public_catalog():
    with pool.connection() as conn:
        return load_catalog(conn, active_only=True)


@router.get("/admin/catalog", response_model=StaffCatalogOut, response_model_exclude_unset=True)
def get_admin_catalog(_: dict = Depends(require_permission("permits.manage"))):
    with pool.connection() as conn:
        return load_catalog(conn, active_only=False)


@router.put("/admin/settings", response_model=PortalSettingsOut, response_model_exclude_unset=True)
def update_portal_settings(
    body: PortalSettingsIn,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Updating permit portal settings")
    fee_url = web_address(body.fee_schedule_url, "fee_schedule_url", or_page=True)
    pay_url = web_address(body.payment_url, "payment_url")
    values = {
        "id": 1,
        "general_instructions": body.general_instructions.strip(),
        "required_documents_note": body.required_documents_note.strip(),
        "fee_schedule_url": fee_url,
        "fee_schedule_label": body.fee_schedule_label.strip(),
        "payment_instructions": body.payment_instructions.strip(),
        "payment_url": pay_url,
        "updated_at": NOW,
    }
    if body.valuation_brackets is not None:
        if sum(1 for b in body.valuation_brackets if b.max_valuation is None) > 1:
            raise HTTPException(status_code=400, detail="Only one valuation bracket may have an open-ended upper limit")
        check_bracket_order([b.max_valuation for b in body.valuation_brackets])
        values["valuation_brackets"] = Jsonb(normalize_valuation_brackets([b.model_dump() for b in body.valuation_brackets]))
    with pool.connection() as conn:
        upsert_row(conn, "permit_portal_settings", "id", values, shown=lambda _: load_settings(conn))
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


@router.post("/admin/types", status_code=201, response_model=StaffPermitTypeOut, response_model_exclude_unset=True)
def create_permit_type(body: PermitTypeIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name
    req_fields = clean_required_fields(body.required_fields) or []
    c_fields = clean_custom_fields(body.custom_fields) or []
    wf_steps = clean_workflow_template(body.workflow_template) or []
    require_longer_extension(body.decision_days, body.decision_days_extended)
    with _saving_catalog_entry("type"), pool.connection() as conn:
        require_reviewers(conn, *(s["assigned_to"] for s in wf_steps))
        row = returned_row(conn.execute(
            "INSERT INTO permit_types "
            "(name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            " pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            " requires_as_built, as_built_requirements_text, as_built_approver_role, decision_days, decision_days_extended) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            "          pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "          requires_as_built, as_built_requirements_text, as_built_approver_role, decision_days, decision_days_extended",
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
                body.decision_days,
                body.decision_days_extended,
            ),
        ))
        record_audit(user["username"], "permits.type_created", "permit_types", row["id"], f"Created permit type '{row['name']}'", conn=conn)
    return permit_type_dict(row)


# Sent as null, these are cleared. For the other columns null means that nothing was sent.
_MAY_BE_BLANK = ("base_fee_cents", "decision_days", "decision_days_extended")


def _new_days(conn: Conn, type_id: int, body: PermitTypePatch) -> DecisionDays:
    """The days to decide after this save. Asks first when the deadlines of open applications move with them."""
    row = conn.execute("SELECT name, decision_days, decision_days_extended FROM permit_types WHERE id = %s FOR UPDATE", (type_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit type not found")
    before = type_days(row)
    sent = body.model_fields_set
    after = DecisionDays(
        body.decision_days if "decision_days" in sent else before.days,
        body.decision_days_extended if "decision_days_extended" in sent else before.extended,
    )
    if after != before:
        require_longer_extension(after.days, after.extended)
    ask_before_moving_deadlines(conn, type_id, row["name"], before, after)
    return after


@router.patch("/admin/types/{type_id}", response_model=StaffPermitTypeOut, response_model_exclude_unset=True)
def update_permit_type(type_id: int, body: PermitTypePatch, user: dict = Depends(require_permission("permits.manage"))):
    base_fee_set = "base_fee_cents" in body.model_fields_set
    with _saving_catalog_entry("type"), pool.connection() as conn:
        sent = {name: value for name, value in body.model_dump(exclude_unset=True).items() if value is not None or name in _MAY_BE_BLANK}
        save = ask_before_overwriting(conn, "permit_types", sent, {"id": type_id}, shown=permit_type_dict)
        clean_req = clean_required_fields(save.get("required_fields"))
        clean_custom = clean_custom_fields(save.get("custom_fields"))
        clean_wf = clean_workflow_template(save.get("workflow_template"))
        _check_new_reviewers(conn, type_id, clean_wf or [])
        days = _new_days(conn, type_id, body)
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
            "as_built_approver_role = COALESCE(%s, as_built_approver_role), "
            "decision_days = %s, decision_days_extended = %s "
            "WHERE id = %s RETURNING id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
            "                        pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "                        requires_as_built, as_built_requirements_text, as_built_approver_role, decision_days, decision_days_extended",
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
                days.days,
                days.extended,
                type_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit type not found")
        record_audit(user["username"], "permits.type_updated", "permit_types", row["id"], f"Updated permit type '{row['name']}'", conn=conn)
    return permit_type_dict(row)


@router.delete("/admin/types/{type_id}", response_model=DeletedOut, response_model_exclude_unset=True)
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


@router.post("/admin/uses", status_code=201, response_model=StaffPermitUseOut, response_model_exclude_unset=True)
def create_permit_use(body: PermitUseIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name
    fee = require_listed_fee(body.fee_amount, "fee_amount")
    with _saving_catalog_entry("use"), pool.connection() as conn:
        row = returned_row(conn.execute(
            sql.SQL("INSERT INTO permit_uses "
            "(permit_type_id, name, description, fee_amount_cents, fee_is_yearly, fee_note, requires_plans, requires_coi, requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
            "RETURNING {}").format(ITEM_COLUMNS),
            (
                body.permit_type_id,
                name,
                body.description.strip(),
                fee.cents,
                fee.yearly,
                body.fee_note.strip(),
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
    return catalog_item(row)


@router.patch("/admin/uses/{use_id}", response_model=StaffPermitUseOut, response_model_exclude_unset=True)
def update_permit_use(use_id: int, body: PermitUsePatch, user: dict = Depends(require_permission("permits.manage"))):
    fee = require_listed_fee(body.fee_amount, "fee_amount") if body.fee_amount is not None else None
    with _saving_catalog_entry("use"), pool.connection() as conn:
        sent = {name: value for name, value in body.model_dump(exclude_unset=True).items() if value is not None or name == "upfront_fee_cents"}
        save = ask_before_overwriting(conn, "permit_uses", sent, {"id": use_id}, shown=catalog_item)
        row = conn.execute(
            sql.SQL("UPDATE permit_uses SET "
            "permit_type_id = COALESCE(%s, permit_type_id), "
            "name = COALESCE(%s, name), "
            "description = COALESCE(%s, description), "
            "fee_amount_cents = CASE WHEN %s THEN %s ELSE fee_amount_cents END, "
            "fee_is_yearly = COALESCE(%s, fee_is_yearly), "
            "fee_note = COALESCE(%s, fee_note), "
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
            "RETURNING {}").format(ITEM_COLUMNS),
            (
                body.permit_type_id,
                body.name,
                body.description.strip() if body.description is not None else None,
                fee is not None,
                fee.cents if fee else None,
                fee.yearly if fee else None,
                body.fee_note.strip() if body.fee_note is not None else None,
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
                json.dumps(save["extra_documents"]) if "extra_documents" in save else None,
                use_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Permit use not found")
        record_audit(user["username"], "permits.use_updated", "permit_uses", row["id"], f"Updated permit use '{row['name']}'", conn=conn)
    return catalog_item(row)


@router.delete("/admin/uses/{use_id}", response_model=DeletedOut, response_model_exclude_unset=True)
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
