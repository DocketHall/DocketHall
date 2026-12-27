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

"""What the module list endpoints answer, for the generated API description.

Only the fields listed here are sent; see ``app.answers``.
"""

from __future__ import annotations

from .answers import PublicAnswer


class ModulePageOut(PublicAnswer):
    id: str
    label: str
    description: str
    action_label: str
    category: str


class PublicModulesOut(PublicAnswer):
    enabled: list[str]
    features: dict[str, dict[str, bool]]
    pages: list[ModulePageOut]


class NavItemOut(PublicAnswer):
    section: str | None = None
    label: str | None = None
    icon: str | None = None
    badge: str | None = None
    permission: str | None = None
    feature: str | None = None
    href: str | None = None


class NavGroupOut(PublicAnswer):
    id: str
    label: str
    section_title: str
    items: list[NavItemOut]


class ModuleOut(PublicAnswer):
    id: str
    name: str
    description: str
    enabled_features: dict[str, bool]
    nav_groups: list[NavGroupOut]


class PermissionOut(PublicAnswer):
    module: str
    module_name: str
    key: str
    label: str


class ModulesOut(PublicAnswer):
    modules: list[ModuleOut]
    permissions_catalog: list[PermissionOut]
