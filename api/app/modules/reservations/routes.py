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

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import HTMLResponse

from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...messages.confirm_pages import email_link_page
from ...refusals import Refusal
from ...answers.paging import cut_page
from ...registry import require_public_card_enabled
from . import bookings, deposits, facilities, program_routes, reservation_requests, reservations
from .answers import CreatedReservationOut, PublicFacilitiesOut, RentalPriceOut, ReservationLookupOut
from .models import DepositIn, FacilityIn, FacilityPatch, PublicReservationIn, ReservationPatch
from .reservation_mail import reservation_when
from ...answers import DeletedOut
from .staff_answers import AcceptedAgreementOut, ReservationFacilityOut, ReservationOut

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
    except Refusal as exc:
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


@router.get("/facilities", response_model=list[ReservationFacilityOut], response_model_exclude_unset=True)
def list_facilities(_: dict = Depends(require_permission("calendar.manage"))):
    return facilities.list_facilities()


@router.post("/facilities", status_code=201, response_model=ReservationFacilityOut, response_model_exclude_unset=True)
def create_facility(body: FacilityIn, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: facilities.create_facility calls record_audit()
    return facilities.create_facility(body, user)


@router.patch("/facilities/{fac_id}", response_model=ReservationFacilityOut, response_model_exclude_unset=True)
def update_facility(fac_id: int, body: FacilityPatch, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Updating facilities")
    # audit-exempt: update_facility calls record_audit()
    return facilities.update_facility(fac_id, body, user["username"])


@router.delete("/facilities/{fac_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_facility(fac_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting facilities")
    # audit-exempt: delete_facility calls record_audit()
    facilities.delete_facility(fac_id, user["username"])
    return {"deleted": True, "id": fac_id}


@router.get("/reservations", response_model=list[ReservationOut], response_model_exclude_unset=True)
def list_reservations(
    response: Response,
    status: Annotated[str, Query(max_length=64)] = "",
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, reservations.list_reservations(status, limit + 1, offset), limit, offset)


@router.patch("/reservations/{res_id}", response_model=ReservationOut, response_model_exclude_unset=True)
def update_reservation(
    res_id: int,
    body: ReservationPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    # audit-exempt: reservations.edit_reservation calls record_audit()
    return reservations.edit_reservation(res_id, body, user)


@router.delete("/reservations/{res_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_reservation(res_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting reservations")
    # audit-exempt: delete_reservation calls record_audit()
    reservations.delete_reservation(res_id, user["username"])
    return {"deleted": True, "id": res_id}


@router.get("/reservations/{res_id}/agreement", response_model=AcceptedAgreementOut)
def read_accepted_agreement(res_id: int, _: dict = Depends(require_permission("calendar.manage"))):
    return reservations.accepted_agreement(res_id)


@router.post("/reservations/{res_id}/deposit", response_model=ReservationOut, response_model_exclude_unset=True)
def settle_deposit(res_id: int, body: DepositIn, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: deposits.settle calls record_audit()
    return deposits.settle(res_id, body, user["username"])


@router.delete("/reservations/{res_id}/deposit", response_model=ReservationOut, response_model_exclude_unset=True)
def undo_deposit(res_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    # audit-exempt: deposits.undo calls record_audit()
    return deposits.undo(res_id, user["username"])


router.include_router(program_routes.router)
