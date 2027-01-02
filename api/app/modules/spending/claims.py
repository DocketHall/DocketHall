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

"""The claims that the city was asked to pay, taken from the report of its accounting program.

They are for comparing with what the council approved. Nothing is paid here, and no books are kept.
"""
from __future__ import annotations

from collections import Counter

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from pydantic import BaseModel

from ...answers.paging import Limit, Offset, Search, cut_page
from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...db import pool
from ...db.rows import Row
from ...processes.separate_process import WORKER, PdfJobError, run_job
from ...refusals import Conflict, NotFound, Refusal
from ...storage import read_upload
from ...storage.file_types import CLAIMS_REPORT
from ...text.words import counted
from ...values.dates import day_text
from ...values.money import format_cents
from . import claim_queries
from .approvals import InvoiceIn, add_invoice_to, approval_detail
from .answers import ClaimOut, ClaimsImportOut, SpendingApprovalDetailOut
from .claims_history import TITLE, Claim, read_claims
from .values import ClaimFilter

router = APIRouter(prefix="/api/spending", tags=["spending"])

_MOST_WORDS = 200_000


class CountIn(BaseModel):
    approval_id: int


def _answer(row: Row) -> dict:
    return {
        **{name: row[name] for name in (
            "id", "number", "vendor", "description", "check_number", "approved", "voided", "approval_id", "approval_purpose", "alike",
        )},
        "claimed_on": day_text(row["claimed_on"]), "may_count": row["may_count"], "amount": format_cents(row["amount_cents"]),
        "accounts": [{"code": a["code"], "amount": format_cents(a["cents"])} for a in row["accounts"]],
    }


def _claims_in(data: bytes) -> list[Claim]:
    try:
        return read_claims(run_job(WORKER, "placed_words", data, only=TITLE, max_words=_MOST_WORDS)[0])
    except PdfJobError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    except ValueError as exc:  # a rule of the reader, such as a password
        raise Refusal(str(exc)) from exc


@router.get("/claims", response_model=list[ClaimOut])
def list_claims(
    response: Response, q: Search = "", show: ClaimFilter = "", limit: Limit = 200, offset: Offset = 0,
    _: dict = Depends(require_permission("spending.view", "spending.manage")),
):
    """``look`` leaves those that may have been entered twice or that the report does not call approved."""
    with pool.connection() as conn:
        rows = claim_queries.claims(conn, show=show, words=q, limit=limit + 1, offset=offset)
    return [_answer(row) for row in cut_page(response, rows, limit, offset)]


@router.post("/claims/import", response_model=ClaimsImportOut)
def import_claims(file: UploadFile = File(...), user: dict = Depends(require_permission("spending.manage"))):
    """All of the report or nothing. The same report can be imported again: what is there is brought up to date."""
    require_not_demo_mode("Importing claims")
    claims = _claims_in(read_upload(file, CLAIMS_REPORT))
    done: Counter[str] = Counter()
    counted_differently = []
    with pool.connection() as conn, conn.transaction():
        claim_queries.hold_claims(conn)
        for claim in claims:
            outcome, differs = claim_queries.save_claim(conn, claim, user["username"])
            done[outcome] += 1
            if differs:
                counted_differently.append(claim.number)
        days = [claim.day for claim in claims]
        total = format_cents(sum(claim.cents for claim in claims))
        record_audit(
            user["username"], "spending.claims_imported", "spending_claims", "",
            f"Imported {counted(len(claims), 'claim')} of {total}: {done['added']} added, {done['changed']} changed", conn=conn,
        )
    return {
        "added": done["added"], "changed": done["changed"], "unchanged": done["unchanged"], "total": total,
        "first_on": day_text(min(days)), "last_on": day_text(max(days)), "counted_differently": counted_differently,
    }


@router.post("/claims/{claim_id}/count", status_code=201, response_model=SpendingApprovalDetailOut, response_model_exclude_unset=True)
def count_claim(claim_id: int, body: CountIn, user: dict = Depends(require_permission("spending.manage"))):
    """Count a claim toward an approval, as an invoice there. Deleting that invoice takes it back."""
    # audit-exempt: add_invoice_to calls record_audit()
    require_not_demo_mode("Adding invoices")
    with pool.connection() as conn:
        claim = claim_queries.lock_claim(conn, claim_id)
        if not claim:
            raise NotFound("Claim not found")
        if claim["invoice_id"]:
            raise Conflict("This claim already counts toward an approval. Delete its invoice there first.")
        if claim["amount_cents"] <= 0:
            raise Refusal("Only a claim of more than $0.00 counts toward an approval.")
        invoice_id = add_invoice_to(conn, body.approval_id, InvoiceIn.model_validate({
            # An invoice takes its amount in dollars, as somebody types it.
            "number": f"Claim {claim['number']}", "invoiced_on": claim["claimed_on"], "amount": format_cents(claim["amount_cents"]), "note": claim["description"][:1000],
        }), user["username"])
        claim_queries.set_invoice(conn, claim_id, invoice_id)
        return approval_detail(conn, body.approval_id)
