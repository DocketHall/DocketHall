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

"""Utility billing rates, customer accounts, meter readings, and statement generation."""
import csv
import io
import json
import base64
import logging
import math
import re
import urllib.error
import urllib.request
import uuid
from decimal import Decimal, ROUND_HALF_UP
from itertools import islice
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from psycopg import sql
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field, field_validator

from .audit import record_audit
from .auth import has_permission, is_demo_mode, require_not_demo_mode, require_permission
from .blog_utils import validate_optional_email
from .csv_utils import safe_csv_writer
from .db import pool
from .registry import is_public_card_enabled
from .tenancy import is_multi_tenant
from .civic_time import city_today
from .payments import _BILL_COLS, _render_utility_batch_pdf, _render_utility_statement_pdf, _row_to_bill
from .payments.schema import normalize_date

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/utilities", tags=["utilities"])

_MAX_PRINT_MAIL_RESP_BYTES = 1024 * 1024
_MAX_PRINT_MAIL_ERR_BYTES = 65536


def _validate_optional_email(raw: str) -> str:
    try:
        return validate_optional_email(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Please enter a valid email address") from exc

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
        from .locks import AdvisoryLock
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.UTILITIES_SCHEMA,))
        conn.execute(SCHEMA)


def _d(val) -> Decimal:
    try:
        d = Decimal(str(val or 0))
        return d if d.is_finite() else Decimal("0")
    except Exception:
        return Decimal("0")


def _money(val: Decimal) -> str:
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"${q:,.2f}"


def _require_utilities_staff(user: dict = Depends(require_permission("utilities.manage", "settings.manage"))) -> dict:
    return user


def _row_to_settings(r) -> dict:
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


def _row_to_account(r) -> dict:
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


_STRICT_MONEY_RE = re.compile(r"^\$?\s*(\d[\d,]*(?:\.\d{1,2})?)$")
_LEADING_MONEY_RE = re.compile(r"^\$?\s*(\d[\d,]*(?:\.\d{1,2})?)\b")


def _parse_money_cents(val: str | None) -> int:
    raw = str(val or "").strip()
    if not raw:
        return 0
    m = _STRICT_MONEY_RE.match(raw) or _LEADING_MONEY_RE.match(raw)
    if not m:
        return 0
    try:
        return max(0, int((Decimal(m.group(1).replace(",", "")) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
    except Exception:
        return 0


def lock_utility_accounts(conn, account_numbers=(), *, bill_id: int | None = None) -> None:
    """Lock these utility accounts, and the account of `bill_id`, before locking any of their bills.

    Everything that locks both must take accounts first, in id order. Otherwise two requests can
    each hold what the other needs, and PostgreSQL cancels one of them.
    """
    numbers = {(n or "").strip().upper() for n in account_numbers}
    if bill_id is not None:
        row = conn.execute(
            "SELECT account_number FROM municipal_bills WHERE id = %s AND bill_type = 'utility'", (bill_id,)
        ).fetchone()
        if row:
            numbers.add((row[0] or "").strip().upper())
    numbers.discard("")
    if numbers:
        conn.execute(
            "SELECT id FROM utility_accounts WHERE UPPER(account_number) = ANY(%s) ORDER BY id FOR UPDATE",
            (sorted(numbers),),
        )


def sync_utility_account_balance(conn, account_number: str) -> float | None:
    """Recompute utility_accounts.previous_balance from open unpaid/partial utility bills."""
    acct = (account_number or "").strip().upper()
    if not acct:
        return None
    # Serialize per account: concurrent payments on two of its bills must not each miss the other.
    conn.execute("SELECT id FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s) FOR UPDATE", (acct,))
    rows = conn.execute(
        "SELECT amount_due, amount_paid FROM municipal_bills "
        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
        "AND payment_status IN ('unpaid', 'partial')",
        (acct,),
    ).fetchall()
    total_cents = 0
    for due_str, paid_str in rows:
        due_c = _parse_money_cents(due_str)
        paid_c = _parse_money_cents(paid_str)
        total_cents += max(0, due_c - paid_c)
    bal = round(total_cents / 100.0, 2)
    conn.execute(
        "UPDATE utility_accounts SET previous_balance = %s, updated_at = now() "
        "WHERE UPPER(account_number) = UPPER(%s)",
        (bal, acct),
    )
    return bal


LATE_FEE_MODES = ("percent", "flat", "both")


def _late_fee_on(settings: dict, total: Decimal) -> Decimal:
    """Late fee the city's rules add to an unpaid `total`."""
    if total <= 0:
        return Decimal("0")
    mode = settings.get("late_fee_mode") or "percent"
    fee = Decimal("0")
    if mode in ("flat", "both"):
        fee += _d(settings.get("late_fee_flat") or 0)
    if mode != "flat":
        fee += total * _d(settings.get("late_penalty_pct") or 0) / Decimal("100")
    return fee.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _late_fee_label(settings: dict) -> str:
    """Wording for the statement, e.g. "$15.00 + 5% late payment penalty"."""
    mode = settings.get("late_fee_mode") or "percent"
    flat = _money(_d(settings.get("late_fee_flat") or 0))
    pct = f"{_d(settings.get('late_penalty_pct') or 0).normalize():f}%"
    amount = {"flat": flat, "both": f"{flat} + {pct}"}.get(mode, pct)
    return f"{amount} late payment penalty"


def calculate_utility_charges(
    settings: dict,
    water_consumption: float,
    sewer_consumption: float | None = None,
    previous_balance: float = 0.0,
    payments: float = 0.0,
    adjustments: float = 0.0,
) -> dict:
    """Compute itemized water, sewer, and fixed charges from the rate schedule."""
    w_cons = max(Decimal("0"), _d(water_consumption))
    s_cons = w_cons if sewer_consumption is None else max(Decimal("0"), _d(sewer_consumption))

    w_div = _d(settings.get("water_unit_divisor") or 1000)
    if w_div <= 0:
        w_div = Decimal("1")
    tiers = settings.get("water_tiers") or []

    if tiers:
        water_charge = Decimal("0")
        remaining = w_cons
        prev_cap = Decimal("0")
        for tier in tiers:
            if remaining <= 0:
                break
            rate = _d(tier.get("rate") or tier.get("rate_per_unit") or 0)
            up_to_raw = tier.get("up_to")
            if up_to_raw is None or str(up_to_raw).strip() == "":
                billable = remaining
            else:
                cap = max(Decimal("0"), _d(up_to_raw) - prev_cap)
                billable = min(remaining, cap)
                prev_cap = _d(up_to_raw)
            water_charge += (billable / w_div) * rate
            remaining -= billable
    else:
        water_charge = (w_cons / w_div) * _d(settings.get("water_rate_per_unit") or 0)

    water_min = _d(settings.get("water_min_charge") or 0)
    if water_min > 0 and water_charge < water_min:
        water_charge = water_min
    water_charge = water_charge.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    s_div = _d(settings.get("sewer_unit_divisor") or 1000)
    if s_div <= 0:
        s_div = Decimal("1")
    sewer_usage = ((s_cons / s_div) * _d(settings.get("sewer_rate_per_unit") or 0)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    sewer_min = _d(settings.get("sewer_min_charge") or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    line_items: list[dict] = []
    if water_charge > 0 or _d(settings.get("water_rate_per_unit") or 0) > 0 or tiers:
        line_items.append({"label": "WATER CONSUMPTION", "amount": _money(water_charge)})
    if sewer_usage > 0 or _d(settings.get("sewer_rate_per_unit") or 0) > 0:
        line_items.append({"label": "SEWER CONSUMPTION", "amount": _money(sewer_usage)})
    if sewer_min > 0:
        line_items.append({"label": "SEWER MIN CHARGE", "amount": _money(sewer_min)})

    for fc in settings.get("fixed_charges") or []:
        lbl = str(fc.get("label") or "").strip()
        amt = _d(fc.get("amount") or 0).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if lbl and amt != 0:
            line_items.append({"label": lbl, "amount": _money(amt)})

    current_charges = sum((_d(str(it["amount"]).replace("$", "").replace(",", "")) for it in line_items), Decimal("0"))
    prev_bal = _d(previous_balance).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    pmt = _d(payments).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    adj = _d(adjustments).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_due = (prev_bal - pmt + adj + current_charges).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    after_due = total_due + _late_fee_on(settings, total_due)

    return {
        "line_items": line_items,
        "current_charges": float(current_charges),
        "current_charges_display": _money(current_charges),
        "total_due": float(total_due),
        "total_due_display": _money(total_due),
        "after_due_date_amount": _money(after_due),
        "previous_balance_display": _money(prev_bal),
        "payments_display": f"{_money(pmt)}CR" if pmt > 0 else _money(Decimal("0")),
        "adjustments_display": "—" if adj == 0 else _money(adj),
    }


class WaterTierIn(BaseModel):
    label: str = Field("", max_length=120)
    up_to: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    rate: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    rate_per_unit: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)


class FixedChargeIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    amount: float = Field(..., ge=-1_000_000, le=1_000_000, allow_inf_nan=False)


class LineItemOverrideIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=120)
    amount: float | str = Field(...)

    @field_validator("amount")
    @classmethod
    def _validate_amount(cls, v):
        if isinstance(v, (int, float)):
            if not math.isfinite(float(v)) or abs(float(v)) > 1_000_000:
                raise ValueError("Line item amount must be finite and within bounds")
            return v
        raw = str(v or "").strip().lstrip("$").replace(",", "").strip()
        try:
            d = Decimal(raw)
        except Exception as exc:
            raise ValueError("Invalid line item amount") from exc
        if not d.is_finite() or abs(d) > Decimal("1000000"):
            raise ValueError("Line item amount must be finite and within bounds")
        return str(v).strip()[:32]


class UtilitySettingsIn(BaseModel):
    utility_name: str = Field("", max_length=200)
    utility_address_line1: str = Field("", max_length=200)
    utility_address_line2: str = Field("", max_length=200)
    billing_phone: str = Field("", max_length=40)
    water_emergency_phone: str = Field("", max_length=40)
    sewer_emergency_phone: str = Field("", max_length=40)
    payable_to: str = Field("", max_length=200)
    remit_to_name: str = Field("", max_length=200)
    remit_to_address_line1: str = Field("", max_length=200)
    remit_to_address_line2: str = Field("", max_length=200)
    promo_notice: str = Field("", max_length=2000)
    late_fee_mode: str = Field("percent", max_length=16)
    late_penalty_pct: float = Field(default=5.0, ge=0, le=100, allow_inf_nan=False)
    late_fee_flat: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    late_fee_grace_days: int = Field(default=0, ge=0, le=90)
    tax_cert_min_balance: float = Field(default=0.0, ge=0, le=10_000_000, allow_inf_nan=False)
    tax_cert_cutoff_month: int = Field(default=11, ge=1, le=12)
    tax_cert_admin_fee: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    tax_cert_county_name: str = Field("", max_length=160)
    water_rate_per_unit: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    water_unit_divisor: float = Field(default=1000.0, gt=0, le=1_000_000_000, allow_inf_nan=False)
    water_min_charge: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    water_tiers: list[WaterTierIn] = Field(default_factory=list, max_length=50)
    sewer_rate_per_unit: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    sewer_unit_divisor: float = Field(default=1000.0, gt=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_min_charge: float = Field(default=0.0, ge=0, le=1_000_000, allow_inf_nan=False)
    fixed_charges: list[FixedChargeIn] = Field(default_factory=list, max_length=50)
    gl_account_code: str = Field("4000-UTIL", max_length=64)

    @field_validator("late_fee_mode")
    @classmethod
    def _validate_late_fee_mode(cls, v: str) -> str:
        mode = {"": "percent", "pct": "percent"}.get(v.strip(), v.strip())
        if mode not in LATE_FEE_MODES:
            raise ValueError("Late fee mode must be percent, flat or both")
        return mode


@router.get("/settings")
def get_utility_settings(_: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    return _row_to_settings(r)


@router.put("/settings")
def update_utility_settings(body: UtilitySettingsIn, user: dict = Depends(_require_utilities_staff)):
    updates: dict = {}
    for field in body.model_fields_set:
        value = getattr(body, field)
        if field == "water_tiers":
            value = Jsonb([t.model_dump(exclude_none=True) for t in value])
        elif field == "fixed_charges":
            value = Jsonb([fc.model_dump() for fc in value])
        elif field == "gl_account_code":
            value = value.strip() or "4000-UTIL"
        elif isinstance(value, str):
            value = value.strip()
        updates[field] = value
    sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in updates] + [sql.SQL("updated_at = now()")]
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(
            sql.SQL("UPDATE utility_billing_settings SET {} WHERE id = 1 RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(_SETTINGS_COLS)
            ),
            tuple(updates.values()),
        ).fetchone()
    record_audit(user["username"], "utilities.update_settings", "utility_settings", "1", "Updated utility rates & billing settings")
    return _row_to_settings(r)


class UtilityAccountIn(BaseModel):
    account_number: str = Field(..., min_length=1, max_length=64)
    customer_name: str = Field(..., min_length=1, max_length=160)
    customer_email: str = Field("", max_length=254)
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    mailing_city: str = Field("", max_length=100)
    mailing_state: str = Field("", max_length=40)
    mailing_zip: str = Field("", max_length=20)
    paperless_only: bool = False
    service_address: str = Field("", max_length=240)
    billing_cycle: str = Field("1", max_length=32)
    meter_id: str = Field("", max_length=64)
    last_read_date: str = Field("", max_length=32)
    last_read_value: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    gl_account_code: str = Field("", max_length=64)
    notes: str = Field("", max_length=2000)
    status: str = Field("active", max_length=16)
    parcel_id: str = Field("", max_length=64)


class UtilityAccountPatchIn(BaseModel):
    customer_name: str | None = Field(None, max_length=160)
    customer_email: str | None = Field(None, max_length=254)
    mailing_address_line1: str | None = Field(None, max_length=200)
    mailing_address_line2: str | None = Field(None, max_length=200)
    mailing_city: str | None = Field(None, max_length=100)
    mailing_state: str | None = Field(None, max_length=40)
    mailing_zip: str | None = Field(None, max_length=20)
    paperless_only: bool | None = None
    service_address: str | None = Field(None, max_length=240)
    billing_cycle: str | None = Field(None, max_length=32)
    meter_id: str | None = Field(None, max_length=64)
    last_read_date: str | None = Field(None, max_length=32)
    last_read_value: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float | None = Field(default=None, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    gl_account_code: str | None = Field(None, max_length=64)
    notes: str | None = Field(None, max_length=2000)
    status: str | None = Field(None, max_length=16)
    parcel_id: str | None = Field(None, max_length=64)


class AccountTransferIn(BaseModel):
    new_customer_name: str = Field(..., min_length=1, max_length=160)
    new_customer_email: str = Field("", max_length=254)
    new_mailing_address_line1: str = Field("", max_length=200)
    new_mailing_address_line2: str = Field("", max_length=200)
    new_mailing_city: str = Field("", max_length=100)
    new_mailing_state: str = Field("", max_length=40)
    new_mailing_zip: str = Field("", max_length=20)
    new_account_number: str = Field("", max_length=64)
    final_read_value: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    final_read_date: str = Field("", max_length=32)
    paperless_only: bool = False
    notes: str = Field("", max_length=2000)


class AccountApplicationIn(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=160)
    customer_email: str = Field("", max_length=200)
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    mailing_city: str = Field("", max_length=100)
    mailing_state: str = Field("", max_length=40)
    mailing_zip: str = Field("", max_length=20)
    service_address: str = Field(..., min_length=1, max_length=240)
    parcel_id: str = Field("", max_length=64)
    meter_id: str = Field("", max_length=64)
    paperless_only: bool = False
    notes: str = Field("", max_length=2000)


@router.get("/accounts")
def list_utility_accounts(_: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts ORDER BY account_number ASC").format(sql.SQL(_ACCOUNT_COLS))
        ).fetchall()
    return [_row_to_account(r) for r in rows]


@router.post("/accounts", status_code=201)
def create_utility_account(body: UtilityAccountIn, user: dict = Depends(_require_utilities_staff)):
    acct = body.account_number.strip().upper()
    clean_email = _validate_optional_email(body.customer_email)
    with pool.connection() as conn:
        try:
            with conn.transaction():
                if conn.execute("SELECT 1 FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (acct,)).fetchone():
                    raise HTTPException(status_code=409, detail=f"Account {acct} already exists")
                r = conn.execute(
                    sql.SQL(
                        "INSERT INTO utility_accounts "
                        "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                        "mailing_city, mailing_state, mailing_zip, paperless_only, "
                        "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance, gl_account_code, notes, status, parcel_id, opened_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now()) RETURNING {}"
                    ).format(sql.SQL(_ACCOUNT_COLS)),
                    (
                        acct,
                        body.customer_name.strip(),
                        clean_email,
                        body.mailing_address_line1.strip(),
                        body.mailing_address_line2.strip(),
                        body.mailing_city.strip(),
                        body.mailing_state.strip(),
                        body.mailing_zip.strip(),
                        bool(body.paperless_only),
                        body.service_address.strip(),
                        body.billing_cycle.strip() or "1",
                        body.meter_id.strip(),
                        body.last_read_date.strip(),
                        body.last_read_value,
                        body.previous_balance,
                        body.gl_account_code.strip(),
                        body.notes.strip(),
                        body.status if body.status in ("active", "pending", "closed") else "active",
                        body.parcel_id.strip(),
                    ),
                ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Account {acct} already exists")
    record_audit(user["username"], "utilities.create_account", "utility_account", acct, f"Created utility account {acct}")
    return _row_to_account(r)


@router.patch("/accounts/{account_id}")
def update_utility_account(account_id: int, body: UtilityAccountPatchIn, user: dict = Depends(_require_utilities_staff)):
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items()}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    if "status" in updates:
        clean_status = str(updates["status"] or "").strip()
        if clean_status not in ("active", "pending", "closed"):
            raise HTTPException(status_code=400, detail="Invalid account status")
        updates["status"] = clean_status
    if "customer_email" in updates:
        updates["customer_email"] = _validate_optional_email(str(updates["customer_email"] or ""))
    sets = [sql.SQL("{} = %s").format(sql.Identifier(k)) for k in updates] + [sql.SQL("updated_at = now()")]
    vals = [v.strip() if isinstance(v, str) else v for v in updates.values()] + [account_id]
    with pool.connection() as conn:
        r = conn.execute(
            sql.SQL("UPDATE utility_accounts SET {} WHERE id = %s RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(_ACCOUNT_COLS)
            ),
            vals,
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Account not found")
    record_audit(user["username"], "utilities.update_account", "utility_account", str(account_id), f"Updated utility account {r[1]}")
    return _row_to_account(r)


@router.delete("/accounts/{account_id}")
def delete_utility_account(account_id: int, user: dict = Depends(_require_utilities_staff)):
    require_not_demo_mode("Deleting utility accounts")
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute(
            "SELECT account_number, tax_certified_year FROM utility_accounts WHERE id = %s FOR UPDATE",
            (account_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Account not found")
        if existing[1] is not None:
            raise HTTPException(status_code=409, detail="Cannot delete a utility account certified to property taxes")
        open_bill = conn.execute(
            "SELECT 1 FROM municipal_bills "
            "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
            "AND payment_status IN ('unpaid', 'partial') LIMIT 1",
            (existing[0],),
        ).fetchone()
        if open_bill:
            raise HTTPException(status_code=409, detail="Cannot delete a utility account with unpaid or partial bills")
        conn.execute("DELETE FROM utility_accounts WHERE id = %s", (account_id,))
    record_audit(user["username"], "utilities.delete_account", "utility_account", str(account_id), f"Deleted utility account {existing[0]}")
    return {"deleted": True}


class CalculatePreviewIn(BaseModel):
    water_consumption: float = Field(default=0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    payments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    adjustments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)


@router.post("/calculate")
def preview_utility_calculation(body: CalculatePreviewIn, _: dict = Depends(_require_utilities_staff)):
    # audit-exempt: read-only utility charge calculation preview
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    settings = _row_to_settings(r)
    return calculate_utility_charges(
        settings,
        water_consumption=body.water_consumption,
        sewer_consumption=body.sewer_consumption,
        previous_balance=body.previous_balance,
        payments=body.payments,
        adjustments=body.adjustments,
    )


class MeterReadingIn(BaseModel):
    meter_id: str = Field("", max_length=64)
    prev_date: str = Field("", max_length=32)
    cur_date: str = Field("", max_length=32)
    prev_read: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    cur_read: float = Field(default=0.0, ge=0, le=1_000_000_000, allow_inf_nan=False)
    consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)


class GenerateBillIn(BaseModel):
    account_id: int | None = None
    account_number: str = Field("", max_length=64)
    customer_name: str = Field("", max_length=160)
    customer_email: str = Field("", max_length=254)
    mailing_address_line1: str = Field("", max_length=200)
    mailing_address_line2: str = Field("", max_length=200)
    service_address: str = Field("", max_length=240)
    billing_cycle: str = Field("1", max_length=32)
    billing_date: str = Field("", max_length=32)
    due_date: str = Field("", max_length=32)
    service_period_from: str = Field("", max_length=32)
    service_period_to: str = Field("", max_length=32)
    previous_balance: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    payments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    adjustments: float = Field(default=0.0, ge=-10_000_000, le=10_000_000, allow_inf_nan=False)
    meter_readings: list[MeterReadingIn] = Field(default_factory=list, max_length=20)
    total_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    sewer_consumption: float | None = Field(default=None, ge=0, le=1_000_000_000, allow_inf_nan=False)
    line_items_override: list[LineItemOverrideIn] | None = Field(default=None, max_length=100)
    gl_account_code: str = Field("", max_length=64)


@router.post("/generate-bill", status_code=201)
def generate_utility_bill(body: GenerateBillIn, user: dict = Depends(_require_utilities_staff)):
    try:
        due_date = normalize_date(body.due_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY") from exc
    with pool.connection() as conn, conn.transaction():
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = _row_to_settings(sr)

        acct_row = None
        if body.account_id is not None:
            ar = conn.execute(
                sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
                (body.account_id,),
            ).fetchone()
            if not ar:
                raise HTTPException(status_code=404, detail="Utility account not found")
            acct_row = _row_to_account(ar)

        account_number = (body.account_number.strip() or (acct_row["account_number"] if acct_row else "")).upper()
        customer_name = body.customer_name.strip() or (acct_row["customer_name"] if acct_row else "")
        customer_email = _validate_optional_email(body.customer_email.strip() or (acct_row["customer_email"] if acct_row else ""))
        mailing1 = body.mailing_address_line1.strip() or (acct_row["mailing_address_line1"] if acct_row else "")
        mailing2 = body.mailing_address_line2.strip() or (acct_row["mailing_address_line2"] if acct_row else "")
        service_addr = body.service_address.strip() or (acct_row["service_address"] if acct_row else "")
        cycle = body.billing_cycle.strip() or (acct_row["billing_cycle"] if acct_row else "1")
        gl_code = body.gl_account_code.strip() or (acct_row["gl_account_code"] if acct_row else "") or settings["gl_account_code"]

        if not account_number or not customer_name:
            raise HTTPException(status_code=400, detail="account_number and customer_name are required")

        meter_rows = []
        sum_consumption = Decimal("0")
        for mr in body.meter_readings:
            cons = _d(mr.consumption) if mr.consumption is not None else max(Decimal("0"), _d(mr.cur_read) - _d(mr.prev_read))
            sum_consumption += cons
            meter_rows.append({
                "meter_id": mr.meter_id,
                "prev_date": mr.prev_date,
                "cur_date": mr.cur_date,
                "prev_read": mr.prev_read,
                "cur_read": mr.cur_read,
                "prev_read_display": f"{int(mr.prev_read):,}" if float(mr.prev_read).is_integer() else f"{mr.prev_read:,}",
                "cur_read_display": f"{int(mr.cur_read):,}" if float(mr.cur_read).is_integer() else f"{mr.cur_read:,}",
                "consumption": float(cons),
                "consumption_display": f"{int(cons):,}" if cons == int(cons) else f"{cons:,}",
            })

        total_cons = float(body.total_consumption) if body.total_consumption is not None else float(sum_consumption)
        eff_prev_bal = (
            float(acct_row["previous_balance"])
            if (acct_row is not None and body.previous_balance == 0.0 and acct_row.get("previous_balance", 0) > 0)
            else body.previous_balance
        )
        calc = calculate_utility_charges(
            settings,
            water_consumption=total_cons,
            sewer_consumption=body.sewer_consumption,
            previous_balance=eff_prev_bal,
            payments=body.payments,
            adjustments=body.adjustments,
        )

        if body.line_items_override is not None:
            line_items = [it.model_dump() for it in body.line_items_override]
            cur_total = sum((_d(str(it.get("amount") or "0").replace("$", "").replace(",", "")) for it in line_items), Decimal("0"))
            prev_bal = _d(eff_prev_bal)
            pmt = _d(body.payments)
            adj = _d(body.adjustments)
            total_due_dec = (prev_bal - pmt + adj + cur_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if total_due_dec < Decimal("0"):
                raise HTTPException(status_code=400, detail="Calculated total due cannot be negative")
            after_due_dec = total_due_dec + _late_fee_on(settings, total_due_dec)
            amount_due_str = _money(total_due_dec)
            after_due_str = _money(after_due_dec)
        else:
            if _d(calc["total_due"]) < Decimal("0"):
                raise HTTPException(status_code=400, detail="Calculated total due cannot be negative")
            line_items = calc["line_items"]
            amount_due_str = calc["total_due_display"]
            after_due_str = calc["after_due_date_amount"]

        service_period = ""
        if body.service_period_from or body.service_period_to:
            service_period = f"From: {body.service_period_from} To: {body.service_period_to}".strip()

        total_cons_display = f"{int(total_cons):,}" if float(total_cons).is_integer() else f"{total_cons:,}"
        statement_meta = {
            "utility_name": settings["utility_name"],
            "utility_address_line1": settings["utility_address_line1"],
            "utility_address_line2": settings["utility_address_line2"],
            "billing_phone": settings["billing_phone"],
            "water_emergency_phone": settings["water_emergency_phone"],
            "sewer_emergency_phone": settings["sewer_emergency_phone"],
            "payable_to": settings["payable_to"] or settings["utility_name"],
            "remit_to_name": settings["remit_to_name"],
            "remit_to_address_line1": settings["remit_to_address_line1"],
            "remit_to_address_line2": settings["remit_to_address_line2"],
            "promo_notice": settings["promo_notice"],
            "late_penalty_pct": settings["late_penalty_pct"],
            "late_fee_label": _late_fee_label(settings),
            "customer_name": customer_name,
            "mailing_address_line1": mailing1,
            "mailing_address_line2": mailing2,
            "mailing_city": (acct_row["mailing_city"] if acct_row else ""),
            "mailing_state": (acct_row["mailing_state"] if acct_row else ""),
            "mailing_zip": (acct_row["mailing_zip"] if acct_row else ""),
            "paperless_only": bool(acct_row["paperless_only"]) if acct_row else False,
            "billing_date": body.billing_date.strip(),
            "due_date": due_date,
            "account_number": account_number,
            "billing_cycle": cycle,
            "service_address": service_addr,
            "service_period": service_period,
            "previous_balance_display": calc["previous_balance_display"],
            "payments_display": calc["payments_display"],
            "adjustments_display": calc["adjustments_display"],
            "meter_readings": meter_rows,
            "total_consumption_display": total_cons_display,
            "after_due_date_amount": after_due_str,
        }

        ref = f"UTIL-{uuid.uuid4().hex[:8].upper()}"
        desc = f"Utility Statement ({service_period})" if service_period else "Utility Statement"
        with conn.transaction():
            br = conn.execute(
                sql.SQL(
                    "INSERT INTO municipal_bills "
                    "(reference_number, bill_type, account_number, payer_name, payer_email, service_address, "
                    "description, amount_due, due_date, line_items, gl_account_code, statement_meta, created_by) "
                    "VALUES (%s, 'utility', %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_BILL_COLS)),
                (
                    ref,
                    account_number,
                    customer_name,
                    customer_email,
                    service_addr,
                    desc,
                    amount_due_str,
                    due_date,
                    json.dumps(line_items),
                    gl_code,
                    json.dumps(statement_meta),
                    user["username"],
                ),
            ).fetchone()

            if acct_row:
                conn.execute(
                    "UPDATE municipal_bills SET payment_status = 'rolled_over', updated_at = now() "
                    "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                    "AND id <> %s AND payment_status IN ('unpaid', 'partial')",
                    (account_number, br[0]),
                )
                last_mr = meter_rows[-1] if meter_rows else {}
                conn.execute(
                    "UPDATE utility_accounts SET last_read_date=%s, last_read_value=%s, previous_balance=%s, updated_at=now() WHERE id=%s",
                    (
                        last_mr.get("cur_date") or acct_row["last_read_date"],
                        last_mr.get("cur_read", acct_row["last_read_value"]),
                        float(_d(amount_due_str.replace("$", "").replace(",", ""))),
                        acct_row["id"],
                    ),
                )

    record_audit(user["username"], "utilities.generate_bill", "municipal_bill", ref, f"Generated utility bill {ref} for {account_number} ({amount_due_str})")
    return _row_to_bill(br, include_private=True)


_CSV_HEADERS = [
    "account_number",
    "customer_name",
    "customer_email",
    "mailing_address_line1",
    "mailing_address_line2",
    "service_address",
    "billing_cycle",
    "billing_date",
    "due_date",
    "service_period_from",
    "service_period_to",
    "previous_balance",
    "payments",
    "adjustments",
    "meter_id",
    "prev_date",
    "cur_date",
    "prev_read",
    "cur_read",
    "total_consumption",
]


@router.get("/csv-template")
def download_utility_csv_template(_: dict = Depends(_require_utilities_staff)):
    buf = io.StringIO()
    writer = safe_csv_writer(buf)
    writer.writerow(_CSV_HEADERS)
    writer.writerow([
        "1001-01", "JANE DOE", "jane.doe@example.com", "123 MAPLE AVE", "OAKDALE, MN 55000",
        "123 MAPLE AVE", "1", "2026-11-19", "2027-01-05", "2026-08-16", "2026-11-16",
        "185.00", "185.00", "0.00", "10000001", "2026-08-16", "2026-11-16", "100000", "105400", "5400",
    ])
    writer.writerow([
        "1001-02", "JOHN SMITH", "john.smith@example.com", "456 OAK ST", "OAKDALE, MN 55000",
        "456 OAK ST", "1", "2026-11-19", "2027-01-05", "2026-08-16", "2026-11-16",
        "0.00", "0.00", "0.00", "10000002", "2026-08-16", "2026-11-16", "50200", "54100", "",
    ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="utility_billing_template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _num_field(row: dict, key: str, default: float = 0.0) -> float:
    raw = str(row.get(key) or "").strip().replace(",", "").replace("$", "")
    if not raw:
        return default
    try:
        val = float(raw)
    except ValueError:
        return default
    if not math.isfinite(val) or abs(val) > 1_000_000_000:
        raise ValueError(f"Invalid numeric value for {key}")
    return val


MAX_UTILITY_CSV_ROWS = 5000


@router.post("/import-csv", status_code=201)
async def import_utility_csv(
    file: UploadFile = File(...),
    user: dict = Depends(_require_utilities_staff),
):
    require_not_demo_mode("Importing utility billing CSV")
    raw_bytes = await file.read(5 * 1024 * 1024 + 1)
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB limit")

    def _run_utility_import() -> dict:
        try:
            text = raw_bytes.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw_bytes.decode("latin-1")

        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise HTTPException(status_code=400, detail="CSV file is empty or missing headers")
        account_column = next((h for h in reader.fieldnames if (h or "").strip().lower() == "account_number"), None)
        account_numbers = [
            r.get(account_column) for r in islice(csv.DictReader(io.StringIO(text)), MAX_UTILITY_CSV_ROWS)
        ] if account_column else []

        batch_id = f"BATCH-{uuid.uuid4().hex[:8].upper()}"
        created_bills: list[dict] = []
        errors: list[dict] = []

        with pool.connection() as conn:
            conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
            sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
            settings = _row_to_settings(sr)

            with conn.transaction():
                lock_utility_accounts(conn, account_numbers)
                for row_num, raw_row in enumerate(reader, start=2):
                    if row_num - 1 > MAX_UTILITY_CSV_ROWS:
                        raise HTTPException(
                            status_code=400,
                            detail=f"CSV import exceeds maximum of {MAX_UTILITY_CSV_ROWS} rows",
                        )
                    row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
                    account_number = row.get("account_number", "").strip().upper()
                    customer_name = row.get("customer_name", "")
                    if not account_number or not customer_name:
                        errors.append({"row": row_num, "account_number": account_number, "error": "Missing account_number or customer_name"})
                        continue
                    try:
                        customer_email = _validate_optional_email(row.get("customer_email", ""))
                    except HTTPException:
                        errors.append({"row": row_num, "account_number": account_number, "error": "Invalid customer_email"})
                        continue

                    try:
                        due_date = normalize_date(row.get("due_date", ""))
                    except ValueError:
                        errors.append({
                            "row": row_num,
                            "account_number": account_number,
                            "error": "Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY",
                        })
                        continue

                    try:
                        prev_read = _num_field(row, "prev_read", 0.0)
                        cur_read = _num_field(row, "cur_read", 0.0)
                        meter_cons = max(0.0, cur_read - prev_read)
                        total_cons_raw = row.get("total_consumption", "")
                        total_cons = _num_field(row, "total_consumption", meter_cons) if total_cons_raw else meter_cons

                        prev_bal_raw = str(row.get("previous_balance", "") or "").strip()
                        if prev_bal_raw:
                            prev_bal = _num_field(row, "previous_balance", 0.0)
                        else:
                            ex_acct = conn.execute(
                                "SELECT previous_balance FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)",
                                (account_number,),
                            ).fetchone()
                            prev_bal = float(ex_acct[0] or 0) if ex_acct else 0.0
                        pmt = _num_field(row, "payments", 0.0)
                        adj = _num_field(row, "adjustments", 0.0)
                    except ValueError as exc:
                        errors.append({"row": row_num, "account_number": account_number, "error": str(exc)})
                        continue

                    calc = calculate_utility_charges(
                        settings,
                        water_consumption=total_cons,
                        previous_balance=prev_bal,
                        payments=pmt,
                        adjustments=adj,
                    )
                    if not math.isfinite(calc["total_due"]) or calc["total_due"] < 0:
                        errors.append({"row": row_num, "account_number": account_number, "error": "Calculated total due cannot be negative"})
                        continue

                    meter_id = row.get("meter_id", "")
                    prev_date = row.get("prev_date") or row.get("service_period_from", "")
                    cur_date = row.get("cur_date") or row.get("service_period_to", "")
                    meter_rows = []
                    if meter_id:
                        meter_rows.append({
                            "meter_id": meter_id,
                            "prev_date": prev_date,
                            "cur_date": cur_date,
                            "prev_read": prev_read,
                            "cur_read": cur_read,
                            "prev_read_display": f"{int(prev_read):,}" if prev_read.is_integer() else f"{prev_read:,}",
                            "cur_read_display": f"{int(cur_read):,}" if cur_read.is_integer() else f"{cur_read:,}",
                            "consumption": meter_cons,
                            "consumption_display": f"{int(meter_cons):,}" if meter_cons.is_integer() else f"{meter_cons:,}",
                        })

                    sp_from = row.get("service_period_from", "")
                    sp_to = row.get("service_period_to", "")
                    service_period = f"From: {sp_from} To: {sp_to}".strip() if (sp_from or sp_to) else ""
                    total_cons_display = f"{int(total_cons):,}" if float(total_cons).is_integer() else f"{total_cons:,}"
                    billing_date = row.get("billing_date", "")
                    service_addr = row.get("service_address") or row.get("mailing_address_line1", "")
                    cycle = row.get("billing_cycle") or "1"

                    statement_meta = {
                        "batch_id": batch_id,
                        "utility_name": settings["utility_name"],
                        "utility_address_line1": settings["utility_address_line1"],
                        "utility_address_line2": settings["utility_address_line2"],
                        "billing_phone": settings["billing_phone"],
                        "water_emergency_phone": settings["water_emergency_phone"],
                        "sewer_emergency_phone": settings["sewer_emergency_phone"],
                        "payable_to": settings["payable_to"] or settings["utility_name"],
                        "remit_to_name": settings["remit_to_name"],
                        "remit_to_address_line1": settings["remit_to_address_line1"],
                        "remit_to_address_line2": settings["remit_to_address_line2"],
                        "promo_notice": settings["promo_notice"],
                        "late_penalty_pct": settings["late_penalty_pct"],
                        "late_fee_label": _late_fee_label(settings),
                        "customer_name": customer_name,
                        "mailing_address_line1": row.get("mailing_address_line1", ""),
                        "mailing_address_line2": row.get("mailing_address_line2", ""),
                        "billing_date": billing_date,
                        "due_date": due_date,
                        "account_number": account_number,
                        "billing_cycle": cycle,
                        "service_address": service_addr,
                        "service_period": service_period,
                        "previous_balance_display": calc["previous_balance_display"],
                        "payments_display": calc["payments_display"],
                        "adjustments_display": calc["adjustments_display"],
                        "meter_readings": meter_rows,
                        "total_consumption_display": total_cons_display,
                        "after_due_date_amount": calc["after_due_date_amount"],
                    }

                    ref = f"UTIL-{uuid.uuid4().hex[:8].upper()}"
                    desc = f"Utility Statement ({service_period})" if service_period else "Utility Statement"
                    br = conn.execute(
                        sql.SQL(
                            "INSERT INTO municipal_bills "
                            "(reference_number, bill_type, account_number, payer_name, payer_email, service_address, "
                            "description, amount_due, due_date, line_items, gl_account_code, statement_meta, created_by) "
                            "VALUES (%s, 'utility', %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s::jsonb, %s) "
                            "RETURNING {}"
                        ).format(sql.SQL(_BILL_COLS)),
                        (
                            ref,
                            account_number,
                            customer_name,
                            customer_email,
                            service_addr,
                            desc,
                            calc["total_due_display"],
                            due_date,
                            json.dumps(calc["line_items"]),
                            settings["gl_account_code"],
                            json.dumps(statement_meta),
                            user["username"],
                        ),
                    ).fetchone()
                    created_bills.append(_row_to_bill(br, include_private=True))
                    conn.execute(
                        "UPDATE municipal_bills SET payment_status = 'rolled_over', updated_at = now() "
                        "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                        "AND id <> %s AND payment_status IN ('unpaid', 'partial')",
                        (account_number, br[0]),
                    )

                    conn.execute(
                        "INSERT INTO utility_accounts "
                        "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                        "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance, gl_account_code) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (UPPER(account_number)) DO UPDATE SET "
                        "customer_name=EXCLUDED.customer_name, "
                        "customer_email=COALESCE(NULLIF(EXCLUDED.customer_email, ''), utility_accounts.customer_email), "
                        "mailing_address_line1=COALESCE(NULLIF(EXCLUDED.mailing_address_line1, ''), utility_accounts.mailing_address_line1), "
                        "mailing_address_line2=COALESCE(NULLIF(EXCLUDED.mailing_address_line2, ''), utility_accounts.mailing_address_line2), "
                        "service_address=COALESCE(NULLIF(EXCLUDED.service_address, ''), utility_accounts.service_address), "
                        "meter_id=COALESCE(NULLIF(EXCLUDED.meter_id, ''), utility_accounts.meter_id), "
                        "last_read_date=EXCLUDED.last_read_date, last_read_value=EXCLUDED.last_read_value, "
                        "previous_balance=EXCLUDED.previous_balance, updated_at=now()",
                        (
                            account_number,
                            customer_name,
                            customer_email,
                            row.get("mailing_address_line1", ""),
                            row.get("mailing_address_line2", ""),
                            service_addr,
                            cycle,
                            meter_id,
                            cur_date,
                            cur_read,
                            calc["total_due"],
                            settings["gl_account_code"],
                        ),
                    )

        record_audit(
            user["username"],
            "utilities.import_csv",
            "utility_batch",
            batch_id,
            f"Imported {len(created_bills)} utility statements in {batch_id}",
        )
        return {
            "batch_id": batch_id,
            "created_count": len(created_bills),
            "errors": errors,
            "bills": created_bills,
            "pdf_url": f"/api/utilities/batches/{batch_id}/statements.pdf",
        }

    return await run_in_threadpool(_run_utility_import)


@router.get("/batches")
def list_utility_batches(_: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT statement_meta->>'batch_id' AS batch_id, "
            "COUNT(*) AS bill_count, "
            "COUNT(*) FILTER (WHERE payment_status = 'paid') AS paid_count, "
            "MIN(created_at) AS created_at, "
            "MAX(statement_meta->>'billing_date') AS billing_date "
            "FROM municipal_bills "
            "WHERE bill_type = 'utility' AND COALESCE(statement_meta->>'batch_id', '') <> '' "
            "GROUP BY statement_meta->>'batch_id' "
            "ORDER BY MIN(created_at) DESC LIMIT 25"
        ).fetchall()
    return [
        {
            "batch_id": r[0],
            "bill_count": r[1],
            "paid_count": r[2],
            "created_at": r[3].isoformat() if r[3] else None,
            "billing_date": r[4] or "",
            "pdf_url": f"/api/utilities/batches/{r[0]}/statements.pdf",
        }
        for r in rows
    ]


@router.get("/batches/{batch_id}/statements.pdf")
def download_utility_batch_pdf(
    batch_id: str,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: dict = Depends(_require_utilities_staff),
):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
                "ORDER BY id ASC LIMIT %s OFFSET %s"
            ).format(sql.SQL(_BILL_COLS)),
            (batch_id.strip(), limit, offset),
        ).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="No utility statements found for this batch")
    bills = [_row_to_bill(r, include_private=True) for r in rows]
    pdf = _render_utility_batch_pdf(bills)
    safe_batch = re.sub(r"[^A-Za-z0-9._-]+", "_", batch_id.strip()).strip("._") or "batch"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_batch}_statements.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


_CSZ_RE = re.compile(r"^(.+?),\s*([A-Za-z]{2})\s+(\d{5}(?:-\d{4})?)$")


def _parse_city_state_zip(line2: str) -> tuple[str, str, str]:
    s = (line2 or "").strip()
    if not s:
        return "", "", ""
    m = _CSZ_RE.match(s)
    if m:
        return m.group(1).strip(), m.group(2).upper(), m.group(3).strip()
    return "", "", ""


def _resolve_bill_mailing_address(conn, bill: dict) -> tuple[dict | None, str]:
    """Return (structured_to_dict, skip_reason) for a utility bill."""
    if bill.get("mail_job_id") or (bill.get("mail_status") or "").strip().lower() in (
        "sending",
        "mailed",
        "in_transit",
        "delivered",
    ):
        return None, "already_mailed"
    meta = bill.get("statement_meta") or {}
    acct_num = (bill.get("account_number") or "").strip().upper()
    acct_row = None
    if acct_num:
        acct_row = conn.execute(
            "SELECT mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only "
            "FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)",
            (acct_num,),
        ).fetchone()
    paperless = bool(meta.get("paperless_only")) or bool(acct_row and acct_row[5])
    if paperless:
        return None, "paperless"
    line1 = (meta.get("mailing_address_line1") or (acct_row[0] if acct_row else "") or "").strip()
    line2 = (meta.get("mailing_address_line2") or (acct_row[1] if acct_row else "") or "").strip()
    city = (meta.get("mailing_city") or (acct_row[2] if acct_row else "") or "").strip()
    state = (meta.get("mailing_state") or (acct_row[3] if acct_row else "") or "").strip()
    zip_code = (meta.get("mailing_zip") or (acct_row[4] if acct_row else "") or "").strip()
    if not (city and state and zip_code) and line2:
        pc, ps, pz = _parse_city_state_zip(line2)
        city = city or pc
        state = state or ps
        zip_code = zip_code or pz
    if not (line1 and city and state and zip_code):
        return None, "missing_address"
    return {
        "name": (bill.get("payer_name") or meta.get("customer_name") or "Utility Customer").strip()[:40],
        "address_line1": line1,
        "address_city": city,
        "address_state": state,
        "address_zip": zip_code,
        "address_country": "US",
    }, ""


def _load_print_mail_runtime(conn) -> tuple[bool, str, str, dict]:
    from .crypto import decrypt_config_secrets, decrypt_secret

    row = conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()
    if not row:
        return False, "lob", "", {}
    cfg = decrypt_config_secrets(row[2] if isinstance(row[2], dict) else {}, ("webhook_secret",))
    return bool(row[0]), (cfg.get("vendor") or "lob").strip(), decrypt_secret((row[1] or "").strip()), cfg


def _send_letter_to_print_mail_api(
    vendor: str,
    api_key: str,
    cfg: dict,
    to_addr: dict,
    pdf_bytes: bytes,
    description: str,
    reference_number: str,
) -> str:
    """Dispatch a single-page PDF letter to the configured print-and-mail vendor API."""
    if is_demo_mode():
        return f"demo_ltr_{uuid.uuid4().hex[:10]}"

    api_url = (cfg.get("api_url") or "https://api.lob.com/v1/letters").strip()
    from_addr = {
        "name": (cfg.get("from_name") or "Municipal Utility Billing").strip()[:40],
        "address_line1": (cfg.get("from_address_line1") or "").strip(),
        "address_city": (cfg.get("from_city") or "").strip(),
        "address_state": (cfg.get("from_state") or "").strip(),
        "address_zip": (cfg.get("from_zip") or "").strip(),
        "address_country": "US",
    }

    if vendor == "custom_webhook":
        payload = json.dumps({
            "reference_number": reference_number,
            "description": description,
            "to": to_addr,
            "from": from_addr,
            "address_placement": cfg.get("address_placement") or "insert_blank_page",
            "color": bool(cfg.get("color", False)),
            "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
        }).encode("utf-8")
        req = urllib.request.Request(
            api_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key}",
            },
            method="POST",
        )
    else:
        # Lob / PostGrid compatible multipart/form-data upload
        boundary = f"----DocketHallMail{uuid.uuid4().hex}"
        parts: list[bytes] = []

        def _add_field(name: str, value: str) -> None:
            parts.append(
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
                f"{value}\r\n".encode("utf-8")
            )

        _add_field("description", description[:255])
        _add_field("color", "true" if cfg.get("color") else "false")
        _add_field("address_placement", cfg.get("address_placement") or "insert_blank_page")
        _add_field("metadata[reference_number]", reference_number)
        for k, v in to_addr.items():
            _add_field(f"to[{k}]", str(v))
        for k, v in from_addr.items():
            _add_field(f"from[{k}]", str(v))
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{reference_number}.pdf"\r\n'
            f"Content-Type: application/pdf\r\n\r\n".encode("utf-8")
            + pdf_bytes
            + b"\r\n"
        )
        parts.append(f"--{boundary}--\r\n".encode("utf-8"))
        body_bytes = b"".join(parts)
        auth_b64 = base64.b64encode(f"{api_key}:".encode("utf-8")).decode("ascii")
        req = urllib.request.Request(
            api_url,
            data=body_bytes,
            headers={
                "Content-Type": f"multipart/form-data; boundary={boundary}",
                "Authorization": f"Basic {auth_b64}",
            },
            method="POST",
        )

    from .external_search import ssrf_safe_urlopen

    try:
        with ssrf_safe_urlopen(req, timeout=20, max_redirects=0) as resp:
            raw_bytes = resp.read(_MAX_PRINT_MAIL_RESP_BYTES + 1)
            if len(raw_bytes) > _MAX_PRINT_MAIL_RESP_BYTES:
                raise RuntimeError("Mail API response too large")
            raw_resp = raw_bytes.decode("utf-8", errors="replace")
            data = json.loads(raw_resp) if raw_resp else {}
            return str(data.get("id") or data.get("job_id") or f"mail_{uuid.uuid4().hex[:10]}")
    except urllib.error.HTTPError as exc:
        err_body = exc.read(_MAX_PRINT_MAIL_ERR_BYTES).decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"Mail API HTTP {exc.code}: {err_body}") from exc


@router.get("/batches/{batch_id}/mail-preview")
def preview_utility_batch_mail(batch_id: str, _: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        enabled, vendor, api_key, _ = _load_print_mail_runtime(conn)
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
                "ORDER BY id ASC"
            ).format(sql.SQL(_BILL_COLS)),
            (batch_id.strip(),),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No utility statements found for this batch")
        bills = [_row_to_bill(r, include_private=True) for r in rows]
        mailable = 0
        skipped_paperless = 0
        skipped_missing = 0
        skipped_mailed = 0
        for b in bills:
            to_addr, reason = _resolve_bill_mailing_address(conn, b)
            if to_addr:
                mailable += 1
            elif reason == "paperless":
                skipped_paperless += 1
            elif reason == "already_mailed":
                skipped_mailed += 1
            else:
                skipped_missing += 1
    return {
        "batch_id": batch_id.strip(),
        "configured": bool(enabled and api_key),
        "vendor": vendor,
        "total_bills": len(bills),
        "mailable_count": mailable,
        "skipped_paperless": skipped_paperless,
        "skipped_missing_address": skipped_missing,
        "skipped_already_mailed": skipped_mailed,
    }


@router.post("/batches/{batch_id}/mail")
def mail_utility_batch(
    batch_id: str,
    limit: Annotated[int, Query(ge=1, le=200)] = 200,
    user: dict = Depends(_require_utilities_staff),
):
    require_not_demo_mode("Mailing utility statements")
    with pool.connection() as conn:
        enabled, vendor, api_key, cfg = _load_print_mail_runtime(conn)
        if not enabled or not api_key:
            raise HTTPException(
                status_code=400,
                detail="Print & Mail integration is not enabled. Configure it under Admin -> Integrations.",
            )
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE bill_type = 'utility' AND statement_meta->>'batch_id' = %s "
                "ORDER BY id ASC"
            ).format(sql.SQL(_BILL_COLS)),
            (batch_id.strip(),),
        ).fetchall()
        if not rows:
            raise HTTPException(status_code=404, detail="No utility statements found for this batch")
        bills = [_row_to_bill(r, include_private=True) for r in rows]
        resolved_addrs: list[tuple[dict, dict | None]] = []
        for b in bills:
            to_addr, _reason = _resolve_bill_mailing_address(conn, b)
            resolved_addrs.append((b, to_addr))

    sent_count = 0
    skipped_count = 0
    failed_count = 0
    remaining_count = 0
    errors: list[dict] = []

    for b, to_addr in resolved_addrs:
        if not to_addr:
            skipped_count += 1
            continue
        if sent_count + failed_count >= limit:
            remaining_count += 1
            continue
        with pool.connection() as conn, conn.transaction():
            claimed = conn.execute(
                "UPDATE municipal_bills SET mail_provider = %s, mail_status = 'sending', updated_at = now() "
                "WHERE id = %s AND COALESCE(mail_job_id, '') = '' "
                "AND COALESCE(mail_status, '') NOT IN ('sending', 'mailed', 'in_transit', 'delivered') "
                "RETURNING id",
                (vendor, b["id"]),
            ).fetchone()
        if not claimed:
            skipped_count += 1
            continue
        try:
            pdf_bytes = _render_utility_statement_pdf(b)
            job_id = _send_letter_to_print_mail_api(
                vendor,
                api_key,
                cfg,
                to_addr,
                pdf_bytes,
                f"Utility Statement {b['reference_number']}",
                b["reference_number"],
            )
            with pool.connection() as conn, conn.transaction():
                conn.execute(
                    "UPDATE municipal_bills SET mail_provider = %s, mail_job_id = %s, "
                    "mail_status = 'mailed', mailed_at = now(), updated_at = now() WHERE id = %s",
                    (vendor, job_id, b["id"]),
                )
            sent_count += 1
        except Exception:
            logger.warning("Print & Mail dispatch failed for bill %s", b["reference_number"], exc_info=True)
            failed_count += 1
            with pool.connection() as conn, conn.transaction():
                conn.execute(
                    "UPDATE municipal_bills SET mail_provider = %s, mail_status = 'failed', updated_at = now() WHERE id = %s",
                    (vendor, b["id"]),
                )
            errors.append({"reference_number": b["reference_number"], "error": "Print & Mail dispatch failed; check server logs"})

    record_audit(
        user["username"],
        "utilities.mail_batch",
        "utility_batch",
        batch_id.strip(),
        f"Mailed {sent_count} statements via {vendor} (skipped={skipped_count}, failed={failed_count})",
    )
    return {
        "batch_id": batch_id.strip(),
        "vendor": vendor,
        "sent_count": sent_count,
        "skipped_count": skipped_count,
        "failed_count": failed_count,
        "remaining_count": remaining_count,
        "errors": errors,
    }


MAX_MAIL_WEBHOOK_BYTES = 1024 * 1024  # 1 MiB


@router.post("/mail-webhook")
async def print_mail_webhook(request: Request):
    """Receive delivery/tracking updates from print-and-mail vendors (e.g., Lob)."""
    import hashlib
    import hmac
    import json
    import time
    from .auth import _read_env_or_file

    content_len = request.headers.get("content-length")
    if content_len:
        try:
            if int(content_len) > MAX_MAIL_WEBHOOK_BYTES:
                raise HTTPException(status_code=413, detail="Webhook payload too large")
        except ValueError:
            pass

    chunks: list[bytes] = []
    total_bytes = 0
    async for chunk in request.stream():
        total_bytes += len(chunk)
        if total_bytes > MAX_MAIL_WEBHOOK_BYTES:
            raise HTTPException(status_code=413, detail="Webhook payload too large")
        chunks.append(chunk)
    raw_body = b"".join(chunks)

    def _process_webhook() -> dict:
        with pool.connection() as conn:
            enabled, vendor, _, cfg = _load_print_mail_runtime(conn)
        if not enabled:
            raise HTTPException(status_code=403, detail="Print & Mail integration is disabled")
        tenant_secret = (cfg.get("webhook_secret") or "").strip()
        if is_multi_tenant():
            secret = tenant_secret
        else:
            secret = tenant_secret or _read_env_or_file("PRINT_MAIL_WEBHOOK_SECRET")
        if not secret:
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

        provided_secret = (request.headers.get("X-Webhook-Secret") or "").strip()
        sig_hdr = (
            (request.headers.get("Lob-Signature") or "").strip()
            or (request.headers.get("X-Webhook-Signature") or "").strip()
        )
        ts_hdr = (
            (request.headers.get("Lob-Signature-Timestamp") or "").strip()
            or (request.headers.get("X-Webhook-Timestamp") or "").strip()
        )
        verified = False
        if sig_hdr:
            ts = ts_hdr
            v1_sigs: list[str] = []
            has_kv = False
            for item in sig_hdr.split(","):
                if "=" in item:
                    has_kv = True
                    k, v = item.split("=", 1)
                    k = k.strip()
                    v = v.strip()
                    if k == "t" and not ts:
                        ts = v
                    elif k == "v1" and v:
                        v1_sigs.append(v)
            if not has_kv and sig_hdr:
                v1_sigs.append(sig_hdr)
            if ts and v1_sigs:
                try:
                    if abs(time.time() - int(ts)) <= 300:
                        signed_payload = f"{ts}.".encode("utf-8") + raw_body
                        expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
                        verified = any(hmac.compare_digest(v1, expected) for v1 in v1_sigs)
                except ValueError:
                    verified = False
        if (
            not verified
            and vendor == "custom_webhook"
            and bool(cfg.get("allow_static_webhook_secret", False))
            and provided_secret
            and hmac.compare_digest(provided_secret, secret)
        ):
            verified = True
        if not verified:
            raise HTTPException(status_code=401, detail="Invalid webhook signature")

        try:
            payload = json.loads(raw_body)
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid JSON payload")
        if not isinstance(payload, dict):
            raise HTTPException(status_code=400, detail="Invalid webhook payload")

        body_obj = payload.get("body") if isinstance(payload.get("body"), dict) else payload
        job_id = str(body_obj.get("id") or payload.get("job_id") or "").strip()
        ev_type = str(
            (payload.get("event_type") or {}).get("id")
            if isinstance(payload.get("event_type"), dict)
            else payload.get("status") or payload.get("event_type") or ""
        ).strip().lower()
        if not job_id:
            return {"ok": True, "ignored": True}

        new_status = "mailed"
        if "deliver" in ev_type:
            new_status = "delivered"
        elif "return" in ev_type:
            new_status = "returned"
        elif "transit" in ev_type or "processed_for_delivery" in ev_type:
            new_status = "in_transit"
        elif "fail" in ev_type or "reject" in ev_type:
            new_status = "failed"

        with pool.connection() as conn:
            row = conn.execute(
                "UPDATE municipal_bills SET mail_status = %s, updated_at = now() "
                "WHERE mail_job_id = %s AND COALESCE(mail_status, '') NOT IN ('delivered', 'returned') "
                "RETURNING id",
                (new_status, job_id),
            ).fetchone()
        return {"ok": True, "updated": bool(row), "mail_status": new_status}

    return await run_in_threadpool(_process_webhook)


# ------------------------------------------------------------------ transfers, applications, late fees & tax certification
@router.post("/accounts/{account_id}/transfer", status_code=201)
def transfer_utility_account(
    account_id: int,
    body: AccountTransferIn,
    user: dict = Depends(_require_utilities_staff),
):
    """Close an outgoing resident's utility account at a meter/address and open a new account for the incoming resident."""
    with pool.connection() as conn, conn.transaction():
        old_r = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
            (account_id,),
        ).fetchone()
        if not old_r:
            raise HTTPException(status_code=404, detail="Source utility account not found")
        old_acct = _row_to_account(old_r)
        if old_acct["status"] == "closed":
            raise HTTPException(status_code=400, detail="Source account is already closed")

        final_read = body.final_read_value if body.final_read_value is not None else old_acct["last_read_value"]
        final_date = body.final_read_date.strip() or old_acct["last_read_date"]
        conn.execute(
            "UPDATE utility_accounts SET status = 'closed', closed_at = now(), "
            "last_read_value = %s, last_read_date = %s, updated_at = now() WHERE id = %s",
            (final_read, final_date, account_id),
        )

        new_acct_num = body.new_account_number.strip().upper()
        if not new_acct_num:
            new_acct_num = f"{old_acct['account_number']}-{uuid.uuid4().hex[:4].upper()}"
        if conn.execute("SELECT 1 FROM utility_accounts WHERE UPPER(account_number) = UPPER(%s)", (new_acct_num,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Account {new_acct_num} already exists")

        try:
            new_r = conn.execute(
                sql.SQL(
                    "INSERT INTO utility_accounts "
                    "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                    "mailing_city, mailing_state, mailing_zip, paperless_only, "
                    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, "
                    "previous_balance, gl_account_code, notes, status, parcel_id, opened_at, transferred_from_account_id) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 0, %s, %s, 'active', %s, now(), %s) "
                    "RETURNING {}"
                ).format(sql.SQL(_ACCOUNT_COLS)),
                (
                    new_acct_num,
                    body.new_customer_name.strip(),
                    _validate_optional_email(body.new_customer_email),
                    body.new_mailing_address_line1.strip() or old_acct["service_address"],
                    body.new_mailing_address_line2.strip(),
                    body.new_mailing_city.strip() or old_acct["mailing_city"],
                    body.new_mailing_state.strip() or old_acct["mailing_state"],
                    body.new_mailing_zip.strip() or old_acct["mailing_zip"],
                    bool(body.paperless_only),
                    old_acct["service_address"],
                    old_acct["billing_cycle"],
                    old_acct["meter_id"],
                    final_date,
                    final_read,
                    old_acct["gl_account_code"],
                    body.notes.strip() or f"Transferred from {old_acct['account_number']}",
                    old_acct["parcel_id"],
                    account_id,
                ),
            ).fetchone()
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"Account {new_acct_num} already exists")
    record_audit(
        user["username"],
        "utilities.transfer_account",
        "utility_account",
        new_acct_num,
        f"Transferred meter {old_acct['meter_id'] or old_acct['service_address']} from {old_acct['account_number']} to {new_acct_num}",
    )
    return {"closed_account_id": account_id, "new_account": _row_to_account(new_r)}


_MAX_PENDING_UTILITY_APPS_PER_EMAIL = 10
_MAX_PENDING_UTILITY_APPS_PER_ADDRESS = 3


@router.post("/accounts/apply", status_code=201)
def apply_for_utility_account(
    body: AccountApplicationIn,
    user: dict = Depends(require_permission("permits.submit", "utilities.manage")),
):
    """Submit a new resident utility account / service transfer application (pending clerk approval)."""
    require_not_demo_mode("Applying for utility accounts")
    is_mgr = has_permission(user, "utilities.manage")
    if not is_mgr and not is_public_card_enabled("utilities"):
        raise HTTPException(status_code=404, detail="Utility account applications are currently disabled")
    clean_email = _validate_optional_email(body.customer_email or user.get("email") or "")
    clean_addr = body.service_address.strip()
    acct_num = f"APP-{uuid.uuid4().hex[:8].upper()}"
    with pool.connection() as conn, conn.transaction():
        if not is_mgr:
            if clean_addr:
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"util_app_addr:{clean_addr.lower()}",))
                addr_cnt = conn.execute(
                    "SELECT COUNT(*) FROM utility_accounts "
                    "WHERE status = 'pending' AND LOWER(service_address) = LOWER(%s)",
                    (clean_addr,),
                ).fetchone()[0]
                if int(addr_cnt or 0) >= _MAX_PENDING_UTILITY_APPS_PER_ADDRESS:
                    raise HTTPException(
                        status_code=429,
                        detail="Too many pending utility account applications for this service address",
                    )
            if clean_email:
                conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"util_app_email:{clean_email.lower()}",))
                email_cnt = conn.execute(
                    "SELECT COUNT(*) FROM utility_accounts "
                    "WHERE status = 'pending' AND LOWER(customer_email) = LOWER(%s)",
                    (clean_email,),
                ).fetchone()[0]
                if int(email_cnt or 0) >= _MAX_PENDING_UTILITY_APPS_PER_EMAIL:
                    raise HTTPException(
                        status_code=429,
                        detail="Too many pending utility account applications for this email address",
                    )
        r = conn.execute(
            sql.SQL(
                "INSERT INTO utility_accounts "
                "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                "mailing_city, mailing_state, mailing_zip, paperless_only, "
                "service_address, meter_id, parcel_id, status, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'pending', %s) RETURNING {}"
            ).format(sql.SQL(_ACCOUNT_COLS)),
            (
                acct_num,
                body.customer_name.strip(),
                clean_email,
                body.mailing_address_line1.strip() or clean_addr,
                body.mailing_address_line2.strip(),
                body.mailing_city.strip(),
                body.mailing_state.strip(),
                body.mailing_zip.strip(),
                bool(body.paperless_only),
                clean_addr,
                body.meter_id.strip(),
                body.parcel_id.strip(),
                body.notes.strip(),
            ),
        ).fetchone()
    record_audit(user["username"], "utilities.apply_account", "utility_account", acct_num, f"Utility account application for {clean_addr}")
    return _row_to_account(r)


@router.post("/accounts/{account_id}/approve")
def approve_utility_account(
    account_id: int,
    close_existing_at_address: bool = True,
    force_close_with_balance: bool = False,
    confirm_close_existing: bool = False,
    user: dict = Depends(_require_utilities_staff),
):
    """Approve a pending application. Closing another customer's active account at the same meter or address must be confirmed."""
    with pool.connection() as conn, conn.transaction():
        r = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
            (account_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Utility account not found")
        acct = _row_to_account(r)
        if acct["status"] != "pending":
            raise HTTPException(status_code=400, detail="Only pending applications can be approved")

        prev_id = None
        carry_read = None
        carry_date = None
        carry_meter = ""
        closed_prior_balance = 0.0
        if close_existing_at_address and (acct["meter_id"] or acct["service_address"]):
            prior = conn.execute(
                "SELECT id, last_read_value, last_read_date, meter_id, previous_balance, account_number, customer_name, service_address "
                "FROM utility_accounts "
                "WHERE id <> %s AND status = 'active' "
                "AND ((%s <> '' AND meter_id = %s) OR (%s <> '' AND LOWER(service_address) = LOWER(%s))) "
                "ORDER BY id DESC LIMIT 1 FOR UPDATE",
                (account_id, acct["meter_id"], acct["meter_id"], acct["service_address"], acct["service_address"]),
            ).fetchone()
            if prior:
                prior_label = f"{prior[5]} ({', '.join(x for x in (prior[6], prior[7], prior[3] and f'meter {prior[3]}') if x) or 'no customer name'})"
                closed_prior_balance = float(prior[4] or 0)
                if closed_prior_balance > 0 and not force_close_with_balance:
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"The prior active account {prior_label} has an unpaid balance of ${closed_prior_balance:.2f}. "
                            "Confirm to close it with that balance still owed."
                        ),
                    )
                if not (confirm_close_existing or force_close_with_balance):
                    raise HTTPException(
                        status_code=409,
                        detail=(
                            f"Approving this application will close active account {prior_label}. "
                            "If that customer is staying, correct the application's meter ID or service address first."
                        ),
                    )
                prev_id = prior[0]
                carry_read = prior[1]
                carry_date = prior[2]
                carry_meter = (prior[3] or "").strip()
                conn.execute(
                    "UPDATE utility_accounts SET status = 'closed', closed_at = now(), updated_at = now() WHERE id = %s",
                    (prev_id,),
                )
        updated = conn.execute(
            sql.SQL(
                "UPDATE utility_accounts SET status = 'active', opened_at = COALESCE(opened_at, now()), "
                "transferred_from_account_id = COALESCE(transferred_from_account_id, %s), "
                "last_read_value = COALESCE(%s, last_read_value), "
                "last_read_date = COALESCE(NULLIF(%s, ''), last_read_date), "
                "meter_id = CASE WHEN meter_id = '' AND %s <> '' THEN %s ELSE meter_id END, "
                "updated_at = now() "
                "WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_ACCOUNT_COLS)),
            (prev_id, carry_read, carry_date or "", carry_meter, carry_meter, account_id),
        ).fetchone()
    record_audit(user["username"], "utilities.approve_account", "utility_account", acct["account_number"], f"Approved utility account {acct['account_number']}" + (f"; closed prior account {prior_label}" if prev_id is not None else ""))
    out = _row_to_account(updated)
    if prev_id is not None:
        out["closed_prior_balance"] = closed_prior_balance
    return out


@router.post("/apply-late-fees")
def apply_utility_late_fees(
    request: Request,
    send_emails: bool = True,
    dry_run: bool = False,
    user: dict = Depends(_require_utilities_staff),
):
    """Apply city-configured flat or percentage late fees to overdue utility bills and sync account balances."""
    # audit-exempt: _apply_late_fees_impl calls record_audit()
    if send_emails and not dry_run:
        require_not_demo_mode("Sending utility late fee emails")
    from .integrations import send_direct_email
    from .payments.bills import _apply_late_fees_impl

    deferred_emails: list[tuple[str, str, str]] = []
    preview: dict | None = {} if dry_run else None
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = _row_to_settings(sr)
        mode = settings.get("late_fee_mode", "percent")
        flat_cents = int(round(float(settings.get("late_fee_flat") or 0) * 100)) if mode in ("flat", "both") else 0
        pct = float(settings.get("late_penalty_pct") or 0) if mode != "flat" else 0.0
        grace = int(settings.get("late_fee_grace_days") or 0)
        applied, emailed = _apply_late_fees_impl(
            conn,
            flat_cents=flat_cents,
            pct=pct,
            grace_days=grace,
            send_emails=send_emails,
            actor=user["username"],
            request=request,
            allowed_bill_types={"utility"},
            deferred_emails=deferred_emails,
            combine=mode == "both",
            preview=preview,
        )
    if preview is not None:
        return {"dry_run": True, "mode": mode, **preview}
    for recipient, subject, body_txt in deferred_emails:
        send_direct_email([recipient], subject, body_txt, link_path="/#pay", request=request)
    return {"applied": applied, "emailed": emailed, "mode": mode, "late_penalty_pct": pct, "late_fee_flat": flat_cents / 100.0}


def _load_certified_roll(conn, year: int) -> list[dict]:
    """Accounts already certified for `year`, with the amounts sent to the county."""
    rows = conn.execute(
        "SELECT account_id, account_number, parcel_id, service_address, customer_name, account_status, "
        "balance_cents, admin_fee_cents, certified_at FROM utility_tax_certifications WHERE tax_year = %s "
        "ORDER BY parcel_id ASC, service_address ASC, account_number ASC",
        (year,),
    ).fetchall()
    return [
        {
            "account_id": r[0],
            "account_number": r[1],
            "parcel_id": r[2],
            "service_address": r[3],
            "customer_name": r[4],
            "status": r[5],
            "utility_balance": r[6] / 100,
            "admin_fee": r[7] / 100,
            "total_certified": (r[6] + r[7]) / 100,
            "tax_certified_year": year,
            "certified_at": r[8].isoformat(),
        }
        for r in rows
    ]


def _load_tax_roll_for_export(conn, year: int, roll: str) -> tuple[dict, list[dict], bool]:
    """Rows for the county export: the certified roll once there is one, otherwise the pending accounts."""
    settings, pending = _load_tax_certification_rows(conn, year)
    certified = _load_certified_roll(conn, year)
    use_certified = roll == "certified" or (roll == "auto" and bool(certified))
    return settings, (certified if use_certified else pending), use_certified


def _load_tax_certification_rows(
    conn, year: int, *, for_update: bool = False
) -> tuple[dict, list[dict]]:
    """Delinquent accounts not yet certified for `year`."""
    conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    settings = _row_to_settings(sr)
    min_bal = float(settings.get("tax_cert_min_balance") or 0)
    admin_fee = round(float(settings.get("tax_cert_admin_fee") or 0), 2)

    order_clause = (
        "ORDER BY id ASC FOR UPDATE"
        if for_update
        else "ORDER BY parcel_id ASC, service_address ASC, account_number ASC"
    )
    rows = conn.execute(
        sql.SQL(
            f"SELECT {{}} FROM utility_accounts "
            f"WHERE previous_balance > %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) "
            f"{order_clause}"
        ).format(sql.SQL(_ACCOUNT_COLS)),
        (min_bal, year),
    ).fetchall()
    items = []
    for r in rows:
        a = _row_to_account(r)
        bal = round(float(a["previous_balance"]), 2)
        total = round(bal + admin_fee, 2)
        items.append({
            "account_id": a["id"],
            "account_number": a["account_number"],
            "parcel_id": a["parcel_id"],
            "service_address": a["service_address"],
            "customer_name": a["customer_name"],
            "status": a["status"],
            "utility_balance": bal,
            "admin_fee": admin_fee,
            "total_certified": total,
            "tax_certified_year": a["tax_certified_year"],
        })
    return settings, items


@router.get("/tax-certification")
def get_tax_certification_list(
    year: int | None = Query(default=None, ge=2000, le=2100),
    include_certified: bool = False,
    _: dict = Depends(_require_utilities_staff),
):
    with pool.connection() as conn:
        yr = year or city_today(conn).year
        settings, items = _load_tax_certification_rows(conn, yr)
        certified = _load_certified_roll(conn, yr)
    if include_certified:
        items = certified + items
    total_sum = round(sum(it["total_certified"] for it in items), 2)
    return {
        "year": yr,
        "county_name": settings.get("tax_cert_county_name") or "",
        "min_balance": settings.get("tax_cert_min_balance") or 0,
        "admin_fee": settings.get("tax_cert_admin_fee") or 0,
        "count": len(items),
        "total_certified": total_sum,
        "certified_count": len(certified),
        "certified_total": round(sum(it["total_certified"] for it in certified), 2),
        "items": items,
    }


@router.get("/tax-certification.csv")
def export_tax_certification_csv(
    year: int | None = Query(default=None, ge=2000, le=2100),
    roll: Literal["auto", "pending", "certified"] = "auto",
    _: dict = Depends(_require_utilities_staff),
):
    with pool.connection() as conn:
        yr = year or city_today(conn).year
        _, items, _ = _load_tax_roll_for_export(conn, yr, roll)
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["Tax Year", "Parcel ID", "Service Address", "Account Number", "Customer / Owner", "Account Status", "Unpaid Utility Balance", "Admin Fee", "Total Certified to Taxes"])
    for it in items:
        w.writerow([
            yr,
            it["parcel_id"],
            it["service_address"],
            it["account_number"],
            it["customer_name"],
            it["status"],
            f"{it['utility_balance']:.2f}",
            f"{it['admin_fee']:.2f}",
            f"{it['total_certified']:.2f}",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="delinquent_utility_tax_roll_{yr}.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/tax-certification.pdf")
def export_tax_certification_pdf(
    year: int | None = Query(default=None, ge=2000, le=2100),
    roll: Literal["auto", "pending", "certified"] = "auto",
    _: dict = Depends(_require_utilities_staff),
):
    from .pdf_ua import data_table_html, esc, render_pdf_ua

    with pool.connection() as conn:
        yr = year or city_today(conn).year
        settings, items, is_certified = _load_tax_roll_for_export(conn, yr, roll)

    util_name = str(settings.get("utility_name") or "City Municipal Utility")
    county = str(settings.get("tax_cert_county_name") or "County Auditor / Treasurer")
    total_sum = sum(it["total_certified"] for it in items)
    rows = [
        [
            it["parcel_id"] or "—",
            it["service_address"] or "—",
            it["account_number"],
            it["customer_name"],
            f"${it['utility_balance']:,.2f}",
            f"${it['admin_fee']:,.2f}",
            f"${it['total_certified']:,.2f}",
        ]
        for it in items
    ]
    if not rows:
        rows = [["—", "No delinquent accounts meeting certification threshold", "—", "—", "$0.00", "$0.00", "$0.00"]]

    headers = ["Parcel ID", "Service Address", "Account #", "Customer / Owner", "Balance", "Admin Fee", "Total"]
    body = (
        f"<h1>{esc(util_name)}</h1>"
        f"<h2>Year-End Delinquent Utility Assessment Roll — {'Certified to Property Taxes' if is_certified else 'Pending Certification'} ({yr})</h2>"
        f'<p class="meta">Submitted to: {esc(county)} &middot; Accounts: {len(items)} &middot; Total Assessment: ${total_sum:,.2f}</p>'
        f"{data_table_html(headers, rows)}"
        '<p style="margin-top:18pt;">I hereby certify that the unpaid utility charges listed above remain delinquent and unpaid and are certified for collection with property taxes.</p>'
        '<p style="margin-top:24pt;">___________________________________________ &nbsp;&nbsp;&nbsp;&nbsp; Date: ___________________</p>'
        "<p>City Clerk / Utility Billing Officer</p>"
    )
    pdf_bytes = render_pdf_ua(f"Delinquent Utility Assessment Roll ({yr})", body, margin="0.5in")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="delinquent_utility_tax_roll_{yr}.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/tax-certification/certify")
def mark_tax_certification_applied(
    year: int | None = Query(default=None, ge=2000, le=2100),
    user: dict = Depends(_require_utilities_staff),
):
    """Mark eligible delinquent utility balances as certified to property taxes for `year` and zero utility ledger balances."""
    require_not_demo_mode("Certifying delinquent utility balances to property taxes")
    certified_count = 0
    with pool.connection() as conn, conn.transaction():
        yr = year or city_today(conn).year
        _, items = _load_tax_certification_rows(conn, yr, for_update=True)
        for it in items:
            conn.execute(
                "SELECT id FROM municipal_bills "
                "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                "AND payment_status IN ('unpaid', 'partial') FOR UPDATE",
                (it["account_number"],),
            ).fetchall()
            updated_acct = conn.execute(
                "UPDATE utility_accounts SET tax_certified_year = %s, tax_certified_at = now(), "
                "previous_balance = 0, updated_at = now() "
                "WHERE id = %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id",
                (yr, it["account_id"], yr),
            ).fetchone()
            if not updated_acct:
                continue
            # The balance is cleared here, so this is the only record of what the county was asked to collect.
            conn.execute(
                "INSERT INTO utility_tax_certifications (tax_year, account_id, account_number, parcel_id, service_address, "
                "customer_name, account_status, balance_cents, admin_fee_cents, certified_by) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    yr, it["account_id"], it["account_number"], it["parcel_id"], it["service_address"], it["customer_name"],
                    it["status"], round(it["utility_balance"] * 100), round(it["admin_fee"] * 100), user["username"],
                ),
            )
            conn.execute(
                "UPDATE municipal_bills SET payment_status = 'certified_to_tax', updated_at = now() "
                "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                "AND payment_status IN ('unpaid', 'partial')",
                (it["account_number"],),
            )
            certified_count += 1
    record_audit(user["username"], "utilities.certify_tax_roll", "tax_year", str(yr), f"Certified {certified_count} delinquent utility account(s) to {yr} property taxes")
    return {"year": yr, "certified_count": certified_count}
