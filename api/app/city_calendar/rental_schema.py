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

TABLES = """
CREATE TABLE reservable_facilities (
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

CREATE TABLE facility_reservations (
    id                 BIGSERIAL PRIMARY KEY,
    reservation_number TEXT NOT NULL UNIQUE,
    facility_id        BIGINT NOT NULL REFERENCES reservable_facilities(id) ON DELETE CASCADE,
    facility_name      TEXT NOT NULL DEFAULT '',
    event_date         DATE NOT NULL,
    rental_mode        TEXT NOT NULL DEFAULT 'full_day'
        CONSTRAINT facility_reservations_rental_mode_allowed CHECK (rental_mode IN ('full_day', 'hourly')),
    start_time         TEXT NOT NULL DEFAULT '',
    end_time           TEXT NOT NULL DEFAULT '',
    event_title        TEXT NOT NULL DEFAULT '',
    requester_name     TEXT NOT NULL,
    requester_email    TEXT NOT NULL DEFAULT '',
    requester_phone    TEXT NOT NULL DEFAULT '',
    notes              TEXT NOT NULL DEFAULT '',
    fee_amount         TEXT NOT NULL DEFAULT '',
    payment_status     TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT facility_reservations_payment_status_allowed CHECK (payment_status IN ('unpaid', 'paid', 'waived')),
    status             TEXT NOT NULL DEFAULT 'pending'
        CONSTRAINT facility_reservations_status_allowed CHECK (status IN (
            'unconfirmed', 'pending', 'approved', 'declined', 'cancelled'
        )),
    staff_notes        TEXT NOT NULL DEFAULT '',
    reviewed_by        TEXT NOT NULL DEFAULT '',
    contact_verified   BOOLEAN NOT NULL DEFAULT TRUE,
    confirm_token_hash TEXT NOT NULL DEFAULT '',
    confirm_expires_at TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX facility_res_date_idx ON facility_reservations (facility_id, event_date, status);
-- Numbers are looked up ignoring case.
CREATE INDEX facility_reservations_number_upper_idx ON facility_reservations (UPPER(reservation_number));
CREATE INDEX facility_reservations_email_idx ON facility_reservations (LOWER(requester_email));

CREATE TABLE recreation_programs (
    id                    SERIAL PRIMARY KEY,
    title                 TEXT NOT NULL,
    category              TEXT NOT NULL DEFAULT 'Recreation',
    description           TEXT NOT NULL DEFAULT '',
    instructor            TEXT NOT NULL DEFAULT '',
    location              TEXT NOT NULL DEFAULT '',
    age_group             TEXT NOT NULL DEFAULT '',
    schedule_summary      TEXT NOT NULL DEFAULT '',
    start_date            DATE NOT NULL,
    end_date              DATE,
    registration_deadline DATE,
    capacity              INTEGER NOT NULL DEFAULT 20,
    fee_amount            TEXT NOT NULL DEFAULT '$0.00',
    is_public             BOOLEAN NOT NULL DEFAULT TRUE,
    status                TEXT NOT NULL DEFAULT 'open'
        CONSTRAINT recreation_programs_status_allowed CHECK (status IN ('open', 'closed', 'cancelled')),
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE program_registrations (
    id                  SERIAL PRIMARY KEY,
    registration_number TEXT UNIQUE NOT NULL DEFAULT '',
    program_id          INTEGER NOT NULL REFERENCES recreation_programs(id) ON DELETE CASCADE,
    participant_name    TEXT NOT NULL,
    participant_age     TEXT NOT NULL DEFAULT '',
    guardian_name       TEXT NOT NULL DEFAULT '',
    contact_email       TEXT NOT NULL DEFAULT '',
    contact_phone       TEXT NOT NULL DEFAULT '',
    emergency_contact   TEXT NOT NULL DEFAULT '',
    notes               TEXT NOT NULL DEFAULT '',
    status              TEXT NOT NULL DEFAULT 'confirmed'
        CONSTRAINT program_registrations_status_allowed CHECK (status IN (
            'confirmed', 'waitlisted', 'cancelled', 'declined'
        )),
    fee_amount          TEXT NOT NULL DEFAULT '$0.00',
    payment_status      TEXT NOT NULL DEFAULT 'unpaid'
        CONSTRAINT program_registrations_payment_status_allowed CHECK (payment_status IN ('unpaid', 'paid', 'waived')),
    staff_notes         TEXT NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    hold_expires_at     TIMESTAMPTZ,
    confirmed_at        TIMESTAMPTZ,
    confirm_token_hash  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX idx_program_registrations_program ON program_registrations (program_id, status, created_at);
CREATE INDEX idx_program_registrations_hold ON program_registrations (hold_expires_at) WHERE hold_expires_at IS NOT NULL;
-- Numbers are looked up ignoring case.
CREATE INDEX program_registrations_number_upper_idx ON program_registrations (UPPER(registration_number));
"""


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.CALENDAR_SCHEMA,))
        migrations.run_baseline(conn, SCHEMA, PROGRAM_SCHEMA)
