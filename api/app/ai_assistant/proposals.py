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

"""What a proposed assistant action will do, worked out before the user is asked to confirm it.

The arguments that get signed are the ones that run: defaults are filled in, the record to change is
looked up by ID or exact title, and the user is told who will be able to see the result.
"""

from __future__ import annotations

from fastapi import HTTPException
from psycopg import sql

from ..db import pool
from ..registry.module_parts import AssistantTool, RecordToChange
from ..db.rows import Conn
from ..registry.tool_helpers import find_cms_record, require_new_title
from .action_text import action_value_text
from .catalog import find_tool

PUBLIC = "Public: anyone can see this as soon as you confirm."
PRIVATE = "Not public: only staff can see this until it is published."


def _yes_or_no(value: object) -> bool | None:
    if isinstance(value, str):
        word = value.strip().lower()
        return True if word in ("true", "yes", "1") else (False if word in ("false", "no", "0") else None)
    return None if value is None else bool(value)


def with_defaults(name: str, args: dict | None) -> dict:
    """The arguments as they will run: flags as real yes/no values, and defaults spelled out."""
    out = dict(args or {})
    found = find_tool(name)
    if not found:
        return out
    tool = found[1]
    out.update({key: _yes_or_no(out[key]) for key in tool.flags & out.keys()})
    # Unless the person asked to publish, the result stays private.
    defaults = {**({tool.publishes: False} if tool.publishes else {}), **tool.defaults}
    out.update({key: value for key, value in defaults.items() if out.get(key) is None or out[key] == ""})
    return tool.complete(out) if tool.complete else out


def _load_record(conn: Conn, target: RecordToChange, args: dict) -> tuple[int, str, bool] | None:
    """The ID, title and current visibility of the record an update tool will change."""
    where: sql.Composable = sql.SQL("id = %s")
    value = args.get(target.id_arg)
    if target.by_title:
        title = str(args.get("title_match") or args.get("title") or "")
        found = find_cms_record(conn, target.table, value, title, has_slug=target.has_slug)
        if not found:
            return None
        value = found["id"]
    elif value is None:
        value = str(args.get(target.name_arg) or "").strip()
        if not target.name_column or not value:
            return None
        where = sql.SQL("LOWER(trim({})) = LOWER(%s)").format(sql.Identifier(target.name_column))
    else:
        value = int(value)
    rows = conn.execute(
        sql.SQL("SELECT id, {} AS title, {} AS visible FROM {} WHERE {} LIMIT 2").format(
            sql.Identifier(target.title_column), sql.Identifier(target.visible_column), sql.Identifier(target.table), where
        ),
        (value,),
    ).fetchall()
    if len(rows) > 1:
        raise HTTPException(status_code=409, detail=f"More than one record matches '{value}'; use {target.id_arg}")
    return (rows[0]["id"], str(rows[0]["title"]), bool(rows[0]["visible"])) if rows else None


def _audience(tool: AssistantTool, args: dict) -> str:
    if tool.publishes:
        return PUBLIC if args.get(tool.publishes) else PRIVATE
    return tool.audience(args) if tool.audience else ""


def _audience_of_change(wanted: bool | None, is_visible: bool) -> str:
    if wanted is None or wanted == is_visible:
        if is_visible:
            return "Already public: anyone can see the change as soon as you confirm."
        return "Stays private: only staff can see this until it is published."
    return PUBLIC if wanted else "Removed from public view as soon as you confirm."


def resolve_action(name: str, args: dict | None, planned: list[dict]) -> tuple[dict, str, str]:
    """Return the final arguments, the title of the record being changed, and who will see the result.

    ``planned`` has the actions already proposed with it. Raises HTTPException when the action cannot run, so the
    user is not asked to confirm it.
    """
    out = with_defaults(name, args)
    found = find_tool(name)
    if not found:
        return out, "", ""
    tool = found[1]
    record, visibility = "", _audience(tool, out)
    if tool.prepare:
        out = tool.prepare(out, planned)
    if new := tool.new_title:
        require_new_title(new.table, str(out.get("title") or "").strip(), new.kind, new.update_tool, has_slug=new.has_slug)
    if tool.changes:
        with pool.connection() as conn:
            target = _load_record(conn, tool.changes, out)
        if not target:
            raise HTTPException(status_code=404, detail="Record not found. Use the matching list or search tool to find its ID or exact title.")
        out[tool.changes.id_arg], record, is_visible = target
        out.pop("title_match", None)
        visibility = _audience_of_change(out.get(tool.changes.visible_arg), is_visible)
    return out, record, visibility


def action_details(args: dict) -> list[dict[str, str]]:
    """Every value that will be saved, in full."""
    return [
        {"label": key.replace("_", " ").capitalize(), "value": action_value_text(value)}
        for key, value in args.items()
        if value is not None and value != "" and value != []
    ]


__all__ = ["action_details", "resolve_action", "with_defaults"]
