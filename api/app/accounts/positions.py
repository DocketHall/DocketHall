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

"""Suggested access by job. See docs/POSITION_PERMISSIONS_DESIGN.md."""

# (key, name, user type, permissions on top of that type)
POSITIONS: tuple[tuple[str, str, str, tuple[str, ...]], ...] = (
    ("city_clerk", "City Clerk or Deputy Clerk", "admin_staff", ()),
    ("department_head", "Department Head", "non_admin_staff", ("agendas.submit",)),
    ("finance", "Treasurer or Finance", "non_admin_staff",
     ("utilities.manage", "citations.manage", "spending.manage", "spending.view", "records.view", "agendas.submit")),
    ("utility_billing", "Utility Billing Clerk", "non_admin_staff", ("utilities.manage",)),
    ("building_inspector", "Building Inspector", "non_admin_staff",
     ("permits.manage", "complaints.manage", "licensing.manage")),
    ("code_enforcement", "Code Enforcement Officer", "non_admin_staff",
     ("complaints.manage", "complaints.work_orders", "complaints.view_private", "citations.manage")),
    ("public_works", "Public Works", "non_admin_staff", ("complaints.work_orders",)),
    ("communications", "Communications", "non_admin_staff",
     ("notices.manage", "pages.manage", "blog.manage", "gallery.manage", "calendar.manage")),
    ("council_member", "Mayor or Council Member", "council_member", ()),
    ("other", "Other Employee or Contractor", "non_admin_staff", ()),
)


def positions_for(available: set[str]) -> list[dict]:
    """Each position, with only the permissions of modules that are on."""
    return [
        {"key": key, "label": label, "role": role, "permissions": [p for p in perms if p in available]}
        for key, label, role, perms in POSITIONS
    ]
