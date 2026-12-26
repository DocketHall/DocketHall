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

"""Permits that come with a purchase from another module, such as a rental.

Other modules issue and revoke permits only through ``PERMIT_SALES``, on their own connection, so the permit and the
purchase are saved together.
"""
from __future__ import annotations

import json
import uuid

from fastapi import HTTPException

from ...audit import record_audit
from ...civic_time import city_today
from ...offers import PermitSales, SoldPermit
from ...registry import permit_types_sold_by_modules
from ...rows import Conn, Row, returned_row
from .revocation import cancel_scheduled_inspections, waive_bill_of_renewed_license


def refuse_if_sold_by_module(conn: Conn, permit_type_id: int | None) -> None:
    if permit_type_id in permit_types_sold_by_modules(conn):
        raise HTTPException(
            status_code=409,
            detail="This permit comes with a reservation. Reserve under Reservations & Rentals to get it.",
        )


def issue_sold_permit(conn: Conn, sold: SoldPermit, *, actor: str) -> int | None:
    """Issue a permit that is already paid for. None when its type no longer exists."""
    ptype = conn.execute("SELECT id, name, kind FROM permit_types WHERE id = %s", (sold.permit_type_id,)).fetchone()
    if not ptype:
        return None
    year = city_today(conn).year
    permit_id = returned_row(conn.execute(
        "INSERT INTO permits "
        "(permit_number, permit_type_id, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        " applicant_phone, property_address, project_description, accepted_terms, status, fee_amount, "
        " payment_status, permit_kind, custom_data, issued_at, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'issued', %s, 'paid', %s, %s::jsonb, now(), %s) "
        "RETURNING id",
        (
            f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}", ptype["id"], ptype["name"], sold.use_name,
            sold.holder_name, sold.holder_email, sold.holder_phone, sold.address, sold.description, sold.accepted_terms,
            f"${sold.price_cents / 100:.2f}", ptype["kind"], json.dumps(sold.answers), sold.expires_on,
        ),
    ))[0]
    number = f"PRM-{year}-{permit_id:04d}"
    conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (number, permit_id))
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
        "VALUES (%s, 'fee', %s, %s, %s, 'paid', now())",
        (permit_id, f"{sold.source} fee", sold.price_cents, actor),
    )
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
        "VALUES (%s, 'payment', %s, %s, %s, %s, %s, 'paid', now())",
        (permit_id, f"{sold.source} payment", sold.price_cents, sold.payment_method, sold.payment_ref, actor),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Issued', %s, %s)",
        (permit_id, actor, f"Issued for a paid {sold.source.lower()}."),
    )
    record_audit(
        actor, "permit.created", "permits", number, f"{number}: issued for a paid {sold.source.lower()}", conn=conn
    )
    return permit_id


def revoke_sold_permit(
    conn: Conn, permit_id: int | None, *, actor: str, refund_cents: int, method: str, reference: str, source: str
) -> None:
    """Revoke the permit of a cancelled purchase and record its refund. Does nothing when there is no permit."""
    if not permit_id:
        return
    found = conn.execute("SELECT permit_number, status FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
    if not found:
        return
    conn.execute("UPDATE permits SET status = 'revoked', updated_at = now() WHERE id = %s", (permit_id,))
    cancel_scheduled_inspections(conn, permit_id, actor=actor, permit_status="revoked")
    waive_bill_of_renewed_license(conn, permit_id, actor=actor)
    if found["status"] != "revoked":
        record_audit(
            actor, "permit.status_changed", "permits", found["permit_number"],
            f"{found['permit_number']}: {found['status']} -> revoked", conn=conn,
        )
    if refund_cents:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
            "VALUES (%s, 'refund', %s, %s, %s, %s, %s, 'paid', now())",
            (permit_id, f"{source} refund", refund_cents, method, reference, actor),
        )
        # A spot's whole price comes back, so the permit no longer counts as paid.
        conn.execute("UPDATE permits SET payment_status = 'refunded' WHERE id = %s", (permit_id,))
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Revoked', %s, %s)",
        (permit_id, actor, f"The {source.lower()} was cancelled."),
    )


def _type_exists(conn: Conn, permit_type_id: int) -> bool:
    return conn.execute("SELECT 1 FROM permit_types WHERE id = %s", (permit_type_id,)).fetchone() is not None


def _active_types(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, name FROM permit_types WHERE is_active ORDER BY name").fetchall()


PERMIT_SALES = PermitSales(
    issue=issue_sold_permit, revoke=revoke_sold_permit, type_exists=_type_exists, active_types=_active_types
)
