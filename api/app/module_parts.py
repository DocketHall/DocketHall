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

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .rows import Conn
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
class RetentionRule:
    """Old records that the city can have deleted after some years (backup/offsite.py)."""

    # The number of years, a setting in ``BackupPolicyIn``. Zero keeps them for good.
    setting: str
    # The name of the count in the answer.
    counted_as: str
    # Given the years: how many were deleted, and the keys of their files.
    delete: Callable[[Conn, int], tuple[int, list[str]]]


@dataclass(frozen=True)
class ReadableCopy:
    """Files for people to read in the backup archive, beside the JSON. A restore does not use them."""

    # The tables ``write`` is given, by name.
    tables: tuple[str, ...]
    # File names under ``human/``, and what is in each.
    write: Callable[[dict[str, list[dict]]], dict[str, str | bytes]]


@dataclass(frozen=True)
class LinkPreview:
    """What a chat or social network shows for a link to one public page."""

    title: str
    description: str = ""
    # An address on this site. The city's logo is shown without one.
    image_path: str = ""


@dataclass(frozen=True)
class AccountItem:
    """One line on a resident's My Account page."""

    title: str
    detail: str = ""
    status: str = ""
    # An address on this site.
    href: str = ""


@dataclass(frozen=True)
class AccountPage:
    """Whose My Account page is being read, and which part of each list."""

    conn: Conn
    user: dict
    # Empty until the person has verified it, so nothing may be matched by email before that.
    email: str
    limit: int
    offset: int


@dataclass(frozen=True)
class AlertTopic:
    """Something people can sign up to be emailed about, and what staff need to write to those who did."""

    id: str
    label: str
    description: str
    permission: str


@dataclass(frozen=True)
class PerformanceReport:
    """A table on the public performance page, and its figure in the summary above. It may name nobody."""

    # The names of the table and of the figure in the answer.
    key: str
    summary_key: str
    # The figure when there is nothing to measure.
    no_summary: Any
    measure: Callable[[Conn], tuple[list[dict], Any]]
    csv_label: str
    # The rest of a line in the download: group, total, completed, on-time rate, average days.
    csv_row: Callable[[dict], list]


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
