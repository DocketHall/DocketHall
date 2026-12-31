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

"""Facility and reservation endpoints: what residents ask for, and what staff manage.

Each checks the request and the permission, and records staff changes. The rules are in ``facilities``,
``bookings``, ``reservations``, ``reservation_requests`` and ``reservation_rules``, the mail in
``reservation_mail``, and the SQL in ``queries``. The recreation programs are in ``program_routes``.
"""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from ...audit import record_audit
from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...confirm_pages import email_link_page
from ...paging import cut_page
from ...registry import require_public_card_enabled
from . import bookings, facilities, program_routes, reservation_requests, reservations
from .answers import CreatedReservationOut, PublicFacilitiesOut, RentalPriceOut, ReservationLookupOut
from .models import FacilityIn, FacilityPatch, PublicReservationIn, ReservationPatch
from .reservation_mail import reservation_when

router = APIRouter(prefix="/api/calendar", tags=["reservations"])


# ------------------------------------------------------------------ public


@router.get(
    "/reservations/public-lookup", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=ReservationLookupOut,
    response_model_exclude_unset=True,
)
def lookup_public_reservation(request: Request, reservation_number: str = Query("", max_length=64)):
    return reservations.look_up(reservation_number, request)


@router.post(
    "/reservations/public", status_code=201, dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=CreatedReservationOut,
    response_model_exclude_unset=True,
)
def create_public_reservation(body: PublicReservationIn, request: Request):
    return reservation_requests.request_reservation(body, request)


def _confirm_link_invalid() -> HTMLResponse:
    return email_link_page(
        "Confirmation Link Invalid",
        "This link has expired or was already used. If you still need the reservation, check its status on the facility's page under Reservations & Rentals or send a new request.",
        status_code=404,
    )


@router.get(
    "/reservations/public/confirm", response_class=HTMLResponse, dependencies=[Depends(require_public_card_enabled("reservations"))]
)
def confirm_reservation_page(token: str = Query("", max_length=128)):
    res = reservation_requests.find_unconfirmed(token)
    if not res:
        return _confirm_link_invalid()
    return email_link_page(
        "Confirm Reservation Request",
        f"Send your request to reserve {res['facility_name']} on {reservation_when(res)} (Fee: {res['fee_text']}) to city staff?",
        action=reservation_requests.confirm_link(token.strip()),
        button="Confirm Request",
    )


@router.post(
    "/reservations/public/confirm", response_class=HTMLResponse, dependencies=[Depends(require_public_card_enabled("reservations"))]
)
def confirm_reservation(token: str = Query("", max_length=128)):
    try:
        res = reservation_requests.confirm(token)
    except HTTPException as exc:
        return email_link_page("Request Not Sent", f"{exc.detail}.", status_code=exc.status_code)
    if not res:
        return _confirm_link_invalid()
    return email_link_page(
        "Request Sent",
        f"City staff will review your request to reserve {res['facility_name']} on {reservation_when(res)}. "
        f"Your reservation number is {res['reservation_number']}.",
    )


@router.get(
    "/facilities/public", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=PublicFacilitiesOut,
    response_model_exclude_unset=True,
)
def list_public_facilities():
    """What the reservation pages need. Works with the calendar module turned off."""
    return bookings.upcoming_bookings()


@router.get(
    "/facilities/public/{fac_id}/price", dependencies=[Depends(require_public_card_enabled("reservations"))], response_model=RentalPriceOut,
)
def get_rental_price(
    fac_id: int, rental_mode: Literal["full_day", "hourly"] = "full_day",
    start_time: str = Query("", max_length=16), end_time: str = Query("", max_length=16),
):
    """What a rental would cost, before the request is sent."""
    return reservation_requests.quote(fac_id, rental_mode, start_time, end_time)


# ------------------------------------------------------------------ staff


@router.get("/facilities")
def list_facilities(_: dict = Depends(require_permission("calendar.manage"))):
    return facilities.list_facilities()


@router.post("/facilities", status_code=201)
def create_facility(body: FacilityIn, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: facilities.create_facility calls record_audit()
    return facilities.create_facility(body, user)


@router.patch("/facilities/{fac_id}")
def update_facility(fac_id: int, body: FacilityPatch, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Updating facilities")
    changed = facilities.update_facility(fac_id, body)
    record_audit(user["username"], "calendar.facility_update", "reservable_facilities", str(fac_id), f"Updated facility {changed['name']}")
    return changed


@router.delete("/facilities/{fac_id}")
def delete_facility(fac_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting facilities")
    name = facilities.delete_facility(fac_id)
    record_audit(user["username"], "calendar.facility_delete", "reservable_facilities", str(fac_id), f"Deleted facility {name}")
    return {"deleted": True, "id": fac_id}


@router.get("/reservations")
def list_reservations(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "",
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, reservations.list_reservations(status, limit + 1, offset), limit, offset)


@router.patch("/reservations/{res_id}")
def update_reservation(
    res_id: int,
    body: ReservationPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    # audit-exempt: reservations.edit_reservation calls record_audit()
    return reservations.edit_reservation(res_id, body, user)


@router.delete("/reservations/{res_id}")
def delete_reservation(res_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting reservations")
    number = reservations.delete_reservation(res_id)
    record_audit(user["username"], "calendar.reservation_delete", "facility_reservations", str(res_id), f"Deleted reservation {number}")
    return {"deleted": True, "id": res_id}


router.include_router(program_routes.router)
