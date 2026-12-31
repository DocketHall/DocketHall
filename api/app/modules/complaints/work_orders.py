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

"""Public works orders and 311 requests: adding, changing, finding and deleting them."""
from __future__ import annotations

from typing import get_args
import io
import mimetypes
import os
import secrets

from fastapi import HTTPException, Request
from psycopg.errors import ForeignKeyViolation

from ...text.stand_ins import ANONYMOUS
from ...messages import mail, webhooks
from ...registry.file_use import remove_unused_files
from ...saving.ask_first import ask_first, ask_to_delete
from ...messages.told import was_told, who_is_told
from ...auth.sessions import current_user
from ...audit import record_audit
from ...values.civic_time import city_today
from ...db import pool
from ...storage.document_privacy import without_private_details
from ...values.field_errors import field_error
from ...messages.mail import send_notification_email
from ...values.money import format_cents, read_cents
from ...limits.public_limits import enforce_visitor_limit, may_email_staff
from ...db.rows import Conn, Row, require_row
from ...storage import (
    WORK_ORDER_PHOTO, StoredFile, document_bucket, document_storage, open_stored_file, staged_object,
    validate_document_upload,
)
from ...tenancy import tenant_object_key
from ...saving.writes import NOW
from . import work_order_queries as queries
from ...messages.receipts import send_receipt
from .case_view import iso_or_empty
from .documents import safe_filename
from .models import PublicWorkOrderIn, WorkOrderIn, WorkOrderPatch
from .numbers import ORDER_NUMBERS
from .queries import lock_case_number, now_unless_set
from .status_emails import work_order_news
from .links import work_order_link
from ...text.words import in_sentence
from .values import WorkOrderStatus

WO_PRIORITIES = ("low", "normal", "high", "emergency")
WO_STATUSES = get_args(WorkOrderStatus)


def _row_to_wo(r: Row) -> dict:
    return {
        "id": r["id"],
        "work_order_number": r["work_order_number"],
        "source_complaint_id": r["source_complaint_id"],
        "category": r["category"],
        "asset_id": r["asset_id"],
        "location": r["location"],
        "description": r["description"],
        "priority": r["priority"],
        "status": r["status"],
        "assigned_crew": r["assigned_crew"],
        "estimated_cost": format_cents(r["estimated_cost_cents"]),
        "reporter_name": r["reporter_name"],
        "reporter_email": r["reporter_email"],
        "completion_notes": r["completion_notes"],
        "completed_at": iso_or_empty(r["completed_at"]),
        "created_at": iso_or_empty(r["created_at"]),
        "updated_at": iso_or_empty(r["updated_at"]),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "asset_record_id": r["asset_record_id"],
        "has_photo": bool(r["photo_object_key"]),
    }


def _asset_with_tag(conn: Conn, typed: str) -> dict:
    """The columns that link an order to the asset with this tag, or to none when nothing was typed."""
    if not typed:
        return {"asset_id": "", "asset_record_id": None}
    asset = queries.asset_by_tag(conn, typed)
    if not asset:
        raise field_error(
            f"No asset has the tag “{typed}”. Check it under Assets & Preventive Maintenance, or leave this empty", "asset_id"
        )
    return {"asset_id": asset["asset_tag"], "asset_record_id": asset["id"]}


def _linked_asset(conn: Conn, record_id: int | None, typed_tag: str) -> dict:
    """The asset the order names by its record or, without one, by its tag."""
    if record_id is None:
        return _asset_with_tag(conn, typed_tag.strip())
    tag = queries.asset_tag(conn, record_id)
    if tag is None:
        raise HTTPException(status_code=400, detail="Referenced municipal asset not found")
    return {"asset_id": tag, "asset_record_id": record_id}


def create_work_order_row(conn: Conn, body: WorkOrderIn) -> dict:
    desc = body.description
    prio = body.priority.strip().lower()
    year = city_today(conn).year
    if body.source_complaint_id is not None and not queries.complaint_exists(conn, body.source_complaint_id):
        raise HTTPException(status_code=400, detail="Referenced complaint not found")
    values = {
        "work_order_number": f"WO-{year}-{secrets.token_hex(4).upper()}",
        "source_complaint_id": body.source_complaint_id,
        "category": body.category.strip() or "Pothole / Street",
        **_linked_asset(conn, body.asset_record_id, body.asset_id),
        "location": body.location.strip(),
        "description": desc,
        "priority": prio if prio in WO_PRIORITIES else "normal",
        "assigned_crew": body.assigned_crew.strip(),
        "estimated_cost_cents": read_cents(body.estimated_cost),
        "reporter_name": body.reporter_name.strip(),
        "reporter_email": body.reporter_email,
        "latitude": body.latitude,
        "longitude": body.longitude,
    }
    try:
        order_id = queries.insert_order(conn, values)
    except ForeignKeyViolation as exc:
        raise HTTPException(status_code=400, detail="Referenced complaint or municipal asset not found") from exc
    number = f"WO-{year}-{order_id:04d}-{secrets.token_hex(4).upper()}"
    wo = _row_to_wo(queries.set_order_number(conn, order_id, number))
    webhooks.dispatch_webhook_event("work_order.created", {"id": wo["id"], "work_order_number": wo["work_order_number"], "category": wo["category"], "location": wo["location"]}, conn=conn)
    return wo


def add_public_request(body: PublicWorkOrderIn, request: Request) -> dict:
    """Add a 311 request from the public, and tell staff."""
    with pool.connection() as conn, conn.transaction():
        wo = create_work_order_row(conn, WorkOrderIn(**body.model_dump(), priority="normal"))
        if may_email_staff(conn, request, "complaints_work_order"):
            pin = ""
            if wo["latitude"] is not None and wo["longitude"] is not None:
                pin = f"\nMap pin: https://www.openstreetmap.org/?mlat={wo['latitude']}&mlon={wo['longitude']}&zoom=18"
            send_notification_email(
                "complaints_work_order",
                f"New 311 Request: {wo['work_order_number']}",
                f"Category: {wo['category']}\nLocation: {wo['location']}{pin}\nDescription: {wo['description']}",
                link_path=f"/app{work_order_link(wo['id'])}",
                conn=conn,
                actor=(current_user(request) or {}).get("username", ""),
            )
        number = wo["work_order_number"]
        held = send_receipt(
            conn,
            body.reporter_email,
            f"We received your 311 request {number}",
            f"Hello,\n\nThe city received your service request. Its number is {number}.\n\n"
            "To check on it, enter that number under Track 311 Work Order # on the city's website. "
            "We email you when work starts, when it is done, or if it is cancelled.",
            f"/#complaints/{number}",
            purpose="service_request",
        )
    if held:
        wo["receipt_held_back"] = True
    return wo


def _read_order(number: str) -> Row | None:
    with pool.connection() as conn:
        return queries.order_by_number(conn, number)


def look_up(work_order_number: str, request: Request) -> dict:
    if not work_order_number.strip():
        raise HTTPException(status_code=400, detail="Work order number is required")
    row = ORDER_NUMBERS.find(work_order_number, request, _read_order)
    if not row:
        raise HTTPException(status_code=404, detail="Work order not found")
    return {
        "work_order_number": row["work_order_number"],
        "category": row["category"],
        "location": row["location"],
        "priority": row["priority"],
        "status": row["status"],
        "assigned_crew": row["assigned_crew"],
        "completion_notes": row["completion_notes"],
        "completed_at": iso_or_empty(row["completed_at"]),
        "created_at": iso_or_empty(row["created_at"]),
    }


def find_orders(conn: Conn, status: str, limit: int, offset: int = 0, text: str = "") -> list[dict]:
    """Work orders for staff, on the screen and through the assistant."""
    return [_row_to_wo(r) for r in queries.find_orders(conn, status.strip().lower(), text.strip(), limit, offset)]


def _ask_for_another(conn: Conn, complaint_id: int) -> None:
    """Ask before a complaint gets another work order: two crews would be sent for one problem."""
    number = lock_case_number(conn, complaint_id)  # Locked, so that pressing the button twice makes one.
    made = [o for o in queries.orders_from_cases(conn, [complaint_id]).get(complaint_id, []) if o["status"] != "cancelled"]
    if made:
        ask_first(
            "another_order", f"Create another work order for complaint {number}?", button="Create Another",
            because=[f"{o['work_order_number']} was made from it already, and is {in_sentence('work_order_status', o['status'])}." for o in made],
        )


def add_work_order(body: WorkOrderIn, user: dict) -> dict:
    """Add a work order for staff."""
    with pool.connection() as conn:
        if body.source_complaint_id is not None:
            _ask_for_another(conn, body.source_complaint_id)
        wo = create_work_order_row(conn, body)
        record_audit(
            user["username"],
            "complaints.wo_create",
            "public_works_orders",
            str(wo["id"]),
            f"{wo['work_order_number']} ({wo['category']})",
            conn=conn,
        )
    return wo


def _order_changes(body: WorkOrderPatch) -> dict:
    """The columns to change. Fields left out keep their value."""
    changes = {name: value.strip() if isinstance(value, str) else value for name, value in body if value is not None}
    for field, allowed in (("status", WO_STATUSES), ("priority", WO_PRIORITIES)):
        if field in changes:
            changes[field] = changes[field].lower()
            if changes[field] not in allowed:
                raise HTTPException(status_code=400, detail=f"Invalid work order {field}")
    if "estimated_cost" in changes:  # An empty one takes the cost away.
        changes["estimated_cost_cents"] = read_cents(changes.pop("estimated_cost"))
    if changes.get("status") == "completed":
        changes["completed_at"] = now_unless_set("completed_at")
    return {**changes, "updated_at": NOW}


def _ask_to_cancel(conn: Conn, row: Row) -> None:
    ask_first(
        "cancel_order", f"Cancel work order {row['work_order_number']}?", button="Cancel Work Order", danger=True,
        because=[
            who_is_told(conn, [row["reporter_email"]], "that the work was cancelled") if row["reporter_email"] else "",
            "" if row["completion_notes"].strip() else
            "There are no Completion / Staff Notes, so whoever reported it is not told why. To give a reason, write it there first.",
        ],
    )


def _tell_reporter(conn: Conn, row: Row) -> bool:
    """Say how the request stands. Anyone can type someone else's address, so this repeats nothing the reporter typed."""
    headline, text = work_order_news(row["status"], row["work_order_number"], row["completion_notes"] or "")
    return bool(mail.send_direct_email(
        [row["reporter_email"]],
        f"311 Request {row['work_order_number']} — {headline}",
        f"Hello,\n\n{text}\n\nTo see its details, enter that number under Track 311 Work Order # on the city's website.",
        link_path=f"/#complaints/{row['work_order_number']}",
        conn=conn,
    ))


def edit_work_order(wo_id: int, body: WorkOrderPatch, user: dict) -> dict:
    """Change a work order, and tell the person who reported it when work starts or ends."""
    changes = _order_changes(body)
    with pool.connection() as conn, conn.transaction():
        before = queries.lock_order(conn, wo_id)
        if not before:
            raise HTTPException(status_code=404, detail="Work order not found")
        # Saved again with the same status, nothing new has happened.
        new_status = changes.get("status") if changes.get("status") != before["status"] else None
        if body.asset_record_id is not None or body.asset_id is not None:
            changes |= _linked_asset(conn, body.asset_record_id, body.asset_id or "")
        try:
            row = require_row(queries.update_order(conn, wo_id, changes))
        except ForeignKeyViolation as exc:
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found") from exc
        if new_status == "cancelled":
            _ask_to_cancel(conn, row)
        if new_status == "completed" and row["asset_record_id"]:
            queries.mark_maintained(conn, row["asset_record_id"])
        record_audit(
            user["username"],
            "complaints.wo_update",
            "public_works_orders",
            str(wo_id),
            f"Updated {row['work_order_number']} -> {in_sentence('work_order_status', row['status'])}",
            conn=conn,
        )
        if new_status == "completed":
            webhooks.dispatch_webhook_event("work_order.completed", {"id": row["id"], "work_order_number": row["work_order_number"], "category": row["category"], "location": row["location"]}, conn=conn)
        told = ""
        if row["reporter_email"] and new_status in ("in_progress", "completed", "cancelled"):
            told = was_told(row["reporter_email"], _tell_reporter(conn, row))
    return {**_row_to_wo(row), "told": told}


_NO_MORE_PHOTOS = "A photo can no longer be added to this request."
# From one internet address in a day, which a library or city hall may share.
_MAX_PHOTOS_PER_VISITOR = 50


def add_photo(work_order_number: str, filename: str | None, raw: bytes, request: Request) -> None:
    """The photo that goes with a 311 request. Whoever sent the request has its number."""
    order = ORDER_NUMBERS.find(work_order_number, request, _read_order)
    if not order:
        raise HTTPException(status_code=404, detail="Work order not found")
    with pool.connection() as conn:
        if not queries.takes_photo(conn, order["id"]):
            raise HTTPException(status_code=409, detail=_NO_MORE_PHOTOS)
    # Reading a picture takes far more work than sending one.
    enforce_visitor_limit(request, "service_request_photos", _MAX_PHOTOS_PER_VISITOR, 86400)
    name = safe_filename(os.path.basename(filename or "photo"))
    validate_document_upload(name, raw, kind=WORK_ORDER_PHOTO)
    # Where and with what it was taken is removed: it can say where the reporter lives.
    raw = without_private_details(name, raw)
    key = tenant_object_key(f"complaints/work-orders/{order['id']}/{secrets.token_hex(8)}_{name}")
    with (
        staged_object(document_storage(), document_bucket(), key, io.BytesIO(raw), length=len(raw)),
        pool.connection() as conn,
        conn.transaction(),
    ):
        if not queries.add_photo(conn, order["id"], key, name):
            raise HTTPException(status_code=409, detail=_NO_MORE_PHOTOS)
        record_audit(
            ANONYMOUS, "complaints.wo_photo", "public_works_orders", str(order["id"]),
            f"Photo added to {order['work_order_number']}", conn=conn,
        )


def open_photo(wo_id: int) -> tuple[StoredFile, str, str]:
    """A request's photo, its media type and its name."""
    with pool.connection() as conn:
        photo = queries.order_photo(conn, wo_id)
    if not photo:
        raise HTTPException(status_code=404, detail="This work order has no photo")
    stored = open_stored_file(photo["photo_object_key"])
    name = safe_filename(photo["photo_filename"])
    return stored, mimetypes.guess_type(name)[0] or "application/octet-stream", name


def delete_order(wo_id: int, user: dict) -> None:
    with pool.connection() as conn:
        deleted = queries.delete_order(conn, wo_id)
        if deleted is None:
            raise HTTPException(status_code=404, detail="Work order not found")
        ask_to_delete(f"work order {deleted['work_order_number']}", because=["Its photo is deleted too."] if deleted["photo_object_key"] else [])
        record_audit(
            user["username"],
            "complaints.wo_delete",
            "public_works_orders",
            str(wo_id),
            f"Deleted {deleted['work_order_number']}",
            conn=conn,
        )
    remove_unused_files([deleted["photo_object_key"]])
