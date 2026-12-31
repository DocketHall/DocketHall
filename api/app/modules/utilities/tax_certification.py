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

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from psycopg import sql

from ...saving.ask_first import ask_first
from ...audit import record_audit
from ...payments.carried_debt import certify_open_statements, not_yet_due_cents
from ...auth.config import require_not_demo_mode
from ...values.civic_time import city_today
from ...answers.csv_utils import Downloaded, csv_download
from ...db import pool
from ...values.money import format_cents, to_cents
from ...pdf.ua import blank, data_table_html, esc, render_pdf_ua
from .common import _ACCOUNT_COLS, _SETTINGS_COLS, require_utilities_staff, row_to_account, row_to_settings
from .rates import late_fee_on
from ...db.rows import Conn
from ...pdf.file_names import named_for_title
from ...text.words import counted
from .staff_answers import TaxCertifiedOut, TaxRollOut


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
            **_amounts(r["balance_cents"], r["admin_fee_cents"]),
            "tax_certified_year": year,
            "certified_at": r["certified_at"].isoformat(),
        }
        for r in rows
    ]


def _amounts(balance_cents: int, admin_fee_cents: int) -> dict:
    """What an account on the roll owes, in cents, and in dollars for the screen."""
    total_cents = balance_cents + admin_fee_cents
    return {
        "balance_cents": balance_cents, "admin_fee_cents": admin_fee_cents, "total_cents": total_cents,
        "utility_balance": balance_cents / 100, "admin_fee": admin_fee_cents / 100, "total_certified": total_cents / 100,
    }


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
    least, admin_fee = to_cents(settings["tax_cert_min_balance"]), to_cents(settings["tax_cert_admin_fee"])

    order_clause = (
        "ORDER BY id ASC FOR UPDATE"
        if for_update
        else "ORDER BY parcel_id ASC, service_address ASC, account_number ASC"
    )
    rows = conn.execute(
        sql.SQL(
            f"SELECT {{}} FROM utility_accounts "
            f"WHERE previous_balance_cents > %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) "
            f"{order_clause}"
        ).format(sql.SQL(_ACCOUNT_COLS)),
        (least, year),
    ).fetchall()
    items: list[dict] = []
    no_parcel: list[dict] = []
    accounts = [row_to_account(r) for r in rows]
    not_due = not_yet_due_cents(conn, [a["id"] for a in accounts], city_today(conn))
    for a in accounts:
        cents = a["previous_balance_cents"] - not_due.get(a["id"], 0)
        if cents <= least:
            continue
        (items if (a["parcel_id"] or "").strip() else no_parcel).append({
            "account_id": a["id"],
            "account_number": a["account_number"],
            "parcel_id": a["parcel_id"],
            "service_address": a["service_address"],
            "customer_name": a["customer_name"],
            "status": a["status"],
            **_amounts(cents, admin_fee),
            "tax_certified_year": a["tax_certified_year"],
        })
    return settings, items, no_parcel


@router.get("/tax-certification", response_model=TaxRollOut, response_model_exclude_unset=True)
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
    return {
        "year": yr,
        "county_name": settings.get("tax_cert_county_name") or "",
        "min_balance": settings.get("tax_cert_min_balance") or 0,
        "admin_fee": settings.get("tax_cert_admin_fee") or 0,
        "count": len(items),
        "total_certified": sum(it["total_cents"] for it in items) / 100,
        "certified_count": len(certified),
        "certified_total": sum(it["total_cents"] for it in certified) / 100,
        "items": items,
        "no_parcel": no_parcel,
    }


@router.get("/tax-certification.csv", response_class=Response)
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


@router.get("/tax-certification.pdf", response_class=Response)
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
    total_sum = sum(it["total_cents"] for it in items)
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
            f"totaling {format_cents(sum(it['total_cents'] for it in listed))}. The other parts are separate files.</strong></p>"
        )
    rows = [
        [
            it["parcel_id"] or "Not recorded",
            it["service_address"] or "Not recorded",
            it["account_number"],
            it["customer_name"] or "Not recorded",
            format_cents(it['balance_cents']),
            format_cents(it['admin_fee_cents']),
            format_cents(it['total_cents']),
        ]
        for it in listed
    ]
    headers = ["Parcel ID", "Service Address", "Account #", "Customer / Owner", "Balance", "Admin Fee", "Total"]
    body = (
        f'<p style="font-size:13pt;font-weight:bold;margin:0 0 2pt;">{esc(util_name)}</p>'
        f"<h1>Year-End Delinquent Utility Assessment Roll — {'Certified to Property Taxes' if is_certified else 'Pending Certification'} ({yr})</h1>"
        f'<p class="meta">Submitted to: {esc(county)} &middot; Accounts: {len(items)} &middot; Total Assessment: {format_cents(total_sum)}</p>'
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


@router.post("/tax-certification/certify", response_model=TaxCertifiedOut, response_model_exclude_unset=True)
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
                    f"{format_cents(sum(it['total_cents'] for it in items))} goes to the county to collect, with the fees, "
                    "and the accounts no longer owe it here.",
                    f"{counted(len(no_parcel), 'more account')} with no parcel ID will be left out." if no_parcel else "",
                    "This cannot be undone here.",
                ],
                button="Certify accounts",
                danger=True,
            )

        def after_due(cents: int) -> str:
            return format_cents(cents + late_fee_on(settings, cents))

        for it in items:
            conn.execute(
                "SELECT id FROM municipal_bills "
                "WHERE utility_account_id = %s AND payment_status IN ('unpaid', 'partial') FOR UPDATE",
                (it["account_id"],),
            ).fetchall()
            updated_acct = conn.execute(
                "UPDATE utility_accounts SET tax_certified_year = %s, tax_certified_at = now(), "
                "previous_balance_cents = previous_balance_cents - %s, updated_at = now() "
                "WHERE id = %s AND (tax_certified_year IS NULL OR tax_certified_year < %s) RETURNING id",
                (yr, it["balance_cents"], it["account_id"], yr),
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
                    it["status"], it["balance_cents"], it["admin_fee_cents"], user["username"],
                ),
            )
            certify_open_statements(conn, it["account_id"], city_today(conn), after_due)
            certified_count += 1
        left_out = [it["account_number"] for it in no_parcel]
        record_audit(
            user["username"], "utilities.certify_tax_roll", "tax_year", yr,
            f"Certified {counted(certified_count, 'delinquent utility account')} to {yr} property taxes"
            + (f"; left out {len(left_out)} without a parcel ID" if left_out else ""),
            conn=conn,
        )
    return {"year": yr, "certified_count": certified_count, "no_parcel": left_out}
