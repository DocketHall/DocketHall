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

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from ...refusals import NotFound, Refusal
from ...values.money import format_cents
from ...auth.config import require_not_demo_mode
from ...auth.roles import has_permission
from ...auth.sessions import current_user, in_person, require_permission, require_session_authenticated
from ...messages.confirm_pages import email_link_page
from ...values.dates import shown_date
from ...db import pool
from ...values.field_errors import field_error
from ...registry.offers import PermitSales
from ...answers.paging import Limit, Offset, Search, cut_page
from ...registry import find_offer, get_hidden_home_cards
from ...storage import SPOT_APPLICATION, read_upload, validate_document_upload
from . import buying, layout, periods, renewals, staff_orders, waitlist
from .answers import PublicSpotMapOut, PublicSpotOrderOut, PublicWaitlistOut, ReleasedOut, SpotPeriodsOut
from .models import (
    BookingPatch, CancelIn, GroupIn, GroupPatch, HoldIn, MapIn, MapPatch, OfferIn, PaymentIn, PeriodIn, SpotPatch, StaffOrderIn,
    WaitlistEntryIn, WaitlistEntryPatch, WaitlistJoinIn,
)
from ...answers import DeletedOut
from .staff_answers import (
    PermitTypeChoiceOut, RenewalsRemindedOut, SavedTagOut, SpotMapOut, SpotOrderOut, SpotRenewalOut, SpotsReleasedOut, StaffSpotPeriodOut,
    WaitlistEntryOut,
)

router = APIRouter(prefix="/api/calendar/spots", tags=["spots"])



def _require_shown() -> None:
    """The public side is part of Reservations & Rentals, so it is hidden with that card."""
    if "reservations" in get_hidden_home_cards():
        raise NotFound('Public feature "reservations" is disabled')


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
def public_map(period_id: int, map_id: int, request: Request):
    """One diagram. Each spot is open or not; nothing says who holds it."""
    return buying.public_map(period_id, map_id, in_person(current_user(request)))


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
        raise Refusal("Invalid application details") from None
    if len(application.address) > 300:
        raise field_error("Address must be 300 characters or fewer", "address")
    return application


def _read_attachment(file: UploadFile | None) -> buying.Attachment | None:
    if file is None or not file.filename:
        return None
    raw = read_upload(file, SPOT_APPLICATION)
    filename = os.path.basename(file.filename)[:200]
    try:
        content_type = validate_document_upload(filename, raw, kind=SPOT_APPLICATION)
    except Refusal as exc:
        raise field_error(str(exc.detail), "file", status_code=exc.status_code) from None
    return buying.Attachment(filename, raw, content_type)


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
def confirm_order_page(token: str = Query("", max_length=128)):
    order = buying.find_unconfirmed(token)
    if not order:
        return _confirm_link_invalid()
    return email_link_page(
        "Keep Your Spots",
        f"Reserve {_spots_in(order)}, and pay {format_cents(order['total_cents'])} {'online, ' if order['online_payment'] else ''}by check or in person?",
        action=buying.confirm_link(token.strip()),
        button="Keep My Spots",
    )


@router.post("/public/confirm", response_class=HTMLResponse, dependencies=_PUBLIC)
def confirm_order(token: str = Query("", max_length=128)):
    require_not_demo_mode("Online reservations")
    try:
        order = buying.confirm(token)
    except Refusal as exc:
        return email_link_page("Spots Not Reserved", f"{exc.detail}.", status_code=exc.status_code)
    if not order:
        return _confirm_link_invalid()
    return email_link_page(
        "Spots Reserved",
        f"{_spots_in(order)}. Pay {format_cents(order['total_cents'])} by {shown_date(order['pay_by'])}, or the spots go back on sale. "
        f"Your reference number is {order['order_number']}."
        + (" We have also emailed you the payment link." if order["emails_payment_link"] else ""),
        link=order["payment_url"],
        link_text=f"Pay {format_cents(order['total_cents'])} Online",
    )


@router.get("/public/maps/{map_id}/waitlist", dependencies=_PUBLIC, response_model=PublicWaitlistOut, response_model_exclude_unset=True)
def public_waitlist(map_id: int, request: Request):
    """How many people wait for a spot on a map, and the place of whoever is signed in."""
    return waitlist.public_waitlist(map_id, in_person(current_user(request)))


@router.post(
    "/public/maps/{map_id}/waitlist", status_code=201, dependencies=_PUBLIC,
    response_model=PublicWaitlistOut, response_model_exclude_unset=True,
)
def join_waitlist(map_id: int, body: WaitlistJoinIn, user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Joining a waiting list")
    # audit-exempt: join calls record_audit()
    return waitlist.join(map_id, body, user)


@router.delete("/public/maps/{map_id}/waitlist", dependencies=_PUBLIC, response_model=PublicWaitlistOut, response_model_exclude_unset=True)
def leave_waitlist(map_id: int, user: dict = Depends(require_session_authenticated)):
    require_not_demo_mode("Leaving a waiting list")
    # audit-exempt: leave calls record_audit()
    return waitlist.leave(map_id, user)


# ------------------------------------------------------------------ staff: waiting lists


@router.get("/maps/{map_id}/waitlist", response_model=list[WaitlistEntryOut], response_model_exclude_unset=True)
def list_waiting(map_id: int, _: dict = Depends(require_permission("spots.manage"))):
    return waitlist.list_waiting(map_id)


@router.post("/maps/{map_id}/waitlist", status_code=201, response_model=WaitlistEntryOut, response_model_exclude_unset=True)
def add_waiting(map_id: int, body: WaitlistEntryIn, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: add calls record_audit()
    return waitlist.add(map_id, body, user["username"])


@router.patch("/waitlist/{entry_id}", response_model=WaitlistEntryOut, response_model_exclude_unset=True)
def change_waiting(entry_id: int, body: WaitlistEntryPatch, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: change calls record_audit()
    return waitlist.change(entry_id, body, user["username"])


@router.delete("/waitlist/{entry_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def remove_waiting(entry_id: int, user: dict = Depends(require_permission("spots.manage"))):
    require_not_demo_mode("Changing a waiting list")
    # audit-exempt: remove calls record_audit()
    waitlist.remove(entry_id, user["username"])
    return {"deleted": True}


@router.post("/waitlist/{entry_id}/offer", response_model=WaitlistEntryOut, response_model_exclude_unset=True)
def offer_spot(entry_id: int, body: OfferIn, user: dict = Depends(require_permission("spots.manage"))):
    """Keep a free spot for somebody on the list, and email them."""
    require_not_demo_mode("Sending email")
    # audit-exempt: offer calls record_audit()
    return waitlist.offer(entry_id, body, user["username"])


@router.delete("/waitlist/{entry_id}/offer", response_model=WaitlistEntryOut, response_model_exclude_unset=True)
def take_back_offer(entry_id: int, user: dict = Depends(require_permission("spots.manage"))):
    require_not_demo_mode("Changing a waiting list")
    # audit-exempt: take_back calls record_audit()
    return waitlist.take_back(entry_id, user["username"])


# ------------------------------------------------------------------ staff: layout


@router.get("/maps", response_model=list[SpotMapOut], response_model_exclude_unset=True)
def list_maps(_: dict = Depends(require_permission("spots.manage"))):
    return layout.list_maps()


@router.get("/permit-types", response_model=list[PermitTypeChoiceOut], response_model_exclude_unset=True)
def list_permit_type_choices(_: dict = Depends(require_permission("spots.manage"))):
    permits = find_offer(PermitSales, even_if_off=True)
    if not permits:
        return []
    with pool.connection() as conn:
        return [{"id": r["id"], "name": r["name"]} for r in permits.active_types(conn)]


@router.post("/maps", status_code=201, response_model=SpotMapOut, response_model_exclude_unset=True)
def create_map(body: MapIn, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: create_map calls record_audit()
    return layout.create_map(body, user["username"], may_choose_permit=has_permission(user, "permits.manage"))


@router.patch("/maps/{map_id}", response_model=SpotMapOut, response_model_exclude_unset=True)
def update_map(map_id: int, body: MapPatch, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: update_map calls record_audit()
    return layout.update_map(map_id, body, user["username"], may_choose_permit=has_permission(user, "permits.manage"))


@router.delete("/maps/{map_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_map(map_id: int, user: dict = Depends(require_permission("spots.manage"))):
    require_not_demo_mode("Deleting spot maps")
    # audit-exempt: delete_map calls record_audit()
    layout.delete_map(map_id, user["username"])
    return {"deleted": True}


@router.post("/maps/{map_id}/groups", status_code=201, response_model=SpotMapOut, response_model_exclude_unset=True)
def add_group(map_id: int, body: GroupIn, user: dict = Depends(require_permission("spots.manage"))):
    """Add a block of rows x cols spots, numbered left to right, then top to bottom."""
    # audit-exempt: add_group calls record_audit()
    return layout.add_group(map_id, body, user["username"])


@router.patch("/groups/{group_id}", response_model=SpotMapOut, response_model_exclude_unset=True)
def update_group(group_id: int, body: GroupPatch, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: update_group calls record_audit()
    return layout.update_group(group_id, body, user["username"])


@router.delete("/groups/{group_id}", response_model=SpotMapOut, response_model_exclude_unset=True)
def delete_group(group_id: int, user: dict = Depends(require_permission("spots.manage"))):
    require_not_demo_mode("Deleting spot groups")
    # audit-exempt: delete_group calls record_audit()
    return layout.delete_group(group_id, user["username"])


@router.patch("/spots/{spot_id}", response_model=SpotMapOut, response_model_exclude_unset=True)
def update_spot(spot_id: int, body: SpotPatch, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: update_spot calls record_audit()
    return layout.update_spot(spot_id, body, user["username"])


# ------------------------------------------------------------------ staff: periods


@router.get("/periods", response_model=list[StaffSpotPeriodOut], response_model_exclude_unset=True)
def list_periods(_: dict = Depends(require_permission("spots.manage"))):
    return periods.list_periods()


@router.post("/periods", status_code=201, response_model=StaffSpotPeriodOut, response_model_exclude_unset=True)
def create_period(body: PeriodIn, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: create_period calls record_audit()
    return periods.create_period(body, user["username"])


@router.put("/periods/{period_id}", response_model=StaffSpotPeriodOut, response_model_exclude_unset=True)
def replace_period(period_id: int, body: PeriodIn, user: dict = Depends(require_permission("spots.manage"))):
    # audit-exempt: replace_period calls record_audit()
    return periods.replace_period(period_id, body, user["username"])


@router.post(
    "/periods/{period_id}/copy", status_code=201,
    response_model=StaffSpotPeriodOut, response_model_exclude_unset=True,
)
def copy_period(period_id: int, user: dict = Depends(require_permission("spots.manage"))):
    """Next year's period: same maps, price and form, every date moved one year on."""
    # audit-exempt: copy_period calls record_audit()
    return periods.copy_period(period_id, user["username"])


@router.delete("/periods/{period_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_period(period_id: int, user: dict = Depends(require_permission("spots.manage"))):
    require_not_demo_mode("Deleting reservation periods")
    # audit-exempt: delete_period calls record_audit()
    periods.delete_period(period_id, user["username"])
    return {"deleted": True}


@router.post("/periods/{period_id}/release-unpaid", response_model=SpotsReleasedOut, response_model_exclude_unset=True)
def release_unpaid_orders(period_id: int, user: dict = Depends(require_permission("spots.manage"))):
    """Put the spots of every reservation of a period that awaits payment back on sale."""
    require_not_demo_mode("Releasing reservations")
    # audit-exempt: release_all_unpaid calls record_audit()
    return {"released": staff_orders.release_all_unpaid(period_id, user["username"])}


@router.get("/periods/{period_id}/renewals", response_model=list[SpotRenewalOut], response_model_exclude_unset=True)
def list_renewals(period_id: int, _: dict = Depends(require_permission("spots.manage"))):
    """Who had each spot last season, and whether it is reserved again."""
    return renewals.list_renewals(period_id)


@router.post("/periods/{period_id}/renewals/remind", response_model=RenewalsRemindedOut, response_model_exclude_unset=True)
def remind_renewals(period_id: int, user: dict = Depends(require_permission("spots.manage"))):
    """Email everyone who has not reserved their spot of last season again."""
    require_not_demo_mode("Sending email")
    # audit-exempt: remind calls record_audit()
    return {"emailed": renewals.remind(period_id, user["username"])}


# ------------------------------------------------------------------ staff: orders


@router.get("/orders", response_model=list[SpotOrderOut], response_model_exclude_unset=True)
def list_orders(
    response: Response,
    period_id: int,
    q: Search = "",
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    _: dict = Depends(require_permission("spots.manage")),
):
    """Paid and held orders for one period. Abandoned checkouts are left out."""
    return cut_page(response, staff_orders.list_orders(period_id, q, limit + 1, offset), limit, offset)


@router.post("/orders", status_code=201, response_model=SpotOrderOut, response_model_exclude_unset=True)
def create_staff_order(body: StaffOrderIn, user: dict = Depends(require_permission("spots.manage"))):
    """Record a paper application. The spots are taken only with both application and payment."""
    # audit-exempt: create_order calls record_audit()
    return staff_orders.create_order(body, user["username"])


@router.post("/orders/{order_id}/payment", response_model=SpotOrderOut, response_model_exclude_unset=True)
def record_payment(order_id: int, body: PaymentIn, user: dict = Depends(require_permission("spots.manage"))):
    """The check or cash promised online has arrived: the spots are now taken and permits issue."""
    # audit-exempt: record_payment calls record_audit()
    return staff_orders.record_payment(order_id, body, user["username"])


@router.post("/orders/{order_id}/release", response_model=SpotsReleasedOut, response_model_exclude_unset=True)
def release_unpaid_order(order_id: int, user: dict = Depends(require_permission("spots.manage"))):
    """Put the spots of an unpaid reservation back on sale."""
    require_not_demo_mode("Releasing reservations")
    # audit-exempt: release calls record_audit()
    staff_orders.release(order_id, user["username"])
    return {"released": True}


@router.get("/orders/{order_id}/attachment", response_class=Response)
def download_attachment(order_id: int, _: dict = Depends(require_permission("spots.manage"))):
    name, data = staff_orders.read_attachment(order_id)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{urllib.parse.quote(name)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.patch("/bookings/{booking_id}", response_model=SavedTagOut, response_model_exclude_unset=True)
def update_booking(booking_id: int, body: BookingPatch, user: dict = Depends(require_permission("spots.manage"))):
    tag_number = body.tag_number.strip()
    # audit-exempt: tag_booking calls record_audit()
    staff_orders.tag_booking(booking_id, tag_number, user["username"])
    return {"id": booking_id, "tag_number": tag_number}


@router.post("/bookings/{booking_id}/cancel", response_model=SpotOrderOut, response_model_exclude_unset=True)
def cancel_booking(booking_id: int, body: CancelIn, user: dict = Depends(require_permission("spots.manage"))):
    """Free the spot, revoke its permit and, if asked, refund that spot's price."""
    require_not_demo_mode("Cancelling reservations")
    # audit-exempt: cancel_booking calls record_audit()
    return staff_orders.cancel_booking(booking_id, body, user["username"])
