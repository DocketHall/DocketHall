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

"""The tables of facilities and their reservations. Those of the recreation programs are in ``programs``."""
from .. import migrations
from ..db import pool
from ..locks import AdvisoryLock
from .programs import PROGRAM_SCHEMA

SCHEMA = """
CREATE TABLE IF NOT EXISTS reservable_facilities (
    id             BIGSERIAL PRIMARY KEY,
    name           TEXT NOT NULL UNIQUE,
    description    TEXT NOT NULL DEFAULT '',
    daily_fee      TEXT NOT NULL DEFAULT '$0.00',
    hourly_fee     TEXT NOT NULL DEFAULT '',
    deposit_amount TEXT NOT NULL DEFAULT '',
    capacity       TEXT NOT NULL DEFAULT '',
    rules          TEXT NOT NULL DEFAULT '',
    is_active      BOOLEAN NOT NULL DEFAULT TRUE,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE reservable_facilities ADD COLUMN IF NOT EXISTS hourly_fee TEXT NOT NULL DEFAULT '';
ALTER TABLE reservable_facilities ADD COLUMN IF NOT EXISTS deposit_amount TEXT NOT NULL DEFAULT '';
CREATE TABLE IF NOT EXISTS facility_reservations (
    id                 BIGSERIAL PRIMARY KEY,
    reservation_number TEXT NOT NULL UNIQUE,
    facility_id        BIGINT NOT NULL REFERENCES reservable_facilities(id) ON DELETE CASCADE,
    facility_name      TEXT NOT NULL DEFAULT '',
    event_date         DATE NOT NULL,
    rental_mode        TEXT NOT NULL DEFAULT 'full_day',
    start_time         TEXT NOT NULL DEFAULT '',
    end_time           TEXT NOT NULL DEFAULT '',
    event_title        TEXT NOT NULL DEFAULT '',
    requester_name     TEXT NOT NULL,
    requester_email    TEXT NOT NULL DEFAULT '',
    requester_phone    TEXT NOT NULL DEFAULT '',
    notes              TEXT NOT NULL DEFAULT '',
    fee_amount         TEXT NOT NULL DEFAULT '',
    payment_status     TEXT NOT NULL DEFAULT 'unpaid',
    status             TEXT NOT NULL DEFAULT 'pending',
    staff_notes        TEXT NOT NULL DEFAULT '',
    reviewed_by        TEXT NOT NULL DEFAULT '',
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS rental_mode TEXT NOT NULL DEFAULT 'full_day';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS start_time TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS end_time TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS contact_verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS confirm_token_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE facility_reservations ADD COLUMN IF NOT EXISTS confirm_expires_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS facility_res_date_idx ON facility_reservations(facility_id, event_date, status);
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.CALENDAR_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA, PROGRAM_SCHEMA)
