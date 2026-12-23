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

"""Utility billing tables, row shapes and the staff permission."""

from decimal import Decimal

from fastapi import Depends

from ..auth.sessions import require_permission
from ..db import pool
from ..locks import AdvisoryLock


SCHEMA = """
CREATE TABLE IF NOT EXISTS utility_billing_settings (
    id                      INTEGER PRIMARY KEY DEFAULT 1,
    utility_name            TEXT NOT NULL DEFAULT '',
    utility_address_line1   TEXT NOT NULL DEFAULT '',
    utility_address_line2   TEXT NOT NULL DEFAULT '',
    billing_phone           TEXT NOT NULL DEFAULT '',
    water_emergency_phone   TEXT NOT NULL DEFAULT '',
    sewer_emergency_phone   TEXT NOT NULL DEFAULT '',
    payable_to              TEXT NOT NULL DEFAULT '',
    remit_to_name           TEXT NOT NULL DEFAULT '',
    remit_to_address_line1  TEXT NOT NULL DEFAULT '',
    remit_to_address_line2  TEXT NOT NULL DEFAULT '',
    promo_notice            TEXT NOT NULL DEFAULT '',
    late_fee_mode           TEXT NOT NULL DEFAULT 'percent',
    late_penalty_pct        NUMERIC(6, 2) NOT NULL DEFAULT 5.00,
    late_fee_flat           NUMERIC(12, 2) NOT NULL DEFAULT 0,
    late_fee_grace_days     INTEGER NOT NULL DEFAULT 0,
    tax_cert_min_balance    NUMERIC(12, 2) NOT NULL DEFAULT 0,
    tax_cert_cutoff_month   INTEGER NOT NULL DEFAULT 11,
    tax_cert_admin_fee      NUMERIC(12, 2) NOT NULL DEFAULT 0,
    tax_cert_county_name    TEXT NOT NULL DEFAULT '',
    water_rate_per_unit     NUMERIC(12, 6) NOT NULL DEFAULT 0,
    water_unit_divisor      NUMERIC(12, 4) NOT NULL DEFAULT 1000,
    water_min_charge        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    water_tiers             JSONB NOT NULL DEFAULT '[]'::jsonb,
    sewer_rate_per_unit     NUMERIC(12, 6) NOT NULL DEFAULT 0,
    sewer_unit_divisor      NUMERIC(12, 4) NOT NULL DEFAULT 1000,
    sewer_min_charge        NUMERIC(12, 2) NOT NULL DEFAULT 0,
    fixed_charges           JSONB NOT NULL DEFAULT '[]'::jsonb,
    gl_account_code         TEXT NOT NULL DEFAULT '4000-UTIL',
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS utility_accounts (
    id                    BIGSERIAL PRIMARY KEY,
    account_number        TEXT NOT NULL UNIQUE,
    customer_name         TEXT NOT NULL DEFAULT '',
    customer_email        TEXT NOT NULL DEFAULT '',
    mailing_address_line1 TEXT NOT NULL DEFAULT '',
    mailing_address_line2 TEXT NOT NULL DEFAULT '',
    mailing_city          TEXT NOT NULL DEFAULT '',
    mailing_state         TEXT NOT NULL DEFAULT '',
    mailing_zip           TEXT NOT NULL DEFAULT '',
    paperless_only        BOOLEAN NOT NULL DEFAULT FALSE,
    service_address       TEXT NOT NULL DEFAULT '',
    billing_cycle         TEXT NOT NULL DEFAULT '1',
    meter_id              TEXT NOT NULL DEFAULT '',
    last_read_date        TEXT NOT NULL DEFAULT '',
    last_read_value       NUMERIC(14, 2) NOT NULL DEFAULT 0,
    previous_balance      NUMERIC(12, 2) NOT NULL DEFAULT 0,
    gl_account_code       TEXT NOT NULL DEFAULT '',
    notes                 TEXT NOT NULL DEFAULT '',
    created_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at            TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS mailing_city TEXT NOT NULL DEFAULT '';
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS mailing_state TEXT NOT NULL DEFAULT '';
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS mailing_zip TEXT NOT NULL DEFAULT '';
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS paperless_only BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active';
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS parcel_id TEXT NOT NULL DEFAULT '';
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS opened_at TIMESTAMPTZ;
CREATE UNIQUE INDEX IF NOT EXISTS utility_accounts_account_number_upper_idx
    ON utility_accounts(UPPER(account_number));
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS closed_at TIMESTAMPTZ;
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS transferred_from_account_id BIGINT REFERENCES utility_accounts(id) ON DELETE SET NULL;
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS tax_certified_year INTEGER;
ALTER TABLE utility_accounts ADD COLUMN IF NOT EXISTS tax_certified_at TIMESTAMPTZ;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS late_fee_mode TEXT NOT NULL DEFAULT 'percent';
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS late_fee_flat NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS late_fee_grace_days INTEGER NOT NULL DEFAULT 0;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS tax_cert_min_balance NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS tax_cert_cutoff_month INTEGER NOT NULL DEFAULT 11;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS tax_cert_admin_fee NUMERIC(12, 2) NOT NULL DEFAULT 0;
ALTER TABLE utility_billing_settings ADD COLUMN IF NOT EXISTS tax_cert_county_name TEXT NOT NULL DEFAULT '';
CREATE INDEX IF NOT EXISTS utility_accounts_acct_idx ON utility_accounts(account_number);
CREATE INDEX IF NOT EXISTS utility_accounts_meter_idx ON utility_accounts(meter_id);
CREATE INDEX IF NOT EXISTS utility_accounts_status_idx ON utility_accounts(status);

CREATE TABLE IF NOT EXISTS utility_tax_certifications (
    id               BIGSERIAL PRIMARY KEY,
    tax_year         INTEGER NOT NULL,
    account_id       BIGINT NOT NULL,
    account_number   TEXT NOT NULL,
    parcel_id        TEXT NOT NULL DEFAULT '',
    service_address  TEXT NOT NULL DEFAULT '',
    customer_name    TEXT NOT NULL DEFAULT '',
    account_status   TEXT NOT NULL DEFAULT '',
    balance_cents    INTEGER NOT NULL DEFAULT 0,
    admin_fee_cents  INTEGER NOT NULL DEFAULT 0,
    certified_by     TEXT NOT NULL DEFAULT '',
    certified_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS utility_tax_certifications_year_acct_idx
    ON utility_tax_certifications(tax_year, account_id);
"""


_BAD_EMAIL = "Please enter a valid email address"

_SETTINGS_COLS = (
    "utility_name, utility_address_line1, utility_address_line2, "
    "billing_phone, water_emergency_phone, sewer_emergency_phone, "
    "payable_to, remit_to_name, remit_to_address_line1, remit_to_address_line2, "
    "promo_notice, late_fee_mode, late_penalty_pct, late_fee_flat, late_fee_grace_days, "
    "tax_cert_min_balance, tax_cert_cutoff_month, tax_cert_admin_fee, tax_cert_county_name, "
    "water_rate_per_unit, water_unit_divisor, water_min_charge, water_tiers, "
    "sewer_rate_per_unit, sewer_unit_divisor, sewer_min_charge, fixed_charges, gl_account_code"
)


_ACCOUNT_COLS = (
    "id, account_number, customer_name, customer_email, "
    "mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only, "
    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, "
    "previous_balance, gl_account_code, notes, "
    "status, parcel_id, opened_at, closed_at, transferred_from_account_id, "
    "tax_certified_year, tax_certified_at, created_at, updated_at"
)


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.UTILITIES_SCHEMA,))
        conn.execute(SCHEMA)


def to_decimal(val) -> Decimal:
    try:
        d = Decimal(str(val or 0))
        return d if d.is_finite() else Decimal("0")
    except (ArithmeticError, TypeError, ValueError):
        return Decimal("0")


def require_utilities_staff(user: dict = Depends(require_permission("utilities.manage", "settings.manage"))) -> dict:
    return user


def row_to_settings(r) -> dict:
    return {
        "utility_name": r[0] or "",
        "utility_address_line1": r[1] or "",
        "utility_address_line2": r[2] or "",
        "billing_phone": r[3] or "",
        "water_emergency_phone": r[4] or "",
        "sewer_emergency_phone": r[5] or "",
        "payable_to": r[6] or "",
        "remit_to_name": r[7] or "",
        "remit_to_address_line1": r[8] or "",
        "remit_to_address_line2": r[9] or "",
        "promo_notice": r[10] or "",
        "late_fee_mode": r[11] or "percent",
        "late_penalty_pct": float(r[12] or 0),
        "late_fee_flat": float(r[13] or 0),
        "late_fee_grace_days": int(r[14] or 0),
        "tax_cert_min_balance": float(r[15] or 0),
        "tax_cert_cutoff_month": int(r[16] or 11),
        "tax_cert_admin_fee": float(r[17] or 0),
        "tax_cert_county_name": r[18] or "",
        "water_rate_per_unit": float(r[19] or 0),
        "water_unit_divisor": float(r[20] or 1000),
        "water_min_charge": float(r[21] or 0),
        "water_tiers": r[22] if isinstance(r[22], list) else [],
        "sewer_rate_per_unit": float(r[23] or 0),
        "sewer_unit_divisor": float(r[24] or 1000),
        "sewer_min_charge": float(r[25] or 0),
        "fixed_charges": r[26] if isinstance(r[26], list) else [],
        "gl_account_code": r[27] or "4000-UTIL",
    }


def row_to_account(r) -> dict:
    return {
        "id": r[0],
        "account_number": r[1],
        "customer_name": r[2],
        "customer_email": r[3],
        "mailing_address_line1": r[4],
        "mailing_address_line2": r[5],
        "mailing_city": r[6],
        "mailing_state": r[7],
        "mailing_zip": r[8],
        "paperless_only": bool(r[9]),
        "service_address": r[10],
        "billing_cycle": r[11],
        "meter_id": r[12],
        "last_read_date": r[13],
        "last_read_value": float(r[14] or 0),
        "previous_balance": float(r[15] or 0),
        "gl_account_code": r[16],
        "notes": r[17],
        "status": r[18] or "active",
        "parcel_id": r[19] or "",
        "opened_at": r[20].isoformat() if r[20] else None,
        "closed_at": r[21].isoformat() if r[21] else None,
        "transferred_from_account_id": r[22],
        "tax_certified_year": r[23],
        "tax_certified_at": r[24].isoformat() if r[24] else None,
        "created_at": r[25].isoformat() if r[25] else None,
        "updated_at": r[26].isoformat() if r[26] else None,
    }
