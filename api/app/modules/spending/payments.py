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

"""The checks that the city wrote, compared with its claims. Nothing is paid here, and no books are kept."""
from __future__ import annotations

from collections import Counter
from itertools import pairwise

from fastapi import APIRouter, Depends, File, Query, UploadFile

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...db.rows import Conn, Row
from ...storage import read_upload
from ...storage.file_types import CLAIMS_REPORT
from ...text.words import counted
from ...values.dates import day_text
from ...values.money import format_cents
from . import payment_queries as queries
from .answers import ChecksComparedOut, ReportImportOut
from .payments_register import HEADING, read_payments
from .report_lines import pages_with

router = APIRouter(prefix="/api/spending", tags=["spending"])

# A longer step is the start of another book of checks, or a month that was not imported.
_LONGEST_STEP = 100


def missing_numbers(checks: list[Row], month: str) -> list[str]:
    """The numbers that were passed over before a check of this month."""
    missing = []
    for before, check in pairwise(checks):
        first, last = before["number"] + 1, check["number"] - 1
        if check["month"] == month and first <= last and last - first < _LONGEST_STEP:
            missing.append(str(first) if first == last else f"{first} to {last}")
    return missing


@router.post("/payments/import", response_model=ReportImportOut)
def import_payments(file: UploadFile = File(...), user: dict = Depends(require_permission("spending.manage"))):
    """All of the register or nothing. It can be imported again, such as after a check was voided."""
    require_not_demo_mode("Importing payments")
    payments = read_payments(pages_with(HEADING, read_upload(file, CLAIMS_REPORT)))
    done: Counter[str] = Counter()
    with pool.connection() as conn, conn.transaction():
        queries.hold_payments(conn)
        for payment in payments:
            done[queries.save_payment(conn, payment, user["username"])] += 1
        total = format_cents(sum(payment.cents for payment in payments))
        record_audit(
            user["username"], "spending.payments_imported", "spending_payments", "",
            f"Imported {counted(len(payments), 'payment')} of {total}: {done['added']} added, {done['changed']} changed", conn=conn,
        )
    days = [payment.day for payment in payments]
    return {
        "added": done["added"], "changed": done["changed"], "unchanged": done["unchanged"], "total": total,
        "first_on": day_text(min(days)), "last_on": day_text(max(days)),
    }


def checks_compared(conn: Conn, month: str) -> dict:
    """The latest month with payments when none is given."""
    months = queries.months(conn)
    month = month or (months[0] if months else "")
    totals = queries.totals(conn, month)
    different = queries.different_checks(conn, month)
    # Before its register is imported, every claim of a month would be here.
    unpaid = queries.unpaid_claims(conn, month) if month in months else []
    without_claim = queries.payments_without_claim(conn, month)
    missing = missing_numbers(queries.check_numbers(conn), month)
    return {
        "months": months, "month": month, "paid": format_cents(totals["paid"]), "claimed": format_cents(totals["claimed"]), "missing": missing,
        "different": [
            {**{name: d[name] for name in ("number", "vendor", "voided", "claims")},
             "paid": format_cents(d["paid_cents"]), "claimed": format_cents(d["claimed_cents"])}
            for d in different
        ],
        "unpaid": [
            {**{name: c[name] for name in ("id", "number", "vendor", "check_number")},
             "claimed_on": day_text(c["claimed_on"]), "amount": format_cents(c["amount_cents"])}
            for c in unpaid
        ],
        "without_claim": [
            {**{name: p[name] for name in ("id", "number", "vendor", "description")},
             "paid_on": day_text(p["paid_on"]), "amount": format_cents(p["amount_cents"])}
            for p in without_claim
        ],
    }


@router.get("/payments/compared", response_model=ChecksComparedOut)
def compare_checks(
    month: str = Query("", pattern=r"^(\d{4}-(0[1-9]|1[0-2]))?$"), _: dict = Depends(require_permission("spending.view", "spending.manage")),
):
    with pool.connection() as conn:
        return checks_compared(conn, month)
