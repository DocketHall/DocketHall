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

"""The staff who review permits: who can be given one, and how they are told."""

from typing import NamedTuple

from ...auth.staff import staff_who_may
from ...field_errors import field_error
from ...mail import own_address, send_direct_email
from ...rows import Conn, Row
from .links import staff_permit_link

_STAFF_ROLE_LABELS = {
    "admin": "Admin",
    "admin_staff": "Admin Staff",
    "non_admin_staff": "Staff",
    "council_member": "Council Member",
}


def reviewers(conn: Conn) -> list[Row]:
    """The staff who can open and decide on permits. Nobody else is asked to review, watch or be assigned one."""
    return staff_who_may(conn, "permits.manage")


def job_of(member: Row) -> str:
    """What this person reviews for, when the step does not say."""
    return (member["title"] or "").strip() or _STAFF_ROLE_LABELS.get(member["role"], member["role"])


def require_reviewers(conn: Conn, *usernames: str, field: str = "assigned_to") -> None:
    """Refuse a name that is not one of the staff who can open permits. A blank name assigns nobody."""
    known = {u["username"] for u in reviewers(conn)}
    for name in usernames:
        if name and name not in known:
            raise field_error(f"{name} is not an active staff member who can manage permits. Choose somebody who is.", field)


class Reviewer(NamedTuple):
    """Who to email that a step is now theirs."""

    email: str
    department: str


_AS_BUILT_JOBS = {
    "building_inspector": "Building Inspector", "city_engineer": "City Engineer", "zoning_admin": "Zoning Admin", "clerk": "clerk",
}


def as_built_job(role: str) -> str:
    """What the permit type calls the person who approves its as-built drawings."""
    return _AS_BUILT_JOBS[role or "city_engineer"]


def as_built_approvers(staff: list[Row], role: str) -> list[Row]:
    """Those of `reviewers` whose job is to decide on as-built drawings of this kind. They are told of a new one."""
    key = role or "city_engineer"
    return [
        u for u in staff
        if key.replace("_", " ") in (u["title"] or "").lower() or (key == "clerk" and u["role"] in ("admin", "admin_staff"))
    ]


def as_built_deciders(staff: list[Row], role: str) -> list[Row]:
    """Those who may decide on one: also every administrator."""
    named = {u["id"] for u in as_built_approvers(staff, role)}
    return [u for u in staff if u["id"] in named or u["role"] == "admin"]


def reviewer_of_step(conn: Conn, step: Row | None) -> Reviewer | None:
    """The person the step is assigned to, if they can open the permit and have an address."""
    member = next((u for u in reviewers(conn) if step and u["username"] == step["assigned_to"]), None)
    if not step or not member or not member["email"]:
        return None
    return Reviewer(member["email"], (step["department"] or "").strip() or job_of(member))


def send_review_request_email(
    target_email: str,
    dept_label: str,
    permit: dict,
    actor_username: str,
    message: str = "",
    *,
    conn: Conn | None = None,
) -> None:
    if not target_email or (conn is not None and target_email.lower() == own_address(conn, actor_username).lower()):
        return
    pnum = permit.get("permit_number") or f"#{permit.get('id')}"
    addr = permit.get("property_address") or ""
    header = f"Permit {pnum} ({addr})" if addr else f"Permit {pnum}"
    lines = [
        f"{actor_username} sent {header} to you ({dept_label}) for review.",
    ]
    if message:
        lines.append(f"\nMessage:\n{message}")
    send_direct_email(
        [target_email],
        f"[DocketHall] Permit {pnum} — Review Requested",
        "\n".join(lines),
        link_path=f"/app{staff_permit_link(permit['id'])}",
        conn=conn,
    )
