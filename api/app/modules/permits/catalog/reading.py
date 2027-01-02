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

"""The catalog and the settings of the permit portal, as they are read."""
from psycopg import sql

from ....db.rows import Conn, Row
from ....registry import permit_types_sold_by_modules
from ..fees.catalog_fees import fee_to_apply
from ..fees.totals import ListedFee, normalize_valuation_brackets
from ..review.workflow import effective_workflow_template
from ..schema import _DEFAULT_PORTAL_SETTINGS


def load_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT general_instructions, required_documents_note, fee_schedule_url, "
        "       fee_schedule_label, payment_instructions, payment_url, valuation_brackets, outside_agencies "
        "FROM permit_portal_settings WHERE id = 1"
    ).fetchone()
    if not row:
        out = dict(_DEFAULT_PORTAL_SETTINGS)
        out["valuation_brackets"] = normalize_valuation_brackets(out.get("valuation_brackets"))
        out["outside_agencies"] = []
        return out
    return {
        "general_instructions": row["general_instructions"],
        "required_documents_note": row["required_documents_note"],
        "fee_schedule_url": row["fee_schedule_url"],
        "fee_schedule_label": row["fee_schedule_label"],
        "payment_instructions": row["payment_instructions"],
        "payment_url": row["payment_url"],
        "valuation_brackets": normalize_valuation_brackets(row["valuation_brackets"]),
        "outside_agencies": row["outside_agencies"],
    }


def permit_type_dict(r: Row) -> dict:
    """A category of the catalog, as every screen gets it."""
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        "sort_order": r["sort_order"],
        "is_active": bool(r["is_active"]),
        "kind": r["kind"] or "construction",
        "expiration_rule": r["expiration_rule"] or "none",
        "required_fields": list(r["required_fields"]) if isinstance(r["required_fields"], list) else ["property_address"],
        "custom_fields": list(r["custom_fields"]) if isinstance(r["custom_fields"], list) else [],
        "workflow_template": effective_workflow_template(r["workflow_template"]),
        "pricing_mode": r["pricing_mode"] or "quote_required",
        "base_fee_cents": r["base_fee_cents"],
        "state_surcharge_cents": int(r["state_surcharge_cents"] or 0),
        "auto_issue_on_payment": bool(r["auto_issue_on_payment"]),
        "requires_as_built": bool(r["requires_as_built"]),
        "as_built_criteria": r["as_built_criteria"],
        "as_built_requirements_text": r["as_built_requirements_text"] or "",
        "as_built_approver_role": r["as_built_approver_role"] or "city_engineer",
        "contractor_registration": r["contractor_registration"],
        "decision_days": r["decision_days"],
        "decision_days_extended": r["decision_days_extended"],
    }


ITEM_COLUMNS = sql.SQL(
    "id, permit_type_id, name, description, fee_amount_cents, fee_is_yearly, fee_note, fee_formula, requires_plans, requires_coi, requires_survey, "
    "gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents, custom_fields"
)


def catalog_item(row: Row) -> dict:
    """A permit item as every screen gets it."""
    return {
        **{name: row[name] for name in (
            "id", "permit_type_id", "name", "description", "fee_note", "fee_formula", "sort_order", "gl_account_code",
            "upfront_fee_cents", "extra_documents", "custom_fields", "requires_plans", "requires_coi", "requires_survey", "gives_occupancy", "is_active",
        )},
        "fee_amount": ListedFee.of(row).text,
        "fee_text": ListedFee.of(row).in_words(row["fee_note"]),
        "escrow_cents": int(row["escrow_cents"] or 0),
    }


def priced_item(conn: Conn, row: Row) -> dict:
    """An item that was just saved, as the catalog shows it."""
    kind = conn.execute(
        "SELECT pricing_mode, base_fee_cents, state_surcharge_cents FROM permit_types WHERE id = %s", (row["permit_type_id"],)
    ).fetchone()
    return catalog_item(row) | fee_to_apply(kind, row)


def load_catalog(conn: Conn, active_only: bool) -> dict:
    where = sql.SQL("WHERE is_active = TRUE ") if active_only else sql.SQL("")
    t_rows = conn.execute(
        sql.SQL(
            "SELECT id, name, description, sort_order, is_active, kind, expiration_rule, "
            "       required_fields, custom_fields, workflow_template, "
            "       pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
            "       requires_as_built, as_built_criteria, as_built_requirements_text, as_built_approver_role, contractor_registration, "
            "       decision_days, decision_days_extended "
            "FROM permit_types {}ORDER BY sort_order ASC, name ASC"
        ).format(where)
    ).fetchall()
    u_rows = conn.execute(
        sql.SQL(
            "SELECT {} FROM permit_uses {}ORDER BY sort_order ASC, name ASC"
        ).format(ITEM_COLUMNS, where)
    ).fetchall()
    types = [permit_type_dict(r) for r in t_rows]

    kinds = {t["id"]: t for t in types}
    comes_with_purchase = permit_types_sold_by_modules(conn)
    for t in types:
        t["comes_with_purchase"] = t["id"] in comes_with_purchase
    return {"settings": load_settings(conn), "types": types, "uses": [catalog_item(r) | fee_to_apply(kinds.get(r["permit_type_id"]), r) for r in u_rows]}
