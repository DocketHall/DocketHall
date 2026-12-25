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

import secrets

from fastapi import HTTPException, Request
from psycopg.errors import ForeignKeyViolation

from ... import mail, webhooks
from ...audit import record_audit
from ...civic_time import city_today
from ...db import pool
from ...field_errors import field_error
from ...mail import send_notification_email
from ...public_limits import may_email_staff
from ...rows import Conn, Row
from ...writes import NOW
from . import work_order_queries as queries
from .messages import confirm_receipt
from .case_view import iso_or_empty
from .models import PublicWorkOrderIn, WorkOrderIn, WorkOrderPatch
from .numbers import ORDER_NUMBERS
from .queries import now_unless_set

WO_PRIORITIES = ("low", "normal", "high", "emergency")
WO_STATUSES = ("open", "assigned", "in_progress", "completed", "cancelled")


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
        "estimated_cost": r["estimated_cost"],
        "reporter_name": r["reporter_name"],
        "reporter_email": r["reporter_email"],
        "completion_notes": r["completion_notes"],
        "completed_at": iso_or_empty(r["completed_at"]),
        "created_at": iso_or_empty(r["created_at"]),
        "updated_at": iso_or_empty(r["updated_at"]),
        "latitude": r["latitude"],
        "longitude": r["longitude"],
        "asset_record_id": r["asset_record_id"],
    }


def _asset_label(conn: Conn, body: WorkOrderIn) -> str:
    """The asset as typed or, when nothing was, the tag of the linked asset."""
    typed = body.asset_id.strip()
    if body.asset_record_id is None:
        return typed
    tag = queries.asset_tag(conn, body.asset_record_id)
    if tag is None:
        raise HTTPException(status_code=400, detail="Referenced municipal asset not found")
    return typed or tag


def create_work_order_row(conn: Conn, body: WorkOrderIn) -> dict:
    desc = body.description.strip()
    if not desc:
        raise field_error("Description is required", "description")
    prio = body.priority.strip().lower()
    year = city_today(conn).year
    if body.source_complaint_id is not None and not queries.complaint_exists(conn, body.source_complaint_id):
        raise HTTPException(status_code=400, detail="Referenced complaint not found")
    values = {
        "work_order_number": f"WO-{year}-{secrets.token_hex(4).upper()}",
        "source_complaint_id": body.source_complaint_id,
        "category": body.category.strip() or "Pothole / Street",
        "asset_id": _asset_label(conn, body),
        "location": body.location.strip(),
        "description": desc,
        "priority": prio if prio in WO_PRIORITIES else "normal",
        "assigned_crew": body.assigned_crew.strip(),
        "estimated_cost": body.estimated_cost.strip(),
        "reporter_name": body.reporter_name.strip(),
        "reporter_email": body.reporter_email.strip(),
        "latitude": body.latitude,
        "longitude": body.longitude,
        "asset_record_id": body.asset_record_id,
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
        if may_email_staff(request, "complaints_work_order"):
            send_notification_email(
                "complaints_work_order",
                f"[DocketHall] New 311 Request: {wo['work_order_number']}",
                f"Category: {wo['category']}\nLocation: {wo['location']}\nDescription: {wo['description']}",
                link_path="/app#complaints-manage/work_orders",
                request=request,
                conn=conn,
            )
        number = wo["work_order_number"]
        confirm_receipt(
            conn,
            body.reporter_email.strip(),
            f"[DocketHall] We received your 311 request {number}",
            f"Hello,\n\nThe city received your service request. Its number is {number}.\n\n"
            "To check on it, enter that number under Track 311 Work Order # on the city's website. "
            "We email you when work starts, when it is done, or if it is cancelled.",
            "/#complaints",
            request,
            purpose="service_request",
        )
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


def add_work_order(body: WorkOrderIn, user: dict) -> dict:
    """Add a work order for staff."""
    with pool.connection() as conn:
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
    if changes.get("status") == "completed":
        changes["completed_at"] = now_unless_set("completed_at")
    return {**changes, "updated_at": NOW}


def _tell_reporter(conn: Conn, row: Row) -> None:
    """Say how the request stands. Anyone can type someone else's address, so this repeats nothing the reporter typed."""
    mail.send_direct_email(
        [row["reporter_email"]],
        f"[DocketHall] 311 Request {row['work_order_number']} — {row['status'].replace('_', ' ').title()}",
        f"Hello,\n\n311 service request {row['work_order_number']} is now {row['status'].replace('_', ' ')}. "
        f"To see its details, enter that number under Track 311 Work Order # on the city's website.\n\n{row['completion_notes'] or ''}".strip(),
        link_path="/#complaints",
        conn=conn,
    )


def edit_work_order(wo_id: int, body: WorkOrderPatch, user: dict) -> dict:
    """Change a work order, and tell the person who reported it when work starts or ends."""
    changes = _order_changes(body)
    next_status = changes.get("status")
    with pool.connection() as conn, conn.transaction():
        # harmless: without this check the foreign key refuses an unknown asset with the same answer
        if body.asset_record_id is not None and queries.asset_tag(conn, body.asset_record_id) is None:
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found")
        try:
            row = queries.update_order(conn, wo_id, changes)
        except ForeignKeyViolation as exc:
            raise HTTPException(status_code=400, detail="Referenced municipal asset not found") from exc
        if not row:
            raise HTTPException(status_code=404, detail="Work order not found")
        if next_status == "completed" and row["asset_record_id"]:
            queries.mark_maintained(conn, row["asset_record_id"])
        record_audit(
            user["username"],
            "complaints.wo_update",
            "public_works_orders",
            str(wo_id),
            f"Updated {row['work_order_number']} -> {row['status']}",
            conn=conn,
        )
        if next_status == "completed":
            webhooks.dispatch_webhook_event("work_order.completed", {"id": row["id"], "work_order_number": row["work_order_number"], "category": row["category"], "location": row["location"]}, conn=conn)
        if row["reporter_email"] and "@" in row["reporter_email"] and next_status in ("in_progress", "completed", "cancelled"):
            _tell_reporter(conn, row)
    return _row_to_wo(row)


def delete_order(wo_id: int, user: dict) -> None:
    with pool.connection() as conn:
        number = queries.delete_order(conn, wo_id)
        if number is None:
            raise HTTPException(status_code=404, detail="Work order not found")
        record_audit(
            user["username"],
            "complaints.wo_delete",
            "public_works_orders",
            str(wo_id),
            f"Deleted {number}",
            conn=conn,
        )
