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

"""Configurable Native Online Payments via Stripe Checkout REST API."""
import json
import re
import secrets
from typing import Literal
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from psycopg import sql
from psycopg.errors import UniqueViolation
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..audit import record_audit
from ..auth import has_permission, is_demo_mode, require_not_demo_mode, require_permission
from ..blog_utils import validate_optional_email
from ..csv_utils import safe_csv_writer
from ..db import pool
from ..registry import is_module_enabled, is_public_card_enabled, require_public_card_enabled


from .schema import _parse_cents

router = APIRouter()

BillType = Literal["utility", "citation", "license", "misc"]
BillStatus = Literal["unpaid", "paid", "waived"]


_BILL_AMOUNT_RE = re.compile(r"^\$?\s*\d[\d,]*(?:\.\d{1,2})?$")
_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class BillLineItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(..., min_length=1, max_length=200)
    amount: str = Field(default="", max_length=32)

    @field_validator("label")
    @classmethod
    def _clean_label(cls, v: str) -> str:
        clean = v.strip()
        if not clean:
            raise ValueError("Line item label cannot be empty")
        return clean

    @field_validator("amount")
    @classmethod
    def _clean_amount(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            return ""
        if not _BILL_AMOUNT_RE.match(cleaned):
            raise ValueError("Invalid line item amount format")
        cents = _parse_cents(cleaned)
        if cents < 0:
            raise ValueError("Line item amount cannot be negative")
        return f"${cents / 100:.2f}"


class BillIn(BaseModel):
    reference_number: str = Field(default="", max_length=64)
    bill_type: BillType = "utility"
    account_number: str = Field(default="", max_length=64)
    payer_name: str = Field(default="", max_length=160)
    payer_email: str = Field(default="", max_length=254)
    service_address: str = Field(default="", max_length=240)
    description: str = Field(default="", max_length=500)
    amount_due: str = Field(default="", max_length=32)
    due_date: str = Field(default="", max_length=32)
    notes: str = Field(default="", max_length=2000)
    gl_account_code: str = Field(default="", max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)

    @field_validator("payer_email")
    @classmethod
    def _validate_payer_email(cls, v: str) -> str:
        return validate_optional_email(v)


class BillPatchIn(BaseModel):
    bill_type: BillType | None = None
    account_number: str | None = Field(default=None, max_length=64)
    payer_name: str | None = Field(default=None, max_length=160)
    payer_email: str | None = Field(default=None, max_length=254)
    service_address: str | None = Field(default=None, max_length=240)
    description: str | None = Field(default=None, max_length=500)
    amount_due: str | None = Field(default=None, max_length=32)
    due_date: str | None = Field(default=None, max_length=32)
    payment_status: BillStatus | None = None
    payment_method: str | None = Field(default=None, max_length=64)
    payment_ref: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=2000)
    amount_paid: str | None = Field(default=None, max_length=32)
    dispute_status: str | None = Field(default=None, max_length=32)
    dispute_notes: str | None = Field(default=None, max_length=2000)
    gl_account_code: str | None = Field(default=None, max_length=64)
    line_items: list[BillLineItemIn] | None = Field(default=None, max_length=100)

    @field_validator("payer_email")
    @classmethod
    def _validate_payer_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return validate_optional_email(v)


_PUBLIC_SAFE_META_KEYS = {
    "billing_period",
    "period_start",
    "period_end",
    "statement_date",
    "cycle",
    "meter_number",
    "previous_reading",
    "current_reading",
    "usage",
    "usage_units",
    "rate_tier",
    "service_type",
    "account_type",
    "ordinance_section",
}


def _row_to_bill(r, include_private: bool = True) -> dict:
    raw_meta = r[24] if len(r) > 24 and isinstance(r[24], dict) else {}
    stmt_meta = (
        raw_meta
        if include_private
        else {k: v for k, v in raw_meta.items() if str(k).lower() in _PUBLIC_SAFE_META_KEYS}
    )
    out = {
        "id": r[0],
        "reference_number": r[1],
        "bill_type": r[2],
        "account_number": r[3],
        "service_address": r[6],
        "description": r[7],
        "amount_due": r[8],
        "due_date": r[9],
        "payment_status": r[10],
        "paid_at": r[11].isoformat() if r[11] else None,
        "created_at": r[16].isoformat() if r[16] else None,
        "line_items": r[18] if len(r) > 18 and isinstance(r[18], list) else [],
        "amount_paid": (r[19] or "") if len(r) > 19 else "",
        "late_fee_applied": bool(r[20]) if len(r) > 20 else False,
        "dispute_status": (r[21] or "") if len(r) > 21 else "",
        "gl_account_code": (r[23] or "") if len(r) > 23 else "",
        "statement_meta": stmt_meta,
    }
    if include_private:
        out.update({
            "payer_name": r[4],
            "payer_email": r[5],
            "payment_method": r[12],
            "payment_ref": r[13],
            "mail_provider": (r[25] or "") if len(r) > 25 else "",
            "mail_job_id": (r[26] or "") if len(r) > 26 else "",
            "mail_status": (r[27] or "") if len(r) > 27 else "",
            "mailed_at": r[28].isoformat() if len(r) > 28 and r[28] else None,
            "notes": r[14],
            "created_by": r[15],
            "updated_at": r[17].isoformat() if r[17] else None,
            "dispute_notes": (r[22] or "") if len(r) > 22 else "",
        })
    return out


_BILL_COLS = (
    "id, reference_number, bill_type, account_number, payer_name, payer_email, "
    "service_address, description, amount_due, due_date, payment_status, paid_at, "
    "payment_method, payment_ref, notes, created_by, created_at, updated_at, "
    "line_items, amount_paid, late_fee_applied, dispute_status, dispute_notes, gl_account_code, statement_meta, "
    "mail_provider, mail_job_id, mail_status, mailed_at"
)


def _matches_bill_verify(row, verify: str) -> bool:
    """Verify a secondary token (street number, ZIP, or last name) for account_number lookups."""
    v = (verify or "").strip().lower()
    if len(v) < 2:
        return False
    payer = (row[4] or "").strip().lower()
    addr = (row[6] or "").strip().lower()
    payer_tokens = [t.strip(".,") for t in payer.split() if t.strip(".,")]
    addr_tokens = [t.strip(".,") for t in addr.replace(",", " ").split() if t.strip(".,")]
    return v in payer_tokens or v in addr_tokens


@router.get("/bills/public-lookup")
def public_lookup_bills(
    q: str = Query(..., min_length=3, max_length=64),
    verify: str = Query("", max_length=64),
):
    """Public lookup of utility bills, citations, or misc fees by exact reference number, or account number + verification token."""
    allow_util = is_public_card_enabled("utilities")
    allow_cit = is_public_card_enabled("citations")
    if not allow_util and not allow_cit:
        raise HTTPException(status_code=404, detail="Public billing lookup is disabled")
    term = q.strip()
    if len(term) < 3:
        raise HTTPException(status_code=400, detail="Enter at least 3 characters")
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE UPPER(reference_number) = UPPER(%s) "
                "ORDER BY (payment_status = 'unpaid') DESC, id DESC LIMIT 20"
            ).format(sql.SQL(_BILL_COLS)),
            (term,),
        ).fetchall()
        if not rows and verify.strip():
            acct_rows = conn.execute(
                sql.SQL(
                    "SELECT {} FROM municipal_bills "
                    "WHERE account_number != '' AND UPPER(account_number) = UPPER(%s) "
                    "ORDER BY (payment_status = 'unpaid') DESC, id DESC LIMIT 20"
                ).format(sql.SQL(_BILL_COLS)),
                (term,),
            ).fetchall()
            rows = [r for r in acct_rows if _matches_bill_verify(r, verify)]
    return [
        _row_to_bill(r, include_private=False)
        for r in rows
        if (r[2] == "utility" and allow_util) or (r[2] == "citation" and allow_cit)
    ]


def _require_billing_staff(user: dict = Depends(require_permission("settings.manage", "utilities.manage", "citations.manage"))) -> dict:
    return user


_ALL_BILL_TYPES = frozenset({"utility", "citation", "license", "misc"})
_TERMINAL_BILL_STATUSES = frozenset({"paid", "certified_to_tax", "rolled_over"})
_VALID_DISPUTE_STATUSES = frozenset({"", "none", "contested", "upheld", "dismissed", "waived"})


def _allowed_bill_types(user: dict) -> set[str]:
    if has_permission(user, "settings.manage"):
        return set(_ALL_BILL_TYPES)
    allowed: set[str] = set()
    if has_permission(user, "utilities.manage"):
        allowed.add("utility")
    if has_permission(user, "citations.manage"):
        allowed.add("citation")
    return allowed


def _require_bill_type_permission(user: dict, bill_type: str) -> None:
    btype = (bill_type or "").strip().lower()
    if btype not in _allowed_bill_types(user):
        raise HTTPException(status_code=403, detail=f"Insufficient permissions for {btype or 'this'} billing")


@router.get("/bills")
def list_bills(
    bill_type: str = "",
    payment_status: str = "",
    q: str = "",
    user: dict = Depends(_require_billing_staff),
):
    allowed = _allowed_bill_types(user)
    if not allowed:
        return []
    clauses = [sql.SQL("bill_type = ANY(%s)")]
    params: list = [sorted(allowed)]
    if bill_type:
        req_type = bill_type.strip().lower()
        if req_type not in allowed:
            raise HTTPException(status_code=403, detail=f"Insufficient permissions for {req_type} billing")
        clauses.append(sql.SQL("bill_type = %s"))
        params.append(req_type)
    if payment_status:
        clauses.append(sql.SQL("payment_status = %s"))
        params.append(payment_status.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        clauses.append(
            sql.SQL(
                "(reference_number ILIKE %s OR account_number ILIKE %s OR payer_name ILIKE %s "
                "OR payer_email ILIKE %s OR service_address ILIKE %s OR description ILIKE %s)"
            )
        )
        params.extend([like, like, like, like, like, like])
    where_sql = sql.SQL(" AND ").join(clauses)
    with pool.connection() as conn:
        rows = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE {} ORDER BY id DESC LIMIT 200").format(
                sql.SQL(_BILL_COLS), where_sql
            ),
            tuple(params),
        ).fetchall()
    return [_row_to_bill(r, include_private=True) for r in rows]


@router.post("/bills", status_code=201)
def create_bill(body: BillIn, user: dict = Depends(_require_billing_staff)):
    _require_bill_type_permission(user, body.bill_type)
    clean_amount_due = _validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False)
    clean_due = _validate_optional_iso_date(body.due_date, "due_date")
    line_items_json = json.dumps([li.model_dump() for li in (body.line_items or [])])
    prefix_map = {"utility": "UTIL", "citation": "CIT", "license": "LIC", "misc": "FEE"}
    prefix = prefix_map.get(body.bill_type, "BILL")
    ref = body.reference_number.strip().upper()
    try:
        with pool.connection() as conn:
            if not ref:
                with conn.transaction():
                    tmp_ref = f"{prefix}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    inserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        "service_address, description, amount_due, due_date, notes, created_by, gl_account_code, line_items) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
                        "RETURNING id",
                        (
                            tmp_ref,
                            body.bill_type,
                            body.account_number.strip(),
                            body.payer_name.strip(),
                            body.payer_email.strip(),
                            body.service_address.strip(),
                            body.description.strip(),
                            clean_amount_due,
                            clean_due,
                            body.notes.strip(),
                            user["username"],
                            body.gl_account_code.strip(),
                            line_items_json,
                        ),
                    ).fetchone()
                    ref = f"{prefix}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"
                    row = conn.execute(
                        sql.SQL("UPDATE municipal_bills SET reference_number = %s WHERE id = %s RETURNING {}").format(
                            sql.SQL(_BILL_COLS)
                        ),
                        (ref, inserted[0]),
                    ).fetchone()
            else:
                row = conn.execute(
                    sql.SQL(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        "service_address, description, amount_due, due_date, notes, created_by, gl_account_code, line_items) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb) "
                        "RETURNING {}"
                    ).format(sql.SQL(_BILL_COLS)),
                    (
                        ref,
                        body.bill_type,
                        body.account_number.strip(),
                        body.payer_name.strip(),
                        body.payer_email.strip(),
                        body.service_address.strip(),
                        body.description.strip(),
                        clean_amount_due,
                        clean_due,
                        body.notes.strip(),
                        user["username"],
                        body.gl_account_code.strip(),
                        line_items_json,
                    ),
                ).fetchone()
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"Reference number '{ref}' already exists")
    record_audit(user["username"], "bill.created", "municipal_bills", row[0], f"Created {body.bill_type} bill {ref}")
    return _row_to_bill(row, include_private=True)


def _validate_optional_iso_date(raw: str | None, field_name: str = "due_date") -> str:
    from datetime import date

    cleaned = (raw or "").strip()
    if not cleaned:
        return ""
    if not _ISO_DATE_RE.match(cleaned):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format; expected YYYY-MM-DD")
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} date; expected YYYY-MM-DD") from exc
    return cleaned


def _validate_bill_amount(raw: str, *, field_name: str, allow_zero: bool = False) -> str:
    cleaned = raw.strip()
    if not cleaned:
        if allow_zero:
            return ""
        raise HTTPException(status_code=400, detail=f"{field_name} must be a positive dollar amount")
    if not _BILL_AMOUNT_RE.match(cleaned):
        raise HTTPException(status_code=400, detail=f"Invalid {field_name} format")
    cents = _parse_cents(cleaned)
    if cents < 0 or (not allow_zero and cents <= 0):
        raise HTTPException(status_code=400, detail=f"{field_name} must be a positive dollar amount")
    return f"${cents / 100:.2f}"


@router.patch("/bills/{bill_id}")
def update_bill(
    bill_id: int,
    body: BillPatchIn,
    user: dict = Depends(_require_billing_staff),
):
    clean_due_amt = _validate_bill_amount(body.amount_due, field_name="amount_due", allow_zero=False) if body.amount_due is not None else None
    clean_paid_amt = _validate_bill_amount(body.amount_paid, field_name="amount_paid", allow_zero=True) if body.amount_paid is not None else None
    if body.due_date is not None:
        _validate_optional_iso_date(body.due_date, "due_date")
    normalized_dispute: str | None = None
    if body.dispute_status is not None:
        dstat = body.dispute_status.strip().lower()
        if dstat not in _VALID_DISPUTE_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid dispute_status (must be none, contested, upheld, dismissed, or waived)")
        normalized_dispute = "" if dstat == "none" else dstat
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute(
            "SELECT bill_type, payment_status FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, existing[0])
        if body.bill_type is not None and body.bill_type != existing[0]:
            _require_bill_type_permission(user, body.bill_type)
        cur_status = (existing[1] or "").strip().lower()
        if cur_status in _TERMINAL_BILL_STATUSES and any(
            v is not None
            for v in (body.amount_due, body.amount_paid, body.payment_status, body.line_items, body.bill_type)
        ):
            raise HTTPException(
                status_code=409,
                detail=f"Cannot modify financial or payment status fields on a {cur_status} bill",
            )
        sets: list[sql.Composable] = [sql.SQL("updated_at = now()")]
        params: list = []
        for field in (
            "bill_type", "account_number", "payer_name", "payer_email",
            "service_address", "description", "due_date",
            "payment_method", "payment_ref", "notes",
            "dispute_notes", "gl_account_code",
        ):
            val = getattr(body, field)
            if val is not None:
                sets.append(sql.SQL("{} = %s").format(sql.Identifier(field)))
                params.append(val.strip())
        if clean_due_amt is not None:
            sets.append(sql.SQL("amount_due = %s"))
            params.append(clean_due_amt)
        if clean_paid_amt is not None:
            sets.append(sql.SQL("amount_paid = %s"))
            params.append(clean_paid_amt)
        if normalized_dispute is not None:
            sets.append(sql.SQL("dispute_status = %s"))
            params.append(normalized_dispute)
        if body.line_items is not None:
            sets.append(sql.SQL("line_items = %s::jsonb"))
            params.append(json.dumps([li.model_dump() for li in body.line_items]))
        if body.payment_status is not None:
            sets.append(sql.SQL("payment_status = %s"))
            params.append(body.payment_status)
            if body.payment_status == "paid":
                sets.append(sql.SQL("paid_at = COALESCE(paid_at, now())"))
            elif body.payment_status == "unpaid":
                sets.append(sql.SQL("paid_at = NULL"))
        params.append(bill_id)
        row = conn.execute(
            sql.SQL("UPDATE municipal_bills SET {} WHERE id = %s RETURNING {}").format(
                sql.SQL(", ").join(sets), sql.SQL(_BILL_COLS)
            ),
            tuple(params),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
        if row[2] == "utility" and row[3]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, row[3])
    record_audit(user["username"], "bill.updated", "municipal_bills", bill_id, f"Updated bill {row[1]}")
    return _row_to_bill(row, include_private=True)


@router.delete("/bills/{bill_id}")
def delete_bill(bill_id: int, user: dict = Depends(_require_billing_staff)):
    require_not_demo_mode("Deleting bills")
    with pool.connection() as conn, conn.transaction():
        existing = conn.execute(
            "SELECT reference_number, bill_type, account_number, payment_status FROM municipal_bills WHERE id = %s FOR UPDATE",
            (bill_id,),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, existing[1])
        if (existing[3] or "").lower() in _TERMINAL_BILL_STATUSES:
            raise HTTPException(status_code=409, detail="Cannot delete a paid, rolled-over, or tax-certified bill")
        conn.execute("DELETE FROM municipal_bills WHERE id = %s", (bill_id,))
        if existing[1] == "utility" and existing[2]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, existing[2])
    record_audit(user["username"], "bill.deleted", "municipal_bills", bill_id, f"Deleted bill {existing[0]}")
    return {"deleted": True}


def upsert_citation_bill(
    conn,
    *,
    complaint_number: str,
    property_address: str,
    ordinance_section: str,
    amount_due: str,
    due_date: str = "",
    actor_username: str = "system",
) -> None:
    """Auto-create or update a payable citation bill when a Code Enforcement citation is assessed."""
    if _parse_cents(amount_due) <= 0:
        return
    desc = f"Code Enforcement Citation ({ordinance_section})" if ordinance_section else f"Code Enforcement Citation ({complaint_number})"
    line_items = [{"label": desc, "amount": amount_due.strip()}]
    existing = conn.execute(
        "SELECT id FROM municipal_bills WHERE bill_type = 'citation' AND account_number = %s ORDER BY id DESC LIMIT 1",
        (complaint_number,),
    ).fetchone()
    if existing:
        conn.execute(
            "UPDATE municipal_bills SET "
            "amount_due = CASE WHEN payment_status = 'unpaid' THEN %s ELSE amount_due END, "
            "due_date = COALESCE(NULLIF(%s, ''), due_date), "
            "service_address = %s, description = %s, line_items = %s::jsonb, updated_at = now() "
            "WHERE id = %s",
            (amount_due.strip(), due_date or "", property_address or "", desc, json.dumps(line_items), existing[0]),
        )
        return
    ref = f"CIT-{complaint_number.strip().upper()}-{secrets.token_hex(4).upper()}"
    conn.execute(
        "INSERT INTO municipal_bills "
        "(reference_number, bill_type, account_number, service_address, description, amount_due, due_date, created_by, line_items) "
        "VALUES (%s, 'citation', %s, %s, %s, %s, %s, %s, %s::jsonb)",
        (ref, complaint_number, property_address or "", desc, amount_due.strip(), due_date or "", actor_username, json.dumps(line_items)),
    )


@router.get("/bills/import-template.csv")
def download_bills_csv_template(_: dict = Depends(_require_billing_staff)):
    import io
    from fastapi.responses import Response
    buf = io.StringIO()
    w = safe_csv_writer(buf)
    w.writerow(["reference_number", "bill_type", "account_number", "payer_name", "payer_email", "service_address", "description", "amount_due", "due_date"])
    w.writerow(["UTIL-2026-1001", "utility", "ACCT-1001", "Jane Resident", "jane@example.com", "101 Main St", "November Water & Sewer", "78.50", "2026-12-15"])
    w.writerow(["CIT-2026-0042", "citation", "", "John Driver", "", "200 Oak Ave", "Overnight Street Parking", "35.00", "2026-12-01"])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="dockethall-bills-import-template.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


MAX_BILLS_CSV_BYTES = 5 * 1024 * 1024
MAX_BILLS_CSV_ROWS = 5000
MAX_BILLS_CSV_EMAILS = 200


@router.post("/bills/import-csv")
async def import_bills_csv(
    request: Request,
    file: UploadFile = File(...),
    send_emails: bool = Form(False),
    user: dict = Depends(_require_billing_staff),
):
    require_not_demo_mode("Importing bills CSV")
    import csv
    import io
    from ..integrations import send_direct_email

    raw = await file.read(MAX_BILLS_CSV_BYTES + 1)
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty")
    if len(raw) > MAX_BILLS_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file exceeds 5 MB limit")

    def _run_import() -> dict:
        text = raw.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        created = 0
        updated = 0
        skipped = 0
        emailed = 0
        processed_rows = 0
        affected_utility_accounts: set[str] = set()
        pending_emails: list[tuple[str, str, str]] = []
        with pool.connection() as conn, conn.transaction():
            for row in reader:
                processed_rows += 1
                if processed_rows > MAX_BILLS_CSV_ROWS:
                    raise HTTPException(status_code=400, detail=f"CSV import exceeds maximum of {MAX_BILLS_CSV_ROWS} rows")
                btype = (row.get("bill_type") or "utility").strip().lower()
                if btype not in ("utility", "citation", "license", "misc"):
                    btype = "utility"
                _require_bill_type_permission(user, btype)
                try:
                    amt = _validate_bill_amount(row.get("amount_due") or "", field_name="amount_due", allow_zero=False)
                except HTTPException:
                    skipped += 1
                    continue
                acct = (row.get("account_number") or "").strip()
                pname = (row.get("payer_name") or "").strip()
                try:
                    pemail = validate_optional_email(row.get("payer_email") or "")
                except ValueError:
                    skipped += 1
                    continue
                addr = (row.get("service_address") or "").strip()
                desc = (row.get("description") or "").strip()
                try:
                    due = _validate_optional_iso_date(row.get("due_date") or "", "due_date")
                except HTTPException:
                    skipped += 1
                    continue
                ref = (row.get("reference_number") or "").strip().upper()
                if not ref:
                    tmp_ref = f"{btype[:4].upper()}-TMP-{uuid.uuid4().hex[:8].upper()}"
                    inserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (tmp_ref, btype, acct, pname, pemail, addr, desc, amt, due, user["username"]),
                    ).fetchone()
                    ref = f"{btype[:4].upper()}-{inserted[0]:05d}-{secrets.token_hex(4).upper()}"
                    conn.execute(
                        "UPDATE municipal_bills SET reference_number = %s WHERE id = %s",
                        (ref, inserted[0]),
                    )
                    created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                else:
                    exists = conn.execute(
                        "SELECT id, bill_type, payment_status, account_number "
                        "FROM municipal_bills WHERE reference_number = %s",
                        (ref,),
                    ).fetchone()
                    if exists:
                        _require_bill_type_permission(user, exists[1])
                        if (exists[2] or "").strip().lower() in _TERMINAL_BILL_STATUSES:
                            skipped += 1
                            continue
                    upserted = conn.execute(
                        "INSERT INTO municipal_bills "
                        "(reference_number, bill_type, account_number, payer_name, payer_email, "
                        " service_address, description, amount_due, due_date, created_by) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                        "ON CONFLICT (reference_number) DO UPDATE SET "
                        "bill_type = EXCLUDED.bill_type, account_number = EXCLUDED.account_number, "
                        "payer_name = EXCLUDED.payer_name, payer_email = EXCLUDED.payer_email, "
                        "service_address = EXCLUDED.service_address, description = EXCLUDED.description, "
                        "amount_due = CASE WHEN municipal_bills.payment_status = 'unpaid' THEN EXCLUDED.amount_due ELSE municipal_bills.amount_due END, "
                        "due_date = EXCLUDED.due_date, updated_at = now() "
                        "WHERE municipal_bills.payment_status NOT IN ('paid', 'certified_to_tax', 'rolled_over') "
                        "RETURNING id",
                        (ref, btype, acct, pname, pemail, addr, desc, amt, due, user["username"]),
                    ).fetchone()
                    if not upserted:
                        skipped += 1
                        continue
                    if exists:
                        updated += 1
                        if exists[1] == "utility" and exists[3]:
                            affected_utility_accounts.add(exists[3])
                    else:
                        created += 1
                    if btype == "utility" and acct:
                        affected_utility_accounts.add(acct)
                if send_emails and pemail and "@" in pemail and len(pending_emails) < MAX_BILLS_CSV_EMAILS:
                    pending_emails.append((
                        pemail,
                        f"[DocketHall] New {btype.title()} Statement — {ref}",
                        f"Hello {pname or 'Resident'},\n\nA municipal statement ({ref}) for {amt} has been issued ({desc or btype}). Due date: {due or 'Upon receipt'}.\n\nLook up and pay online using Reference #{ref}.",
                    ))
            if affected_utility_accounts:
                from ..utilities import sync_utility_account_balance
                for util_acct in sorted(affected_utility_accounts):
                    sync_utility_account_balance(conn, util_acct)
        for recipient, subject, body_txt in pending_emails:
            send_direct_email(
                [recipient],
                subject,
                body_txt,
                link_path="/#pay",
                request=request,
            )
            emailed += 1
        record_audit(user["username"], "bill.import_csv", "municipal_bills", "csv_import", f"created={created}, updated={updated}, skipped={skipped}, emailed={emailed}")
        return {"created": created, "updated": updated, "skipped": skipped, "emailed": emailed}

    return await run_in_threadpool(_run_import)


class LateFeeIn(BaseModel):
    flat_fee: str = Field(default="10.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    send_emails: bool = False


def _apply_late_fees_impl(
    conn,
    flat_cents: int,
    pct: float,
    grace_days: int = 0,
    send_emails: bool = True,
    actor: str = "system",
    request: Request | None = None,
    allowed_bill_types: set[str] | frozenset[str] | None = None,
    deferred_emails: list[tuple[str, str, str]] | None = None,
) -> tuple[int, int]:
    from datetime import date, timedelta

    if allowed_bill_types is None:
        raise ValueError("allowed_bill_types must be explicitly provided")
    if send_emails and deferred_emails is None:
        raise ValueError("deferred_emails must be provided when send_emails=True")
    if not allowed_bill_types:
        return 0, 0
    cutoff_str = (date.today() - timedelta(days=max(0, grace_days))).isoformat()
    applied = 0
    emailed = 0
    pending_emails: list[tuple[str, str, str, str, int, str]] = []
    with conn.transaction():
        rows = conn.execute(
            sql.SQL(
                "SELECT {} FROM municipal_bills "
                "WHERE payment_status IN ('unpaid', 'partial') AND late_fee_applied = FALSE "
                "AND due_date ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' AND due_date < %s AND bill_type = ANY(%s) "
                "FOR UPDATE SKIP LOCKED"
            ).format(sql.SQL(_BILL_COLS)),
            (cutoff_str, sorted(allowed_bill_types)),
        ).fetchall()
        for r in rows:
            cur_cents = _parse_cents(r[8])
            paid_cents = _parse_cents(r[19] if len(r) > 19 else "")
            remaining_cents = max(0, cur_cents - paid_cents)
            if remaining_cents <= 0:
                continue
            fee_cents = flat_cents if flat_cents > 0 else int(round(remaining_cents * (pct / 100.0)))
            if fee_cents <= 0:
                continue
            new_total_cents = cur_cents + fee_cents
            items = list(r[18]) if len(r) > 18 and isinstance(r[18], list) else [{"label": r[7] or "Principal Balance", "amount": f"${cur_cents / 100:.2f}"}]
            items.append({"label": "Past-Due Late Fee", "amount": f"${fee_cents / 100:.2f}"})
            new_amt = f"${new_total_cents / 100:.2f}"
            updated = conn.execute(
                "UPDATE municipal_bills SET amount_due = %s, line_items = %s::jsonb, late_fee_applied = TRUE, updated_at = now() "
                "WHERE id = %s AND late_fee_applied = FALSE AND payment_status IN ('unpaid', 'partial') RETURNING id",
                (new_amt, json.dumps(items), r[0]),
            ).fetchone()
            if not updated:
                continue
            if r[2] == "utility" and r[3]:
                from ..utilities import sync_utility_account_balance
                sync_utility_account_balance(conn, r[3])
            applied += 1
            if send_emails and r[5] and "@" in r[5]:
                pending_emails.append((r[5], r[1], r[4], r[9], fee_cents, new_amt))
    for recipient, ref_num, payer_name, orig_due, fee_cents, new_amt in pending_emails:
        subj = f"[DocketHall] Past-Due Notice & Late Fee — {ref_num}"
        body_txt = f"Hello {payer_name or 'Resident'},\n\nStatement {ref_num} (originally due {orig_due}) is past due. A late fee of ${fee_cents / 100:.2f} has been applied. New total due: {new_amt}."
        deferred_emails.append((recipient, subj, body_txt))
        emailed += 1
    if applied > 0:
        record_audit(actor, "bill.apply_late_fees", "municipal_bills", "late_fees", f"Applied late fees to {applied} overdue bill(s)", conn=conn)
    return applied, emailed


@router.post("/bills/apply-late-fees")
def apply_late_fees(
    body: LateFeeIn,
    request: Request,
    user: dict = Depends(_require_billing_staff),
):
    # audit-exempt: _apply_late_fees_impl calls record_audit()
    from ..integrations import send_direct_email

    if body.send_emails:
        require_not_demo_mode("Sending late fee emails")
    clean_flat = _validate_bill_amount(body.flat_fee, field_name="flat_fee", allow_zero=True)
    flat_cents = _parse_cents(clean_flat)
    pct = max(0.0, float(body.percent_fee or 0.0))
    deferred_emails: list[tuple[str, str, str]] = []
    with pool.connection() as conn:
        applied, emailed = _apply_late_fees_impl(
            conn,
            flat_cents,
            pct,
            grace_days=0,
            send_emails=body.send_emails,
            actor=user["username"],
            request=request,
            allowed_bill_types=_allowed_bill_types(user),
            deferred_emails=deferred_emails,
        )
    for recipient, subj, body_txt in deferred_emails:
        send_direct_email([recipient], subj, body_txt, link_path="/#pay", request=request)
    return {"applied": applied, "emailed": emailed}


class BillingAutomationIn(BaseModel):
    auto_late_fees_enabled: bool = False
    grace_days: int = Field(default=5, ge=0, le=90)
    flat_fee: str = Field(default="$15.00", max_length=32)
    percent_fee: float = Field(default=0.0, ge=0.0, le=50.0, allow_inf_nan=False)
    delinquency_notice_days: int = Field(default=15, ge=1, le=180)
    send_emails: bool = True


@router.get("/automation-settings")
def get_billing_automation_settings(_: dict = Depends(_require_billing_staff)):
    with pool.connection() as conn:
        row = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
    if not row:
        return BillingAutomationIn().model_dump()
    return {
        "auto_late_fees_enabled": bool(row[0]),
        "grace_days": row[1],
        "flat_fee": row[2],
        "percent_fee": float(row[3] or 0.0),
        "delinquency_notice_days": row[4],
        "send_emails": bool(row[5]),
    }


@router.put("/automation-settings")
def update_billing_automation_settings(body: BillingAutomationIn, user: dict = Depends(require_permission("settings.manage"))):
    require_not_demo_mode("Updating billing automation settings")
    clean_flat = _validate_bill_amount(body.flat_fee, field_name="flat_fee", allow_zero=True) or "$0.00"
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO billing_automation_settings "
            "(id, auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "auto_late_fees_enabled = EXCLUDED.auto_late_fees_enabled, "
            "grace_days = EXCLUDED.grace_days, "
            "flat_fee = EXCLUDED.flat_fee, "
            "percent_fee = EXCLUDED.percent_fee, "
            "delinquency_notice_days = EXCLUDED.delinquency_notice_days, "
            "send_emails = EXCLUDED.send_emails, "
            "updated_at = now()",
            (
                body.auto_late_fees_enabled,
                body.grace_days,
                clean_flat,
                body.percent_fee,
                body.delinquency_notice_days,
                body.send_emails,
            ),
        )
    record_audit(user["username"], "billing.automation_updated", "billing_automation", "1", "Updated billing automation settings")
    return {**body.model_dump(), "flat_fee": clean_flat}


def run_daily_late_fees_and_delinquency(request: Request | None = None) -> dict:
    """Apply configured automatic late fees and send delinquency notices for overdue bills."""
    from datetime import date, timedelta
    from ..integrations import send_direct_email

    if is_demo_mode():
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
    enabled_bill_types: set[str] = set()
    if is_module_enabled("utilities"):
        enabled_bill_types.add("utility")
    if is_module_enabled("citations"):
        enabled_bill_types.add("citation")
    if is_module_enabled("licensing") or is_module_enabled("permits"):
        enabled_bill_types.update({"license", "misc"})
    if not enabled_bill_types:
        return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}

    deferred_late_fee_emails: list[tuple[str, str, str]] = []
    pending_delinq_emails: list[tuple[str, str, str, str, str]] = []
    with pool.connection() as conn:
        cfg = conn.execute(
            "SELECT auto_late_fees_enabled, grace_days, flat_fee, percent_fee, delinquency_notice_days, send_emails "
            "FROM billing_automation_settings WHERE id = 1"
        ).fetchone()
        if not cfg or not cfg[0]:
            return {"enabled": False, "late_fees_applied": 0, "delinquency_notices": 0}
        clean_flat = _validate_bill_amount(str(cfg[2] or ""), field_name="flat_fee", allow_zero=True)
        flat_cents = _parse_cents(clean_flat)
        pct = float(cfg[3] or 0.0)
        grace_days = int(cfg[1] or 0)
        delinq_days = int(cfg[4] or 15)
        send_emails = bool(cfg[5])

        applied, emailed = _apply_late_fees_impl(
            conn,
            flat_cents,
            pct,
            grace_days=grace_days,
            send_emails=send_emails,
            actor="system",
            request=request,
            allowed_bill_types=enabled_bill_types,
            deferred_emails=deferred_late_fee_emails,
        )

        if send_emails:
            today_str = date.today().isoformat()
            delinq_cutoff = (date.today() - timedelta(days=max(1, delinq_days))).isoformat()
            with conn.transaction():
                overdue = conn.execute(
                    sql.SQL(
                        "SELECT {} FROM municipal_bills "
                        "WHERE payment_status IN ('unpaid', 'partial') AND due_date ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}$' AND due_date < %s "
                        "AND bill_type = ANY(%s) "
                        "AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <> %s "
                        "FOR UPDATE SKIP LOCKED"
                    ).format(sql.SQL(_BILL_COLS)),
                    (delinq_cutoff, sorted(enabled_bill_types), today_str),
                ).fetchall()
                for r in overdue:
                    meta = dict(r[24]) if len(r) > 24 and isinstance(r[24], dict) else {}
                    if meta.get("last_delinquency_notice_date") == today_str:
                        continue
                    if not (r[5] and "@" in r[5]):
                        continue
                    meta["last_delinquency_notice_date"] = today_str
                    claimed = conn.execute(
                        "UPDATE municipal_bills SET statement_meta = %s::jsonb, updated_at = now() "
                        "WHERE id = %s AND COALESCE(statement_meta->>'last_delinquency_notice_date', '') <> %s "
                        "RETURNING id",
                        (json.dumps(meta), r[0], today_str),
                    ).fetchone()
                    if claimed:
                        pending_delinq_emails.append((r[5], r[1], r[4], r[9], r[8]))
    for recipient, subj, body_txt in deferred_late_fee_emails:
        send_direct_email([recipient], subj, body_txt, link_path="/#pay", request=request)
    delinq_sent = 0
    for recipient, ref_num, payer_name, orig_due, amt_due in pending_delinq_emails:
        send_direct_email(
            [recipient],
            f"[DocketHall] Delinquency Notice — {ref_num}",
            f"Hello {payer_name or 'Resident'},\n\nStatement {ref_num} (due {orig_due}) remains unpaid/partial. Current amount due: {amt_due}. Please remit payment promptly.",
            link_path="/#pay",
            request=request,
        )
        delinq_sent += 1
    return {"enabled": True, "late_fees_applied": applied, "late_fee_emails": emailed, "delinquency_notices": delinq_sent}


class RecordPaymentIn(BaseModel):
    payment_amount: str = Field(..., max_length=32)
    payment_method: str = Field(default="check", max_length=64)
    payment_ref: str = Field(default="", max_length=128)


class RefundIn(BaseModel):
    refund_amount: str = Field(..., max_length=32)
    refund_method: str = Field(default="check", max_length=64)
    refund_ref: str = Field(default="", max_length=128)
    reason: str = Field(default="", max_length=500)


@router.get("/bills/{bill_id}/transactions")
def list_bill_transactions(bill_id: int, user: dict = Depends(_require_billing_staff)):
    with pool.connection() as conn:
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, brow[0])
        rows = conn.execute(
            "SELECT id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by, created_at "
            "FROM bill_transactions WHERE bill_id = %s ORDER BY id DESC",
            (bill_id,),
        ).fetchall()
    return [
        {
            "id": r[0],
            "kind": r[1],
            "amount": f"${r[2] / 100:.2f}",
            "amount_cents": r[2],
            "payment_method": r[3],
            "payment_ref": r[4],
            "reason": r[5],
            "recorded_by": r[6],
            "created_at": r[7].isoformat() if r[7] else None,
        }
        for r in rows
    ]


def apply_bill_payment(
    conn,
    bill_id: int,
    pay_cents: int,
    method: str,
    payment_ref: str,
    actor_username: str,
    *,
    notes: str = "",
):
    """Record a bill payment with partial-payment status, ledger transaction, utility sync, and audit."""
    r = conn.execute(
        sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
        (bill_id,),
    ).fetchone()
    if not r:
        return None
    cur_status = (r[10] or "").strip().lower()
    if cur_status in ("paid", "waived", "rolled_over", "certified_to_tax"):
        raise HTTPException(status_code=409, detail=f"Cannot record payment on a {cur_status} bill")
    due_cents = _parse_cents(r[8])
    prev_paid = _parse_cents(r[19] if len(r) > 19 else "")
    new_paid = prev_paid + pay_cents
    next_status = "paid" if (due_cents > 0 and new_paid >= due_cents) else "partial"
    row = conn.execute(
        sql.SQL(
            "UPDATE municipal_bills SET "
            "amount_paid = %s, payment_method = %s, payment_ref = %s, "
            "payment_status = %s, "
            "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) ELSE paid_at END, "
            "notes = COALESCE(NULLIF(%s, ''), notes), "
            "updated_at = now() WHERE id = %s RETURNING {}"
        ).format(sql.SQL(_BILL_COLS)),
        (
            f"${new_paid / 100:.2f}",
            method,
            payment_ref,
            next_status,
            next_status,
            notes,
            bill_id,
        ),
    ).fetchone()
    conn.execute(
        "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, recorded_by) "
        "VALUES (%s, 'payment', %s, %s, %s, %s)",
        (bill_id, pay_cents, method, payment_ref, actor_username),
    )
    if row[2] == "utility" and row[3]:
        from ..utilities import sync_utility_account_balance
        sync_utility_account_balance(conn, row[3])
    record_audit(actor_username, "bill.payment_recorded", "municipal_bills", str(bill_id), f"{row[1]}: +${pay_cents / 100:.2f} via {method}", conn=conn)
    return row


@router.post("/bills/{bill_id}/record-payment")
def record_partial_or_full_payment(
    bill_id: int,
    body: RecordPaymentIn,
    user: dict = Depends(_require_billing_staff),
):
    # audit-exempt: _apply_bill_payment calls record_audit()
    clean_pay = _validate_bill_amount(body.payment_amount, field_name="payment_amount", allow_zero=False)
    pay_cents = _parse_cents(clean_pay)
    method = body.payment_method.strip() or "check"
    ref = body.payment_ref.strip()
    with pool.connection() as conn, conn.transaction():
        brow = conn.execute("SELECT bill_type FROM municipal_bills WHERE id = %s", (bill_id,)).fetchone()
        if not brow:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, brow[0])
        row = apply_bill_payment(conn, bill_id, pay_cents, method, ref, user["username"])
        if not row:
            raise HTTPException(status_code=404, detail="Bill not found")
    return _row_to_bill(row, include_private=True)


@router.post("/bills/{bill_id}/refund")
def record_bill_refund(
    bill_id: int,
    body: RefundIn,
    user: dict = Depends(_require_billing_staff),
):
    clean_refund = _validate_bill_amount(body.refund_amount, field_name="refund_amount", allow_zero=False)
    refund_cents = _parse_cents(clean_refund)
    method = body.refund_method.strip() or "check"
    ref = body.refund_ref.strip()
    reason = body.reason.strip()
    with pool.connection() as conn, conn.transaction():
        r = conn.execute(
            sql.SQL("SELECT {} FROM municipal_bills WHERE id = %s FOR UPDATE").format(sql.SQL(_BILL_COLS)),
            (bill_id,),
        ).fetchone()
        if not r:
            raise HTTPException(status_code=404, detail="Bill not found")
        _require_bill_type_permission(user, r[2])
        cur_status = (r[10] or "").strip().lower()
        if cur_status == "certified_to_tax":
            raise HTTPException(status_code=409, detail="Cannot refund a bill certified to county property taxes")
        if cur_status == "rolled_over":
            raise HTTPException(status_code=409, detail="Cannot refund a rolled-over bill")
        due_cents = _parse_cents(r[8])
        prev_paid = _parse_cents(r[19] if len(r) > 19 else "")
        if prev_paid <= 0:
            raise HTTPException(status_code=400, detail="No recorded payments to refund")
        if refund_cents > prev_paid:
            raise HTTPException(status_code=400, detail="Refund amount exceeds amount paid")
        new_paid = prev_paid - refund_cents
        if new_paid == 0:
            next_status = "refunded"
        elif due_cents > 0 and new_paid >= due_cents:
            next_status = "paid"
        else:
            next_status = "partial"
        row = conn.execute(
            sql.SQL(
                "UPDATE municipal_bills SET "
                "amount_paid = %s, payment_status = %s, "
                "paid_at = CASE WHEN %s = 'paid' THEN paid_at ELSE NULL END, "
                "updated_at = now() WHERE id = %s RETURNING {}"
            ).format(sql.SQL(_BILL_COLS)),
            (
                f"${new_paid / 100:.2f}",
                next_status,
                next_status,
                bill_id,
            ),
        ).fetchone()
        conn.execute(
            "INSERT INTO bill_transactions (bill_id, kind, amount_cents, payment_method, payment_ref, reason, recorded_by) "
            "VALUES (%s, 'refund', %s, %s, %s, %s, %s)",
            (bill_id, refund_cents, method, ref, reason, user["username"]),
        )
        if row[2] == "utility" and row[3]:
            from ..utilities import sync_utility_account_balance
            sync_utility_account_balance(conn, row[3])
    record_audit(user["username"], "bill.refund_recorded", "municipal_bills", str(bill_id), f"{row[1]}: -${refund_cents / 100:.2f} via {method} ({reason or 'refund'})")
    return _row_to_bill(row, include_private=True)


class ContestCitationIn(BaseModel):
    reference_number: str = Field(..., max_length=64)
    reason: str = Field(default="", max_length=2000)


@router.post("/public/bills/contest", dependencies=[Depends(require_public_card_enabled("citations"))])
def contest_public_citation(body: ContestCitationIn, request: Request):
    ref = body.reference_number.strip().upper()
    reason = body.reason.strip()
    if not ref or not reason:
        raise HTTPException(status_code=400, detail="Reference number and reason are required")
    with pool.connection() as conn:
        row = conn.execute(
            sql.SQL(
                "UPDATE municipal_bills SET dispute_status = 'contested', dispute_notes = %s, updated_at = now() "
                "WHERE UPPER(reference_number) = %s AND bill_type = 'citation' AND payment_status = 'unpaid' "
                "  AND COALESCE(dispute_status, '') = '' "
                "RETURNING {}"
            ).format(sql.SQL(_BILL_COLS)),
            (reason, ref),
        ).fetchone()
        if not row:
            already = conn.execute(
                "SELECT 1 FROM municipal_bills "
                "WHERE UPPER(reference_number) = %s AND bill_type = 'citation' AND COALESCE(dispute_status, '') <> ''",
                (ref,),
            ).fetchone()
            if already:
                raise HTTPException(status_code=409, detail="Citation has already been contested")
            raise HTTPException(status_code=404, detail="Unpaid citation not found")
    from ..integrations import send_notification_email
    send_notification_email(
        "citations_contested",
        f"[DocketHall] Citation Contested: {ref}",
        f"Citation {ref} was contested online.\nReason: {reason}",
        link_path="/app#citations-manage",
        request=request,
    )
    return _row_to_bill(row, include_private=False)


