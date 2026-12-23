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

from ...civic_time import city_timezone
from ... import mail, migrations, registry
from ...offers import PermitSales, SoldPermit
from ...db import pool
from ...locks import AdvisoryLock
from ...rows import Conn
from .links import spot_order_page

SPOT_SCHEMA = """
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;
CREATE TABLE IF NOT EXISTS spot_maps (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL DEFAULT '',
    permit_type_id BIGINT,
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS spot_groups (
    id          BIGSERIAL PRIMARY KEY,
    map_id      BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    label       TEXT NOT NULL DEFAULT '',
    pos_row     INTEGER NOT NULL DEFAULT 1,
    pos_col     INTEGER NOT NULL DEFAULT 1,
    price_cents INTEGER
);
CREATE TABLE IF NOT EXISTS spots (
    id         BIGSERIAL PRIMARY KEY,
    map_id     BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    group_id   BIGINT NOT NULL REFERENCES spot_groups(id) ON DELETE CASCADE,
    label      TEXT NOT NULL,
    row_num    INTEGER NOT NULL DEFAULT 1,
    col_num    INTEGER NOT NULL DEFAULT 1,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (map_id, label)
);
CREATE TABLE IF NOT EXISTS spot_periods (
    id                  BIGSERIAL PRIMARY KEY,
    name                TEXT NOT NULL,
    sales_open_at       TIMESTAMPTZ NOT NULL,
    starts_at           TIMESTAMPTZ NOT NULL,
    ends_at             TIMESTAMPTZ NOT NULL,
    price_cents         INTEGER NOT NULL DEFAULT 0,
    hold_minutes        INTEGER NOT NULL DEFAULT 10,
    fields              JSONB NOT NULL DEFAULT '[]'::jsonb,
    waiver_text         TEXT NOT NULL DEFAULT '',
    address_required    BOOLEAN NOT NULL DEFAULT FALSE,
    attachment_required BOOLEAN NOT NULL DEFAULT FALSE,
    attachment_label    TEXT NOT NULL DEFAULT '',
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS spot_period_maps (
    id        BIGSERIAL PRIMARY KEY,
    period_id BIGINT NOT NULL REFERENCES spot_periods(id) ON DELETE CASCADE,
    map_id    BIGINT NOT NULL REFERENCES spot_maps(id) ON DELETE CASCADE,
    UNIQUE (period_id, map_id)
);
CREATE TABLE IF NOT EXISTS spot_orders (
    id                   BIGSERIAL PRIMARY KEY,
    order_number         TEXT NOT NULL UNIQUE,
    period_id            BIGINT NOT NULL REFERENCES spot_periods(id) ON DELETE RESTRICT,
    buyer_name           TEXT NOT NULL,
    buyer_email          TEXT NOT NULL DEFAULT '',
    buyer_phone          TEXT NOT NULL DEFAULT '',
    buyer_address        TEXT NOT NULL DEFAULT '',
    total_cents          INTEGER NOT NULL DEFAULT 0,
    status               TEXT NOT NULL DEFAULT 'held',
    payment_status       TEXT NOT NULL DEFAULT 'unpaid',
    payment_method       TEXT NOT NULL DEFAULT '',
    payment_ref          TEXT NOT NULL DEFAULT '',
    hold_expires_at      TIMESTAMPTZ,
    attachment_key       TEXT NOT NULL DEFAULT '',
    attachment_name      TEXT NOT NULL DEFAULT '',
    waiver_text          TEXT NOT NULL DEFAULT '',
    waiver_accepted_at   TIMESTAMPTZ,
    details_completed_at TIMESTAMPTZ,
    created_by           TEXT NOT NULL DEFAULT '',
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    paid_at              TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS spot_bookings (
    id             BIGSERIAL PRIMARY KEY,
    order_id       BIGINT NOT NULL REFERENCES spot_orders(id) ON DELETE CASCADE,
    spot_id        BIGINT NOT NULL REFERENCES spots(id) ON DELETE RESTRICT,
    starts_at      TIMESTAMPTZ NOT NULL,
    ends_at        TIMESTAMPTZ NOT NULL,
    answers        JSONB NOT NULL DEFAULT '{}'::jsonb,
    price_cents    INTEGER NOT NULL DEFAULT 0,
    refunded_cents INTEGER NOT NULL DEFAULT 0,
    status         TEXT NOT NULL DEFAULT 'held',
    tag_number     TEXT NOT NULL DEFAULT '',
    permit_id      BIGINT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT spot_bookings_no_overlap EXCLUDE USING gist (spot_id WITH =, tstzrange(starts_at, ends_at) WITH &&) WHERE (status IN ('held', 'confirmed'))
);
ALTER TABLE spot_maps ADD COLUMN IF NOT EXISTS scene_above TEXT NOT NULL DEFAULT '';
ALTER TABLE spot_maps ADD COLUMN IF NOT EXISTS scene_below TEXT NOT NULL DEFAULT '';
ALTER TABLE spot_maps ADD COLUMN IF NOT EXISTS group_style TEXT NOT NULL DEFAULT '';
ALTER TABLE spot_periods ADD COLUMN IF NOT EXISTS pay_later_days INTEGER NOT NULL DEFAULT 0;
ALTER TABLE spot_periods ADD COLUMN IF NOT EXISTS pay_later_instructions TEXT NOT NULL DEFAULT '';
-- The public address, /reserve/<link_name>. Blank means it is made from the name.
ALTER TABLE spot_periods ADD COLUMN IF NOT EXISTS link_name TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS spot_bookings_order_idx ON spot_bookings(order_id);
CREATE INDEX IF NOT EXISTS spot_orders_hold_idx ON spot_orders(status, hold_expires_at);
"""


# An order in one of these states has not been paid for but still keeps its spots until its hold runs out.
UNPAID_STATES = ("held", "awaiting_payment")

# Kept on the permit's own records. See SoldPermit.
PERMIT_SOURCE = "Spot reservation"


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.CALENDAR_SCHEMA,))
        migrations.run_baseline(conn, SPOT_SCHEMA)


def give_to_city_that_uses_it(conn: Conn) -> None:
    """This was a switch of the reservations module. A city that has set up a map or a season keeps it, on or off."""
    if not conn.execute("SELECT 1 FROM spot_maps UNION ALL SELECT 1 FROM spot_periods LIMIT 1").fetchone():
        return
    # Before that, reservations were part of the calendar.
    before = conn.execute(
        "SELECT enabled, features FROM core_modules WHERE module_id IN ('reservations', 'calendar') "
        "ORDER BY module_id DESC LIMIT 1"
    ).fetchone()
    was_on = not before or (before["enabled"] and before["features"].get("spot_reservations", True))
    registry.give_module(conn, "spots", enabled=bool(was_on))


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
        "  UPDATE spot_orders SET status = 'expired' "
        "  WHERE status IN ('held', 'awaiting_payment') AND hold_expires_at < now() RETURNING id"
        ") "
        "UPDATE spot_bookings SET status = 'expired' "
        "WHERE status = 'held' AND order_id IN (SELECT id FROM gone)"
    )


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
        "payment_ref = %s, paid_at = now(), hold_expires_at = NULL WHERE id = %s",
        (method, reference, order_id),
    )
    for booking_id in sorted(booking_ids):
        _issue_permit(conn, booking_id, actor)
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


def send_confirmation(order_id: int, *, conn: Conn) -> None:
    """Queue mail to the buyer and staff after an order is paid online, in the payment's transaction."""

    email, number, summary = order_email(conn, order_id)
    page = spot_order_page(conn, order_id)
    if not number:
        return
    mail.send_notification_email(
        "calendar_reservation_requested",
        f"[DocketHall] Spot reservation paid: {number}",
        f"{summary}\nThe order is paid. Review its details and attachment.",
        link_path="/app#spots",
        conn=conn,
    )
    if email:
        mail.send_direct_email(
            [email],
            f"[DocketHall] Your reservation is confirmed: {number}",
            f"{summary}\nReference number: {number}",
            link_path=page,
            conn=conn,
        )
