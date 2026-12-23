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

from psycopg import sql

from ..rows import Row
from ..untrusted_text import wrap_untrusted
from ..tool_call import ToolCall, ToolHandler, ToolResult
from .. import audit, registry
from ..auth import config as auth_config


def _toggle_module(call: ToolCall) -> ToolResult:
    conn, name, args, username = call.conn, call.name, call.args, call.username
    if auth_config.is_demo_mode():
        return {"ok": False, "error": "Toggling modules is disabled in demo mode"}, None
    mid = str(args.get("module_id") or "").strip().lower()
    valid_modules = {m.id for m in registry.get_all_registered_modules()}
    if mid not in valid_modules:
        return {"ok": False, "error": f"Unknown module '{mid}'"}, None
    en = bool(args.get("enabled", True))
    conn.execute(
        "INSERT INTO core_modules (module_id, enabled, updated_at) VALUES (%s, %s, now()) "
        "ON CONFLICT (module_id) DO UPDATE SET enabled = EXCLUDED.enabled, updated_at = now()",
        (mid, en),
    )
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
    updates: list[sql.Composable] = []
    params = []
    for col in ("city_title", "meeting_time", "meeting_location", "footer_text"):
        if args.get(col) is not None and str(args[col]).strip():
            updates.append(sql.SQL("{} = %s").format(sql.Identifier(col)))
            params.append(str(args[col]).strip())
    if updates:
        conn.execute(
            sql.SQL("UPDATE agenda_preferences SET {}, updated_at = now() WHERE id = 1").format(
                sql.SQL(", ").join(updates)
            ),
            tuple(params),
        )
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


def _role_change_refusal(conn, user: dict, target: Row, new_role: str | None, new_active: bool | None) -> str | None:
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


def _role_updates(new_role: str | None, cur_role: str, new_active: bool | None) -> tuple[list, list]:
    sets = []
    params = []
    if new_role is not None:
        sets.append(sql.SQL("role = %s"))
        params.append(new_role)
        if new_role != cur_role:
            sets.append(sql.SQL("permissions = '[]'::jsonb"))
    if new_active is not None:
        sets.append(sql.SQL("is_active = %s"))
        params.append(new_active)
    return sets, params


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
    sets, params = _role_updates(new_role, cur_role, new_active)
    if not sets:
        return {"ok": False, "error": "No fields provided"}, None
    params.append(target_id)
    row = conn.execute(
        sql.SQL("UPDATE users SET {} WHERE id = %s RETURNING id, username, role, is_active").format(
            sql.SQL(", ").join(sets)
        ),
        tuple(params),
    ).fetchone()
    if not row:
        return {"ok": False, "error": f"User '{uname}' not found"}, None
    if new_active is False:
        conn.execute("DELETE FROM sessions WHERE user_id = %s", (target_id,))
        conn.execute("DELETE FROM password_reset_tokens WHERE user_id = %s AND used_at IS NULL", (target_id,))
    audit.record_audit(
        username,
        "user.update",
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
    q = str(args.get("action_filter") or "").strip()
    if q:
        rows = conn.execute(
            "SELECT id, actor_username, action, target_type, summary, created_at FROM core_audit_log WHERE action ILIKE %s OR summary ILIKE %s ORDER BY id DESC LIMIT %s",
            (f"%{q}%", f"%{q}%", lim),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, actor_username, action, target_type, summary, created_at FROM core_audit_log ORDER BY id DESC LIMIT %s",
            (lim,),
        ).fetchall()
    return (
        {"ok": True, "audit_log": [{"id": r["id"], "actor": r["actor_username"], "action": r["action"], "target_type": r["target_type"], "summary": wrap_untrusted(r["summary"]), "created_at": r["created_at"].isoformat() if r["created_at"] else None} for r in rows]},
        None,
    )


TOOLS: dict[str, ToolHandler] = {
    "toggle_module": _toggle_module,
    "update_branding": _update_branding,
    "list_users": _list_users,
    "update_user_role": _update_user_role,
    "list_audit_log": _list_audit_log,
}
