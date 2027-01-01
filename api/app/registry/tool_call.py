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

"""What an AI assistant tool handler is given."""
from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple
from ..db.rows import Conn


class ToolCall(NamedTuple):
    """One call of a tool that only reads."""

    conn: Conn
    name: str
    args: dict
    user: dict
    username: str


ToolResult = tuple[dict, dict | None]
ToolHandler = Callable[[ToolCall], ToolResult]
# Given the arguments and the person, for work that opens its own database connections, such as what a screen calls.
ToolAction = Callable[[dict, dict], ToolResult]
