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

"""The SQL behind changes to the permit catalog. What reads the whole catalog is in reading."""
from __future__ import annotations

from psycopg import sql

from ....db.rows import Conn, Row, returned_row
from ....saving.writes import insert_row
from .reading import ITEM_COLUMNS

_TYPE_COLS = (
    "id, name, description, sort_order, is_active, kind, expiration_rule, required_fields, custom_fields, workflow_template, "
    "pricing_mode, base_fee_cents, state_surcharge_cents, auto_issue_on_payment, "
    "requires_as_built, as_built_criteria, as_built_requirements_text, as_built_approver_role, contractor_registration, "
    "decision_days, decision_days_extended"
)

# ------------------------------------------------------------------ permit types


def workflow_of_type(conn: Conn, type_id: int) -> Row | None:
    return conn.execute("SELECT workflow_template FROM permit_types WHERE id = %s", (type_id,)).fetchone()


def lock_type(conn: Conn, type_id: int) -> Row | None:
    """The type's name and days to decide."""
    return conn.execute(
        "SELECT name, decision_days, decision_days_extended FROM permit_types WHERE id = %s FOR UPDATE", (type_id,)
    ).fetchone()


def insert_type(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "permit_types", values, _TYPE_COLS)


def update_type(conn: Conn, type_id: int, values: dict) -> Row | None:
    """Change a type. None leaves a column as it is, except the days to decide, which are always written.

    The base fee is written, also as None, when `base_fee_sent` is true.
    """
    return conn.execute(
        "UPDATE permit_types SET "
        "name = COALESCE(%(name)s, name), "
        "description = COALESCE(%(description)s, description), "
        "sort_order = COALESCE(%(sort_order)s, sort_order), "
        "is_active = COALESCE(%(is_active)s, is_active), "
        "kind = COALESCE(%(kind)s, kind), "
        "expiration_rule = COALESCE(%(expiration_rule)s, expiration_rule), "
        "required_fields = COALESCE(%(required_fields)s::jsonb, required_fields), "
        "custom_fields = COALESCE(%(custom_fields)s::jsonb, custom_fields), "
        "workflow_template = COALESCE(%(workflow_template)s::jsonb, workflow_template), "
        "pricing_mode = COALESCE(%(pricing_mode)s, pricing_mode), "
        "base_fee_cents = CASE WHEN %(base_fee_sent)s THEN %(base_fee_cents)s ELSE base_fee_cents END, "
        "state_surcharge_cents = COALESCE(%(state_surcharge_cents)s, state_surcharge_cents), "
        "auto_issue_on_payment = COALESCE(%(auto_issue_on_payment)s, auto_issue_on_payment), "
        "requires_as_built = COALESCE(%(requires_as_built)s, requires_as_built), "
        "as_built_criteria = COALESCE(%(as_built_criteria)s::jsonb, as_built_criteria), "
        "as_built_requirements_text = COALESCE(%(as_built_requirements_text)s, as_built_requirements_text), "
        "as_built_approver_role = COALESCE(%(as_built_approver_role)s, as_built_approver_role), "
        "contractor_registration = COALESCE(%(contractor_registration)s, contractor_registration), "
        "decision_days = %(decision_days)s, decision_days_extended = %(decision_days_extended)s "
        f"WHERE id = %(id)s RETURNING {_TYPE_COLS}",
        {**values, "id": type_id},
    ).fetchone()


def type_with_item_count(conn: Conn, type_id: int) -> Row | None:
    return conn.execute(
        "SELECT name, (SELECT COUNT(*) FROM permit_uses WHERE permit_type_id = t.id) AS items FROM permit_types t WHERE id = %s", (type_id,)
    ).fetchone()


def delete_type(conn: Conn, type_id: int) -> Row | None:
    return conn.execute("DELETE FROM permit_types WHERE id = %s RETURNING id, name", (type_id,)).fetchone()


# ------------------------------------------------------------------ permit uses


def questions_of_type(conn: Conn, type_id: int) -> list[dict]:
    row = conn.execute("SELECT custom_fields FROM permit_types WHERE id = %s", (type_id,)).fetchone()
    return row["custom_fields"] if row else []


def questions_of_items(conn: Conn, type_id: int) -> list[dict]:
    """Those of every item in a category."""
    rows = conn.execute("SELECT custom_fields FROM permit_uses WHERE permit_type_id = %s", (type_id,)).fetchall()
    return [question for row in rows for question in row["custom_fields"]]


def use_to_move(conn: Conn, use_id: int) -> Row | None:
    return conn.execute("SELECT permit_type_id, custom_fields FROM permit_uses WHERE id = %s FOR UPDATE", (use_id,)).fetchone()


def insert_use(conn: Conn, values: dict) -> Row:
    return returned_row(conn.execute(
        sql.SQL(
            "INSERT INTO permit_uses "
            "(permit_type_id, name, description, fee_amount_cents, fee_is_yearly, fee_note, fee_formula, requires_plans, requires_coi, "
            " requires_survey, gives_occupancy, sort_order, is_active, gl_account_code, upfront_fee_cents, escrow_cents, extra_documents, custom_fields) "
            "VALUES (%(permit_type_id)s, %(name)s, %(description)s, %(fee_amount_cents)s, %(fee_is_yearly)s, %(fee_note)s, %(fee_formula)s, "
            " %(requires_plans)s, %(requires_coi)s, %(requires_survey)s, %(gives_occupancy)s, %(sort_order)s, %(is_active)s, "
            " %(gl_account_code)s, %(upfront_fee_cents)s, %(escrow_cents)s, %(extra_documents)s::jsonb, %(custom_fields)s) "
            "RETURNING {}"
        ).format(ITEM_COLUMNS),
        values,
    ))


def update_use(conn: Conn, use_id: int, values: dict) -> Row | None:
    """Change a use. None leaves a column as it is.

    The fee and the upfront fee are written, also as None, when `fee_sent` and `upfront_fee_sent` are true.
    """
    return conn.execute(
        sql.SQL(
            "UPDATE permit_uses SET "
            "permit_type_id = COALESCE(%(permit_type_id)s, permit_type_id), "
            "name = COALESCE(%(name)s, name), "
            "description = COALESCE(%(description)s, description), "
            "fee_amount_cents = CASE WHEN %(fee_sent)s THEN %(fee_amount_cents)s ELSE fee_amount_cents END, "
            "fee_is_yearly = COALESCE(%(fee_is_yearly)s, fee_is_yearly), "
            "fee_note = COALESCE(%(fee_note)s, fee_note), "
            "fee_formula = COALESCE(%(fee_formula)s, fee_formula), "
            "requires_plans = COALESCE(%(requires_plans)s, requires_plans), "
            "requires_coi = COALESCE(%(requires_coi)s, requires_coi), "
            "requires_survey = COALESCE(%(requires_survey)s, requires_survey), "
            "gives_occupancy = COALESCE(%(gives_occupancy)s, gives_occupancy), "
            "sort_order = COALESCE(%(sort_order)s, sort_order), "
            "is_active = COALESCE(%(is_active)s, is_active), "
            "gl_account_code = COALESCE(%(gl_account_code)s, gl_account_code), "
            "upfront_fee_cents = CASE WHEN %(upfront_fee_sent)s THEN %(upfront_fee_cents)s ELSE upfront_fee_cents END, "
            "escrow_cents = COALESCE(%(escrow_cents)s, escrow_cents), "
            "extra_documents = COALESCE(%(extra_documents)s::jsonb, extra_documents), "
            "custom_fields = COALESCE(%(custom_fields)s::jsonb, custom_fields) "
            "WHERE id = %(id)s "
            "RETURNING {}"
        ).format(ITEM_COLUMNS),
        {**values, "id": use_id},
    ).fetchone()


def delete_use(conn: Conn, use_id: int) -> Row | None:
    return conn.execute("DELETE FROM permit_uses WHERE id = %s RETURNING id, name", (use_id,)).fetchone()
