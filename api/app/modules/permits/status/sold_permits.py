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

from fastapi import HTTPException

from ....audit import record_audit
from ....registry.offers import PermitSales, SoldPermit
from ....registry import permit_types_sold_by_modules
from ....db.rows import Conn, Row, returned_row
from ..activity import log_activity
from ..applications.queries import give_number, number_until_saved
from ..loading import get_permit_or_404
from ..parcels.property_links import link_permits_to_parcels
from .changes import move_permit, tell_webhooks_of_status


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
    permit_id = returned_row(conn.execute(
        "INSERT INTO permits "
        "(permit_number, permit_type_id, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        " applicant_phone, property_address, project_description, accepted_terms, status, fee_amount_cents, "
        " payment_status, permit_kind, custom_data, issued_at, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'issued', %s, 'paid', %s, %s::jsonb, now(), %s) "
        "RETURNING id",
        (
            number_until_saved(), ptype["id"], ptype["name"], sold.use_name,
            sold.holder_name, sold.holder_email, sold.holder_phone, sold.address, sold.description, sold.accepted_terms,
            sold.price_cents, ptype["kind"], json.dumps(sold.answers), sold.expires_on,
        ),
    ))[0]
    number = give_number(conn, permit_id)
    link_permits_to_parcels(conn, permit_id)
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
    log_activity(conn, permit_id, "Issued", actor, f"Issued for a paid {sold.source.lower()}.")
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
    cancelled = f"The {source.lower()} was cancelled."
    if not conn.execute(
        "UPDATE permits SET revocation_reason = %s, revoked_from_status = '', updated_at = now() WHERE id = %s",
        (cancelled, permit_id),
    ).rowcount:
        return  # staff deleted it
    permit = get_permit_or_404(conn, permit_id)
    if permit["status"] != "revoked":
        # The seller's message about the cancelled purchase tells the buyer about the permit too, so none goes from here.
        tell_webhooks_of_status(move_permit(conn, permit, "revoked", actor, log=("Revoked", cancelled)), conn=conn)
    if refund_cents:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
            "VALUES (%s, 'refund', %s, %s, %s, %s, %s, 'paid', now())",
            (permit_id, f"{source} refund", refund_cents, method, reference, actor),
        )
        # A spot's whole price comes back, so the permit no longer counts as paid.
        conn.execute("UPDATE permits SET payment_status = 'refunded' WHERE id = %s", (permit_id,))


def _type_exists(conn: Conn, permit_type_id: int) -> bool:
    return conn.execute("SELECT 1 FROM permit_types WHERE id = %s", (permit_type_id,)).fetchone() is not None


def _active_types(conn: Conn) -> list[Row]:
    return conn.execute("SELECT id, name FROM permit_types WHERE is_active ORDER BY name").fetchall()


PERMIT_SALES = PermitSales(
    issue=issue_sold_permit, revoke=revoke_sold_permit, type_exists=_type_exists, active_types=_active_types
)
