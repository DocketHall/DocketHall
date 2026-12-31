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

"""General ledger reconciliation report."""
from collections import Counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from ..values.dates import date_text
from ..values.civic_time import city_timezone
from ..auth.roles import has_permission
from ..answers.csv_utils import Downloaded, csv_download, csv_moment
from ..db import pool
from ..registry.payable import FeeLines, LedgerLine
from ..registry import get_all_registered_modules, is_module_enabled
from .bill_status import billed_cents, owed_cents
from .bills import (
    bill_types_allowed_for,
    parse_bill_types,
    require_bill_type_permission,
    require_billing_staff,
)
from .reconciliation_queries import DETAIL_COLS, ledger_rows
from ..values.money import format_cents
from .models import ReconciliationOut
from ..text.words import words_for, counted

router = APIRouter()


def _fees_requested(user: dict, req_types: list[str]) -> tuple[list[FeeLines], list[str]]:
    """The modules' own fees to include, and the requested types that are bills."""
    chosen: list[FeeLines] = []
    kinds: set[str] = set()
    for module in get_all_registered_modules():
        fees = module.billing.fee_lines
        if not fees:
            continue
        kinds.add(fees.bill_type)
        allowed = is_module_enabled(module.id) and (
            has_permission(user, "billing.manage") or has_permission(user, fees.permission)
        )
        if fees.bill_type in req_types and not allowed:
            raise HTTPException(status_code=403, detail=f"Insufficient permissions for {fees.bill_type} reconciliation")
        if allowed and (not req_types or fees.bill_type in req_types):
            chosen.append(fees)
    return chosen, [t for t in req_types if t not in kinds]


def _bill_lines(
    allowed_bills: set[str], req_bills: list[str], clean_from: str, clean_to: str, payment_status: str, totals: bool
) -> list[LedgerLine]:
    with pool.connection() as conn:
        rows = ledger_rows(
            conn, allowed_bills, only=req_bills, date_from=clean_from, date_to=clean_to, payment_status=payment_status, totals=totals
        )
    return [
        LedgerLine(
            bill_type=r["bill_type"],
            gl_account_code=r["gl_account_code"] or "",
            payment_status=r["payment_status"],
            billed_cents=billed_cents(r),
            collected_cents=r["amount_paid_cents"] or 0,
            outstanding_cents=owed_cents(r),
            **({"reference_number": "", "count": r["count"]} if totals
               else {"paid_at": r["paid_at"], **{c: r[c] or "" for c in DETAIL_COLS}}),
        )
        for r in rows
    ]


def _query_reconciliation_rows(
    date_from: str = "",
    date_to: str = "",
    bill_type: str = "",
    payment_status: str = "",
    *,
    user: dict,
    totals: bool = False,
) -> list[LedgerLine]:
    """Every matching bill and fee. With `totals`, equal bills are one line with their `count`."""
    clean_from = date_text(date_from, "Invalid date_from: expected YYYY-MM-DD")
    clean_to = date_text(date_to, "Invalid date_to: expected YYYY-MM-DD")
    req_types = parse_bill_types(bill_type)
    allowed_bills = bill_types_allowed_for(user)
    fees_requested, req_bills = _fees_requested(user, req_types)
    for req_type in req_bills:
        require_bill_type_permission(user, req_type)

    status = payment_status.strip()
    items: list[LedgerLine] = []
    if (req_bills or not req_types) and allowed_bills:
        items += _bill_lines(allowed_bills, req_bills, clean_from, clean_to, status, totals)
    for fees in fees_requested:
        with pool.connection() as conn:
            items += fees.lines(conn, clean_from, clean_to, status)
    return items


@router.get("/reconciliation", response_model=ReconciliationOut, response_model_exclude_unset=True)
def get_gl_reconciliation(
    date_from: Annotated[str, Query(max_length=32)] = "",
    date_to: Annotated[str, Query(max_length=32)] = "",
    bill_type: Annotated[str, Query(max_length=64)] = "",
    payment_status: Annotated[str, Query(max_length=64)] = "",
    user: dict = Depends(require_billing_staff),
):
    """Summarize billed and collected totals grouped by GL account code."""
    items = _query_reconciliation_rows(date_from, date_to, bill_type, payment_status, user=user, totals=True)
    groups: dict[str, Counter[str]] = {}
    for line in items:
        group = groups.setdefault(line.gl_account_code.strip() or "(Unassigned)", Counter())
        group["count"] += line.count
        group["billed"] += line.billed_cents * line.count
        group["collected"] += line.collected_cents * line.count
        group["outstanding"] += line.outstanding_cents * line.count
    summary = [
        {
            "gl_account_code": code,
            "count": group["count"],
            "billed": format_cents(group["billed"]),
            "collected": format_cents(group["collected"]),
            "outstanding": format_cents(group["outstanding"]),
        }
        for code, group in sorted(groups.items())
    ]
    return {"summary": summary, "total_rows": sum(group["count"] for group in groups.values())}


@router.get("/reconciliation.csv", response_class=Response)
def export_gl_reconciliation_csv(
    date_from: Annotated[str, Query(max_length=32)] = "",
    date_to: Annotated[str, Query(max_length=32)] = "",
    bill_type: Annotated[str, Query(max_length=64)] = "",
    payment_status: Annotated[str, Query(max_length=64)] = "",
    user: dict = Depends(require_billing_staff),
):
    """Export accounting reconciliation batch CSV with GL account codes."""

    items = _query_reconciliation_rows(date_from, date_to, bill_type, payment_status, user=user)
    zone = city_timezone()
    lines: list[list] = [[
        "Reference #", "Bill Type", "GL Account Code", "Account #",
        "Payer Name", "Service Address", "Description",
        "Total Billed", "Collected", "Outstanding", "Payment Status",
        "Paid At", "Payment Method", "Payment Ref",
    ]]
    for line in items:
        lines.append([
            line.reference_number, words_for("bill_type", line.bill_type), line.gl_account_code, line.account_number,
            line.payer_name, line.service_address, line.description,
            format_cents(line.billed_cents), format_cents(line.collected_cents), format_cents(line.outstanding_cents),
            words_for("payment_status", line.payment_status),
            csv_moment(line.paid_at, zone), words_for("payment_method", line.payment_method), line.payment_ref,
        ])
    return csv_download("dockethall-gl-reconciliation.csv", lines, log=Downloaded(
        user["username"], "payments.reconciliation_export", "municipal_bills", "", f"Exported {counted(len(items), 'reconciliation row')} as CSV",
    ))
