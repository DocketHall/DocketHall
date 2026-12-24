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
        "complaints.manage", "complaints.submit", "complaints.log",
        "calendar.manage", "notices.manage", "directory.manage",
        "pages.manage", "forms.manage", "blog.manage", "gallery.manage", "licensing.manage",
        "utilities.manage", "citations.manage",
        "billing.manage", "settings.manage",
    ],
    "council_member": ["agendas.submit", "agendas.view", "complaints.submit", "complaints.log"],
    "non_admin_staff": ["agendas.view", "complaints.submit", "complaints.log"],
    "applicant": ["permits.submit", "complaints.submit", "complaints.log"],
    "read_only": ["complaints.log"],
}


def effective_permissions(role: str, explicit: list[str] | None = None) -> list[str]:
    """Return sorted unique permissions combining role presets and explicit user grants."""
    perms = set(ROLE_PRESET_PERMISSIONS.get(role, []))
    if explicit:
        perms.update(str(p).strip() for p in explicit if str(p).strip())
    if "agendas.submit" in perms:
        perms.add("agendas.view")  # whoever proposes for a meeting can read it
    return sorted(perms)


def has_permission(user: dict, perm: str) -> bool:
    perms = user.get("permissions") or []
    return "*" in perms or perm in perms
