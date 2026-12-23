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

"""City Permitting module: public catalog, applications, documents, review, and Permit PDFs."""
"""Itemized fee ledger, escrow, receipts, neighbor notices, and recurring renewals."""
from datetime import timedelta
import json
import logging
import os
import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, field_validator

from ..audit import record_audit
from ..auth.roles import has_permission
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..auth.sessions import require_permission
from ..civic_time import city_date_text, city_timezone, city_today
from ..db import pool
from ..mail import send_direct_email
from ..registry import is_module_enabled
from .models import (
    FEE_CATEGORIES,
    FEE_ENTRY_TYPES,
    FEE_ITEM_STATUSES,
    FeeEntryIn,
    FeeEntryPatch,
)

MAX_PERMIT_DOC_BYTES = int(os.environ.get("MAX_PERMIT_DOC_BYTES", str(50 * 1024 * 1024)))
logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")
from .fees import QUOTED_FEE_DESCRIPTION, _compute_valuation_fee, _ensure_quoted_fee_entry, _sync_permit_fee_totals
from .notices import (
    _build_payment_context,
    _notify_permit_staff,
    _resolve_applicant_email,
    _send_permit_payment_request,
)
from .loading import _check_permit_access, _get_permit_or_404, _load_settings
from .status_changes import _maybe_auto_issue_permit
from ..pdf_ua import data_table_html, esc, kv_table_html, render_pdf_ua
from ..city_calendar.spots import spot_sold_permit_types

router = APIRouter()

_TERMINAL_PERMIT_STATUSES = frozenset({"denied", "withdrawn", "expired", "closed"})


def _lock_mutable_permit(conn, permit_id: int) -> None:
    row = conn.execute("SELECT status FROM permits WHERE id = %s FOR UPDATE", (permit_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Permit not found")
    if (row[0] or "").strip().lower() in _TERMINAL_PERMIT_STATUSES:
        raise HTTPException(status_code=409, detail="Cannot modify fee ledger on a closed, denied, withdrawn, or expired permit")


def _require_mutable_fee_entry(entry_type: str, payment_method: str, *, action: str) -> None:
    if (payment_method or "").strip().lower() == "stripe":
        raise HTTPException(status_code=409, detail=f"Cannot {action} an online Stripe payment ledger entry")
    if (entry_type or "").strip().lower() in ("payment", "refund"):
        raise HTTPException(status_code=409, detail=f"Cannot {action} a paid payment ledger entry. Record a refund to correct it.")


@router.post("/{permit_id}/fees", status_code=201)
def add_fee_entry(  # noqa: C901
    permit_id: int,
    body: FeeEntryIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    etype = body.entry_type.strip().lower()
    if etype not in FEE_ENTRY_TYPES:
        raise HTTPException(status_code=400, detail="Invalid fee entry type")
    cat = (body.category or "other").strip().lower()
    if cat not in FEE_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid fee category")
    # A payment, refund, or waiver has already happened, whatever status the client sent.
    forced_status = {"payment": "paid", "refund": "paid", "waiver": "waived"}.get(etype)
    item_status = forced_status or body.status.strip().lower() or "unpaid"
    if item_status not in FEE_ITEM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid fee item status")
    desc = body.description.strip()
    if not desc:
        raise HTTPException(status_code=400, detail="Description is required")
    cents = int(round(body.amount_dollars * 100))
    if cents <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than zero")
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        if etype != "fee":
            _ensure_quoted_fee_entry(conn, permit_id, user["username"])
        if etype == "refund":
            received = _get_permit_or_404(conn, permit_id)["fee_summary"]["payments_cents"]
            if cents > received:
                raise HTTPException(status_code=400, detail=f"Refund is more than the ${received / 100:,.2f} received")
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, category, description, amount_cents, status, invoice_ref, "
            " payment_method, reference_number, recorded_by, notes, paid_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, CASE WHEN %s = 'paid' THEN now() ELSE NULL END)",
            (
                permit_id,
                etype,
                cat,
                desc,
                cents,
                item_status,
                body.invoice_ref.strip(),
                body.payment_method.strip(),
                body.reference_number.strip(),
                user["username"],
                body.notes.strip(),
                item_status,
            ),
        )
        if etype == "fee" and item_status == "paid":
            conn.execute(
                "INSERT INTO permit_fee_entries "
                "(permit_id, entry_type, category, description, amount_cents, status, invoice_ref, "
                " payment_method, reference_number, recorded_by, notes, paid_at) "
                "VALUES (%s, 'payment', %s, %s, %s, 'paid', %s, %s, %s, %s, %s, now())",
                (
                    permit_id,
                    cat,
                    f"Payment for {desc}",
                    cents,
                    body.invoice_ref.strip(),
                    body.payment_method.strip() or "counter",
                    body.reference_number.strip(),
                    user["username"],
                    body.notes.strip(),
                ),
            )
        _sync_permit_fee_totals(conn, permit_id)
        if etype in ("payment", "waiver") or (etype == "fee" and item_status == "paid"):
            _maybe_auto_issue_permit(conn, permit_id, user["username"])
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, %s, %s, %s)",
            (permit_id, f"Ledger: {etype.replace('_', ' ').title()}", user["username"], f"{desc} (${cents / 100:,.2f})"),
        )
        record_audit(user["username"], f"permits.fee_{etype}", "permits", permit_id, f"{desc} (${cents / 100:,.2f})", conn=conn)
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        applicant_email = _resolve_applicant_email(conn, updated) if etype == "fee" else ""
        pay_ctx = (
            _build_payment_context(conn, updated)
            if etype == "fee" and updated["fee_summary"]["balance_due_cents"] > 0
            else {"payable": False}
        )
        _notify_permit_staff(
            "permits_activity",
            updated,
            f"Fee Ledger: {etype.replace('_', ' ').title()}",
            f"{desc} (${cents / 100:,.2f})",
            user["username"],
            request=request,
            conn=conn,
        )
        if etype == "fee" and applicant_email and pay_ctx["payable"]:
            bal_cents = updated["fee_summary"]["balance_due_cents"]
            _send_permit_payment_request(
                applicant_email,
                updated,
                pay_ctx,
                request=request,
                balance_due_text=f"${bal_cents / 100:,.2f}",
                conn=conn,
            )
    return updated


@router.patch("/{permit_id}/fees/{entry_id}")
def update_fee_entry(
    permit_id: int,
    entry_id: int,
    body: FeeEntryPatch,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    new_cat = body.category.strip().lower() if body.category is not None else None
    if new_cat is not None and new_cat not in FEE_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid fee category")
    new_status = body.status.strip().lower() if body.status is not None else None
    if new_status is not None and new_status not in FEE_ITEM_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid fee item status")
    new_cents = int(round(body.amount_dollars * 100)) if body.amount_dollars is not None else None
    if new_cents is not None and new_cents <= 0:
        raise HTTPException(status_code=400, detail="Amount must be greater than zero")
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        existing = conn.execute(
            "SELECT entry_type, status, payment_method FROM permit_fee_entries WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        _require_mutable_fee_entry(existing[0], existing[2], action="modify")
        row = conn.execute(
            "UPDATE permit_fee_entries SET "
            "description = COALESCE(%s, description), "
            "amount_cents = COALESCE(%s, amount_cents), "
            "category = COALESCE(%s, category), "
            "status = COALESCE(%s, status), "
            "invoice_ref = COALESCE(%s, invoice_ref), "
            "notes = COALESCE(%s, notes), "
            "paid_at = CASE WHEN %s = 'paid' THEN COALESCE(paid_at, now()) WHEN %s IN ('unpaid', 'waived') THEN NULL ELSE paid_at END "
            "WHERE id = %s AND permit_id = %s RETURNING description, amount_cents, status",
            (
                body.description.strip() if body.description is not None else None,
                new_cents,
                new_cat,
                new_status,
                body.invoice_ref.strip() if body.invoice_ref is not None else None,
                body.notes.strip() if body.notes is not None else None,
                new_status,
                new_status,
                entry_id,
                permit_id,
            ),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        if existing[0] == "fee" and existing[1] != "paid" and new_status == "paid":
            ledger_rows = conn.execute(
                "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
                (permit_id,),
            ).fetchall()
            pay_sum = sum(int(r[1] or 0) for r in ledger_rows if r[0] == "payment")
            paid_fee_sum = sum(int(r[1] or 0) for r in ledger_rows if r[0] == "fee" and r[2] == "paid")
            shortfall = paid_fee_sum - pay_sum
            if shortfall > 0:
                conn.execute(
                    "INSERT INTO permit_fee_entries "
                    "(permit_id, entry_type, description, amount_cents, payment_method, recorded_by, status, paid_at) "
                    "VALUES (%s, 'payment', %s, %s, 'counter', %s, 'paid', now())",
                    (permit_id, f"Payment for {row[0]}", shortfall, user["username"]),
                )
        _sync_permit_fee_totals(conn, permit_id)
        if new_status == "paid":
            _maybe_auto_issue_permit(conn, permit_id, user["username"])
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Ledger Entry Updated', %s, %s)",
            (permit_id, user["username"], f"{row[0]} (${row[1] / 100:,.2f}, {row[2]})"),
        )
        record_audit(user["username"], "permits.fee_updated", "permits", permit_id, f"{row[0]} (${row[1] / 100:,.2f}, {row[2]})", conn=conn)
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Fee Ledger Entry Updated",
            f"{row[0]} (${row[1] / 100:,.2f}, {row[2]})",
            user["username"],
            request=request,
            conn=conn,
        )
    return updated


@router.delete("/{permit_id}/fees/{entry_id}")
def delete_fee_entry(
    permit_id: int,
    entry_id: int,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Deleting permit fee entries")
    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        existing = conn.execute(
            "SELECT entry_type, status, payment_method, description, amount_cents "
            "FROM permit_fee_entries WHERE id = %s AND permit_id = %s FOR UPDATE",
            (entry_id, permit_id),
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Fee ledger entry not found")
        _require_mutable_fee_entry(existing[0], existing[2], action="delete")
        conn.execute(
            "DELETE FROM permit_fee_entries WHERE id = %s AND permit_id = %s",
            (entry_id, permit_id),
        )
        row = (existing[3], existing[4])
        _sync_permit_fee_totals(conn, permit_id)
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Ledger Entry Removed', %s, %s)",
            (permit_id, user["username"], f"{row[0]} (${row[1] / 100:,.2f})"),
        )
        record_audit(user["username"], "permits.fee_deleted", "permits", permit_id, f"{row[0]} (${row[1] / 100:,.2f})", conn=conn)
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Fee Ledger Entry Removed",
            f"{row[0]} (${row[1] / 100:,.2f})",
            user["username"],
            request=request,
            conn=conn,
        )
    return updated


@router.get("/{permit_id}/receipt")
def get_permit_receipt_pdf(
    permit_id: int,
    user: dict = Depends(require_permission("permits.submit", "permits.manage")),
):
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    _check_permit_access(permit, user)

    meta_rows = [
        ("Applicant", permit["applicant_name"] or "—"),
        ("Property Address", permit["property_address"] or "—"),
        ("Permit Type / Use", f"{permit['permit_type_name']} — {permit['permit_use_name']}"),
        ("Overall Payment Status", str(permit["payment_status"] or "unpaid").title()),
    ]
    entries = permit.get("fee_entries") or []
    summary = permit.get("fee_summary") or {}
    ledger_html = ""
    if entries:
        tz = city_timezone()
        t_rows = [
            [
                city_date_text(e.get("created_at"), tz) or "—",
                e["entry_type"].replace("_", " ").title(),
                e["description"],
                " / ".join(x for x in (e.get("payment_method"), e.get("reference_number")) if x) or "—",
                f"${e['amount_cents'] / 100:,.2f}",
            ]
            for e in entries
        ]
        ledger_html = (
            "<h2>Itemized Fee &amp; Escrow Ledger</h2>"
            + data_table_html(["Date", "Type", "Description", "Method / Ref", "Amount"], t_rows)
        )
    sum_rows = [
        ("Total Fees Assessed", f"${summary.get('fees_assessed_cents', 0) / 100:,.2f}"),
        ("Waivers / Credits", f"${summary.get('waivers_cents', 0) / 100:,.2f}"),
        ("Payments Received", f"${summary.get('payments_cents', 0) / 100:,.2f}"),
        ("Balance Due", f"${summary.get('balance_due_cents', 0) / 100:,.2f}"),
        ("Escrow Deposited", f"${summary.get('escrow_deposited_cents', 0) / 100:,.2f}"),
        ("Escrow Refunded / Released", f"${summary.get('escrow_refunded_cents', 0) / 100:,.2f}"),
        ("Current Escrow Held", f"${summary.get('escrow_held_cents', 0) / 100:,.2f}"),
    ]
    body = (
        "<h1>Fee &amp; Escrow Payment Receipt</h1>"
        f'<p class="meta">Permit Number: <strong>{esc(permit["permit_number"] or "")}</strong> · Receipt Generated: {city_today().isoformat()}</p>'
        f"{kv_table_html(meta_rows, caption='Permit Details')}"
        f"{ledger_html}"
        "<h2>Summary</h2>"
        f"{kv_table_html(sum_rows)}"
    )
    pdf_bytes = render_pdf_ua(f"Fee Receipt — {permit['permit_number'] or permit_id}", body)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_pnum}-receipt.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


class FeeCalculateIn(BaseModel):
    valuation_dollars: float = Field(default=0.0, ge=0.0, le=1_000_000_000.0, allow_inf_nan=False)
    square_feet: float = Field(default=0.0, ge=0.0, le=100_000_000.0, allow_inf_nan=False)
    rate_per_sqft: float = Field(default=0.25, ge=0.0, le=100_000.0, allow_inf_nan=False)
    plan_review_pct: float = Field(default=65.0, ge=0.0, le=1000.0, allow_inf_nan=False)
    add_to_ledger: bool = False


def _remove_superseded_fees(conn, permit_id: int, username: str) -> None:
    """Remove the fee lines a new calculation stands in for: the upfront base fee and earlier calculations.

    Waived lines, the state surcharge, and fees staff entered by hand are kept. Money already received
    stays in the ledger as payments, so only the difference is billed.
    """
    rows = conn.execute(
        "SELECT entry_type, amount_cents, status FROM permit_fee_entries WHERE permit_id = %s",
        (permit_id,),
    ).fetchall()
    received = sum(int(r[1] or 0) for r in rows if r[0] == "payment")
    marked_paid = sum(int(r[1] or 0) for r in rows if r[0] == "fee" and r[2] == "paid")
    removed = conn.execute(
        "DELETE FROM permit_fee_entries e USING permits p "
        "WHERE p.id = e.permit_id AND p.id = %s AND e.entry_type = 'fee' AND e.status <> 'waived' AND ("
        " (e.category = 'base_permit' AND (e.description = p.permit_type_name || ' Base Fee' OR e.description = %s))"
        " OR e.description LIKE 'Calculated Permit Fee (%%' OR e.description LIKE 'Plan Review Fee (%%') "
        "RETURNING e.description, e.amount_cents",
        (permit_id, QUOTED_FEE_DESCRIPTION),
    ).fetchall()
    if not removed:
        return
    # A fee can be marked paid without its own payment row; keep that money on record.
    if marked_paid > received:
        conn.execute(
            "INSERT INTO permit_fee_entries "
            "(permit_id, entry_type, description, amount_cents, payment_method, recorded_by, status, paid_at) "
            "VALUES (%s, 'payment', 'Payment for replaced fees', %s, 'counter', %s, 'paid', now())",
            (permit_id, marked_paid - received, username),
        )
    conn.execute(
        "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
        "VALUES (%s, 'Fees Replaced', %s, %s)",
        (permit_id, username, "; ".join(f"{d} (${c / 100:,.2f})" for d, c in removed)),
    )


@router.post("/{permit_id}/fees/calculate")
def calculate_permit_fees(
    permit_id: int,
    body: FeeCalculateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Calculate building permit + plan review fees from construction valuation or square footage."""
    val = max(0.0, body.valuation_dollars)
    sqft = max(0.0, body.square_feet)
    if val <= 0 and sqft <= 0:
        raise HTTPException(status_code=400, detail="Enter construction valuation or square footage")

    if val > 0:
        with pool.connection() as conn:
            brackets = _load_settings(conn)["valuation_brackets"]
        base_fee = _compute_valuation_fee(val, brackets)
        basis_label = f"Valuation ${val:,.0f}"
    else:
        base_fee = round(sqft * max(0.01, body.rate_per_sqft), 2)
        basis_label = f"{sqft:,.0f} sq ft @ ${body.rate_per_sqft:.2f}/sq ft"

    base_fee = round(base_fee, 2)
    plan_review_fee = round(base_fee * (max(0.0, body.plan_review_pct) / 100.0), 2)
    total_fee = round(base_fee + plan_review_fee, 2)

    if not body.add_to_ledger:
        return {
            "base_fee_dollars": base_fee,
            "plan_review_fee_dollars": plan_review_fee,
            "total_fee_dollars": total_fee,
            "basis": basis_label,
        }

    with pool.connection() as conn, conn.transaction():
        _lock_mutable_permit(conn, permit_id)
        _remove_superseded_fees(conn, permit_id, user["username"])
        conn.execute(
            "INSERT INTO permit_fee_entries (permit_id, entry_type, category, description, amount_cents, recorded_by) "
            "VALUES (%s, 'fee', 'base_permit', %s, %s, %s)",
            (permit_id, f"Calculated Permit Fee ({basis_label})", int(round(base_fee * 100)), user["username"]),
        )
        if plan_review_fee > 0:
            conn.execute(
                "INSERT INTO permit_fee_entries (permit_id, entry_type, description, amount_cents, recorded_by) "
                "VALUES (%s, 'fee', %s, %s, %s)",
                (permit_id, f"Plan Review Fee ({body.plan_review_pct:.0f}%)", int(round(plan_review_fee * 100)), user["username"]),
            )
        _sync_permit_fee_totals(conn, permit_id)
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Calculated Fees Added', %s, %s)",
            (permit_id, user["username"], f"Total ${total_fee:,.2f} ({basis_label})"),
        )
        record_audit(user["username"], "permits.fee_calculated", "permits", permit_id, f"Total ${total_fee:,.2f} ({basis_label})", conn=conn)
        updated = _get_permit_or_404(conn, permit_id, include_internal=True)
        _notify_permit_staff(
            "permits_activity",
            updated,
            "Calculated Fees Added",
            f"Total ${total_fee:,.2f} ({basis_label})",
            user["username"],
            request=request,
            conn=conn,
        )
    return updated


@router.get("/{permit_id}/neighbor-notices-pdf")
def get_neighbor_notices_pdf(
    permit_id: int,
    _: dict = Depends(require_permission("permits.manage")),
):
    """Generate printable abutting neighbor Public Hearing Notice letters & mailing roster PDF."""

    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
    pd = permit.get("planning_data") or {}
    owners = pd.get("abutting_owners") or []
    if not owners:
        raise HTTPException(status_code=400, detail="Add at least one abutting neighbor in Planning & Zoning before generating notice letters.")

    hearing_dt = pd.get("public_hearing_date") or pd.get("planning_commission_date") or pd.get("council_hearing_date") or "TBD"
    notice_date = city_today().isoformat()
    sections = []
    for idx, ow in enumerate(owners):
        pb = ' class="page-break"' if idx > 0 else ""
        parcel_txt = f" (Parcel: {esc(ow['parcel_id'])})" if ow.get("parcel_id") else ""
        sections.append(
            f"<section{pb}>"
            "<h1>Notice of Public Hearing — Zoning &amp; Land Use</h1>"
            f'<p class="meta">Date: {notice_date}</p>'
            f"<p><strong>To:</strong> {esc(ow.get('name') or 'Property Owner')}<br/>"
            f"{esc(ow.get('address') or '')}{parcel_txt}</p>"
            f"<p>Dear {esc(ow.get('name') or 'Neighbor')},</p>"
            f"<p>Please take notice that an application (<strong>{esc(permit['permit_number'])}</strong> — "
            f"{esc(permit['permit_type_name'])}: {esc(permit['permit_use_name'])}) has been filed for the property located at "
            f"<strong>{esc(permit['property_address'] or '—')}</strong> "
            f"(Zoning District: {esc(pd.get('zoning_district') or '—')}).</p>"
            f"<p><strong>Public Hearing Date:</strong> {esc(hearing_dt)}<br/>"
            f"<strong>Applicant:</strong> {esc(permit['applicant_name'] or '—')}</p>"
            "<p>All interested residents and abutting property owners are invited to attend and be heard, "
            "or submit written comments to City Hall prior to the hearing date.</p>"
            "<p>Sincerely,<br/><strong>Planning &amp; Zoning Administration</strong></p>"
            "</section>"
        )

    r_rows = [[ow.get("name") or "—", ow.get("address") or "—", ow.get("parcel_id") or "—"] for ow in owners]
    roster = (
        '<section class="page-break">'
        "<h2>Abutting Property Owners Mailing Roster</h2>"
        + data_table_html(["Owner Name", "Mailing / Property Address", "Parcel ID"], r_rows)
        + "</section>"
    )
    pdf_bytes = render_pdf_ua(f"Public Hearing Notices — {permit['permit_number'] or permit_id}", "".join(sections) + roster)
    safe_pnum = _SAFE_FILENAME_RE.sub("_", str(permit["permit_number"] or "")).strip("._") or f"permit-{permit_id}"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_pnum}-neighbor-notices.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/{permit_id}/push-to-agenda")
def push_permit_to_agenda_backlog(
    permit_id: int,
    user: dict = Depends(require_permission("permits.manage")),
):
    """Create a Council/Commission Agenda Backlog item for a Planning & Zoning hearing."""
    if not is_module_enabled("agendas"):
        raise HTTPException(status_code=404, detail='Module "agendas" is disabled')
    if not has_permission(user, "agendas.manage"):
        raise HTTPException(status_code=403, detail="Insufficient permissions: agendas.manage required")
    with pool.connection() as conn:
        permit = _get_permit_or_404(conn, permit_id)
        pd = dict(permit.get("planning_data") or {})
        title = f"Public Hearing: {permit['permit_number']} — {permit['permit_type_name']} ({permit['property_address'] or permit['applicant_name']})"
        desc_parts = [
            f"Applicant: {permit['applicant_name']}",
            f"Property: {permit['property_address'] or '—'} (Parcel: {permit['parcel_id'] or '—'})",
            f"Zoning District: {pd.get('zoning_district') or '—'}",
            f"Request: {permit['permit_use_name']}",
        ]
        if pd.get("conditions_of_approval"):
            desc_parts.append(f"Proposed Conditions: {pd['conditions_of_approval']}")
        target_date = pd.get("council_hearing_date") or pd.get("public_hearing_date") or pd.get("planning_commission_date") or None
        target_body = "City Council" if pd.get("council_hearing_date") else "Planning Commission"
        try:
            row = conn.execute(
                "INSERT INTO agenda_items (agenda_id, position, title, description, section, target_body, target_date) "
                "VALUES (NULL, COALESCE((SELECT MAX(position) FROM agenda_items WHERE agenda_id IS NULL), 0) + 1, %s, %s, 'Public Hearings', %s, %s) "
                "RETURNING id",
                (title, "\n".join(desc_parts), target_body, target_date),
            ).fetchone()
        except Exception as exc:
            logger.warning("Agenda backlog unavailable when pushing permit %s", permit_id, exc_info=True)
            raise HTTPException(status_code=400, detail="Agenda backlog unavailable") from exc
        pd["agenda_backlog_id"] = row[0]
        conn.execute(
            "UPDATE permits SET planning_data = %s::jsonb, updated_at = now() WHERE id = %s",
            (json.dumps(pd), permit_id),
        )
        conn.execute(
            "INSERT INTO permit_activity_log (permit_id, action, actor_username, note) "
            "VALUES (%s, 'Pushed to Agenda Backlog', %s, %s)",
            (permit_id, user["username"], f"Backlog item #{row[0]} ({target_body})"),
        )
        record_audit(
            user["username"],
            "permits.pushed_to_agenda",
            "permits",
            str(permit_id),
            f"Backlog item #{row[0]} ({target_body})",
            conn=conn,
        )
        return _get_permit_or_404(conn, permit_id, include_internal=True)


_POSITIVE_FEE_RE = re.compile(r"^\$?\s*\d[\d,]*(?:\.\d{1,2})?$")


def _validate_positive_fee(raw: str) -> str:
    cleaned = (raw or "").strip()
    if not cleaned or not _POSITIVE_FEE_RE.match(cleaned):
        raise ValueError("Fee must be a positive dollar amount (e.g. 100.00)")
    cents = int(round(float(cleaned.lstrip("$").replace(",", "").strip()) * 100))
    if cents <= 0:
        raise ValueError("Fee must be greater than $0.00")
    return f"${cents / 100:.2f}"


class RenewalsGenerateIn(BaseModel):
    days_ahead: int = Field(default=60, ge=1, le=365)
    default_license_fee: str = Field(default="100.00", max_length=500)
    default_compliance_fee: str = Field(default="75.00", max_length=500)
    default_contractor_fee: str = Field(default="100.00", max_length=500)
    send_emails: bool = True

    @field_validator("default_license_fee", "default_compliance_fee", "default_contractor_fee")
    @classmethod
    def _validate_fee(cls, v: str) -> str:
        return _validate_positive_fee(v)


# Items that lapsed longer ago than this are treated as abandoned and are not billed.
_RENEWAL_LOOKBACK_DAYS = 90


def _collect_upcoming_renewals(conn, days_ahead: int = 60) -> list[dict]:
    today = city_today(conn)
    cutoff = today + timedelta(days=max(1, min(days_ahead, 365)))
    earliest = today - timedelta(days=_RENEWAL_LOOKBACK_DAYS)
    items: list[dict] = []

    # 1. Expiring annual licenses. Construction permits expire too, but they are not renewed yearly.

    # Spot permits are not renewed: the holder picks a spot again when sales reopen.
    not_from_spots = (
        "AND NOT EXISTS (SELECT 1 FROM spot_bookings b WHERE b.permit_id = permits.id) "
        if conn.execute("SELECT to_regclass('spot_bookings')").fetchone()[0]
        else ""
    )
    p_rows = conn.execute(
        "SELECT id, permit_number, permit_type_name, permit_kind, applicant_name, applicant_email, "
        "       property_address, fee_amount, expires_at "
        "FROM permits "
        "WHERE permit_kind = 'annual_license' AND expires_at BETWEEN %s AND %s AND status IN ('approved', 'issued') "
        "AND NOT EXISTS (SELECT 1 FROM permits n WHERE n.renewed_from_id = permits.id AND n.status NOT IN ('denied', 'withdrawn')) "
        + not_from_spots
        + "AND (permit_type_id IS NULL OR NOT permit_type_id = ANY(%s)) "
        "ORDER BY expires_at ASC, id ASC",
        (earliest, cutoff, list(spot_sold_permit_types(conn))),
    ).fetchall()
    for r in p_rows:
        exp_d = r[8]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "business_license",
            "category_label": "Annual License",
            "source_id": r[0],
            "reference": r[1],
            "bill_reference": f"REN-LIC-{r[0]}-{yr}",
            "bill_type": "license",
            "entity_name": r[4] or r[2] or "License Holder",
            "email": _resolve_applicant_email(conn, {"id": r[0], "applicant_email": r[5]}),
            "address": r[6] or "",
            "description": f"Annual Renewal: {r[2] or r[1]}",
            "suggested_fee": (r[7] or "").strip(),
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # 2. Recurring Rental & Fire Compliance Inspections
    c_rows = conn.execute(
        "SELECT id, program_type, property_address, owner_name, local_agent_name, local_agent_email, next_inspection_date "
        "FROM recurring_compliance_programs "
        "WHERE status = 'active' AND next_inspection_date BETWEEN %s AND %s "
        "ORDER BY next_inspection_date ASC, id ASC",
        (earliest, cutoff),
    ).fetchall()
    for r in c_rows:
        exp_d = r[6]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "compliance_program",
            "category_label": f"{r[1]} Inspection",
            "source_id": r[0],
            "reference": f"COMP-{r[0]}",
            "bill_reference": f"REN-COMP-{r[0]}-{yr}",
            "bill_type": "misc",
            "entity_name": r[4] or r[3] or "Property Owner",
            "email": (r[5] or "").strip(),
            "address": r[2] or "",
            "description": f"{r[1]} Inspection Renewal — {r[2]}",
            "suggested_fee": "",
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # 3. Contractor Registrations
    ctr_rows = conn.execute(
        "SELECT id, license_number, business_name, contact_name, email, address, license_expires_at "
        "FROM contractor_licenses "
        "WHERE status IN ('active', 'expired') AND license_expires_at BETWEEN %s AND %s "
        "ORDER BY license_expires_at ASC, id ASC",
        (earliest, cutoff),
    ).fetchall()
    for r in ctr_rows:
        exp_d = r[6]
        yr = exp_d.year if exp_d else today.year
        items.append({
            "category": "contractor",
            "category_label": "Contractor Registration",
            "source_id": r[0],
            "reference": r[1],
            "bill_reference": f"REN-CTR-{r[0]}-{yr}",
            "bill_type": "license",
            "entity_name": r[2] or r[3] or "Contractor",
            "email": (r[4] or "").strip(),
            "address": r[5] or "",
            "description": f"Contractor Registration Renewal ({r[1]} — {r[2]})",
            "suggested_fee": "",
            "expires_at": exp_d.isoformat() if exp_d else "",
            "days_remaining": (exp_d - today).days if exp_d else 0,
        })

    # Attach existing bill status if municipal_bills table exists
    has_bills = conn.execute("SELECT to_regclass('municipal_bills')").fetchone()
    if has_bills and has_bills[0] and items:
        refs = [it["bill_reference"] for it in items]
        b_rows = conn.execute(
            "SELECT reference_number, payment_status, amount_due FROM municipal_bills WHERE reference_number = ANY(%s)",
            (refs,),
        ).fetchall()
        b_map = {br[0]: {"payment_status": br[1], "amount_due": br[2]} for br in b_rows}
        for it in items:
            b = b_map.get(it["bill_reference"])
            it["bill_exists"] = b is not None
            it["payment_status"] = b["payment_status"] if b else ""
            it["bill_amount"] = b["amount_due"] if b else ""
    else:
        for it in items:
            it["bill_exists"] = False
            it["payment_status"] = ""
            it["bill_amount"] = ""

    items.sort(key=lambda x: (x["days_remaining"], x["category"], x["reference"]))
    return items


def run_recurring_renewals(
    days_ahead: int = 60,
    *,
    default_license_fee: str = "100.00",
    default_compliance_fee: str = "75.00",
    default_contractor_fee: str = "100.00",
    send_emails: bool = True,
    actor_username: str = "system",
    request: Request | None = None,
) -> dict:
    if not is_module_enabled("permits") or is_demo_mode():
        return {
            "days_ahead": days_ahead,
            "total_upcoming": 0,
            "created_bills": 0,
            "skipped_existing": 0,
            "emailed": 0,
            "items": [],
        }
    pending_emails: list[tuple[str, str, str]] = []
    with pool.connection() as conn, conn.transaction():
        items = _collect_upcoming_renewals(conn, days_ahead=days_ahead)
        pay_note = (_load_settings(conn).get("payment_instructions") or "").strip() if send_emails and items else ""
        has_bills = conn.execute("SELECT to_regclass('municipal_bills')").fetchone()
        bills_ok = bool(has_bills and has_bills[0])
        created_bills = 0
        skipped_existing = 0
        emailed = 0
        fee_defaults = {
            "business_license": default_license_fee.strip() or "100.00",
            "compliance_program": default_compliance_fee.strip() or "75.00",
            "contractor": default_contractor_fee.strip() or "100.00",
        }
        for it in items:
            raw_amt = it["suggested_fee"] or fee_defaults.get(it["category"], "$100.00")
            amt = raw_amt.strip()
            if amt and not amt.startswith("$"):
                amt = f"${amt}"
            if it["bill_exists"]:
                skipped_existing += 1
                continue
            if bills_ok:
                inserted = conn.execute(
                    "INSERT INTO municipal_bills "
                    "(reference_number, bill_type, account_number, payer_name, payer_email, "
                    " service_address, description, amount_due, due_date, created_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (reference_number) DO NOTHING RETURNING id",
                    (
                        it["bill_reference"],
                        it["bill_type"],
                        it["reference"],
                        it["entity_name"],
                        it["email"],
                        it["address"],
                        it["description"],
                        amt,
                        it["expires_at"],
                        actor_username,
                    ),
                ).fetchone()
                if not inserted:
                    skipped_existing += 1
                    continue
                created_bills += 1
                it["bill_exists"] = True
                it["payment_status"] = "unpaid"
                it["bill_amount"] = amt

            if send_emails and bills_ok and it["email"]:
                pending_emails.append((
                    it["email"],
                    f"[DocketHall] Renewal Notice & Payment Link — {it['reference']}",
                    f"Hello {it['entity_name']},\n\n"
                    f"Your {it['category_label']} ({it['reference']}) is due for renewal on {it['expires_at']}.\n"
                    f"- Description: {it['description']}\n"
                    f"- Renewal Fee: {amt}\n"
                    f"- Payment Reference #: {it['bill_reference']}\n\n"
                    f"To pay, sign in to My Account with this email address ({it['email']}) and open this bill, "
                    "or contact City Hall and quote the Payment Reference #."
                    + (f"\n\n{pay_note}" if pay_note else ""),
                ))
        for recipient, subject, body_txt in pending_emails:
            send_direct_email([recipient], subject, body_txt, link_path="/app/my-account", request=request, conn=conn)
            emailed += 1

    return {
        "days_ahead": days_ahead,
        "total_upcoming": len(items),
        "created_bills": created_bills,
        "skipped_existing": skipped_existing,
        "emailed": emailed,
        "items": items,
    }


@router.get("/renewals/upcoming")
def list_upcoming_renewals(
    days: int = Query(60, ge=1, le=365),
    _: dict = Depends(require_permission("permits.manage")),
):
    with pool.connection() as conn:
        items = _collect_upcoming_renewals(conn, days_ahead=days)
    return {
        "days_ahead": days,
        "summary": {
            "total": len(items),
            "business_licenses": sum(1 for i in items if i["category"] == "business_license"),
            "compliance_programs": sum(1 for i in items if i["category"] == "compliance_program"),
            "contractors": sum(1 for i in items if i["category"] == "contractor"),
        },
        "items": items,
    }


@router.post("/renewals/generate")
def generate_recurring_renewals(
    body: RenewalsGenerateIn,
    request: Request,
    user: dict = Depends(require_permission("permits.manage")),
):
    require_not_demo_mode("Generating recurring renewals")
    res = run_recurring_renewals(
        days_ahead=body.days_ahead,
        default_license_fee=body.default_license_fee,
        default_compliance_fee=body.default_compliance_fee,
        default_contractor_fee=body.default_contractor_fee,
        send_emails=body.send_emails,
        actor_username=user["username"],
        request=request,
    )
    record_audit(
        user["username"],
        "permits.generate_renewals",
        "permits",
        "recurring",
        f"days={body.days_ahead}, created_bills={res['created_bills']}, emailed={res['emailed']}",
    )
    return res
