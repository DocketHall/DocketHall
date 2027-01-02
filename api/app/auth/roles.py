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

"""Roles and permissions."""


ROLE_PRESET_PERMISSIONS: dict[str, list[str]] = {
    "admin": ["*"],
    "admin_staff": [
        "agendas.manage", "permits.manage", "permits.submit", "codification.manage",
        "records.manage", "records.view",
        "complaints.manage", "complaints.work_orders", "complaints.delete", "complaints.settings", "complaints.submit", "complaints.log",
        "calendar.manage", "notices.manage", "directory.manage",
        "pages.manage", "forms.manage", "blog.manage", "gallery.manage", "licensing.manage",
        "utilities.manage", "citations.manage", "spending.manage", "spending.view",
        "billing.manage", "settings.manage", "residents.verify",
    ],
    "council_member": ["agendas.submit", "agendas.view", "complaints.submit", "complaints.log"],
    "non_admin_staff": ["agendas.view", "complaints.submit", "complaints.log"],
    "applicant": ["permits.submit", "complaints.submit", "complaints.log"],
    "read_only": ["complaints.log"],
}

# The people of the city, as opposed to residents and read-only accounts.
CITY_ROLES = frozenset({"admin", "admin_staff", "non_admin_staff", "council_member"})


def effective_permissions(role: str, explicit: list[str] | None = None) -> list[str]:
    """Return sorted unique permissions combining role presets and explicit user grants."""
    perms = set(ROLE_PRESET_PERMISSIONS.get(role, []))
    if explicit:
        perms.update(str(p).strip() for p in explicit if str(p).strip())
    if perms & {"agendas.submit", "agendas.own_boards"}:
        perms.add("agendas.view")  # whoever proposes for a meeting, or manages a board's, can read them
    if "calendar.manage" in perms:
        perms.add("spots.manage")  # whoever manages all reservations; the other may be given to somebody who runs only the spots
    return sorted(perms)


def does_staff_work(user: dict) -> bool:
    """Whether to offer this person the tools for staff, such as the staff assistant.

    Council members use the city's website as residents do. An employee without any permission for their job, which
    is how a new account from Microsoft sign-in starts, has no staff work yet.
    """
    role = user.get("role")
    if role in ("applicant", "read_only", "council_member"):
        return False
    return role != "non_admin_staff" or not set(user.get("permissions") or []) <= set(ROLE_PRESET_PERMISSIONS[role])


def uses_staff_assistant(user: dict) -> bool:
    """Whether this person gets the staff assistant. A council member does when the city gives them the permission.

    It can do only what their other permissions allow.
    """
    return does_staff_work(user) or (has_workspace(user) and has_permission(user, "assistant.use"))


def has_workspace(user: dict) -> bool:
    """Whether the account is of someone at the city, who works in the staff workspace and needs a longer password."""
    return user.get("role") in CITY_ROLES


def browses_as_resident(user: dict) -> bool:
    """Whether to offer the tools for residents in the workspace. A read-only account only looks on."""
    return not does_staff_work(user) and user.get("role") != "read_only"


def has_permission(user: dict, perm: str) -> bool:
    perms = user.get("permissions") or []
    return "*" in perms or perm in perms
