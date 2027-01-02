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

from fastapi import APIRouter, Depends, Query
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.types.json import Jsonb

from ....refusals import Conflict, NotFound, Refusal
from ....values.fee_formulas import require_formula
from ....values.web_addresses import web_address
from ....saving.ask_first import ask_to_delete, goes_too
from ....audit import record_audit
from ....auth.roles import has_permission
from ....auth.config import require_not_demo_mode
from ....auth.sessions import require_permission
from ....db import pool
from ....registry import require_public_card_enabled
from . import queries
from ..catalog.reading import catalog_item, load_catalog, load_settings, permit_type_dict, priced_item
from .decision_deadline import DecisionDays, ask_before_moving_deadlines, require_longer_extension, type_days
from ..fees.catalog_fees import VALUE
from ..fees.totals import check_bracket_order, normalize_valuation_brackets, require_listed_fee
from ..review.reviewers import require_reviewers
from ..fees.value_fees import price_text
from ..review.workflow import effective_workflow_template
from .custom_fields import clean_custom_fields, clean_required_fields, clean_workflow_template, each_once, keys_of
from ..models import PermitTypeIn, PermitTypePatch, PermitUseIn, PermitUsePatch, PortalSettingsIn
from ..response_models import CatalogOut
from ....db.rows import Conn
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
            raise Refusal("Only one valuation bracket may have an open-ended upper limit")
        check_bracket_order([b.max_valuation for b in body.valuation_brackets])
        values["valuation_brackets"] = Jsonb(normalize_valuation_brackets([b.model_dump() for b in body.valuation_brackets]))
    if body.outside_agencies is not None:
        values["outside_agencies"] = Jsonb(each_once(body.outside_agencies))
    with pool.connection() as conn:
        upsert_row(conn, "permit_portal_settings", "id", values, shown=lambda _: load_settings(conn))
        record_audit(user["username"], "permits.portal_settings_updated", "permit_portal_settings", "1", "Updated permit portal settings", conn=conn)
        return load_settings(conn)


@contextmanager
def _saving_catalog_entry(kind: str):
    try:
        yield
    except UniqueViolation as exc:
        raise Conflict(f"A permit {kind} with this name already exists") from exc
    except ForeignKeyViolation as exc:
        raise NotFound("Permit type not found") from exc


def _check_new_reviewers(conn: Conn, type_id: int, steps: list[dict]) -> None:
    """A reviewer who has left does not stop staff from saving the other steps."""
    row = queries.workflow_of_type(conn, type_id)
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
        row = queries.insert_type(conn, {
            "name": name,
            "description": body.description.strip(),
            "sort_order": body.sort_order,
            "is_active": body.is_active,
            "kind": body.kind,
            "expiration_rule": body.expiration_rule,
            "required_fields": Jsonb(req_fields),
            "custom_fields": Jsonb(c_fields),
            "workflow_template": Jsonb(wf_steps),
            "pricing_mode": body.pricing_mode,
            "base_fee_cents": body.base_fee_cents,
            "state_surcharge_cents": max(0, int(body.state_surcharge_cents or 0)),
            "auto_issue_on_payment": bool(body.auto_issue_on_payment),
            "requires_as_built": bool(body.requires_as_built),
            "as_built_criteria": Jsonb(each_once(body.as_built_criteria)),
            "as_built_requirements_text": body.as_built_requirements_text.strip(),
            "as_built_approver_role": body.as_built_approver_role,
            "contractor_registration": body.contractor_registration,
            "decision_days": body.decision_days,
            "decision_days_extended": body.decision_days_extended,
        })
        record_audit(user["username"], "permits.type_created", "permit_types", row["id"], f"Created permit type '{row['name']}'", conn=conn)
    return permit_type_dict(row)


# Sent as null, these are cleared. For the other columns null means that nothing was sent.
_MAY_BE_BLANK = ("base_fee_cents", "decision_days", "decision_days_extended")


def _new_days(conn: Conn, type_id: int, body: PermitTypePatch) -> DecisionDays:
    """The days to decide after this save. Asks first when the deadlines of open applications move with them."""
    row = queries.lock_type(conn, type_id)
    if not row:
        raise NotFound("Permit type not found")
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
        clean_custom = clean_custom_fields(save.get("custom_fields"), keys_of(queries.questions_of_items(conn, type_id)))
        clean_wf = clean_workflow_template(save.get("workflow_template"))
        _check_new_reviewers(conn, type_id, clean_wf or [])
        days = _new_days(conn, type_id, body)
        row = queries.update_type(conn, type_id, {
            "name": body.name,
            "description": body.description.strip() if body.description is not None else None,
            "sort_order": body.sort_order,
            "is_active": body.is_active,
            "kind": body.kind,
            "expiration_rule": body.expiration_rule,
            "required_fields": json.dumps(clean_req) if clean_req is not None else None,
            "custom_fields": json.dumps(clean_custom) if clean_custom is not None else None,
            "workflow_template": json.dumps(clean_wf) if clean_wf is not None else None,
            "pricing_mode": body.pricing_mode,
            "base_fee_sent": base_fee_set,
            "base_fee_cents": body.base_fee_cents,
            "state_surcharge_cents": max(0, int(body.state_surcharge_cents)) if body.state_surcharge_cents is not None else None,
            "auto_issue_on_payment": body.auto_issue_on_payment,
            "requires_as_built": body.requires_as_built,
            "as_built_criteria": json.dumps(each_once(save["as_built_criteria"])) if "as_built_criteria" in save else None,
            "as_built_requirements_text": body.as_built_requirements_text.strip() if body.as_built_requirements_text is not None else None,
            "as_built_approver_role": body.as_built_approver_role,
            "contractor_registration": body.contractor_registration,
            "decision_days": days.days,
            "decision_days_extended": days.extended,
        })
        if not row:
            raise NotFound("Permit type not found")
        record_audit(user["username"], "permits.type_updated", "permit_types", row["id"], f"Updated permit type '{row['name']}'", conn=conn)
    return permit_type_dict(row)


@router.delete("/admin/types/{type_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_permit_type(type_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit types")
    with pool.connection() as conn:
        found = queries.type_with_item_count(conn, type_id)
        if found:
            ask_to_delete(f"the category {found['name']}", because=[
                goes_too((found["items"], "item")),
                "Permits already applied for stay, but cannot be renewed.",
            ])
        row = queries.delete_type(conn, type_id)
        if not row:
            raise NotFound("Permit type not found")
        record_audit(user["username"], "permits.type_deleted", "permit_types", type_id, f"Deleted permit type '{row['name']}'", conn=conn)
    return {"deleted": True, "id": type_id}


def _read_formula(typed: str) -> str:
    """The formula of an item as it is stored, or "" for none."""
    return require_formula(typed, "fee_formula", (VALUE,)).text if typed.strip() else ""


def _item_questions(conn: Conn, use_id: int, new_type_id: int | None, sent: list[dict] | None) -> list[dict] | None:
    """The questions to store for an item, or None to leave them. Answers are kept by the key of their question, so a key stays."""
    cur = queries.use_to_move(conn, use_id)
    if not cur:
        raise NotFound("Permit use not found")
    type_id = new_type_id or cur["permit_type_id"]
    taken = keys_of(queries.questions_of_type(conn, type_id))
    if type_id != cur["permit_type_id"] and taken & keys_of(cur["custom_fields"]):
        raise Conflict("A question of this item is also asked by that category. Remove it from one of them first.")
    return clean_custom_fields(sent, taken)


@router.post("/admin/uses", status_code=201, response_model=StaffPermitUseOut, response_model_exclude_unset=True)
def create_permit_use(body: PermitUseIn, user: dict = Depends(require_permission("permits.manage"))):
    name = body.name
    fee = require_listed_fee(body.fee_amount, "fee_amount")
    formula = _read_formula(body.fee_formula)
    with _saving_catalog_entry("use"), pool.connection() as conn:
        row = queries.insert_use(conn, {
            "permit_type_id": body.permit_type_id,
            "name": name,
            "description": body.description.strip(),
            "fee_amount_cents": fee.cents,
            "fee_is_yearly": fee.yearly,
            "fee_note": body.fee_note.strip(),
            "fee_formula": formula,
            "requires_plans": body.requires_plans,
            "requires_coi": body.requires_coi,
            "requires_survey": body.requires_survey,
            "gives_occupancy": body.gives_occupancy,
            "sort_order": body.sort_order,
            "is_active": body.is_active,
            "gl_account_code": body.gl_account_code.strip(),
            "upfront_fee_cents": body.upfront_fee_cents,
            "escrow_cents": body.escrow_cents,
            "extra_documents": json.dumps([d.model_dump() for d in body.extra_documents]),
            "custom_fields": Jsonb(clean_custom_fields(body.custom_fields, keys_of(queries.questions_of_type(conn, body.permit_type_id)))),
        })
        record_audit(user["username"], "permits.use_created", "permit_uses", row["id"], f"Created permit use '{row['name']}'", conn=conn)
        return priced_item(conn, row)


@router.patch("/admin/uses/{use_id}", response_model=StaffPermitUseOut, response_model_exclude_unset=True)
def update_permit_use(use_id: int, body: PermitUsePatch, user: dict = Depends(require_permission("permits.manage"))):
    fee = require_listed_fee(body.fee_amount, "fee_amount") if body.fee_amount is not None else None
    formula = _read_formula(body.fee_formula) if body.fee_formula is not None else None
    with _saving_catalog_entry("use"), pool.connection() as conn:
        sent = {name: value for name, value in body.model_dump(exclude_unset=True).items() if value is not None or name == "upfront_fee_cents"}
        if formula is not None:
            sent["fee_formula"] = formula
        save = ask_before_overwriting(conn, "permit_uses", sent, {"id": use_id}, shown=catalog_item)
        questions = _item_questions(conn, use_id, body.permit_type_id, save.get("custom_fields"))
        row = queries.update_use(conn, use_id, {
            "permit_type_id": body.permit_type_id,
            "name": body.name,
            "description": body.description.strip() if body.description is not None else None,
            "fee_sent": fee is not None,
            "fee_amount_cents": fee.cents if fee else None,
            "fee_is_yearly": fee.yearly if fee else None,
            "fee_note": body.fee_note.strip() if body.fee_note is not None else None,
            "fee_formula": formula,
            "requires_plans": body.requires_plans,
            "requires_coi": body.requires_coi,
            "requires_survey": body.requires_survey,
            "gives_occupancy": body.gives_occupancy,
            "sort_order": body.sort_order,
            "is_active": body.is_active,
            "gl_account_code": body.gl_account_code.strip() if body.gl_account_code is not None else None,
            "upfront_fee_sent": "upfront_fee_cents" in body.model_fields_set,
            "upfront_fee_cents": body.upfront_fee_cents,
            "escrow_cents": body.escrow_cents,
            "extra_documents": json.dumps(save["extra_documents"]) if "extra_documents" in save else None,
            "custom_fields": json.dumps(questions) if questions is not None else None,
        })
        if not row:
            raise NotFound("Permit use not found")
        record_audit(user["username"], "permits.use_updated", "permit_uses", row["id"], f"Updated permit use '{row['name']}'", conn=conn)
        return priced_item(conn, row)


@router.delete("/admin/uses/{use_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_permit_use(use_id: int, user: dict = Depends(require_permission("permits.manage"))):
    require_not_demo_mode("Deleting permit uses")
    with pool.connection() as conn:
        row = queries.delete_use(conn, use_id)
        if not row:
            raise NotFound("Permit use not found")
        # A no, or no answer yet, takes the delete back.
        ask_to_delete(f"the item {row['name']}", because=["Permits already applied for stay, but cannot be renewed."])
        record_audit(user["username"], "permits.use_deleted", "permit_uses", use_id, f"Deleted permit use '{row['name']}'", conn=conn)
    return {"deleted": True, "id": use_id}
