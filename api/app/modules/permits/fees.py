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
from collections import Counter
import re
from fastapi import HTTPException
from typing import Any

from ...money import exact, format_cents, money_text, parse_plain_cents, require_plain_amount, round_dollars
from .activity import log_activity
from .schema import DEFAULT_VALUATION_BRACKETS, FINISHED_PERMIT_STATUSES, UNPAYABLE_PERMIT_STATUSES
from ...rows import Conn, Row
from ...words import in_sentence, words_for

def normalize_valuation_brackets(raw: Any) -> list[dict]:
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


def check_bracket_order(limits: list[float | None]) -> None:
    """Refuse brackets that do not go from the lowest maximum to the highest, with the open-ended one last."""
    for number, (before, limit) in enumerate(zip(limits, limits[1:], strict=False), start=2):
        if before is None or (limit is not None and limit <= before):
            shown = "no maximum" if before is None else f"a maximum of ${before:,.0f}"
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Bracket {number} must have a higher Max Valuation than bracket {number - 1}, which has {shown}. "
                    "List the brackets from the lowest to the highest, with the open-ended one last."
                ),
            )


def compute_valuation_fee(val: float, brackets: list[dict]) -> float:
    """Compute base building permit fee from valuation using configured brackets."""
    normalized = normalize_valuation_brackets(brackets)
    chosen = normalized[-1]
    for b in normalized:
        if b["max_valuation"] is None or val <= b["max_valuation"]:
            chosen = b
            break
    units = max(exact(0), exact(val) - exact(chosen["excess_over"])) / exact(chosen["unit_size"])
    if chosen.get("round_up_fraction"):
        units = exact(math.ceil(units))
    return round_dollars(exact(chosen["base_fee"]) + units * exact(chosen["rate_per_unit"]))


PLAN_REVIEW_PCT = 65.0


def plan_review_share(base_fee: float, percent: float) -> float:
    return round_dollars(exact(base_fee) * exact(max(0.0, percent)) / 100)


def add_calculated_fees(
    conn: Conn, permit_id: int, base_fee: float, plan_review_fee: float, basis: str, percent: float, username: str
) -> None:
    """The ledger lines of a calculated fee. `remove_superseded_fees` finds them by these descriptions."""
    conn.execute(
        "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, recorded_by) "
        "VALUES (%s, 'fee', 'base_permit', %s, %s, %s)",
        (permit_id, f"Calculated Permit Fee ({basis})", int(round(base_fee * 100)), username),
    )
    if plan_review_fee > 0:
        conn.execute(
            "INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, recorded_by) "
            "VALUES (%s, 'fee', %s, %s, %s)",
            (permit_id, f"Plan Review Fee ({percent:.0f}%)", int(round(plan_review_fee * 100)), username),
        )


def permit_payment_received(conn: Conn, permit_id: int) -> bool:
    """True once any money has been recorded for the permit."""
    return bool(
        conn.execute(
            "SELECT 1 FROM permit_fee_entries WHERE permit_id = %s AND entry_type IN ('payment', 'refund', 'escrow_deposit') LIMIT 1",
            (permit_id,),
        ).fetchone()
    )


def remove_quoted_fee_entry(conn: Conn, permit_id: int) -> None:
    """Take out the quoted fee line before the permit type's own fees are added. Money paid toward it stays."""
    conn.execute(
        "DELETE FROM permit_fee_entries WHERE permit_id = %s AND entry_type = 'fee' AND description = %s",
        (permit_id, QUOTED_FEE_DESCRIPTION),
    )


def _sum_ledger(entries) -> Counter[str]:
    """Cents by entry type. A waived fee line also counts as a waiver."""
    totals: Counter[str] = Counter()
    for item in entries:
        etype = item["entry_type"] or ""
        amt = int(item["amount_cents"] or 0)
        totals[etype] += amt
        if etype == "fee" and (item["status"] or "") == "waived":
            totals["waiver"] += amt
    return totals


def owed_on_fee_line(entries, line, balance_cents: int) -> int:
    """Cents still owed on one fee line: what was not paid toward it, and never more than the permit's balance."""
    paid = sum(int(e["amount_cents"] or 0) for e in entries if e["paid_fee_id"] == line["id"])
    return max(0, min(balance_cents, int(line["amount_cents"]) - paid))


def set_status_without_ledger(conn: Conn, permit_id: int, status: str) -> None:
    """Write the payment status of a permit that has no fee lines. With any, `sync_permit_fee_totals` reads it from them."""
    conn.execute("UPDATE permits SET payment_status = %s, updated_at = now() WHERE id = %s", (status, permit_id))


def reopen_paid_fees(conn: Conn, permit_id: int) -> None:
    """Mark fees unpaid after a waiver or lowered fee is taken back, except those whose own payments cover them.

    Syncing the totals marks them paid again if nothing is owed.
    """
    conn.execute(
        "UPDATE permit_fee_entries f SET status = 'unpaid', paid_at = NULL "
        "WHERE f.permit_id = %s AND f.entry_type = 'fee' AND f.status = 'paid' AND f.amount_cents > "
        "(SELECT COALESCE(SUM(p.amount_cents), 0) FROM permit_fee_entries p WHERE p.paid_fee_id = f.id)",
        (permit_id,),
    )


def compute_permit_ledger_cents(entries) -> dict[str, int]:
    """Compute permit fee, adjustment, waiver, payment, refund, and escrow totals in integer cents.

    Each entry is a dict or a database row with entry_type, amount_cents and status. Money received is
    only what payment entries record.
    """
    totals = _sum_ledger(entries)
    refunds = totals["refund"]
    escrow_dep, escrow_ref = totals["escrow_deposit"], totals["escrow_refund"]

    fees_assessed = max(0, totals["fee"] + totals["adjustment"])
    waivers = min(totals["waiver"], fees_assessed)  # a fee lowered since cannot have more than all of it waived
    net_payments = max(0, totals["payment"] - refunds)
    balance_due = max(0, fees_assessed - waivers - net_payments)
    return {
        "fees_assessed_cents": fees_assessed,
        "waivers_cents": waivers,
        "payments_cents": net_payments,
        "refunds_cents": refunds,
        "balance_due_cents": balance_due,
        "overpaid_cents": max(0, net_payments - (fees_assessed - waivers)),
        "escrow_deposited_cents": escrow_dep,
        "escrow_refunded_cents": escrow_ref,
        "escrow_held_cents": max(0, escrow_dep - escrow_ref),
    }


def asked_for(summary: dict[str, int], status: str) -> dict[str, int]:
    """The totals of a permit with this status. What is left on a draft or on a denied or revoked permit is not asked for."""
    dropped = summary["balance_due_cents"] if status in UNPAYABLE_PERMIT_STATUSES else 0
    return {**summary, "balance_due_cents": summary["balance_due_cents"] - dropped, "not_collected_cents": dropped}


def with_quoted_fee(entries: list, fee_amount: str, payment_status: str) -> list:
    """Add the fee held only in `permits.fee_amount` when the ledger has no fee entry yet."""
    if any(e["entry_type"] == "fee" for e in entries):
        return entries
    cents = quoted_fee_cents(fee_amount)
    if cents <= 0:
        return entries
    status = "waived" if payment_status == "waived" else "unpaid"
    return [*entries, {"entry_type": "fee", "amount_cents": cents, "status": status}]


def permit_fee_totals(permit: Row | dict, entries: list) -> dict[str, int]:
    """What a permit charges, received and still asks for. Every screen, report and email uses this.

    `permit` has its status, fee_amount and payment_status, and `entries` its ledger. A draft is not charged anything yet.
    So whoever has a balance here can pay it: a permit that takes no payment has none.
    """
    is_draft = permit["status"] == "draft"
    charged = entries if is_draft else with_quoted_fee(entries, permit["fee_amount"], permit["payment_status"])
    return asked_for(compute_permit_ledger_cents(charged), permit["status"])


def payment_text(permit: Row | dict, summary: dict[str, int], fee_on_bill: dict | None = None) -> str:
    """Whether the permit is paid, in the words of every page and paper. `payment_status` stays "unpaid" until nothing is owed.

    A renewal that is charged on a bill of its own (`renewal_bills.py`) is as that bill says, unless it has fees itself.
    """
    if fee_on_bill and not summary["fees_assessed_cents"]:
        return f"{words_for('bill_status', fee_on_bill['payment_status'])}, on a bill"
    if permit["payment_status"] == "refunded":
        return "Refunded"
    received = summary["payments_cents"] + summary["escrow_deposited_cents"] > 0
    if summary["balance_due_cents"] + summary["escrow_due_cents"] > 0:
        return words_for("bill_status", "partial" if received else "unpaid")
    if permit["status"] == "draft" and not received:
        return "Nothing is due before you apply"
    if summary["not_collected_cents"]:
        return f"{words_for('bill_status', 'partial')}, the rest is not collected" if received else "Not collected"
    if received or permit["payment_status"] == "paid":
        return "Paid"
    if summary["waivers_cents"] or permit["payment_status"] == "waived":
        return "Waived"
    return "Nothing due" if permit["fee_amount"].strip() else "No fee recorded"


def fee_totals_by_permit(conn: Conn, permits: list[Row]) -> dict[int, dict[str, int]]:
    """`permit_fee_totals` of each of these permits, by ID."""
    entries: dict[int, list] = {p["id"]: [] for p in permits}
    for entry in conn.execute(
        "SELECT permit_id, entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = ANY(%s)",
        (list(entries),),
    ).fetchall():
        entries[entry["permit_id"]].append(entry)
    return {p["id"]: permit_fee_totals(p, entries[p["id"]]) for p in permits}


# The spaces before it are left for the reader of the amount: a pattern that starts with them is slow on a long run of spaces.
_PER_YEAR_RE = re.compile(r"(/\s*(yr|year)|per year|annually)$", re.IGNORECASE)


def quoted_fee_for_submission(listed_fee: str) -> str:
    """The listed fee, or "" when staff must work the fee out."""
    return "" if _listed_cents(listed_fee) is None else (listed_fee or "").strip()


def require_listed_fee(text: str, field: str) -> None:
    """Refuse a fee for a permit item that is not one amount, once or each year. The item's fee note takes words."""
    require_plain_amount(_PER_YEAR_RE.sub("", text.strip()), field)


def listed_fee_words(fee: str, note: str) -> str:
    """What the public reads about the price of a permit item."""
    return " · ".join(part for part in (money_text(fee), note.strip()) if part)


def _listed_cents(text: str | None) -> int | None:
    return parse_plain_cents(_PER_YEAR_RE.sub("", (text or "").strip()))


def quoted_fee_cents(text: str | None) -> int:
    """The cents of a fee quoted on a permit; 0 when the text describes a fee instead of naming one amount."""
    return _listed_cents(text) or 0


QUOTED_FEE_DESCRIPTION = "Assessed permit fee"


def ensure_quoted_fee_entry(conn: Conn, permit_id: int, recorded_by: str) -> bool:
    """Move a quoted `permits.fee_amount` into the ledger before any payment, waiver, or escrow entry.

    Totals are recomputed from the ledger, so without this row the quoted fee would become $0.00.
    """
    row = conn.execute(
        "SELECT fee_amount, payment_status, "
        "EXISTS (SELECT 1 FROM permit_fee_entries e WHERE e.permit_id = permits.id AND e.entry_type = 'fee') AS has_fee_entry "
        "FROM permits WHERE id = %s",
        (permit_id,),
    ).fetchone()
    if not row or row["has_fee_entry"]:
        return False
    cents = quoted_fee_cents(row["fee_amount"])
    if cents <= 0:
        return False
    status = "waived" if row["payment_status"] == "waived" else "unpaid"
    conn.execute(
        "INSERT INTO permit_fee_entries "
        "(permit_id, entry_type, category, description, amount_cents, status, recorded_by) "
        "VALUES (%s, 'fee', 'base_permit', %s, %s, %s, %s)",
        (permit_id, QUOTED_FEE_DESCRIPTION, cents, status, recorded_by),
    )
    return True


def override_assessed_fee(conn: Conn, permit_id: int, status: str, new_fee: str, username: str) -> bool:
    """Make `new_fee` the assessed total of a permit that already has fee entries.

    The difference is recorded as an adjustment, so the original entries stay in the history. Returns
    False when there are no fee entries: the quoted `permits.fee_amount` is then the only record.
    """
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status, category FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    if not any(r["entry_type"] == "fee" for r in rows):
        return False
    target = quoted_fee_cents(new_fee)
    assessed = compute_permit_ledger_cents(rows)["fees_assessed_cents"]
    if target == assessed:
        return True
    if (status or "").strip().lower() in FINISHED_PERMIT_STATUSES:
        raise HTTPException(status_code=409, detail=f"Cannot change the fee on a {in_sentence('permit_status', status)} permit")
    # The state surcharge and plan check fees are reported separately, so the city's share cannot go below zero.
    fixed = sum(int(r["amount_cents"] or 0) for r in rows if r["entry_type"] == "fee" and r["category"] in ("state_surcharge", "plan_check"))
    if target <= 0 or target < fixed:
        least = f" of at least {format_cents(fixed)}" if fixed else ""
        raise HTTPException(
            status_code=400,
            detail=f"Enter a fee amount{least}. To charge nothing, waive the fees under Fees & Escrow.",
        )
    conn.execute(
        "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, recorded_by) "
        "VALUES (%s, 'adjustment', 'other', %s, %s, %s)",
        (permit_id, f"Assessed fee changed from {format_cents(assessed)} to {format_cents(target)}", target - assessed, username),
    )
    sync_permit_fee_totals(conn, permit_id)
    return True


def sync_permit_fee_totals(conn: Conn, permit_id: int) -> None:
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
            (format_cents(fees), pay_status, permit_id),
        )
    else:
        conn.execute(
            "UPDATE permits SET fee_amount = '$0.00', payment_status = 'unpaid', updated_at = now() WHERE id = %s",
            (permit_id,),
        )


def remove_superseded_fees(conn: Conn, permit_id: int, username: str) -> list[Row]:
    """Remove, and give back, the fee lines a new calculation stands in for: the upfront base fee and earlier calculations.

    Waived lines, the state surcharge, and fees staff entered by hand are kept. Money already received
    stays in the ledger as payments, so only the difference is billed.
    """
    removed = conn.execute(
        "DELETE FROM permit_fee_entries e USING permits p "
        "WHERE p.id = e.permit_id AND p.id = %s AND e.entry_type = 'fee' AND e.status <> 'waived' AND ("
        " (e.category = 'base_permit' AND (e.description = p.permit_type_name || ' Base Fee' OR e.description = %s))"
        " OR e.description LIKE 'Calculated Permit Fee (%%' OR e.description LIKE 'Plan Review Fee (%%') "
        "RETURNING e.description, e.amount_cents",
        (permit_id, QUOTED_FEE_DESCRIPTION),
    ).fetchall()
    if removed:
        log_activity(
            conn, permit_id, "Fees Replaced", username,
            "; ".join(f"{r['description']} ({format_cents(r['amount_cents'])})" for r in removed),
        )
    return removed
