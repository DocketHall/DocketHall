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

"""What a module can add to the shared parts of the app. ``CivicModule`` in registry.py lists them all."""
from __future__ import annotations

from dataclasses import dataclass, field

from .tool_call import ToolHandler


@dataclass(frozen=True)
class PublicPage:
    """A module's page on the city's website, at ``/services/<module id>``, and its card on the home page.

    The page itself is ``web/src/modules/<module id>/PublicPage.jsx``.
    """

    label: str
    description: str
    action_label: str
    # The filter on the home page that shows the card: city_info, services, meetings or pay_report.
    category: str = "services"


@dataclass(frozen=True)
class StoredFiles:
    """A table column that holds the key of a stored file, so that backups and the storage screens find it."""

    table: str
    column: str
    # What the storage screen calls a file: ``{label}`` is replaced by ``label_sql`` for its row.
    label: str
    label_sql: str = "id::text"


@dataclass(frozen=True)
class AccountItem:
    """One line on a resident's My Account page."""

    title: str
    detail: str = ""
    status: str = ""
    # An address on this site.
    href: str = ""


@dataclass(frozen=True)
class AssistantTool:
    """Something the AI assistant can do for staff. A tool that changes data is always confirmed by a person first."""

    name: str
    description: str
    handler: ToolHandler
    # The assistant offers it to people with any of these.
    permissions: tuple[str, ...]
    parameters: dict = field(default_factory=lambda: {"type": "OBJECT", "properties": {}})
    changes_data: bool = True
    # The switch in the module's ``features`` that also turns this off.
    feature: str = ""

    @property
    def declaration(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}
