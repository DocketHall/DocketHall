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

"""Utility bills, statement batches and late fees."""

import json
import re
import uuid
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from psycopg import sql
from pydantic import BaseModel, Field

from .. import mail
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..blog_utils import checked_email
from ..db import pool
from ..money import format_dollars, read_cents
from ..payments import _BILL_COLS, render_utility_batch_pdf, row_to_bill, late_fees
from ..payments.schema import normalize_date
from .common import _BAD_EMAIL, _ACCOUNT_COLS, _SETTINGS_COLS, to_decimal, require_utilities_staff, row_to_account, row_to_settings
from .rates import LineItemOverrideIn, late_fee_label, late_fee_on, calculate_utility_charges
from ..rows import returned_row


generate_router = APIRouter()
batches_router = APIRouter()
late_fees_router = APIRouter()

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


@generate_router.post("/generate-bill", status_code=201)
def generate_utility_bill(body: GenerateBillIn, user: dict = Depends(require_utilities_staff)):  # noqa: C901, PLR0915
    try:
        due_date = normalize_date(body.due_date)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid due_date; expected YYYY-MM-DD or MM/DD/YYYY") from exc
    with pool.connection() as conn, conn.transaction():
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = row_to_settings(sr)

        acct_row = None
        if body.account_id is not None:
            ar = conn.execute(
                sql.SQL("SELECT {} FROM utility_accounts WHERE id = %s FOR UPDATE").format(sql.SQL(_ACCOUNT_COLS)),
                (body.account_id,),
            ).fetchone()
            if not ar:
                raise HTTPException(status_code=404, detail="Utility account not found")
            acct_row = row_to_account(ar)

        account_number = (body.account_number.strip() or (acct_row["account_number"] if acct_row else "")).upper()
        customer_name = body.customer_name.strip() or (acct_row["customer_name"] if acct_row else "")
        customer_email = checked_email(body.customer_email.strip() or (acct_row["customer_email"] if acct_row else ""), _BAD_EMAIL)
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
            cons = to_decimal(mr.consumption) if mr.consumption is not None else max(Decimal("0"), to_decimal(mr.cur_read) - to_decimal(mr.prev_read))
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
            cur_total = sum((to_decimal(str(it.get("amount") or "0").replace("$", "").replace(",", "")) for it in line_items), Decimal("0"))
            prev_bal = to_decimal(eff_prev_bal)
            pmt = to_decimal(body.payments)
            adj = to_decimal(body.adjustments)
            total_due_dec = (prev_bal - pmt + adj + cur_total).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if total_due_dec < Decimal("0"):
                raise HTTPException(status_code=400, detail="Calculated total due cannot be negative")
            after_due_dec = total_due_dec + late_fee_on(settings, total_due_dec)
            amount_due_str = format_dollars(total_due_dec)
            after_due_str = format_dollars(after_due_dec)
        else:
            if to_decimal(calc["total_due"]) < Decimal("0"):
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
            "late_fee_label": late_fee_label(settings),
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
            br = returned_row(conn.execute(
                sql.SQL(
                    "INSERT INTO municipal_bills "
                    "(reference_number, bill_type, account_number, payer_name, payer_email, service_address, "
                    "description, amount_due_cents, due_date, line_items, gl_account_code, statement_meta, created_by) "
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
                    read_cents(amount_due_str),
                    due_date,
                    json.dumps(line_items),
                    gl_code,
                    json.dumps(statement_meta),
                    user["username"],
                ),
            ))

            if acct_row:
                conn.execute(
                    "UPDATE municipal_bills SET payment_status = 'rolled_over', updated_at = now() "
                    "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                    "AND id <> %s AND payment_status IN ('unpaid', 'partial')",
                    (account_number, br["id"]),
                )
                last_mr = meter_rows[-1] if meter_rows else {}
                conn.execute(
                    "UPDATE utility_accounts SET last_read_date=%s, last_read_value=%s, previous_balance=%s, updated_at=now() WHERE id=%s",
                    (
                        last_mr.get("cur_date") or acct_row["last_read_date"],
                        last_mr.get("cur_read", acct_row["last_read_value"]),
                        float(to_decimal(amount_due_str.replace("$", "").replace(",", ""))),
                        acct_row["id"],
                    ),
                )

    record_audit(user["username"], "utilities.generate_bill", "municipal_bill", ref, f"Generated utility bill {ref} for {account_number} ({amount_due_str})")
    return row_to_bill(br, include_private=True)


@batches_router.get("/batches")
def list_utility_batches(_: dict = Depends(require_utilities_staff)):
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
            "batch_id": r["batch_id"],
            "bill_count": r["bill_count"],
            "paid_count": r["paid_count"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "billing_date": r["billing_date"] or "",
            "pdf_url": f"/api/utilities/batches/{r['batch_id']}/statements.pdf",
        }
        for r in rows
    ]


@batches_router.get("/batches/{batch_id}/statements.pdf")
def download_utility_batch_pdf(
    batch_id: str,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
    offset: Annotated[int, Query(ge=0)] = 0,
    _: dict = Depends(require_utilities_staff),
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
    bills = [row_to_bill(r, include_private=True) for r in rows]
    pdf = render_utility_batch_pdf(bills)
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


@late_fees_router.post("/apply-late-fees")
def apply_utility_late_fees(
    request: Request,
    send_emails: bool = True,
    dry_run: bool = False,
    user: dict = Depends(require_utilities_staff),
):
    """Apply city-configured flat or percentage late fees to overdue utility bills and sync account balances."""
    # audit-exempt: apply_late_fees_impl calls record_audit()
    if send_emails and not dry_run:
        require_not_demo_mode("Sending utility late fee emails")

    deferred_emails: list[tuple[str, str, str]] = []
    preview: dict | None = {} if dry_run else None
    with pool.connection() as conn, conn.transaction():
        conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
        sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
        settings = row_to_settings(sr)
        mode = settings.get("late_fee_mode", "percent")
        flat_cents = int(round(float(settings.get("late_fee_flat") or 0) * 100)) if mode in ("flat", "both") else 0
        pct = float(settings.get("late_penalty_pct") or 0) if mode != "flat" else 0.0
        grace = int(settings.get("late_fee_grace_days") or 0)
        applied, emailed = late_fees.apply_late_fees_impl(
            conn,
            flat_cents=flat_cents,
            pct=pct,
            grace_days=grace,
            send_emails=send_emails,
            actor=user["username"],
            allowed_bill_types={"utility"},
            deferred_emails=deferred_emails,
            combine=mode == "both",
            preview=preview,
        )
        for recipient, subject, body_txt in deferred_emails:
            mail.send_direct_email([recipient], subject, body_txt, link_path="/#pay", request=request, conn=conn)
    if preview is not None:
        return {"dry_run": True, "mode": mode, **preview}
    return {"applied": applied, "emailed": emailed, "mode": mode, "late_penalty_pct": pct, "late_fee_flat": flat_cents / 100.0}
