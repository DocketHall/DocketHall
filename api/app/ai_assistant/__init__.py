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

"""Admin AI Assistant powered by Google Gemini Function Calling."""
"""Admin & Public AI Assistant package."""
from ..ai_tools_ext.declarations import (
    EXT_TOOL_DECLARATIONS,
)
from .declarations import (
    _PUBLIC_TOOL_NAMES,
    _PUBLIC_USER,
    _TOOL_ACCESS,
    _TOOL_DECLARATIONS,
)
from .providers import (
    _call_gemini,
    _call_meta,
    _enforce_daily_budget,
    _gemini_payload_to_openai,
    _load_gemini_config,
    _openai_response_to_gemini,
    _record_gemini_usage,
)
from .tool_helpers import (
    _allowed_tools_for_user,
    _check_tool_access,
)
from .executor import _execute_tool
from .routes import _READ_ONLY_TOOLS, _describe_proposed_action, ensure_ai_assistant_schema, router

__all__ = ["_READ_ONLY_TOOLS", "_describe_proposed_action", "_execute_tool", "ensure_ai_assistant_schema", "router"]
