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

"""Permit fees: valuation brackets, the ledger and assessed totals."""
import math
import re
from fastapi import HTTPException
from typing import Any

from ..money import parse_fee_cents
from .schema import DEFAULT_VALUATION_BRACKETS

def _normalize_valuation_brackets(raw: Any) -> list[dict]:
    """Normalize and sort configurable valuation fee brackets, falling back to defaults when empty."""
    if not isinstance(raw, list) or len(raw) == 0:
        return [dict(b) for b in DEFAULT_VALUATION_BRACKETS]
    cleaned: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        max_val = item.get("max_valuation")
        max_val_num = float(max_val) if max_val not in (None, "") else None
        unit_size = max(1.0, float(item.get("unit_size") or 1000.0))
        cleaned.append({
            "max_valuation": max_val_num,
            "base_fee": round(max(0.0, float(item.get("base_fee") or 0.0)), 2),
            "excess_over": max(0.0, float(item.get("excess_over") or 0.0)),
            "rate_per_unit": round(max(0.0, float(item.get("rate_per_unit") or 0.0)), 4),
            "unit_size": unit_size,
            "round_up_fraction": bool(item.get("round_up_fraction", False)),
        })
    if not cleaned:
        return [dict(b) for b in DEFAULT_VALUATION_BRACKETS]
    cleaned.sort(key=lambda b: (b["max_valuation"] is None, b["max_valuation"] or 0.0))
    return cleaned


def _compute_valuation_fee(val: float, brackets: list[dict]) -> float:
    """Compute base building permit fee from valuation using configured brackets."""
    normalized = _normalize_valuation_brackets(brackets)
    chosen = normalized[-1]
    for b in normalized:
        if b["max_valuation"] is None or val <= b["max_valuation"]:
            chosen = b
            break
    excess = max(0.0, val - chosen["excess_over"])
    units = (
        math.ceil(excess / chosen["unit_size"])
        if chosen.get("round_up_fraction")
        else (excess / chosen["unit_size"])
    )
    return round(chosen["base_fee"] + units * chosen["rate_per_unit"], 2)


def _permit_payment_received(conn, permit: dict) -> bool:
    """True once any money has been recorded for the permit."""
    if permit.get("payment_status") == "paid":
        return True
    return bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s "
            "AND (entry_type IN ('payment', 'refund', 'escrow_deposit') OR (entry_type = 'fee' AND status = 'paid')) LIMIT 1",
            (permit["id"],),
        ).fetchone()
    )


def _carry_draft_payment(conn, permit_id: int, recorded_by: str, *, replaces_quote: bool) -> bool:
    """Keep money recorded on a draft when it is submitted, so the applicant is billed only the difference.

    `replaces_quote` is set when the permit type's own fees are about to be added in place of the quote.
    """
    paid = conn.execute("SELECT 1 FROM permits WHERE id = %s AND payment_status = 'paid'", (permit_id,)).fetchone()
    added = bool(paid) and _ensure_quoted_fee_entry(conn, permit_id, recorded_by)
    if replaces_quote:
        conn.execute(
            "DELETE FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' AND description = %s",
            (permit_id, QUOTED_FEE_DESCRIPTION),
        )
    if added:
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "SELECT id, 'Payment Carried Over', %s, 'Marked paid at ' || fee_amount || ' before submission. "
            "Confirm the amount received before issuing.' FROM permits WHERE id = %s",
            (recorded_by, permit_id),
        )
    return added


def _has_payable_fee(permit: dict) -> bool:
    """Return True when the permit is unpaid and has a positive dollar balance."""
    if (permit.get("payment_status") or "unpaid") != "unpaid":
        return False
    summary = permit.get("fee_summary") or {}
    if summary.get("fees_assessed_cents"):
        return int(summary.get("balance_due_cents") or 0) > 0
    return parse_fee_cents(permit.get("fee_amount") or "") > 0


def compute_permit_ledger_cents(entries) -> dict[str, int]:  # noqa: C901
    """Compute permit fee, adjustment, waiver, payment, refund, and escrow totals in integer cents.

    Accepts either dicts (keys: entry_type, amount_cents, status) or 3-tuples
    (entry_type, amount_cents, status).
    """
    fees = 0
    adjustments = 0
    waivers = 0
    payment_rows = 0
    paid_fee_rows = 0
    refunds = 0
    escrow_dep = 0
    escrow_ref = 0
    for item in entries:
        if isinstance(item, dict):
            etype = item.get("entry_type") or ""
            amt = int(item.get("amount_cents") or 0)
            st = item.get("status") or ""
        else:
            etype = item[0] or ""
            amt = int(item[1] or 0)
            st = item[2] or ""
        if etype == "fee":
            fees += amt
            if st == "waived":
                waivers += amt
            elif st == "paid":
                paid_fee_rows += amt
        elif etype == "adjustment":
            adjustments += amt
        elif etype == "waiver":
            waivers += amt
        elif etype == "payment":
            payment_rows += amt
        elif etype == "refund":
            refunds += amt
        elif etype == "escrow_deposit":
            escrow_dep += amt
        elif etype == "escrow_refund":
            escrow_ref += amt

    fees_assessed = max(0, fees + adjustments)
    gross_payments = max(payment_rows, paid_fee_rows)
    net_payments = max(0, gross_payments - refunds)
    balance_due = max(0, fees_assessed - waivers - net_payments)
    return {
        "fees_assessed_cents": fees_assessed,
        "waivers_cents": waivers,
        "payments_cents": net_payments,
        "refunds_cents": refunds,
        "balance_due_cents": balance_due,
        "escrow_deposited_cents": escrow_dep,
        "escrow_refunded_cents": escrow_ref,
        "escrow_held_cents": max(0, escrow_dep - escrow_ref),
    }


def _with_quoted_fee(entries: list[dict], fee_amount: str, payment_status: str) -> list[dict]:
    """Add the fee held only in `permits.fee_amount` when the ledger has no fee entry yet."""
    if any((e.get("entry_type") or "") == "fee" for e in entries):
        return entries
    cents = parse_fee_cents(fee_amount or "")
    if cents <= 0:
        return entries
    status = payment_status if payment_status in ("paid", "waived") else "unpaid"
    return [*entries, {"entry_type": "fee", "amount_cents": cents, "status": status}]


_PLAIN_FEE_RE = re.compile(r"\s*\$?\s*\d[\d,]*(\.\d{1,2})?\s*(/\s*(yr|year)|per year|annually)?\s*", re.IGNORECASE)


def quoted_fee_for_submission(listed_fee: str) -> str:
    """The listed fee when it is one plain amount, or "" when staff must work the fee out.

    Listings such as "$150 + $100/hr" or "Valuation-based: $29.50 to $5,608.75" describe a fee; they are
    not an amount an applicant can be asked to pay.
    """
    text = (listed_fee or "").strip()
    return text if _PLAIN_FEE_RE.fullmatch(text) else ""


QUOTED_FEE_DESCRIPTION = "Assessed permit fee"


def _ensure_quoted_fee_entry(conn, permit_id: int, recorded_by: str) -> bool:
    """Move a quoted `permits.fee_amount` into the ledger before any payment, waiver, or escrow entry.

    Totals are recomputed from the ledger, so without this row the quoted fee would become $0.00.
    """
    row = conn.execute(
        "SELECT fee_amount, payment_status, "
        "EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id AND e.entry_type = 'fee'), "
        "EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id AND e.entry_type = 'payment') "
        "FROM permits WHERE id = %s",
        (permit_id,),
    ).fetchone()
    if not row or row[2]:
        return False
    cents = parse_fee_cents(row[0] or "")
    if cents <= 0:
        return False
    status = row[1] if row[1] in ("paid", "waived") else "unpaid"
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, recorded_by, paid_at) "
        "VALUES (%s, 'fee', 'base_permit', %s, %s, %s, %s, CASE WHEN %s = 'paid' THEN now() ELSE NULL END)",
        (permit_id, QUOTED_FEE_DESCRIPTION, cents, status, recorded_by, status),
    )
    if status == "paid" and not row[3]:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, category, description, amount_cents, status, recorded_by, paid_at) "
            "VALUES (%s, 'payment', 'base_permit', 'Payment for Assessed permit fee', %s, 'paid', %s, now())",
            (permit_id, cents, recorded_by),
        )
    return True


def _override_assessed_fee(conn, permit_id: int, status: str, new_fee: str, username: str) -> bool:
    """Make `new_fee` the assessed total of a permit that already has fee entries.

    The difference is recorded as an adjustment, so the original entries stay in the history. Returns
    False when there are no fee entries: the quoted `permits.fee_amount` is then the only record.
    """
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status, category FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    if not any(r[0] == "fee" for r in rows):
        return False
    target = parse_fee_cents(new_fee)
    assessed = compute_permit_ledger_cents([r[:3] for r in rows])["fees_assessed_cents"]
    if target == assessed:
        return True
    if (status or "").strip().lower() in ("denied", "withdrawn", "expired", "closed"):
        raise HTTPException(status_code=409, detail="Cannot change the fee on a closed, denied, withdrawn, or expired permit")
    # The state surcharge and plan check fees are reported separately, so the city's share cannot go below zero.
    fixed = sum(int(r[1] or 0) for r in rows if r[0] == "fee" and r[3] in ("state_surcharge", "plan_check"))
    if target <= 0 or target < fixed:
        least = f" of at least ${fixed / 100:,.2f}" if fixed else ""
        raise HTTPException(
            status_code=400,
            detail=f"Enter a fee amount{least}. To charge nothing, waive the fees under Fees & Escrow.",
        )
    conn.execute(
        "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, recorded_by) "
        "VALUES (%s, 'adjustment', 'other', %s, %s, %s)",
        (permit_id, f"Assessed fee changed from ${assessed / 100:,.2f} to ${target / 100:,.2f}", target - assessed, username),
    )
    _sync_permit_fee_totals(conn, permit_id)
    return True


def _sync_permit_fee_totals(conn, permit_id: int) -> None:
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    if not rows:
        conn.execute(
            "UPDATE permits SET fee_amount = '$0.00', payment_status = 'unpaid', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
        return
    summary = compute_permit_ledger_cents(rows)
    fees = summary["fees_assessed_cents"]
    waivers = summary["waivers_cents"]
    payments = summary["payments_cents"]
    bal = summary["balance_due_cents"]
    if fees > 0:
        pay_status = "paid" if (bal <= 0 and payments > 0) else ("waived" if (bal <= 0 and waivers > 0) else "unpaid")
        if pay_status == "paid":
            conn.execute(
                "UPDATE permit_fee_entries SET status = 'paid', paid_at = COALESCE(paid_at, now()) "
                "WHERE permit_id = %s AND entry_type = 'fee' AND status = 'unpaid'",
                (permit_id,),
            )
        conn.execute(
            "UPDATE permits SET fee_amount = %s, payment_status = %s, updated_at = now() WHERE id = %s",
            (f"${fees / 100:,.2f}", pay_status, permit_id),
        )
    else:
        conn.execute(
            "UPDATE permits SET fee_amount = '$0.00', payment_status = 'unpaid', updated_at = now() WHERE id = %s",
            (permit_id,),
        )
