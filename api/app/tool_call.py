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
from .rows import Conn


class ToolCall(NamedTuple):
    """One approved tool call, inside the caller's database transaction."""

    conn: Conn
    name: str
    args: dict
    user: dict
    username: str


ToolResult = tuple[dict, dict | None]
ToolHandler = Callable[[ToolCall], ToolResult]
# Given the arguments and the person, for work that opens its own database connections, such as what a screen calls.
ToolAction = Callable[[dict, dict], ToolResult]


def dispatch(handlers: dict[str, ToolHandler], call: ToolCall) -> ToolResult | None:
    """Run the handler for ``call``, or return None when this table does not have the tool."""
    handler = handlers.get(call.name)
    return handler(call) if handler else None
