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

"""Who may use the staff assistant, and whether the city has it on."""

from fastapi import Request

from ..auth.roles import uses_staff_assistant
from ..auth.sessions import require_session_authenticated
from ..refusals import NotAllowed
from ..registry import is_module_enabled


def require_ai_user(request: Request) -> dict:
    """A signed-in person who works for the city, or a council member who was given it. A token has its own way to the same tools, at /api/mcp."""
    user = require_session_authenticated(request)
    if not uses_staff_assistant(user):
        raise NotAllowed("Staff or administrator access required")
    return user


def require_ai_module_enabled() -> None:
    if not is_module_enabled("ai_assistant"):
        raise NotAllowed("AI Admin Assistant module is disabled. Enable it in Manage Modules.")
