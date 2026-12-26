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

"""Spot reservation endpoints: public checkout and staff management.

Each checks the request and the permission, and records staff changes. The rules are in ``layout``, ``periods``,
``buying`` and ``staff_orders``, and the SQL in ``queries``.
"""
from __future__ import annotations

import json
import os
from typing import Annotated
import urllib.parse

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import require_permission
from ...confirm_pages import email_link_page
from ...dates import shown_date
from ...db import pool
from ...field_errors import field_error
from ...offers import PermitSales
from ...paging import Limit, Offset, cut_page
from ...registry import find_offer, get_hidden_home_cards
from ...storage import validate_document_upload
from . import buying, layout, periods, staff_orders
from .answers import PublicSpotMapOut, PublicSpotOrderOut, ReleasedOut, SpotPeriodsOut
from .models import (
    BookingPatch, CancelIn, GroupIn, GroupPatch, HoldIn, MapIn, MapPatch, PaymentIn, PeriodIn, SpotPatch, StaffOrderIn,
)

router = APIRouter(prefix="/api/calendar/spots", tags=["spots"])

ATTACHMENT_EXTS = frozenset({".pdf", ".jpg", ".jpeg", ".png", ".webp", ".heic"})


def _require_shown() -> None:
    """The public side is part of Reservations & Rentals, so it is hidden with that card."""
    if "reservations" in get_hidden_home_cards():
        raise HTTPException(status_code=404, detail='Public feature "reservations" is disabled')


_PUBLIC = [Depends(_require_shown)]


# ------------------------------------------------------------------ public


@router.get("/public", dependencies=_PUBLIC, response_model=SpotPeriodsOut, response_model_exclude_unset=True)
def list_public_periods(response: Response, limit: Limit = 50, offset: Offset = 0):
    """Periods that are on sale or coming up, with the maps each one covers."""
    page = cut_page(response, buying.public_periods(limit + 1, offset), limit, offset)
    return {"periods": [p for p in page if p["maps"]]}


@router.get(
    "/public/periods/{period_id}/maps/{map_id}", dependencies=_PUBLIC,
    response_model=PublicSpotMapOut, response_model_exclude_unset=True,
)
def public_map(period_id: int, map_id: int):
    """One diagram. Each spot is open or not; nothing says who holds it."""
    return buying.public_map(period_id, map_id)


@router.post(
    "/public/orders", status_code=201, dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut, response_model_exclude_unset=True,
)
def hold_spots(body: HoldIn, request: Request):
    require_not_demo_mode("Online reservations")
    return buying.hold_spots(body, request)


@router.get(
    "/public/orders/{order_number}", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut, response_model_exclude_unset=True,
)
def get_public_order(order_number: str):
    return buying.get_order(order_number)


@router.delete(
    "/public/orders/{order_number}", dependencies=_PUBLIC,
    response_model=ReleasedOut, response_model_exclude_unset=True,
)
def release_order(order_number: str):  # audit-exempt: a buyer dropping their own unpaid hold
    require_not_demo_mode("Releasing reservations")
    buying.release(order_number)
    return {"released": True}


@router.post(
    "/public/orders/{order_number}/extend", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut, response_model_exclude_unset=True,
)
def extend_hold(order_number: str):  # audit-exempt: a buyer asking for more time on their own unpaid hold
    """More time to finish, within the limit on how long unpaid spots may be held."""
    require_not_demo_mode("Online reservations")
    return buying.extend_hold(order_number)


def _read_application(payload: str) -> buying.Application:
    try:
        data = json.loads(payload)
        application = buying.Application(
            address=str(data.get("address") or "").strip(),
            waiver_accepted=bool(data.get("waiver_accepted")),
            answers={int(k): dict(v) for k, v in (data.get("answers") or {}).items()},
        )
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(status_code=400, detail="Invalid application details") from None
    if len(application.address) > 300:
        raise field_error("Address must be 300 characters or fewer", "address")
    return application


def _read_attachment(file: UploadFile | None) -> buying.Attachment | None:
    if file is None or not file.filename:
        return None
    raw = file.file.read(staff_orders.MAX_ATTACHMENT_BYTES + 1)
    if len(raw) > staff_orders.MAX_ATTACHMENT_BYTES:
        raise field_error("The file must be 8 MB or smaller", "file", status_code=413)
    filename = os.path.basename(file.filename)[:200]
    try:
        content_type = validate_document_upload(filename, raw, allowed_exts=ATTACHMENT_EXTS)
    except HTTPException as exc:
        raise field_error(str(exc.detail), "file", status_code=exc.status_code) from None
    return buying.Attachment(filename, raw, content_type) if raw else None


@router.post(
    "/public/orders/{order_number}/details", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut, response_model_exclude_unset=True,
)
def save_order_details(
    order_number: str,
    payload: Annotated[str, Form(max_length=40_000)],
    file: Annotated[UploadFile | None, File()] = None,
):
    """Application answers, address, waiver and attachment for a held order."""
    require_not_demo_mode("Online reservations")
    return buying.save_application(order_number, _read_application(payload), _read_attachment(file))


@router.post(
    "/public/orders/{order_number}/pay-later", dependencies=_PUBLIC,
    response_model=PublicSpotOrderOut, response_model_exclude_unset=True,
)
def promise_to_pay(order_number: str, request: Request):
    """Keep the spots while the buyer brings or drops off payment. No permit until it arrives."""
    require_not_demo_mode("Online reservations")
    return buying.promise_to_pay(order_number, request)


def _spots_in(order: dict) -> str:
    return f"{order['period']['name']}: " + ", ".join(f"{b['map_name']} #{b['spot_label']}" for b in order["bookings"])


def _confirm_link_invalid() -> HTMLResponse:
    return email_link_page(
        "Confirmation Link Invalid",
        "This link has expired or was already used. If you still need the spots, choose them again under Reservations & Rentals.",
        status_code=404,
    )


@router.get("/public/confirm", response_class=HTMLResponse, dependencies=_PUBLIC)
def confirm_order_page(token: str = Query(..., min_length=8, max_length=128)):
    order = buying.find_unconfirmed(token)
    if not order:
        return _confirm_link_invalid()
    return email_link_page(
        "Keep Your Spots",
        f"Reserve {_spots_in(order)}, and pay ${order['total_cents'] / 100:.2f} {'online, ' if order['online_payment'] else ''}by check or in person?",
        action=buying.confirm_link(token.strip()),
        button="Keep My Spots",
    )


@router.post("/public/confirm", response_class=HTMLResponse, dependencies=_PUBLIC)
def confirm_order(token: str = Query(..., min_length=8, max_length=128)):
    require_not_demo_mode("Online reservations")
    try:
        order = buying.confirm(token)
    except HTTPException as exc:
        return email_link_page("Spots Not Reserved", f"{exc.detail}.", status_code=exc.status_code)
    if not order:
        return _confirm_link_invalid()
    return email_link_page(
        "Spots Reserved",
        f"{_spots_in(order)}. Pay ${order['total_cents'] / 100:.2f} by {shown_date(order['pay_by'])}, or the spots go back on sale. "
        f"Your reference number is {order['order_number']}."
        + (" We have also emailed you the payment link." if order["emails_payment_link"] else ""),
        link=order["payment_url"],
        link_text=f"Pay ${order['total_cents'] / 100:.2f} Online",
    )


# ------------------------------------------------------------------ staff: layout


@router.get("/maps")
def list_maps(_: dict = Depends(require_permission("calendar.manage"))):
    return layout.list_maps()


@router.get("/permit-types")
def list_permit_type_choices(_: dict = Depends(require_permission("calendar.manage"))):
    permits = find_offer(PermitSales, even_if_off=True)
    if not permits:
        return []
    with pool.connection() as conn:
        return [{"id": r["id"], "name": r["name"]} for r in permits.active_types(conn)]


@router.post("/maps", status_code=201)
def create_map(body: MapIn, user: dict = Depends(require_permission("calendar.manage"))):
    result = layout.create_map(body, may_choose_permit=has_permission(user, "permits.manage"))
    record_audit(user["username"], "spot_map.created", "spot_maps", result["id"], body.name)
    return result


@router.patch("/maps/{map_id}")
def update_map(map_id: int, body: MapPatch, user: dict = Depends(require_permission("calendar.manage"))):
    result = layout.update_map(map_id, body, may_choose_permit=has_permission(user, "permits.manage"))
    record_audit(user["username"], "spot_map.updated", "spot_maps", map_id, result["name"])
    return result


@router.delete("/maps/{map_id}")
def delete_map(map_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting spot maps")
    name = layout.delete_map(map_id)
    record_audit(user["username"], "spot_map.deleted", "spot_maps", map_id, name)
    return {"deleted": True}


@router.post("/maps/{map_id}/groups", status_code=201)
def add_group(map_id: int, body: GroupIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Add a block of rows x cols spots, numbered left to right, then top to bottom."""
    result = layout.add_group(map_id, body)
    record_audit(user["username"], "spot_group.created", "spot_maps", map_id, body.label)
    return result


@router.patch("/groups/{group_id}")
def update_group(group_id: int, body: GroupPatch, user: dict = Depends(require_permission("calendar.manage"))):
    result = layout.update_group(group_id, body)
    record_audit(user["username"], "spot_group.updated", "spot_groups", group_id, "")
    return result


@router.delete("/groups/{group_id}")
def delete_group(group_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting spot groups")
    result = layout.delete_group(group_id)
    record_audit(user["username"], "spot_group.deleted", "spot_groups", group_id, "")
    return result


@router.patch("/spots/{spot_id}")
def update_spot(spot_id: int, body: SpotPatch, user: dict = Depends(require_permission("calendar.manage"))):
    result = layout.update_spot(spot_id, body)
    record_audit(user["username"], "spot.updated", "spots", spot_id, "")
    return result


# ------------------------------------------------------------------ staff: periods


@router.get("/periods")
def list_periods(_: dict = Depends(require_permission("calendar.manage"))):
    return periods.list_periods()


@router.post("/periods", status_code=201)
def create_period(body: PeriodIn, user: dict = Depends(require_permission("calendar.manage"))):
    result = periods.create_period(body)
    record_audit(user["username"], "spot_period.created", "spot_periods", result["id"], body.name)
    return result


@router.put("/periods/{period_id}")
def replace_period(period_id: int, body: PeriodIn, user: dict = Depends(require_permission("calendar.manage"))):
    result = periods.replace_period(period_id, body)
    record_audit(user["username"], "spot_period.updated", "spot_periods", period_id, body.name)
    return result


@router.post("/periods/{period_id}/copy", status_code=201)
def copy_period(period_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    """Next year's period: same maps, price and form, every date moved one year on."""
    result = periods.copy_period(period_id)
    record_audit(user["username"], "spot_period.copied", "spot_periods", result["id"], result["name"])
    return result


@router.delete("/periods/{period_id}")
def delete_period(period_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting reservation periods")
    name = periods.delete_period(period_id)
    record_audit(user["username"], "spot_period.deleted", "spot_periods", period_id, name)
    return {"deleted": True}


@router.post("/periods/{period_id}/release-unpaid")
def release_unpaid_orders(period_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    """Put the spots of every reservation of a period that awaits payment back on sale."""
    require_not_demo_mode("Releasing reservations")
    released = staff_orders.release_all_unpaid(period_id)
    for order_id, number in released:
        record_audit(user["username"], "spot_order.released", "spot_orders", order_id, number)
    return {"released": len(released)}


# ------------------------------------------------------------------ staff: orders


@router.get("/orders")
def list_orders(
    response: Response,
    period_id: int,
    q: str = Query("", max_length=100),
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    """Paid and held orders for one period. Abandoned checkouts are left out."""
    return cut_page(response, staff_orders.list_orders(period_id, q, limit + 1, offset), limit, offset)


@router.post("/orders", status_code=201)
def create_staff_order(body: StaffOrderIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Record a paper application. The spots are taken only with both application and payment."""
    result = staff_orders.create_order(body, user["username"])
    record_audit(user["username"], "spot_order.counter_sale", "spot_orders", result["id"], result["order_number"])
    return result


@router.post("/orders/{order_id}/payment")
def record_payment(order_id: int, body: PaymentIn, user: dict = Depends(require_permission("calendar.manage"))):
    """The check or cash promised online has arrived: the spots are now taken and permits issue."""
    result = staff_orders.record_payment(order_id, body, user["username"])
    record_audit(user["username"], "spot_order.payment_recorded", "spot_orders", order_id, result["order_number"])
    return result


@router.post("/orders/{order_id}/release")
def release_unpaid_order(order_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    """Put the spots of an unpaid reservation back on sale."""
    require_not_demo_mode("Releasing reservations")
    number = staff_orders.release(order_id)
    record_audit(user["username"], "spot_order.released", "spot_orders", order_id, number)
    return {"released": True}


@router.get("/orders/{order_id}/attachment")
def download_attachment(order_id: int, _: dict = Depends(require_permission("calendar.manage"))):
    name, data = staff_orders.read_attachment(order_id)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(name)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/bookings/{booking_id}")
def update_booking(booking_id: int, body: BookingPatch, user: dict = Depends(require_permission("calendar.manage"))):
    tag_number = body.tag_number.strip()
    staff_orders.tag_booking(booking_id, tag_number)
    record_audit(user["username"], "spot_booking.tagged", "spot_bookings", booking_id, body.tag_number)
    return {"id": booking_id, "tag_number": tag_number}


@router.post("/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: int, body: CancelIn, user: dict = Depends(require_permission("calendar.manage"))):
    """Free the spot, revoke its permit and, if asked, refund that spot's price."""
    require_not_demo_mode("Cancelling reservations")
    result, refunded = staff_orders.cancel_booking(booking_id, body, user["username"])
    record_audit(
        user["username"], "spot_booking.cancelled", "spot_bookings", booking_id,
        f"{result['order_number']}: refunded ${refunded / 100:.2f}" if refunded else result["order_number"],
    )
    return result
