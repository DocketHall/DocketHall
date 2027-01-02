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
"""Joining a permit whose contractor was only typed to a registration.

Staff choose a suggested registration, register the contractor from what was typed, or email an invitation to register.
Nothing is joined by a license number that staff have not reviewed: anybody can type somebody else's.
"""
import re

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....auth.roles import has_permission
from ....auth.sessions import require_permission
from ....db import pool
from ....db.rows import Conn
from ....limits.public_limits import within_limit
from ....messages.mail import send_direct_email
from ....messages.told import was_told
from ....refusals import Conflict, NotFound, TooMany
from ....site_settings.queries import load_city_name
from ....values.bounded_types import Email
from ....values.field_errors import field_error
from ..activity import log_activity
from ..licensing_staff import require_licensing_staff
from ..loading import get_permit_or_404
from ..queries import lock_permit
from ..staff_answers import ContractorInvitationOut, ContractorMatchesOut, PermitDetailOut
from . import queries
from .changes import unused_license_number

router = APIRouter()

# Words that say what kind of company it is, and not which one.
_COMPANY_WORDS = re.compile(r"\b(llc|inc|incorporated|corp|corporation|co|company|ltd|the)\b")


def _plain(name: str) -> str:
    """A business name without capitals, punctuation and words such as LLC."""
    return " ".join(_COMPANY_WORDS.sub(" ", re.sub(r"[^a-z0-9 ]", "", name.lower().replace("&", " and "))).split())


def _unregistered(conn: Conn, permit_id: int) -> dict:
    """The locked permit, if its contractor was typed and is not registered."""
    if not lock_permit(conn, permit_id):
        raise NotFound("Permit not found")
    permit = get_permit_or_404(conn, permit_id)
    if permit["contractor_standing"] != "not_registered":
        raise Conflict("This permit has no contractor who still has to be registered. Reload the page to see it as it is now.")
    return permit


@router.get("/{permit_id}/contractor-matches", response_model=ContractorMatchesOut, response_model_exclude_unset=True)
def suggest_contractors(permit_id: int, user: dict = Depends(require_permission("permits.manage"))):
    """Registrations with the license or the business name that was typed. Staff decide whether one of them is meant."""
    with pool.connection() as conn:
        permit = get_permit_or_404(conn, permit_id)
        name, number = _plain(permit["contractor_name"]), permit["contractor_license"].strip().lower()
        found = [
            {
                "id": row["id"], "business_name": row["business_name"], "license_number": row["license_number"], "status": row["status"],
                "same_license": bool(number) and row["license_number"].strip().lower() == number,
            }
            for row in queries.names_of_contractors(conn)
            if (number and row["license_number"].strip().lower() == number) or (name and _plain(row["business_name"]) == name)
        ]
    found.sort(key=lambda match: not match["same_license"])
    return {"matches": found[:5], "can_register": has_permission(user, "licensing.manage")}


@router.post("/{permit_id}/register-contractor", response_model=PermitDetailOut, response_model_exclude_unset=True)
def register_typed_contractor(permit_id: int, user: dict = Depends(require_licensing_staff)):
    """Start a registration from what was typed, and name it on the permit. It waits for review like any other."""
    with pool.connection() as conn, conn.transaction():
        permit = _unregistered(conn, permit_id)
        name, number = permit["contractor_name"].strip(), permit["contractor_license"].strip()
        if not name or not number:
            raise field_error("Enter the contractor's name and license number on the permit first", "contractor_license")
        with unused_license_number():
            row = queries.insert_contractor(conn, {
                "business_name": name, "license_number": number, "status": "pending", "license_checked": False,
                "notes": f"Registered from permit {permit['permit_number']}.",
            })
        queries.name_contractor(conn, permit_id, row["id"])
        log_activity(conn, permit_id, "Contractor Registered", user["username"], f"{name} ({number}), waiting for review")
        record_audit(
            user["username"], "permits.contractor_create", "contractor_licenses", str(row["id"]),
            f"{number} ({name}), from permit {permit['permit_number']}", conn=conn,
        )
        return get_permit_or_404(conn, permit_id)


class InvitationIn(BaseModel):
    email: Email


@router.post("/{permit_id}/invite-contractor", response_model=ContractorInvitationOut, response_model_exclude_unset=True)
def invite_contractor(permit_id: int, body: InvitationIn, user: dict = Depends(require_permission("permits.manage"))):
    """Ask the contractor by email to register."""
    require_not_demo_mode("Inviting contractors")
    if not body.email:
        raise field_error("Enter the contractor's email address", "email")
    with pool.connection() as conn, conn.transaction():
        permit = _unregistered(conn, permit_id)
        if not within_limit("contractor_invitation", str(permit_id), 3, 86400, conn):
            raise TooMany("Three invitations were sent for this permit today. Try again tomorrow, or call the contractor.")
        number, city = permit["contractor_license"].strip(), load_city_name(conn)
        sent = send_direct_email(
            [body.email],
            f"Register as a contractor with {city}",
            f"You are named as the contractor on permit {permit['permit_number']} at {permit['property_address'] or 'a property in the city'}. "
            f"{city} asks contractors to register.\n\n"
            "Sign in or create an account, then enter your license and insurance."
            + (f" Use the license number {number}, as on the permit, so that the permit finds your registration." if number else "")
            + "\n\nIf you do not know this project, please tell the city.",
            link_path="/app/my-account/contractor", conn=conn,
        )
        if sent:
            log_activity(conn, permit_id, "Contractor Invited", user["username"], f"Asked {body.email} to register")
        record_audit(
            user["username"], "permits.contractor_invited", "permits", permit["permit_number"],
            f"{'Invited' if sent else 'Could not invite'} a contractor to register for {permit['permit_number']}", conn=conn,
        )
    return {"told": was_told(body.email, sent)}
