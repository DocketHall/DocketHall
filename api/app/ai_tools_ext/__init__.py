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

"""Extended AI Assistant tool declarations and handlers covering all DocketHall modules."""
from __future__ import annotations


"""Extended AI Assistant tool declarations and handlers package."""
from .declarations import (
    EXT_READ_ONLY_TOOLS,
    EXT_TOOL_ACCESS,
    EXT_TOOL_DECLARATIONS,
    action_value_text,
    describe_action_values,
    describe_ext_action,
)
from .exec_admin import execute_admin_ext_tool
from .exec_civic import execute_civic_ext_tool


def execute_ext_tool(conn, name: str, args: dict, user: dict) -> tuple[dict, dict | None] | None:
    """Handle extended DocketHall tools; return None if `name` is not handled here."""
    username = user["username"]
    res = execute_civic_ext_tool(conn, name, args, user, username)
    if res is not None:
        return res
    return execute_admin_ext_tool(conn, name, args, user, username)


__all__ = [
    "EXT_READ_ONLY_TOOLS",
    "EXT_TOOL_ACCESS",
    "EXT_TOOL_DECLARATIONS",
    "action_value_text",
    "describe_action_values",
    "describe_ext_action",
    "execute_ext_tool",
]
