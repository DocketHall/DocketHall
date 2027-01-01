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

"""Parks & Recreation program endpoints: the public catalog and registration, and staff management.

Each checks the request and the permission, and records staff changes. The rules are in ``program_catalog``,
``program_registration``, ``program_places`` and ``program_roster``, the mail in ``program_mail``, and the SQL in
``program_queries``.
"""


from fastapi import APIRouter, Depends, Query, Request, Response

from ...auth.config import require_not_demo_mode
from ...auth.sessions import require_permission
from ...answers.paging import cut_page
from ...registry import require_public_card_enabled
from . import program_catalog, program_registration, program_roster
from .answers import ProgramRegistrationOut, PublicProgramOut, RegistrationLookupOut
from .program_models import ProgramIn, ProgramPatch, PublicProgramRegisterIn, RegistrationPatch
from ...answers import DeletedOut
from .staff_answers import ReservationProgramOut, StaffProgramRegistrationOut

router = APIRouter()

# ------------------------------------------------------------------ public


@router.get(
    "/programs/public", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=list[PublicProgramOut],
    response_model_exclude_unset=True,
)
def list_public_programs(category: str = Query("", max_length=80)):
    """Publicly list active Parks & Recreation programs with live seat availability."""
    return program_catalog.public_programs(category)


@router.post(
    "/programs/{program_id}/register", status_code=201, dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=ProgramRegistrationOut,
    response_model_exclude_unset=True,
)
def register_for_program(program_id: int, body: PublicProgramRegisterIn, request: Request):
    """Register a participant for a public program (automatically waitlists if full).

    A new spot is held for a limited time until it is paid, confirmed from the emailed link, or
    confirmed by staff. The same route accepts that link's token to confirm.
    """
    if body.confirm_token:
        return program_registration.confirm(program_id, body.confirm_token)
    return program_registration.register(program_id, body, request)


@router.get(
    "/programs/registrations/public-lookup", dependencies=[Depends(require_public_card_enabled("reservations"))],
    response_model=RegistrationLookupOut,
    response_model_exclude_unset=True,
)
def lookup_public_registration(request: Request, registration_number: str = Query(..., min_length=3, max_length=64)):
    """Look up a program registration by registration number (PII & staff notes redacted)."""
    return program_registration.look_up(registration_number, request)


# ------------------------------------------------------------------ staff


@router.get("/programs", response_model=list[ReservationProgramOut], response_model_exclude_unset=True)
def list_programs(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, program_catalog.list_programs(limit + 1, offset), limit, offset)


@router.post("/programs", status_code=201, response_model=ReservationProgramOut, response_model_exclude_unset=True)
def create_program(body: ProgramIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating recreation programs")
    # audit-exempt: create_program calls record_audit()
    return program_catalog.create_program(body, user["username"])


@router.patch("/programs/{program_id}", response_model=ReservationProgramOut, response_model_exclude_unset=True)
def update_program(
    program_id: int,
    body: ProgramPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating recreation programs")
    # audit-exempt: update_program calls record_audit()
    return program_catalog.update_program(program_id, body, user["username"])


@router.delete("/programs/{program_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_program(program_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting recreation programs")
    # audit-exempt: delete_program calls record_audit()
    program_catalog.delete_program(program_id, user["username"])
    return {"deleted": True, "id": program_id}


@router.get(
    "/programs/{program_id}/registrations",
    response_model=list[StaffProgramRegistrationOut], response_model_exclude_unset=True,
)
def list_program_registrations(
    response: Response,
    program_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, program_roster.list_registrations(program_id, limit + 1, offset), limit, offset)


@router.get("/programs/{program_id}/registrations/export", response_class=Response)
def export_program_roster_csv(
    program_id: int,
    user: dict = Depends(require_permission("calendar.manage")),
):
    return program_roster.roster_csv(program_id, user["username"])


@router.patch(
    "/programs/registrations/{reg_id}", response_model=StaffProgramRegistrationOut, response_model_exclude_unset=True,
)
def update_program_registration(
    reg_id: int,
    body: RegistrationPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating program registrations")
    # audit-exempt: update_registration calls record_audit()
    return program_roster.update_registration(reg_id, body, user["username"])
