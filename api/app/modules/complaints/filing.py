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

"""Filing a complaint, and the token that lets someone without an account add files to it."""
from __future__ import annotations

import hashlib
import secrets

from fastapi import Request

from ... import webhooks
from ...civic_time import city_today
from ...dates import saved_date
from ...db import pool
from ...field_errors import field_error
from ...mail import send_notification_email
from ...public_limits import may_email_staff
from . import queries
from .messages import confirm_receipt
from .case_view import fetch_activity, fetch_docs, serialize_private
from .models import ComplaintCreateIn
from .schema import VALID_CHANNELS


def hash_upload_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _channel(body: ComplaintCreateIn, allow_staff_channel: bool) -> str:
    channel = (body.intake_channel or "written").strip().lower()
    if channel not in VALID_CHANNELS or (channel == "oral" and not allow_staff_channel):
        return "written"
    return channel


def _contact_details(body: ComplaintCreateIn, is_anonymous: bool) -> dict:
    """Who complained, which an anonymous complaint never keeps."""
    return {
        f"complainant_{part}": "" if is_anonymous else getattr(body, f"complainant_{part}").strip()
        for part in ("name", "email", "phone", "address")
    }


def _filed_as(user: dict | None, contact: dict, *, is_anonymous: bool, oral: bool, allow_staff_channel: bool) -> dict | None:
    """The account the complaint belongs to, or None.

    Staff log paper complaints for others, often unsigned. Link a filing to the staff
    member only when the complainant details are recognizably their own.
    """
    if is_anonymous or not user:
        return None
    name, email = contact["complainant_name"].lower(), contact["complainant_email"].lower()
    is_own = name == user["username"].lower() or (bool(email) and email == (user.get("email") or "").lower())
    on_behalf = allow_staff_channel and (oral or not is_own)
    return None if on_behalf else user


def create_complaint_row(
    body: ComplaintCreateIn,
    user: dict | None,
    allow_staff_channel: bool,
    request: Request | None = None,
) -> dict:
    conduct = body.conduct_description.strip()
    if not conduct:
        raise field_error("Conduct description is required", "conduct_description")

    # The public form sends a calendar date. Older callers may send words, which are kept as written.
    observed = saved_date(body.date_observed)
    if observed and observed > city_today():
        raise field_error("The date observed cannot be in the future", "date_observed")

    channel = _channel(body, allow_staff_channel)
    is_anonymous = bool(body.is_anonymous) or channel == "anonymous"
    contact = _contact_details(body, is_anonymous)
    owner = _filed_as(user, contact, is_anonymous=is_anonymous, oral=channel == "oral", allow_staff_channel=allow_staff_channel)
    shown_channel = "anonymous" if is_anonymous else channel
    address = body.subject_property_address.strip()
    year = city_today().year
    upload_token = "" if owner else secrets.token_urlsafe(32)

    with pool.connection() as conn, conn.transaction():
        cid = queries.insert_case(conn, {
            "complaint_number": f"CMP-{year}-{secrets.token_hex(6)}",
            "intake_channel": shown_channel,
            "is_anonymous": is_anonymous,
            "is_real_property_complaint": body.is_real_property_complaint,
            "complainant_user_id": owner["id"] if owner else None,
            "complainant_username": owner["username"] if owner else "",
            **contact,
            "subject_property_address": address,
            "subject_person_name": body.subject_person_name.strip(),
            "ordinance_section": body.ordinance_section.strip(),
            "conduct_description": conduct,
            "date_observed": body.date_observed.strip(),
            "latitude": body.latitude,
            "longitude": body.longitude,
            "upload_token_hash": hash_upload_token(upload_token) if upload_token else "",
        })
        number = f"CMP-{year}-{cid:04d}-{secrets.token_hex(4).upper()}"
        row = queries.set_case_number(conn, cid, number)
        queries.claim_by_email(conn, complaint_id=cid)
        actor = "anonymous" if is_anonymous else (user["username"] if user else "public")
        queries.add_activity(conn, cid, "submitted", actor, f"Complaint {number} filed ({shown_channel}). No filing fee.")
        docs = fetch_docs(conn, cid, include_confidential=True)
        activity = fetch_activity(conn, cid, include_internal=False)
        if allow_staff_channel or may_email_staff(request, "complaints_submitted"):
            send_notification_email(
                "complaints_submitted",
                f"[DocketHall] New Complaint {number}",
                f"Complaint {number} ({shown_channel}) was filed"
                + (f" regarding {address}" if address else "")
                + ".\n\n(Complainant identity is kept confidential per applicable public-records law.)",
                link_path=f"/app#complaints-manage/{cid}",
                request=request,
                conn=conn,
                not_to=(user or {}).get("email", ""),
            )
        held = confirm_receipt(
            conn,
            contact["complainant_email"],
            f"[DocketHall] We received your code complaint {number}",
            f"Hello,\n\nThe city received your code complaint. Its number is {number}.\n\n"
            "Keep this number: it is how you check on the complaint. We email you when its status changes.",
            f"/#complaints/{number}",
            request,
            purpose="complaint",
        )
        webhooks.dispatch_webhook_event("complaint.created", {"id": cid, "reference_number": number, "status": "submitted", "category": channel}, conn=conn)
    out = serialize_private(row, docs=docs, activity=activity, include_internal=False)
    if upload_token:
        out["upload_token"] = upload_token
    if held:
        out["receipt_held_back"] = True
    return out
