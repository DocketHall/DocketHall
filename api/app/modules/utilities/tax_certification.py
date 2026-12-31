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

"""Certifying unpaid balances to the county tax roll."""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from psycopg import sql

from ...ask_first import ask_first
from ...audit import record_audit
from ...payments.carried_debt import certify_open_statements, not_yet_due_cents
from ...auth.config import require_not_demo_mode
from ...civic_time import city_today
from ...csv_utils import Downloaded, csv_download
from ...db import pool
from ...money import format_dollars
from ...pdf.ua import blank, data_table_html, esc, render_pdf_ua
from .common import _ACCOUNT_COLS, _SETTINGS_COLS, require_utilities_staff, row_to_account, row_to_settings
from .rates import late_fee_on
from ...payments.bill_status import IS_OPEN
from ...rows import Conn
from ...pdf.file_names import named_for_title
from ...words import counted


router = APIRouter()

# A row takes about 150 KB of memory to typeset, so a longer roll is printed in parts that each fit.
_ACCOUNTS_PER_PDF = 3000

def _load_certified_roll(conn: Conn, year: int) -> list[dict]:
    """Accounts already certified for `year`, with the amounts sent to the county."""
    rows = conn.execute(
        "SELECT account_id, account_number, parcel_id, service_address, customer_name, account_status, "
        "balance_cents, admin_fee_cents, certified_at FROM utility_tax_certifications WHERE tax_year = %s "
        "ORDER BY parcel_id ASC, service_address ASC, account_number ASC",
        (year,),
    ).fetchall()
    return [
        {
            "account_id": r["account_id"],
            "account_number": r["account_number"],
            "parcel_id": r["parcel_id"],
            "service_address": r["service_address"],
            "customer_name": r["customer_name"],
            "status": r["account_status"],
            "utility_balance": r["balance_cents"] / 100,
            "admin_fee": r["admin_fee_cents"] / 100,
            "total_certified": (r["balance_cents"] + r["admin_fee_cents"]) / 100,
            "tax_certified_year": year,
            "certified_at": r["certified_at"].isoformat(),
        }
        for r in rows
    ]


def _load_tax_roll_for_export(conn: Conn, year: int, roll: str) -> tuple[dict, list[dict], bool]:
    """Rows for the county export: the certified roll once there is one, otherwise the pending accounts."""
    settings, pending, _no_parcel = _load_tax_certification_rows(conn, year)
    certified = _load_certified_roll(conn, year)
    use_certified = roll == "certified" or (roll == "auto" and bool(certified))
    return settings, (certified if use_certified else pending), use_certified


def _load_tax_certification_rows(
    conn: Conn, year: int, *, for_update: bool = False
) -> tuple[dict, list[dict], list[dict]]:
    """The settings, the delinquent accounts not yet certified for `year`, and those among them without a parcel ID.

    Only what is past due is delinquent: charges of bills not yet due are left out of each balance.
    The county bills a parcel, so an account without one cannot be certified. It keeps its balance.
    """
    conn.execute("INSERT INTO utility_billing_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    sr = conn.execute(sql.SQL("SELECT {} FROM utility_billing_settings WHERE id = 1").format(sql.SQL(_SETTINGS_COLS))).fetchone()
    settings = row_to_settings(sr)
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
    items: list[dict] = []
    no_parcel: list[dict] = []
    accounts = [row_to_account(r) for r in rows]
    not_due = not_yet_due_cents(conn, [a["account_number"] for a in accounts], city_today(conn))
    for a in accounts:
        cents = round(a["previous_balance"] * 100) - not_due.get(a["account_number"].upper(), 0)
        if cents <= round(min_bal * 100):
            continue
        bal = cents / 100
        total = round(bal + admin_fee, 2)
        (items if (a["parcel_id"] or "").strip() else no_parcel).append({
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
    return settings, items, no_parcel


@router.get("/tax-certification")
def get_tax_certification_list(
    year: int | None = Query(default=None, ge=2000, le=2100),
    include_certified: bool = False,
    _: dict = Depends(require_utilities_staff),
):
    with pool.connection() as conn:
        yr = year or city_today(conn).year
        settings, items, no_parcel = _load_tax_certification_rows(conn, yr)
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
        "no_parcel": no_parcel,
    }


@router.get("/tax-certification.csv")
def export_tax_certification_csv(
    year: int | None = Query(default=None, ge=2000, le=2100),
    roll: Literal["auto", "pending", "certified"] = "auto",
    user: dict = Depends(require_utilities_staff),
):
    with pool.connection() as conn:
        yr = year or city_today(conn).year
        _settings, items, _certified = _load_tax_roll_for_export(conn, yr, roll)
    lines: list[list] = [["Tax Year", "Parcel ID", "Service Address", "Account Number", "Customer / Owner", "Account Status", "Unpaid Utility Balance", "Admin Fee", "Total Certified to Taxes"]]
    for it in items:
        lines.append([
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
    return csv_download(f"delinquent_utility_tax_roll_{yr}.csv", lines, log=Downloaded(
        user["username"], "utilities.tax_roll_export", "utility_accounts", str(yr), f"Exported the {yr} delinquent utility roll as CSV ({counted(len(items), 'account')})",
    ))


@router.get("/tax-certification.pdf")
def export_tax_certification_pdf(
    year: int | None = Query(default=None, ge=2000, le=2100),
    roll: Literal["auto", "pending", "certified"] = "auto",
    _: dict = Depends(require_utilities_staff),
    part: Annotated[int, Query(ge=1)] = 1,
):
    with pool.connection() as conn:
        yr = year or city_today(conn).year
        settings, items, is_certified = _load_tax_roll_for_export(conn, yr, roll)

    util_name = str(settings.get("utility_name") or "City Municipal Utility")
    county = str(settings.get("tax_cert_county_name") or "County Auditor / Treasurer")
    total_sum = sum(it["total_certified"] for it in items)
    parts = max(1, -(-len(items) // _ACCOUNTS_PER_PDF))
    if part > parts:
        raise HTTPException(status_code=404, detail="The roll has no such part")
    start = (part - 1) * _ACCOUNTS_PER_PDF
    listed = items[start:start + _ACCOUNTS_PER_PDF]
    title = f"Delinquent Utility Assessment Roll ({yr})"
    part_note = ""
    if parts > 1:
        title += f", part {part} of {parts}"
        part_note = (
            f"<p><strong>Part {part} of {parts}: accounts {start + 1:,} to {start + len(listed):,} of {len(items):,}, "
            f"totaling {format_dollars(sum(it['total_certified'] for it in listed))}. The other parts are separate files.</strong></p>"
        )
    rows = [
        [
            it["parcel_id"] or "Not recorded",
            it["service_address"] or "Not recorded",
            it["account_number"],
            it["customer_name"] or "Not recorded",
            format_dollars(it['utility_balance']),
            format_dollars(it['admin_fee']),
            format_dollars(it['total_certified']),
        ]
        for it in listed
    ]
    headers = ["Parcel ID", "Service Address", "Account #", "Customer / Owner", "Balance", "Admin Fee", "Total"]
    body = (
        f'<p style="font-size:13pt;font-weight:bold;margin:0 0 2pt;">{esc(util_name)}</p>'
        f"<h1>Year-End Delinquent Utility Assessment Roll — {'Certified to Property Taxes' if is_certified else 'Pending Certification'} ({yr})</h1>"
        f'<p class="meta">Submitted to: {esc(county)} &middot; Accounts: {len(items)} &middot; Total Assessment: {format_dollars(total_sum)}</p>'
        f"{part_note}"
    )
    if rows:
        body += (
            f"{data_table_html(headers, rows)}"
            '<p style="margin-top:18pt;">I hereby certify that the unpaid utility charges listed above remain delinquent and unpaid and are certified for collection with property taxes.</p>'
            f'<p style="margin-top:24pt;">Signature: {blank("22em", "Signature")} &nbsp;&nbsp;&nbsp;&nbsp; Date: {blank("10em", "Date")}</p>'
            "<p>City Clerk / Utility Billing Officer</p>"
        )
    else:
        body += "<p>No delinquent accounts meet the certification threshold, so there is nothing to certify.</p>"
    pdf_bytes = render_pdf_ua(title, body, margin="0.5in")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": named_for_title(pdf_bytes, f"delinquent_utility_tax_roll_{yr}"),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/tax-certification/certify")
def mark_tax_certification_applied(
    year: int | None = Query(default=None, ge=2000, le=2100),
    user: dict = Depends(require_utilities_staff),
):
    """Certify past-due utility balances to property taxes for `year` and take them off the utility ledger."""
    require_not_demo_mode("Certifying delinquent utility balances to property taxes")
    certified_count = 0
    with pool.connection() as conn, conn.transaction():
        yr = year or city_today(conn).year
        settings, items, no_parcel = _load_tax_certification_rows(conn, yr, for_update=True)

        if items:
            ask_first(
                "certify_tax_roll",
                f"Certify {counted(len(items), 'account')} to {yr} property taxes?",
                because=[
                    f"{format_dollars(sum(it['total_certified'] for it in items))} goes to the county to collect, with the fees, "
                    "and the accounts no longer owe it here.",
                    f"{counted(len(no_parcel), 'more account')} with no parcel ID will be left out." if no_parcel else "",
                    "This cannot be undone here.",
                ],
                button="Certify accounts",
                danger=True,
            )

        def after_due(cents: int) -> str:
            total = Decimal(cents) / 100
            return format_dollars(total + late_fee_on(settings, total))

        for it in items:
            conn.execute(
                "SELECT id FROM municipal_bills "
                "WHERE bill_type = 'utility' AND UPPER(account_number) = UPPER(%s) "
                "AND " + IS_OPEN + " FOR UPDATE",
                (it["account_number"],),
            ).fetchall()
            updated_acct = conn.execute(
                "UPDATE utility_accounts SET tax_certified_year = %s, tax_certified_at = now(), "
                "previous_balance = previous_balance - %s, updated_at = now() "
                "WHERE id = %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id",
                (yr, Decimal(str(it["utility_balance"])), it["account_id"], yr),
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
            certify_open_statements(conn, it["account_number"], city_today(conn), after_due)
            certified_count += 1
    left_out = [it["account_number"] for it in no_parcel]
    record_audit(
        user["username"], "utilities.certify_tax_roll", "tax_year", str(yr),
        f"Certified {counted(certified_count, 'delinquent utility account')} to {yr} property taxes"
        + (f"; left out {len(left_out)} without a parcel ID" if left_out else ""),
    )
    return {"year": yr, "certified_count": certified_count, "no_parcel": left_out}
