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

"""Contesting a citation online. Staff decide a contest on its bill, through ``payments/bills.py``."""
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, field_validator

from ... import mail
from ...db import pool
from ...email_addresses import validate_email_field
from ...field_errors import field_error
from ...payments.bill_queries import contest_bill
from ...payments.bills import load_verified_public_bill, row_to_bill
from ...payments.models import PublicBillOut
from ...phone_numbers import validate_phone_field
from ...rate_limit import check_public_confirm_email_rate_limit
from ...registry import require_public_card_enabled
from .queries import was_contested

router = APIRouter(prefix="/api/payments", tags=["payments"])


class ContestCitationIn(BaseModel):
    reference_number: str = Field(..., max_length=64)
    verify: str = Field(default="", max_length=64)
    reason: str = Field(default="", max_length=2000)
    contact_email: str = Field(default="", max_length=254)
    contact_phone: str = Field(default="", max_length=40)

    _validate_contact_email = field_validator("contact_email")(validate_email_field)
    _validate_contact_phone = field_validator("contact_phone")(validate_phone_field)


@router.post("/public/bills/contest", dependencies=[Depends(require_public_card_enabled("citations"))], response_model=PublicBillOut, response_model_exclude_unset=True)
def contest_public_citation(body: ContestCitationIn, request: Request):
    ref = body.reference_number.strip().upper()
    reason = body.reason.strip()
    if not ref:
        raise field_error("Enter the citation number", "reference_number")
    if not reason:
        raise field_error("Say why you are contesting the citation", "reason")
    contact = ", ".join(c for c in (body.contact_email, body.contact_phone) if c)
    if not contact:
        raise field_error("Enter an email address or a phone number, so the city can reply", "contact_email", "contact_phone")
    with pool.connection() as conn, conn.transaction():
        load_verified_public_bill(conn, ref, body.verify, request)
        row = contest_bill(
            conn, "citation", ref, reason, contact_email=body.contact_email, contact_phone=body.contact_phone
        )
        if not row:
            if was_contested(conn, ref):
                raise HTTPException(status_code=409, detail="Citation has already been contested")
            raise HTTPException(status_code=404, detail="Unpaid citation not found")
        mail.send_notification_email(
            "citations_contested",
            f"[DocketHall] Citation Contested: {ref}",
            f"Citation {ref} was contested online.\nReason: {reason}\nReply to: {contact}",
            link_path="/app#citations-manage",
            request=request,
            conn=conn,
        )
        held = bool(body.contact_email) and not check_public_confirm_email_rate_limit(body.contact_email, "citation_contest")
        if body.contact_email and not held:
            mail.send_direct_email(
                [body.contact_email],
                f"[DocketHall] We received your contest of citation {ref}",
                f"Hello,\n\nThe city received your contest of citation {ref}. "
                "You do not need to send it again. We email you when the city has decided it.",
                link_path=f"/pay?ref={quote(ref, safe='')}",
                request=request,
                conn=conn,
            )
    return row_to_bill(row, include_private=False) | ({"receipt_held_back": True} if held else {})
