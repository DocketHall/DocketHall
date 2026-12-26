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
"""Asking the city to verify an address, and the staff screen where that is decided. The rules are in ``residency.py``."""
from __future__ import annotations

import io
import os
from typing import Annotated, Literal
import urllib.parse
import uuid
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel, Field

from .dates import long_date
from . import residency, saved_contact, tenancy
from .audit import record_audit
from .auth.config import require_not_demo_mode
from .auth.sessions import require_authenticated, require_permission
from .civic_time import city_timezone
from .db import pool
from .field_errors import field_error
from .mail import send_direct_email
from .offers import AddressRecord, AddressRecords
from .paging import Limit, Offset, cut_pages
from .rate_limit import rate_limiter
from .registry import find_offers
from .rows import Conn, Row
from .storage import (
    document_bucket, get_storage_client, open_stored_file, remove_storage_objects, staged_object, StoredFileResponse,
    validate_document_upload,
)

my_router = APIRouter(prefix="/api/my-account/addresses", tags=["my-account"])
router = APIRouter(prefix="/api/residency", tags=["residency"])

MAX_PROOF_BYTES = 8 * 1024 * 1024
PROOF_EXTS = frozenset({".pdf", ".png", ".jpg", ".jpeg", ".webp", ".heic"})
REQUESTS_PER_DAY = 10

ProofKind = Literal["utility_bill", "lease", "tax_statement", "photo_id", "other"]
Connection = Literal["owner", "renter", "manager", "business", "other"]


# ------------------------------------------------------------------ for the person themselves


def _own_account(user: dict) -> int:
    if user.get("is_platform_support"):
        raise HTTPException(status_code=400, detail="Platform support sessions do not have a local profile")
    return user["id"]


def _read_proof(file: UploadFile | None) -> tuple[str, bytes, str] | None:
    """The name, content and type of the file, if one was sent."""
    if file is None or not file.filename:
        return None
    raw = file.file.read(MAX_PROOF_BYTES + 1)
    if len(raw) > MAX_PROOF_BYTES:
        raise field_error("The file must be 8 MB or smaller", "file", status_code=413)
    name = os.path.basename(file.filename)[:200]
    wrong_kind = "Send a PDF or a photo (JPG, PNG, WebP or HEIC)"
    if os.path.splitext(name)[1].lower() not in PROOF_EXTS:
        raise field_error(wrong_kind, "file")
    try:
        return name, raw, validate_document_upload(name, raw, allowed_exts=PROOF_EXTS)
    except HTTPException as exc:
        # The kind is one that is taken, so say what is wrong with this file.
        raise field_error(str(exc.detail), "file", status_code=exc.status_code) from None


def _ask(user_id: int, username: str, address_id: int, values: dict) -> dict:
    with pool.connection() as conn, conn.transaction():
        saved_contact.lock_account(conn, user_id)
        address = saved_contact.address_row(conn, user_id, address_id)
        if not address:
            raise HTTPException(status_code=404, detail="Address not found")
        rules = residency.load_settings(conn)
        if not rules["enabled"]:
            raise HTTPException(status_code=409, detail="The city does not verify addresses online. Please contact city hall.")
        if address["connection"] not in rules["connections"]:
            raise HTTPException(
                status_code=409, detail="The city does not verify addresses for this connection. Contact city hall if you have questions."
            )
        if rules["must_live_there"] and not values["lives_there"]:
            raise field_error("The city verifies only people who live at the address", "lives_there")
        if residency.is_waiting(conn, address_id):
            raise HTTPException(status_code=409, detail="The city already has your request for this address")
        residency.ask(conn, user_id, address, values)
        # Staff read the audit log, so it does not say which address.
        record_audit(username, "residency.requested", "users", user_id, "Asked to have an address verified", conn=conn)
        return {"addresses": saved_contact.addresses_of(conn, user_id)}


@my_router.post("/{address_id}/verification", status_code=201)
def ask_to_verify(
    address_id: int,
    proof_kind: Annotated[ProofKind, Form()],
    lives_there: Annotated[bool, Form()] = False,
    in_person: Annotated[bool, Form()] = False,
    file: Annotated[UploadFile | None, File()] = None,
    user: dict = Depends(require_authenticated),
):
    """Send proof of an address, or say that it will be shown at city hall."""
    require_not_demo_mode("Verifying an address")
    user_id = _own_account(user)
    proof = None if in_person else _read_proof(file)
    if not proof and not in_person:
        raise field_error("Add a file, or choose to show your proof at city hall", "file")
    account = f"{tenancy.get_current_tenant_slug() or 'default'}:{user_id}"
    allowed, _, retry_after = rate_limiter.check("address_verification", account, REQUESTS_PER_DAY, 86400)
    if not allowed:
        raise HTTPException(
            status_code=429, detail="You have sent many requests today. Please try again tomorrow, or contact city hall.",
            headers={"Retry-After": str(retry_after)},
        )
    values = {"proof_kind": proof_kind, "lives_there": lives_there}
    if not proof:
        return _ask(user_id, user["username"], address_id, values)
    name, raw, content_type = proof
    key = tenancy.tenant_object_key(f"address-proofs/{uuid.uuid4().hex}{os.path.splitext(name)[1].lower()}")
    with staged_object(get_storage_client(), document_bucket(), key, io.BytesIO(raw), length=len(raw), content_type=content_type):
        return _ask(user_id, user["username"], address_id, {**values, "proof_file_key": key, "proof_file_name": name})


@my_router.delete("/{address_id}/verification")
def withdraw_request(address_id: int, user: dict = Depends(require_authenticated)):
    require_not_demo_mode("Verifying an address")
    user_id = _own_account(user)
    with pool.connection() as conn, conn.transaction():
        saved_contact.lock_account(conn, user_id)
        found, files = residency.withdraw(conn, user_id, address_id)
        if not found:
            raise HTTPException(status_code=409, detail="There is no request to withdraw. The city may have just answered it.")
        record_audit(user["username"], "residency.withdrawn", "users", user_id, "Withdrew a request to verify an address", conn=conn)
        addresses = saved_contact.addresses_of(conn, user_id)
    remove_storage_objects(files)
    return {"addresses": addresses}


# ------------------------------------------------------------------ for staff


class SettingsIn(BaseModel):
    enabled: bool
    connections: list[Connection] = Field(..., min_length=1, max_length=5)
    must_live_there: bool
    owner_years: int = Field(..., ge=1, le=10)
    renter_years: int = Field(..., ge=1, le=10)


class ApproveIn(BaseModel):
    # What staff saw, which may not be what the person said they would send.
    proof_kind: ProofKind


class ReasonIn(BaseModel):
    reason: str = Field(..., min_length=1, max_length=500)


def _name(row: Row) -> str:
    return " ".join(part for part in (row["first_name"], row["last_name"]) if part) or row["username"]


def _hint(row: Row, record: AddressRecord) -> str:
    """Says whether the names agree, but not the name: this person may not be allowed to see that record."""
    surname = residency.address_words(row["last_name"])
    if not surname or not record.name.strip():
        return f"{record.label} at this address."
    same = set(surname) <= set(residency.address_words(record.name))
    return f"{record.label} at this address, in {'a matching' if same else 'a different'} last name."


def _hints(conn: Conn, rows: list[Row]) -> dict[int, list[str]]:
    """What the city's own records say about each address. Never enough to decide by."""
    streets = {row["id"]: residency.address_words(row["address_text"].split(",")[0]) for row in rows}
    numbers = sorted({words[0] for words in streets.values() if words})
    records = [record for offer in find_offers(AddressRecords) for record in offer.by_house_number(conn, numbers)]
    at = [(residency.address_words(record.address), record) for record in records]
    verified = residency.verified_at(conn, [row["household_key"] for row in rows])
    hints: dict[int, list[str]] = {}
    for row in rows:
        street = streets[row["id"]]
        found = dict.fromkeys(_hint(row, record) for words, record in at if street and words[:len(street)] == street)
        others = {v["user_id"] for v in verified if v["household_key"] == row["household_key"]} - {row["user_id"]}
        hints[row["id"]] = list(found)[:5]
        if others:
            hints[row["id"]].append(f"Other people verified at this address: {len(others)}.")
    return hints


def _for_staff(row: Row, zone: ZoneInfo) -> dict:
    """`requested_on` and `decided_on` are the city's days: the database keeps times in UTC."""
    return {
        "id": row["id"],
        "name": _name(row),
        "email": row["email"] or "",
        "phone": row["phone"],
        "address": row["address_text"],
        "connection": row["connection"],
        "lives_there": row["lives_there"],
        "proof_kind": row["proof_kind"],
        "has_file": bool(row["proof_file_key"]),
        "file_name": row["proof_file_name"],
        "requested_on": row["requested_at"].astimezone(zone).date().isoformat(),
        "decided_by": row["decided_by"],
        "decided_on": row["decided_at"].astimezone(zone).date().isoformat() if row["decided_at"] else "",
        "expires_on": row["expires_on"].isoformat() if row["expires_on"] else "",
    }


@router.get("/requests")
def list_requests(
    response: Response, limit: Limit = 50, offset: Offset = 0, _: dict = Depends(require_permission("residents.verify")),
):
    """Addresses waiting for a decision, oldest first."""
    with pool.connection() as conn:
        rows = residency.requests_waiting(conn, limit + 1, offset)
        hints = _hints(conn, rows)
        zone = city_timezone(conn)
    return cut_pages(response, {"requests": [{**_for_staff(row, zone), "hints": hints[row["id"]]} for row in rows]}, limit, offset)


@router.get("/verified")
def list_verified(
    response: Response, search: str = Query("", max_length=200), limit: Limit = 50, offset: Offset = 0,
    _: dict = Depends(require_permission("residents.verify")),
):
    with pool.connection() as conn:
        rows = residency.verified_people(conn, search, limit + 1, offset)
        zone = city_timezone(conn)
    return cut_pages(response, {"people": [_for_staff(row, zone) for row in rows]}, limit, offset)


@router.get("/requests/{request_id}/proof")
def read_proof(request_id: int, _: dict = Depends(require_permission("residents.verify"))):
    with pool.connection() as conn:
        row = residency.request_row(conn, request_id)
    if not row or not row["proof_file_key"]:
        raise HTTPException(status_code=404, detail="There is no file. It is deleted once a request is decided.")
    return StoredFileResponse(
        open_stored_file(row["proof_file_key"], MAX_PROOF_BYTES),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(row['proof_file_name'] or 'proof')}",
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


def _tell(conn: Conn, row: Row, subject: str, text: str, request: Request) -> None:
    if row["email"]:
        send_direct_email([row["email"]], f"[DocketHall] {subject}", text, link_path="/app/my-account", request=request, conn=conn)


def _locked(conn: Conn, request_id: int, status: str, gone: str) -> Row:
    row = residency.request_row(conn, request_id, lock=True)
    if not row:
        raise HTTPException(status_code=404, detail="Request not found")
    if row["status"] != status:
        raise HTTPException(status_code=409, detail=gone)
    return row


_ANSWERED = "This request was already answered or withdrawn"


@router.post("/requests/{request_id}/approve")
def approve(request_id: int, body: ApproveIn, request: Request, user: dict = Depends(require_permission("residents.verify"))):
    require_not_demo_mode("Verifying an address")
    with pool.connection() as conn, conn.transaction():
        row = _locked(conn, request_id, "waiting", _ANSWERED)
        until = residency.last_day(conn, row["connection"])
        files = residency.decide(
            conn, row, "approved", decided_by=user["username"], proof_kind=body.proof_kind, expires_on=until,
        )
        record_audit(
            user["username"], "residency.approved", "users", row["user_id"],
            f"Verified an address for '{row['username']}' until {until}. Proof: {residency.PROOF_KINDS[body.proof_kind]}", conn=conn,
        )
        _tell(
            conn, row, "Your address is verified",
            f"The city has verified your address: {row['address_text']}.\nThis lasts until {long_date(until)}. "
            "Changing the address on your account ends it.\n\nAny file you sent as proof is now being deleted.", request,
        )
    remove_storage_objects(files)
    return {"expires_on": until.isoformat()}


@router.post("/requests/{request_id}/decline")
def decline(request_id: int, body: ReasonIn, request: Request, user: dict = Depends(require_permission("residents.verify"))):
    require_not_demo_mode("Verifying an address")
    reason = _reason(body)
    with pool.connection() as conn, conn.transaction():
        row = _locked(conn, request_id, "waiting", _ANSWERED)
        files = residency.decide(conn, row, "declined", decided_by=user["username"], reason=reason)
        record_audit(
            user["username"], "residency.declined", "users", row["user_id"],
            f"Did not verify an address for '{row['username']}'", conn=conn,
        )
        _tell(
            conn, row, "Your address could not be verified",
            f"The city could not verify your address: {row['address_text']}.\nReason: {reason}\n\n"
            "You can ask again under My Account. Any file you sent as proof is now being deleted.", request,
        )
    remove_storage_objects(files)
    return {"declined": True}


def _reason(body: ReasonIn) -> str:
    reason = body.reason.strip()
    if not reason:
        raise field_error("Enter a reason. The resident sees it.", "reason")
    return reason


@router.post("/verified/{request_id}/end")
def end_verification(request_id: int, body: ReasonIn, request: Request, user: dict = Depends(require_permission("residents.verify"))):
    """For someone who moved away, or was approved by mistake."""
    require_not_demo_mode("Verifying an address")
    reason = _reason(body)
    with pool.connection() as conn, conn.transaction():
        row = _locked(conn, request_id, "approved", "This address is no longer verified")
        residency.decide(conn, row, "ended", decided_by=user["username"], reason=reason)
        record_audit(
            user["username"], "residency.ended", "users", row["user_id"],
            f"Ended the verified address of '{row['username']}'", conn=conn,
        )
        _tell(
            conn, row, "Your address is no longer verified",
            f"The city no longer counts this address as verified: {row['address_text']}.\nReason: {reason}\n\n"
            "If this is wrong, contact city hall or ask again under My Account.", request,
        )
    return {"ended": True}


@router.get("/settings")
def get_settings(_: dict = Depends(require_permission("residents.verify", "settings.manage"))):
    with pool.connection() as conn:
        return residency.load_settings(conn)


@router.put("/settings")
def save_settings(body: SettingsIn, user: dict = Depends(require_permission("settings.manage"))):
    require_not_demo_mode("Changing who counts as a resident")
    with pool.connection() as conn, conn.transaction():
        residency.save_settings(conn, body.model_dump())
        record_audit(user["username"], "residency.settings_updated", "residency", "settings", "Updated who counts as a resident", conn=conn)
        return residency.load_settings(conn)
