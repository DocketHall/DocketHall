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

import re

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..auth.sessions import require_permission
from ..paging import cut_page
from ..registry import require_public_card_enabled
from . import program_catalog, program_registration, program_roster
from .rental_answers import ProgramRegistrationOut, PublicProgramOut, RegistrationLookupOut
from .program_models import ProgramIn, ProgramPatch, PublicProgramRegisterIn, RegistrationPatch

router = APIRouter()

PROGRAM_SCHEMA = """
CREATE TABLE IF NOT EXISTS recreation_programs (
    id                      SERIAL PRIMARY KEY,
    title                   TEXT NOT NULL,
    category                TEXT NOT NULL DEFAULT 'Recreation',
    description             TEXT NOT NULL DEFAULT '',
    instructor              TEXT NOT NULL DEFAULT '',
    location                TEXT NOT NULL DEFAULT '',
    age_group               TEXT NOT NULL DEFAULT '',
    schedule_summary        TEXT NOT NULL DEFAULT '',
    start_date              DATE NOT NULL,
    end_date                DATE,
    registration_deadline   DATE,
    capacity                INTEGER NOT NULL DEFAULT 20,
    fee_amount              TEXT NOT NULL DEFAULT '$0.00',
    is_public               BOOLEAN NOT NULL DEFAULT TRUE,
    status                  TEXT NOT NULL DEFAULT 'open',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS program_registrations (
    id                      SERIAL PRIMARY KEY,
    registration_number     TEXT UNIQUE NOT NULL DEFAULT '',
    program_id              INTEGER NOT NULL REFERENCES recreation_programs(id) ON DELETE CASCADE,
    participant_name        TEXT NOT NULL,
    participant_age         TEXT NOT NULL DEFAULT '',
    guardian_name           TEXT NOT NULL DEFAULT '',
    contact_email           TEXT NOT NULL DEFAULT '',
    contact_phone           TEXT NOT NULL DEFAULT '',
    emergency_contact       TEXT NOT NULL DEFAULT '',
    notes                   TEXT NOT NULL DEFAULT '',
    status                  TEXT NOT NULL DEFAULT 'confirmed',
    fee_amount              TEXT NOT NULL DEFAULT '$0.00',
    payment_status          TEXT NOT NULL DEFAULT 'unpaid',
    staff_notes             TEXT NOT NULL DEFAULT '',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    hold_expires_at         TIMESTAMPTZ,
    confirmed_at            TIMESTAMPTZ,
    confirm_token_hash      TEXT NOT NULL DEFAULT ''
);
-- A spot is held until hold_expires_at unless it is paid or confirmed. NULL never expires.
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS hold_expires_at TIMESTAMPTZ;
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS confirmed_at TIMESTAMPTZ;
ALTER TABLE program_registrations ADD COLUMN IF NOT EXISTS confirm_token_hash TEXT NOT NULL DEFAULT '';

CREATE INDEX IF NOT EXISTS idx_program_registrations_program
    ON program_registrations(program_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_program_registrations_hold
    ON program_registrations(hold_expires_at) WHERE hold_expires_at IS NOT NULL;
"""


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
def lookup_public_registration(registration_number: str = Query(..., min_length=3, max_length=64)):
    """Look up a program registration by registration number (PII & staff notes redacted)."""
    return program_registration.look_up(registration_number)


# ------------------------------------------------------------------ staff


@router.get("/programs")
def list_programs(
    response: Response,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, program_catalog.list_programs(limit + 1, offset), limit, offset)


@router.post("/programs", status_code=201)
def create_program(body: ProgramIn, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Creating recreation programs")
    result = program_catalog.create_program(body)
    record_audit(user["username"], "calendar.program_create", "recreation_programs", str(result["id"]), f"Created program {result['title']}")
    return result


@router.patch("/programs/{program_id}")
def update_program(
    program_id: int,
    body: ProgramPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating recreation programs")
    result = program_catalog.update_program(program_id, body)
    promoted = result.get("promoted_registration_numbers")
    record_audit(user["username"], "calendar.program_update", "recreation_programs", str(program_id), f"Updated program #{program_id}" + (f"; confirmed {len(promoted)} from the waitlist" if promoted else ""))
    return result


@router.delete("/programs/{program_id}")
def delete_program(program_id: int, user: dict = Depends(require_permission("calendar.manage"))):
    require_not_demo_mode("Deleting recreation programs")
    title = program_catalog.delete_program(program_id)
    record_audit(user["username"], "calendar.program_delete", "recreation_programs", str(program_id), f"Deleted program {title}")
    return {"deleted": True, "id": program_id}


@router.get("/programs/{program_id}/registrations")
def list_program_registrations(
    response: Response,
    program_id: int,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: dict = Depends(require_permission("calendar.manage")),
):
    return cut_page(response, program_roster.list_registrations(program_id, limit + 1, offset), limit, offset)


@router.get("/programs/{program_id}/registrations/export")
def export_program_roster_csv(
    program_id: int,
    user: dict = Depends(require_permission("calendar.manage")),
):
    title, csv_text, count = program_roster.roster_csv(program_id)
    record_audit(
        user["username"],
        "calendar.program_roster_export",
        "recreation_programs",
        str(program_id),
        f"Exported roster CSV ({count} row(s)) for '{title}'",
    )
    safe_slug = re.sub(r"[^A-Za-z0-9_-]+", "_", title).strip("_") or f"program_{program_id}"
    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_slug}_roster.csv"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.patch("/programs/registrations/{reg_id}")
def update_program_registration(
    reg_id: int,
    body: RegistrationPatch,
    user: dict = Depends(require_permission("calendar.manage")),
):
    require_not_demo_mode("Updating program registrations")
    result = program_roster.update_registration(reg_id, body)
    record_audit(user["username"], "calendar.registration_update", "program_registrations", str(reg_id), f"Updated registration #{reg_id}")
    return result
