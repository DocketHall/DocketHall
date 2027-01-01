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


"""Every tool the assistant has: the modules' own (``CivicModule.assistant_tools``) and the shared ones."""

from ..text.stand_ins import PUBLIC
from ..auth.config import is_demo_mode
from ..auth.roles import has_permission
from ..auth.sessions import is_full_admin
from ..registry.module_parts import AssistantTool
from ..registry import (
    find_assistant_tool,
    get_all_registered_modules,
    is_feature_enabled,
    is_module_enabled,
    permission_label,
)
from ..registry.tool_helpers import section_is_open
from .providers import load_external_search_urls
from .shared_tools import SHARED_TOOLS

PUBLIC_USER: dict = {"id": 0, "username": PUBLIC, "role": "public", "permissions": []}


def all_tools() -> list[AssistantTool]:
    return [*SHARED_TOOLS, *(tool for m in get_all_registered_modules() for tool in m.assistant_tools)]


def refuse_modules_that_reuse_a_name() -> None:
    """Refuse to start when a module's tool has the name of a shared one, which would always run instead.

    ``module_checks.py`` compares the modules with each other. It is loaded before the shared tools can be.
    """
    shared = {tool.name for tool in SHARED_TOOLS}
    if found := [f"{m.id}: {t.name}" for m in get_all_registered_modules() for t in m.assistant_tools if t.name in shared]:
        raise RuntimeError(f"These modules have assistant tools with the name of a shared one: {', '.join(found)}")


def find_tool(name: str) -> tuple[str, AssistantTool] | None:
    """A tool and the module it belongs to, which is empty for a shared one."""
    shared = next((tool for tool in SHARED_TOOLS if tool.name == name), None)
    return ("", shared) if shared else find_assistant_tool(name)


def is_read_only_tool(name: str) -> bool:
    """Whether a tool runs at once. Every other one is only proposed, and a person confirms it."""
    found = find_tool(name)
    return bool(found and not found[1].changes_data)


def _closed_in_demo(tool: AssistantTool) -> bool:
    return is_demo_mode() and tool.closed_in_demo


def _switched_off(module_id: str, tool: AssistantTool) -> str | None:
    if module_id and not is_module_enabled(module_id):
        return f"The '{module_id}' module is currently disabled."
    if reason := tool.unavailable and tool.unavailable():
        return reason
    if tool.features and not any(is_feature_enabled(module_id, feature) for feature in tool.features):
        return f"'{tool.name}' belongs to a feature that is turned off in Manage Modules."
    return None


def _hidden(tool: AssistantTool, user: dict) -> str | None:
    if tool.public_section and not section_is_open(tool.public_section, user):
        return f"The '{tool.public_section.card}' section is currently hidden on the public portal."
    return None


def _lacks_permission(tool: AssistantTool, user: dict) -> str | None:
    if user.get("role") == "public":
        return None if tool.public else "This tool is not available on the public portal."
    if tool.admin_only and not is_full_admin(user):
        return "Administrator access is required for this action."
    if tool.permissions and not any(has_permission(user, p) for p in tool.permissions):
        return f"Insufficient permissions for '{tool.name}' (requires one of: {'; '.join(map(permission_label, tool.permissions))})."
    if tool.also_needs:
        module_id, permission = tool.also_needs
        if not is_module_enabled(module_id):
            return f"The '{module_id}' module is currently disabled."
        if not has_permission(user, permission):
            return f"Insufficient permissions for '{tool.name}' (requires: {permission_label(permission)})."
    return None


def check_tool_access(name: str, user: dict) -> str | None:
    """Return None if user may run tool `name`, otherwise a human-readable denial reason."""
    found = find_tool(name)
    if not found:
        return f"Unknown or unauthorized tool: {name}"
    module_id, tool = found
    if _closed_in_demo(tool):
        return f"'{name}' is disabled in Demo Mode."
    if off := _switched_off(module_id, tool):
        return off
    return _lacks_permission(tool, user) or _hidden(tool, user)


def allowed_tools_for_user(user: dict) -> list[dict]:
    has_ext = (not is_demo_mode()) and bool(load_external_search_urls())
    return [
        tool.declaration for tool in all_tools()
        if check_tool_access(tool.name, user) is None and (tool.name != "search_external_website" or has_ext)
    ]
