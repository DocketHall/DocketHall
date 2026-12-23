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

import uuid

from fastapi import HTTPException
from psycopg.errors import ExclusionViolation

from ..civic_time import city_timezone, city_today
from ..reserve_links import spot_order_page
import json
from .. import mail
from .. import registry
from ..rows import Conn, returned_row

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


def spot_sold_permit_types(conn: Conn) -> set[int]:
    """Permit types that are only issued by buying a spot on a map."""

    if not registry.is_feature_enabled("reservations", "spot_reservations"):
        return set()
    table = conn.execute("SELECT to_regclass('spot_maps')").fetchone()
    if not table or not table[0]:
        return set()
    rows = conn.execute(
        "SELECT DISTINCT permit_type_id FROM spot_maps WHERE is_active AND permit_type_id IS NOT NULL"
    ).fetchall()
    return {r[0] for r in rows}


SOLD_BY_SPOT_MESSAGE = (
    "This permit comes with a reserved spot. Choose your spot under Reservations & Rentals to get it."
)


def refuse_if_sold_by_spot(conn: Conn, permit_type_id: int | None) -> None:
    if permit_type_id in spot_sold_permit_types(conn):
        raise HTTPException(status_code=409, detail=SOLD_BY_SPOT_MESSAGE)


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
    if not row or not row["permit_type_id"] or not registry.is_module_enabled("permits"):
        return
    ptype = conn.execute("SELECT id, name, kind FROM permit_types WHERE id = %s", (row["permit_type_id"],)).fetchone()
    if not ptype:
        return
    map_name, label, name = row["name"], row["label"], row["buyer_name"]
    email, phone, address = row["buyer_email"], row["buyer_phone"], row["buyer_address"]
    price, ends_at, answers = row["price_cents"], row["ends_at"], row["answers"]
    method, ref, waived_at = row["payment_method"], row["payment_ref"], row["waiver_accepted_at"]
    expires = ends_at.astimezone(city_timezone(conn)).date()
    year = city_today(conn).year
    fee_text = f"${price / 100:.2f}"
    permit_id = returned_row(conn.execute(
        "INSERT INTO permits "
        "(permit_number, permit_type_id, permit_type_name, permit_use_name, applicant_name, applicant_email, "
        " applicant_phone, property_address, project_description, accepted_terms, status, fee_amount, "
        " payment_status, permit_kind, custom_data, issued_at, expires_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'issued', %s, 'paid', %s, %s::jsonb, now(), %s) "
        "RETURNING id",
        (
            f"PRM-{year}-{uuid.uuid4().hex[:8].upper()}", ptype["id"], ptype["name"], f"{map_name} #{label}",
            name, email, phone, address, f"Spot {label} at {map_name}", waived_at is not None,
            fee_text, ptype["kind"], _json(answers), expires,
        ),
    ))[0]
    conn.execute("UPDATE permits SET permit_number = %s WHERE id = %s", (f"PRM-{year}-{permit_id:04d}", permit_id))
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, recorded_by, status, paid_at) "
        "VALUES (%s, 'fee', 'Spot reservation fee', %s, %s, 'paid', now())",
        (permit_id, price, actor),
    )
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
        "VALUES (%s, 'payment', 'Spot reservation payment', %s, %s, %s, %s, 'paid', now())",
        (permit_id, price, method, ref, actor),
    )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Issued', %s, 'Issued for a paid spot reservation.')",
        (permit_id, actor),
    )
    conn.execute("UPDATE spot_bookings SET permit_id = %s WHERE id = %s", (permit_id, booking_id))


def _json(value) -> str:
    return json.dumps(value or {})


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


def cancel_booking_permit(conn: Conn, permit_id: int | None, *, actor: str, refund_cents: int, method: str, reference: str) -> None:
    if not permit_id:
        return
    found = conn.execute(
        "UPDATE permits SET status = 'revoked', updated_at = now() WHERE id = %s RETURNING id", (permit_id,)
    ).fetchone()
    if not found:
        return
    if refund_cents:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, reference_number, recorded_by, status, paid_at) "
            "VALUES (%s, 'refund', 'Spot reservation refund', %s, %s, %s, %s, 'paid', now())",
            (permit_id, refund_cents, method, reference, actor),
        )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Revoked', %s, 'The spot reservation was cancelled.')",
        (permit_id, actor),
    )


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
        link_path="/app#calendar-manage/spots",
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
