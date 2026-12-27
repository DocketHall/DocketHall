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

from psycopg import sql

from ..rows import Conn, Row
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import audit, registry, user_queries
from ..notifications import pending_action_items
from ..offers import MeetingDefaults
from ..site_settings.models import GeneralPreferencesIn
from ..site_settings.queries import save_preference_columns
from ..auth import config as auth_config
from ..module_queries import save_module
from ..tool_helpers import require_screen_limits


def _toggle_module(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Toggling modules is disabled in demo mode"}, None
    mid = str(args.get("module_id") or "").strip().lower()
    valid_modules = {m.id for m in registry.modules_of_city(conn)}
    if mid not in valid_modules:
        return {"ok": False, "error": f"Unknown module '{mid}'"}, None
    en = bool(args.get("enabled", True))
    save_module(conn, mid, en, {})
    audit.record_audit(
        username,
        "module.enabled" if en else "module.disabled",
        "modules",
        mid,
        f"{'Enabled' if en else 'Disabled'} module '{mid}' via AI assistant",
        conn=conn,
    )
    return (
        {"ok": True, "module_id": mid, "enabled": en},
        {"tool": name, "summary": f"{'Enabled' if en else 'Disabled'} module '{mid}'", "route": "/app/modules"},
    )


def _update_branding(call: ToolCall) -> ToolResult:
    conn, name, args = call.conn, call.name, call.args
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Updating city branding is disabled in demo mode"}, None
    updates = {
        col: str(args[col]).strip()
        for col in ("city_title", "meeting_time", "meeting_location", "footer_text")
        if args.get(col) is not None and str(args[col]).strip()
    }
    if updates:
        general = {k: v for k, v in updates.items() if k in GeneralPreferencesIn.model_fields}
        meeting = {k: v for k, v in updates.items() if k not in general}
        meetings = registry.find_offer(MeetingDefaults, even_if_off=True) if meeting else None
        if meeting and not meetings:
            return {"ok": False, "error": "There are no agendas here to set a meeting time or place for"}, None
        require_screen_limits(GeneralPreferencesIn, **general)
        if meetings:
            meetings.check(meeting)
        if general:
            save_preference_columns(conn, general)
        if meetings:
            meetings.save(conn, meeting)
    return (
        {"ok": True, "updated": list(args.keys())},
        {"tool": name, "summary": "Updated city branding/preferences", "route": "/app/preferences-general"},
    )


def _list_users(call: ToolCall) -> ToolResult:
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


def _role_change_refusal(conn: Conn, user: dict, target: Row, new_role: str | None, new_active: bool | None) -> str | None:
    """Why this change to a locked account row is refused, or None. Locks the active administrators when it matters."""
    target_id, cur_role = target["id"], target["role"]
    valid_roles = ("council_member", "admin_staff", "non_admin_staff", "applicant", "read_only")
    if new_role is not None and new_role not in valid_roles:
        return f"Invalid role '{new_role}'. Must be one of: {', '.join(valid_roles)}"
    if target_id == user.get("id") and ((new_role is not None and new_role != cur_role) or new_active is False):
        return "You cannot change your own role or disable your own account"
    if cur_role == "admin":
        if new_role is not None and new_role != "admin":
            return "Cannot change an administrator's role via the AI assistant"
        if new_active is False:
            active_admins = conn.execute(
                "SELECT id FROM users WHERE role = 'admin' AND is_active = TRUE ORDER BY id FOR UPDATE"
            ).fetchall()
            if not any(r["id"] != target_id for r in active_admins):
                return "Cannot disable the last active administrator"
    return None


def _role_updates(new_role: str | None, cur_role: str, new_active: bool | None) -> dict:
    changes: dict = {}
    if new_role is not None:
        changes["role"] = new_role
        if new_role != cur_role:
            changes["permissions"] = sql.SQL("'[]'::jsonb")
    if new_active is not None:
        changes["is_active"] = new_active
    return changes


def _update_user_role(call: ToolCall) -> ToolResult:
    conn, name, args, user, username = call.conn, call.name, call.args, call.user, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "User role changes are disabled in demo mode"}, None
    uname = str(args["username"]).strip()
    target = conn.execute(
        "SELECT id, username, role, is_active FROM users WHERE username = %s FOR UPDATE",
        (uname,),
    ).fetchone()
    if not target:
        return {"ok": False, "error": f"User '{uname}' not found"}, None
    target_id, cur_role = target["id"], target["role"]
    new_role = str(args["role"]).strip() if args.get("role") else None
    new_active = bool(args["is_active"]) if args.get("is_active") is not None else None
    refusal = _role_change_refusal(conn, user, target, new_role, new_active)
    if refusal:
        return {"ok": False, "error": refusal}, None
    changes = _role_updates(new_role, cur_role, new_active)
    if not changes:
        return {"ok": False, "error": "No fields provided"}, None
    row = user_queries.update_user(conn, target_id, changes, "id, username, role, is_active")
    if not row:
        return {"ok": False, "error": f"User '{uname}' not found"}, None
    if new_active is False:
        user_queries.end_sessions(conn, target_id)
        user_queries.drop_reset_tokens(conn, target_id)
    audit.record_audit(
        username,
        "user.updated",
        "users",
        row["id"],
        f"Updated user '{row['username']}' (role={row['role']}, is_active={row['is_active']}) via AI assistant",
        conn=conn,
    )
    return (
        {"ok": True, "user_id": row["id"], "username": row["username"], "role": row["role"], "is_active": row["is_active"]},
        {"tool": name, "summary": f"Updated user '{row['username']}' ({row['role']})", "route": "/app/users"},
    )


def _list_audit_log(call: ToolCall) -> ToolResult:
    conn, args = call.conn, call.args
    lim = max(1, min(int(args.get("limit") or 20), 50))
    rows = audit.find_entries(conn, str(args.get("action_filter") or ""), lim)
    return (
        {"ok": True, "audit_log": [{"id": r["id"], "actor": r["actor_username"], "action": r["action"], "target_type": r["target_type"], "summary": wrap_untrusted(r["summary"]), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]},
        None,
    )


def _list_action_items(call: ToolCall) -> ToolResult:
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


TOOLS: dict[str, ToolHandler] = {
    "toggle_module": _toggle_module,
    "update_branding": _update_branding,
    "list_users": _list_users,
    "update_user_role": _update_user_role,
    "list_audit_log": _list_audit_log,
    "list_action_items": _list_action_items,
}
