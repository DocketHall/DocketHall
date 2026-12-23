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

See ``app.answers`` for why these can neither drop a field nor add one.
"""

from __future__ import annotations

from typing import Any

from .answers import Answer


class PublicModulesOut(Answer):
    enabled: list[str]
    features: dict[str, dict[str, bool]]


class NavGroupOut(Answer):
    id: str
    label: str
    section_title: str
    items: list[Any]


class ModuleOut(Answer):
    id: str
    name: str
    description: str
    enabled_features: dict[str, bool]
    nav_groups: list[NavGroupOut]


class PermissionOut(Answer):
    module: str
    key: str
    label: str


class ModulesOut(Answer):
    modules: list[ModuleOut]
    permissions_catalog: list[PermissionOut]
