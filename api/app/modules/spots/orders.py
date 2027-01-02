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

"""Spot reservations: schema and the state changes shared by the routes and payments.

A "spot" is one numbered thing on a diagram: a storage rack slot, a pavilion, a seat.
A "period" is what is on sale: a season, a day, a time slot or a single show.
"""
from __future__ import annotations

from psycopg.errors import ExclusionViolation

from ...audit import record_audit
from ...registry.file_use import remove_unused_files
from ...values.civic_time import city_timezone
from ...values.dates import long_date
from ...values.money import format_cents
from ... import registry
from ...messages import mail
from ...registry.offers import PermitSales, SoldPermit
from ...db import pool
from ...db.rows import Conn
from . import queries, waitlist_queries
from .links import spot_order_page

# An order in one of these states has not been paid for but still keeps its spots until its hold runs out.
UNPAID_STATES = ("held", "awaiting_payment")

# Kept on the permit's own records. See SoldPermit.
PERMIT_SOURCE = "Spot reservation"


def spot_sold_permit_types(conn: Conn) -> set[int]:
    """Permit types that are only issued by buying a spot on a map."""
    if not registry.is_module_enabled("spots"):
        return set()
    rows = conn.execute(
        "SELECT DISTINCT permit_type_id FROM spot_maps WHERE is_active AND permit_type_id IS NOT NULL"
    ).fetchall()
    return {r[0] for r in rows}


def permits_sold(conn: Conn) -> set[int]:
    """The permits issued with a spot, whether or not the module is on."""
    return {r[0] for r in conn.execute("SELECT permit_id FROM spot_bookings WHERE permit_id IS NOT NULL").fetchall()}


def expire_holds(conn: Conn) -> None:
    """Free the spots of unpaid orders whose hold has run out."""
    conn.execute(
        "WITH gone AS ("
        "  UPDATE spot_orders SET status = 'expired', client_key = '', confirm_token_hash = '' "
        "  WHERE status IN ('held', 'awaiting_payment') AND hold_expires_at < now() RETURNING id"
        ") "
        "UPDATE spot_bookings SET status = 'expired' "
        "WHERE status = 'held' AND order_id IN (SELECT id FROM gone)"
    )


def delete_abandoned_attachments() -> None:
    """Delete the files of released orders, and of expired ones once a late payment can no longer arrive.

    The orders forget their files first, in a transaction that checks that nobody has paid, so no lock is held while
    storage answers. A file that storage fails to delete shows up as an orphan in storage admin.
    """
    batch = 200
    while True:
        with pool.connection() as conn:
            keys = queries.forget_attachments(conn, limit=batch)
        remove_unused_files(keys)
        if len(keys) < batch:
            return


def _issue_permit(conn: Conn, booking_id: int, actor: str) -> None:
    """Issue the permit a map asks for. It expires when the booked period ends."""

    row = conn.execute(
        "SELECT m.permit_type_id, m.name, s.label, o.buyer_name, o.buyer_email, o.buyer_phone, "
        "       o.buyer_address, b.price_cents, b.ends_at, b.answers, o.payment_method, o.payment_ref, "
        "       o.waiver_accepted_at "
        "FROM spot_bookings b JOIN spots s ON s.id = b.spot_id JOIN spot_maps m ON m.id = s.map_id "
        "JOIN spot_orders o ON o.id = b.order_id WHERE b.id = %s",
        (booking_id,),
    ).fetchone()
    if not row or not row["permit_type_id"]:
        return
    permits = registry.find_offer(PermitSales)
    if not permits:
        return
    permit_id = permits.issue(
        conn,
        SoldPermit(
            permit_type_id=row["permit_type_id"],
            use_name=f"{row['name']} #{row['label']}",
            description=f"Spot {row['label']} at {row['name']}",
            holder_name=row["buyer_name"],
            holder_email=row["buyer_email"],
            holder_phone=row["buyer_phone"],
            address=row["buyer_address"],
            accepted_terms=row["waiver_accepted_at"] is not None,
            answers=row["answers"] or {},
            price_cents=row["price_cents"],
            payment_method=row["payment_method"],
            payment_ref=row["payment_ref"],
            source=PERMIT_SOURCE,
            expires_on=row["ends_at"].astimezone(city_timezone(conn)).date(),
        ),
        actor=actor,
    )
    if permit_id is None:
        return
    conn.execute("UPDATE spot_bookings SET permit_id = %s WHERE id = %s", (permit_id, booking_id))


def confirm_order(conn: Conn, order_id: int, *, method: str, reference: str, actor: str) -> bool:
    """Mark an order paid and its spots taken. Call inside a transaction.

    Returns False when the order was cancelled, was already paid, or its hold ran out
    and someone else now has one of the spots.
    """
    row = conn.execute(
        "SELECT status, payment_status FROM spot_orders WHERE id = %s FOR UPDATE", (order_id,)
    ).fetchone()
    if not row or row["payment_status"] != "unpaid" or row["status"] not in (*UNPAID_STATES, "expired"):
        return False
    expire_holds(conn)
    try:
        with conn.transaction():
            booking_ids = [
                r[0]
                for r in conn.execute(
                    "UPDATE spot_bookings SET status = 'confirmed' "
                    "WHERE order_id = %s AND status IN ('held', 'expired') RETURNING id",
                    (order_id,),
                ).fetchall()
            ]
    except ExclusionViolation:
        return False
    conn.execute(
        "UPDATE spot_orders SET status = 'confirmed', payment_status = 'paid', payment_method = %s, "
        "payment_ref = %s, paid_at = now(), hold_expires_at = NULL, client_key = '', confirm_token_hash = '' WHERE id = %s",
        (method, reference, order_id),
    )
    for booking_id in sorted(booking_ids):
        _issue_permit(conn, booking_id, actor)
    for entry_id, name, since in waitlist_queries.delete_placed(conn, order_id):
        record_audit(actor, "spot_waitlist.placed", "spot_waitlist", entry_id, f"{name}, waiting since {long_date(since)}", conn=conn)
    return True


def order_email(conn: Conn, order_id: int) -> tuple[str, str, str]:
    """(recipient, order number, plain-text list of spots) for a confirmation message."""
    head = conn.execute(
        "SELECT o.buyer_email, o.order_number, p.name FROM spot_orders o "
        "JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    lines = conn.execute(
        "SELECT m.name, s.label FROM spot_bookings b JOIN spots s ON s.id = b.spot_id "
        "JOIN spot_maps m ON m.id = s.map_id WHERE b.order_id = %s AND b.status = 'confirmed' ORDER BY m.name, s.id",
        (order_id,),
    ).fetchall()
    if not head:
        return "", "", ""
    return head["buyer_email"], head["order_number"], f"{head['name']}: " + ", ".join(f"{line['name']} #{line['label']}" for line in lines)


def paid_text(conn: Conn, order_id: int) -> str:
    """What was paid and for which season, for the buyer's records."""
    row = conn.execute(
        "SELECT o.total_cents, p.name, p.starts_at, p.ends_at FROM spot_orders o "
        "JOIN spot_periods p ON p.id = o.period_id WHERE o.id = %s",
        (order_id,),
    ).fetchone()
    if not row:
        return ""
    zone = city_timezone(conn)
    first, last = (long_date(row[column].astimezone(zone).date()) for column in ("starts_at", "ends_at"))
    return f"Amount paid: {format_cents(row['total_cents'])}\nSeason: {row['name']} ({first} to {last})"


KEEP_CONFIRMATION = "You do not need to do anything more. Keep this email as proof of your reservation."


def send_confirmation(order_id: int, *, conn: Conn) -> None:
    """Queue mail to the buyer and staff after an order is paid online, in the payment's transaction."""

    email, number, summary = order_email(conn, order_id)
    page = spot_order_page(conn, order_id)
    if not number:
        return
    mail.send_notification_email(
        "calendar_reservation_requested",
        f"Spot reservation paid: {number}",
        f"{summary}\nThe order is paid. Review its details and attachment.",
        link_path="/app#spots",
        conn=conn,
        actor="",
    )
    if email:
        mail.send_direct_email(
            [email],
            f"Your reservation is confirmed: {number}",
            f"{summary}\nReference number: {number}\n{paid_text(conn, order_id)}\n\n{KEEP_CONFIRMATION}",
            link_path=page,
            conn=conn,
        )
