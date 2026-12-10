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
import re
import urllib.error
import urllib.request
import uuid
from decimal import Decimal, ROUND_HALF_UP
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from psycopg import sql
from pydantic import BaseModel, Field

from .audit import record_audit
from .auth import is_demo_mode, require_permission
from .db import pool
from .payments import _BILL_COLS, _render_utility_batch_pdf, _render_utility_statement_pdf, _row_to_bill

router = APIRouter(prefix="/api/utilities", tags=["utilities"])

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
    late_penalty_pct        NUMERIC(6, 2) NOT NULL DEFAULT 5.00,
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
CREATE INDEX IF NOT EXISTS utility_accounts_acct_idx ON utility_accounts(account_number);
"""

_SETTINGS_COLS = (
    "utility_name, utility_address_line1, utility_address_line2, "
    "billing_phone, water_emergency_phone, sewer_emergency_phone, "
    "payable_to, remit_to_name, remit_to_address_line1, remit_to_address_line2, "
    "promo_notice, late_penalty_pct, "
    "water_rate_per_unit, water_unit_divisor, water_min_charge, water_tiers, "
    "sewer_rate_per_unit, sewer_unit_divisor, sewer_min_charge, fixed_charges, gl_account_code"
)

_ACCOUNT_COLS = (
    "id, account_number, customer_name, customer_email, "
    "mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only, "
    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, "
    "previous_balance, gl_account_code, notes, created_at, updated_at"
)


def bootstrap() -> None:
    with pool.connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(424256)")
        conn.execute(SCHEMA)


def _d(val) -> Decimal:
    try:
        return Decimal(str(val or 0))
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
        "late_penalty_pct": float(r[11] or 0),
        "water_rate_per_unit": float(r[12] or 0),
        "water_unit_divisor": float(r[13] or 1000),
        "water_min_charge": float(r[14] or 0),
        "water_tiers": r[15] if isinstance(r[15], list) else [],
        "sewer_rate_per_unit": float(r[16] or 0),
        "sewer_unit_divisor": float(r[17] or 1000),
        "sewer_min_charge": float(r[18] or 0),
        "fixed_charges": r[19] if isinstance(r[19], list) else [],
        "gl_account_code": r[20] or "4000-UTIL",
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
        "created_at": r[18].isoformat() if r[18] else None,
        "updated_at": r[19].isoformat() if r[19] else None,
    }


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

    penalty_pct = _d(settings.get("late_penalty_pct") or 0)
    after_due = total_due
    if total_due > 0 and penalty_pct > 0:
        after_due = (total_due * (Decimal("1") + penalty_pct / Decimal("100"))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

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


class UtilitySettingsIn(BaseModel):
    utility_name: str = ""
    utility_address_line1: str = ""
    utility_address_line2: str = ""
    billing_phone: str = ""
    water_emergency_phone: str = ""
    sewer_emergency_phone: str = ""
    payable_to: str = ""
    remit_to_name: str = ""
    remit_to_address_line1: str = ""
    remit_to_address_line2: str = ""
    promo_notice: str = ""
    late_penalty_pct: float = Field(default=5.0, ge=0, le=100)
    water_rate_per_unit: float = Field(default=0.0, ge=0)
    water_unit_divisor: float = Field(default=1000.0, gt=0)
    water_min_charge: float = Field(default=0.0, ge=0)
    water_tiers: list[dict] = Field(default_factory=list)
    sewer_rate_per_unit: float = Field(default=0.0, ge=0)
    sewer_unit_divisor: float = Field(default=1000.0, gt=0)
    sewer_min_charge: float = Field(default=0.0, ge=0)
    fixed_charges: list[dict] = Field(default_factory=list)
    gl_account_code: str = "4000-UTIL"


@router.get("/settings")
def get_utility_settings(_: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    return _row_to_settings(r)


@router.put("/settings")
def update_utility_settings(body: UtilitySettingsIn, user: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        r = conn.execute(
            sql.SQL(
                "UPDATE utility_billing_settings SET "
                "utility_name=%s, utility_address_line1=%s, utility_address_line2=%s, "
                "billing_phone=%s, water_emergency_phone=%s, sewer_emergency_phone=%s, "
                "payable_to=%s, remit_to_name=%s, remit_to_address_line1=%s, remit_to_address_line2=%s, "
                "promo_notice=%s, late_penalty_pct=%s, "
                "water_rate_per_unit=%s, water_unit_divisor=%s, water_min_charge=%s, water_tiers=%s::jsonb, "
                "sewer_rate_per_unit=%s, sewer_unit_divisor=%s, sewer_min_charge=%s, fixed_charges=%s::jsonb, "
                "gl_account_code=%s, updated_at=now() "
                "WHERE id = 1 RETURNING {}"
            ).format(sql.SQL(_SETTINGS_COLS)),
            (
                body.utility_name.strip(),
                body.utility_address_line1.strip(),
                body.utility_address_line2.strip(),
                body.billing_phone.strip(),
                body.water_emergency_phone.strip(),
                body.sewer_emergency_phone.strip(),
                body.payable_to.strip(),
                body.remit_to_name.strip(),
                body.remit_to_address_line1.strip(),
                body.remit_to_address_line2.strip(),
                body.promo_notice.strip(),
                body.late_penalty_pct,
                body.water_rate_per_unit,
                body.water_unit_divisor,
                body.water_min_charge,
                json.dumps(body.water_tiers),
                body.sewer_rate_per_unit,
                body.sewer_unit_divisor,
                body.sewer_min_charge,
                json.dumps(body.fixed_charges),
                body.gl_account_code.strip() or "4000-UTIL",
            ),
        ).fetchone()
    record_audit(user["username"], "utilities.update_settings", "utility_settings", "1", "Updated utility rates & billing settings")
    return _row_to_settings(r)


class UtilityAccountIn(BaseModel):
    account_number: str = Field(..., min_length=1, max_length=64)
    customer_name: str = Field(..., min_length=1, max_length=160)
    customer_email: str = ""
    mailing_address_line1: str = ""
    mailing_address_line2: str = ""
    mailing_city: str = ""
    mailing_state: str = ""
    mailing_zip: str = ""
    paperless_only: bool = False
    service_address: str = ""
    billing_cycle: str = "1"
    meter_id: str = ""
    last_read_date: str = ""
    last_read_value: float = 0.0
    previous_balance: float = 0.0
    gl_account_code: str = ""
    notes: str = ""


class UtilityAccountPatchIn(BaseModel):
    customer_name: str | None = None
    customer_email: str | None = None
    mailing_address_line1: str | None = None
    mailing_address_line2: str | None = None
    mailing_city: str | None = None
    mailing_state: str | None = None
    mailing_zip: str | None = None
    paperless_only: bool | None = None
    service_address: str | None = None
    billing_cycle: str | None = None
    meter_id: str | None = None
    last_read_date: str | None = None
    last_read_value: float | None = None
    previous_balance: float | None = None
    gl_account_code: str | None = None
    notes: str | None = None


@router.get("/accounts")
def list_utility_accounts(_: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM utility_accounts ORDER BY account_number ASC").format(sql.SQL(_ACCOUNT_COLS))
        ).fetchall()
    return [_row_to_account(r) for r in rows]


@router.post("/accounts", status_code=201)
def create_utility_account(body: UtilityAccountIn, user: dict = Depends(_require_utilities_staff)):
    acct = body.account_number.strip()
    with pool.connection() as conn:
        if conn.execute("SELECT 1 FROM utility_accounts WHERE account_number = %s", (acct,)).fetchone():
            raise HTTPException(status_code=409, detail=f"Account {acct} already exists")
        r = conn.execute(
            sql.SQL(
                "INSERT INTO utility_accounts "
                "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                "mailing_city, mailing_state, mailing_zip, paperless_only, "
                "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance, gl_account_code, notes) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING {}"
            ).format(sql.SQL(_ACCOUNT_COLS)),
            (
                acct,
                body.customer_name.strip(),
                body.customer_email.strip(),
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
            ),
        ).fetchone()
    record_audit(user["username"], "utilities.create_account", "utility_account", acct, f"Created utility account {acct}")
    return _row_to_account(r)


@router.patch("/accounts/{account_id}")
def update_utility_account(account_id: int, body: UtilityAccountPatchIn, user: dict = Depends(_require_utilities_staff)):
    updates = {k: v for k, v in body.model_dump(exclude_unset=True).items()}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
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
    with pool.connection() as conn:
        r = conn.execute("DELETE FROM utility_accounts WHERE id = %s RETURNING account_number", (account_id,)).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Account not found")
    record_audit(user["username"], "utilities.delete_account", "utility_account", str(account_id), f"Deleted utility account {r[0]}")
    return {"deleted": True}


class CalculatePreviewIn(BaseModel):
    water_consumption: float = Field(default=0, ge=0)
    sewer_consumption: float | None = Field(default=None, ge=0)
    previous_balance: float = 0.0
    payments: float = 0.0
    adjustments: float = 0.0


@router.post("/calculate")
def preview_utility_calculation(body: CalculatePreviewIn, _: dict = Depends(_require_utilities_staff)):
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
    meter_id: str = ""
    prev_date: str = ""
    cur_date: str = ""
    prev_read: float = 0
    cur_read: float = 0
    consumption: float | None = None


class GenerateBillIn(BaseModel):
    account_id: int | None = None
    account_number: str = ""
    customer_name: str = ""
    customer_email: str = ""
    mailing_address_line1: str = ""
    mailing_address_line2: str = ""
    service_address: str = ""
    billing_cycle: str = "1"
    billing_date: str = ""
    due_date: str = ""
    service_period_from: str = ""
    service_period_to: str = ""
    previous_balance: float = 0.0
    payments: float = 0.0
    adjustments: float = 0.0
    meter_readings: list[MeterReadingIn] = Field(default_factory=list)
    total_consumption: float | None = None
    sewer_consumption: float | None = None
    line_items_override: list[dict] | None = None
    gl_account_code: str = ""


@router.post("/generate-bill", status_code=201)
def generate_utility_bill(body: GenerateBillIn, user: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = _row_to_settings(sr)

        acct_row = None
        if body.account_id is not None:
            ar = conn.execute(
                sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s").format(sql.SQL(_ACCOUNT_COLS)),
                (body.account_id,),
            ).fetchone()
            if not ar:
                raise HTTPException(status_code=404, detail="Utility account not found")
            acct_row = _row_to_account(ar)

        account_number = body.account_number.strip() or (acct_row["account_number"] if acct_row else "")
        customer_name = body.customer_name.strip() or (acct_row["customer_name"] if acct_row else "")
        customer_email = body.customer_email.strip() or (acct_row["customer_email"] if acct_row else "")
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
        calc = calculate_utility_charges(
            settings,
            water_consumption=total_cons,
            sewer_consumption=body.sewer_consumption,
            previous_balance=body.previous_balance,
            payments=body.payments,
            adjustments=body.adjustments,
        )

        if body.line_items_override is not None:
            line_items = body.line_items_override
            cur_total = sum((_d(str(it.get("amount") or "0").replace("$", "").replace(",", "")) for it in line_items), Decimal("0"))
            prev_bal = _d(body.previous_balance)
            pmt = _d(body.payments)
            adj = _d(body.adjustments)
            total_due_dec = (prev_bal - pmt + adj + cur_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            penalty_pct = _d(settings.get("late_penalty_pct") or 0)
            after_due_dec = (
                (total_due_dec * (Decimal("1") + penalty_pct / Decimal("100"))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if total_due_dec > 0 and penalty_pct > 0
                else total_due_dec
            )
            amount_due_str = _money(total_due_dec)
            after_due_str = _money(after_due_dec)
        else:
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
            "customer_name": customer_name,
            "mailing_address_line1": mailing1,
            "mailing_address_line2": mailing2,
            "mailing_city": (acct_row["mailing_city"] if acct_row else ""),
            "mailing_state": (acct_row["mailing_state"] if acct_row else ""),
            "mailing_zip": (acct_row["mailing_zip"] if acct_row else ""),
            "paperless_only": bool(acct_row["paperless_only"]) if acct_row else False,
            "billing_date": body.billing_date.strip(),
            "due_date": body.due_date.strip(),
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
                    body.due_date.strip(),
                    json.dumps(line_items),
                    gl_code,
                    json.dumps(statement_meta),
                    user["username"],
                ),
            ).fetchone()

            if acct_row and meter_rows:
                last_mr = meter_rows[-1]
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
    writer = csv.writer(buf)
    writer.writerow(_CSV_HEADERS)
    writer.writerow([
        "1001-01", "JANE DOE", "jane.doe@example.com", "123 MAPLE AVE", "OAKDALE, MN 55000",
        "123 MAPLE AVE", "1", "11/19/2026", "01/05/2027", "08/16/2026", "11/16/2026",
        "185.00", "185.00", "0.00", "10000001", "08/16/2026", "11/16/2026", "100000", "105400", "5400",
    ])
    writer.writerow([
        "1001-02", "JOHN SMITH", "john.smith@example.com", "456 OAK ST", "OAKDALE, MN 55000",
        "456 OAK ST", "1", "11/19/2026", "01/05/2027", "08/16/2026", "11/16/2026",
        "0.00", "0.00", "0.00", "10000002", "08/16/2026", "11/16/2026", "50200", "54100", "",
    ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="utility_billing_template.csv"'},
    )


def _num_field(row: dict, key: str, default: float = 0.0) -> float:
    raw = str(row.get(key) or "").strip().replace(",", "").replace("$", "")
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@router.post("/import-csv", status_code=201)
async def import_utility_csv(
    file: UploadFile = File(...),
    user: dict = Depends(_require_utilities_staff),
):
    raw_bytes = await file.read()
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="CSV file exceeds 5 MB limit")
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV file is empty or missing headers")

    batch_id = f"BATCH-{uuid.uuid4().hex[:8].upper()}"
    created_bills: list[dict] = []
    errors: list[dict] = []

    with pool.connection() as conn:
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = _row_to_settings(sr)

        with conn.transaction():
            for row_num, raw_row in enumerate(reader, start=2):
                row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
                account_number = row.get("account_number", "")
                customer_name = row.get("customer_name", "")
                if not account_number or not customer_name:
                    errors.append({"row": row_num, "error": "Missing account_number or customer_name"})
                    continue

                prev_read = _num_field(row, "prev_read", 0.0)
                cur_read = _num_field(row, "cur_read", 0.0)
                meter_cons = max(0.0, cur_read - prev_read)
                total_cons_raw = row.get("total_consumption", "")
                total_cons = _num_field(row, "total_consumption", meter_cons) if total_cons_raw else meter_cons

                prev_bal = _num_field(row, "previous_balance", 0.0)
                pmt = _num_field(row, "payments", 0.0)
                adj = _num_field(row, "adjustments", 0.0)

                calc = calculate_utility_charges(
                    settings,
                    water_consumption=total_cons,
                    previous_balance=prev_bal,
                    payments=pmt,
                    adjustments=adj,
                )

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
                due_date = row.get("due_date", "")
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
                        row.get("customer_email", ""),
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
                    "INSERT INTO utility_accounts "
                    "(account_number, customer_name, customer_email, mailing_address_line1, mailing_address_line2, "
                    "service_address, billing_cycle, meter_id, last_read_date, last_read_value, previous_balance, gl_account_code) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (account_number) DO UPDATE SET "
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
                        row.get("customer_email", ""),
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
def download_utility_batch_pdf(batch_id: str, _: dict = Depends(_require_utilities_staff)):
    with pool.connection() as conn:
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
    pdf = _render_utility_batch_pdf(bills)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{batch_id}_statements.pdf"'},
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
    if bill.get("mail_job_id"):
        return None, "already_mailed"
    meta = bill.get("statement_meta") or {}
    acct_num = (bill.get("account_number") or "").strip()
    acct_row = None
    if acct_num:
        acct_row = conn.execute(
            "SELECT mailing_address_line1, mailing_address_line2, mailing_city, mailing_state, mailing_zip, paperless_only "
            "FROM utility_accounts WHERE account_number = %s",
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
    row = conn.execute(
        "SELECT enabled, api_key, config FROM core_integrations WHERE provider = 'print_mail'"
    ).fetchone()
    if not row:
        return False, "lob", "", {}
    cfg = row[2] if isinstance(row[2], dict) else {}
    return bool(row[0]), (cfg.get("vendor") or "lob").strip(), (row[1] or "").strip(), cfg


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

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_resp = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw_resp) if raw_resp else {}
            return str(data.get("id") or data.get("job_id") or f"mail_{uuid.uuid4().hex[:10]}")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:300]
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
def mail_utility_batch(batch_id: str, user: dict = Depends(_require_utilities_staff)):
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

        sent_count = 0
        skipped_count = 0
        failed_count = 0
        errors: list[dict] = []

        for b in bills:
            to_addr, reason = _resolve_bill_mailing_address(conn, b)
            if not to_addr:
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
                conn.execute(
                    "UPDATE municipal_bills SET mail_provider = %s, mail_job_id = %s, "
                    "mail_status = 'mailed', mailed_at = now(), updated_at = now() WHERE id = %s",
                    (vendor, job_id, b["id"]),
                )
                sent_count += 1
            except Exception as exc:
                failed_count += 1
                conn.execute(
                    "UPDATE municipal_bills SET mail_provider = %s, mail_status = 'failed', updated_at = now() WHERE id = %s",
                    (vendor, b["id"]),
                )
                errors.append({"reference_number": b["reference_number"], "error": str(exc)})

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
        "errors": errors,
    }


@router.post("/mail-webhook")
async def print_mail_webhook(request: Request):
    """Receive delivery/tracking updates from print-and-mail vendors (e.g., Lob)."""
    try:
        payload = await request.json()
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
            "WHERE mail_job_id = %s RETURNING id",
            (new_status, job_id),
        ).fetchone()
    return {"ok": True, "updated": bool(row), "mail_status": new_status}
