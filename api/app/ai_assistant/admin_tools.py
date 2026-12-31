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

"""Assistant tools for modules, branding, users and the audit log."""
from __future__ import annotations

from collections import Counter

from .. import audit, registry
from ..db import pool
from ..accounts.notifications import pending_action_items
from ..registry.offers import MeetingDefaults
from ..registry.module_switches import ModuleToggleIn, change_module
from ..site_settings.general import update_general_preferences
from ..site_settings.models import GeneralPreferencesIn
from ..registry.tool_call import ToolCall, ToolResult
from ..registry.tool_helpers import text_arg
from ..text.untrusted_text import wrap_untrusted
from ..accounts.users import UpdateUserIn, change_account


def toggle_module(args: dict, user: dict) -> ToolResult:
    module_id, enabled = text_arg(args, "module_id").lower(), bool(args.get("enabled", True))
    change_module(module_id, ModuleToggleIn(enabled=enabled), user)
    return (
        {"ok": True, "module_id": module_id, "enabled": enabled},
        {"summary": f"{'Enabled' if enabled else 'Disabled'} module '{module_id}'", "route": "/app/modules"},
    )


def update_branding(args: dict, user: dict) -> ToolResult:
    general = {k: text_arg(args, k) for k in ("city_title", "footer_text") if text_arg(args, k)}
    meeting = {k: text_arg(args, k) for k in ("meeting_time", "meeting_location") if text_arg(args, k)}
    checked = GeneralPreferencesIn.model_validate(general)
    if meeting:
        meetings = registry.find_offer(MeetingDefaults, even_if_off=True)
        if not meetings:
            return {"ok": False, "error": "There are no agendas here to set a meeting time or place for"}, None
        meetings.save(meeting, user)
    if general:
        update_general_preferences(checked, user)
    return (
        {"ok": True, "updated": [*general, *meeting]},
        {"summary": "Updated city branding/preferences", "route": "/app/preferences-general"},
    )


def list_users(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 25), 50))
    rows = conn.execute(
        "SELECT id, username, role, email, is_active FROM users ORDER BY id ASC LIMIT %s",
        (lim,),
    ).fetchall()
    return (
        {"ok": True, "users": [{"id": r["id"], "username": r["username"], "role": r["role"], "email": r["email"], "is_active": r["is_active"]} for r in rows]},
        None,
    )


def update_user_role(args: dict, user: dict) -> ToolResult:
    with pool.connection() as conn:
        found = conn.execute("SELECT id FROM users WHERE username = %s", (text_arg(args, "username"),)).fetchone()
    if not found:
        return {"ok": False, "error": f"User '{text_arg(args, 'username')}' not found"}, None
    changes = UpdateUserIn.model_validate({"role": text_arg(args, "role") or None, "is_active": args.get("is_active")})
    account = change_account(found["id"], changes, user)
    return (
        {"ok": True, "user_id": account["id"], **{k: account[k] for k in ("username", "role", "is_active")}},
        {"summary": f"Updated user '{account['username']}' ({account['role']})", "route": "/app/users"},
    )


def list_audit_log(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 20), 50))
    rows = audit.find_entries(conn, str(args.get("action_filter") or ""), lim)
    return (
        {"ok": True, "audit_log": [{"id": r["id"], "actor": r["actor_username"], "action": r["action"], "target_type": r["target_type"], "summary": wrap_untrusted(r["summary"]), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]},
        None,
    )


def list_action_items(call: ToolCall) -> ToolResult:
    """The same items as the Action Items page and the number in the header."""
    items, more = pending_action_items(call.conn, call.user)
    lim = max(1, min(int(call.args.get("limit") or 25), 50))
    return {
        "ok": True,
        "count": len(items),
        "count_is_at_least": more,
        "urgent": sum(it["severity"] == "urgent" for it in items),
        "by_kind": dict(Counter(it["badge"] for it in items)),
        "items": [
            {
                "kind": it["badge"], "severity": it["severity"], "title": wrap_untrusted(it["title"]),
                "detail": wrap_untrusted(it["detail"]), "route": it["route"], "since": it["created_at"],
            }
            for it in items[:lim]
        ],
    }, None
