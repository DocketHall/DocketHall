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

from typing import Any

from fastapi import HTTPException
from psycopg import sql

from .action_declarations import action_value_text
from ..db import pool
from .tool_helpers import find_active_facility, find_cms_record
from . import rest_actions
from .rest_actions import require_new_title
from ..rows import Conn

# Tools that create something the public may see, and the argument that decides it.
# Unless the user asked to publish, the result stays private.
_CREATE_VISIBILITY = {
    "create_notice": "is_public",
    "create_page": "is_public",
    "create_public_record": "is_public",
    "create_calendar_event": "is_public",
    "create_directory_entry": "is_public",
    "create_faq": "is_public",
    "create_blog_post": "is_published",
    "create_code_chapter": "is_published",
    "create_code_section": "is_published",
    "archive_item_to_records": "is_public",
}

_ACTION_DEFAULTS: dict[str, dict[str, Any]] = {
    **{tool: {flag: False} for tool, flag in _CREATE_VISIBILITY.items()},
    "create_agenda": {"title": "Meeting Agenda", "body": "City Council", "meeting_time": "6:30 PM"},
    "add_agenda_item": {"section_name": "New Business"},
    "assign_todo_to_agenda": {"section_name": "New Business"},
    "push_permit_to_agenda": {"section_name": "New Business"},
    "propose_agenda_item": {"section": "New Business"},
    "create_notice": {"category": "Notice", "is_public": False},
    "create_faq": {"category": "General", "is_public": False},
    "create_public_record": {"category": "Policy", "is_public": False},
    "archive_item_to_records": {"category": "Resolution", "is_public": False},
    "create_permit": {"accepted_terms": False},
    "send_permit_message": {"is_internal": False},
    "schedule_inspection": {"inspection_type": "Site Inspection"},
    "add_permit_fee": {"entry_type": "fee"},
    "add_contractor_license": {"license_type": "General Contractor"},
    "create_compliance_program": {"cycle_months": 12},
    "create_work_order": {"category": "Pothole / Street", "priority": "normal"},
    "create_utility_bill": {"description": "Quarterly Utility Bill"},
    "record_bill_payment": {"payment_method": "check"},
    "create_facility": {"daily_fee": "$0.00"},
    "toggle_module": {"enabled": True},
    "update_urgent_alert": {"enabled": False},
}

_FLAGS = frozenset({
    "is_public", "is_published", "is_internal", "is_anonymous", "is_elected", "is_active",
    "enabled", "accepted_terms", "allow_anonymous",
})

# Tools that change a record: table, ID argument, title column, visibility column, visibility argument
_UPDATE_TARGETS = {
    "update_notice": ("city_notices", "notice_id", "title", "is_published", "is_public"),
    "update_blog_post": ("blog_posts", "post_id", "title", "is_published", "is_published"),
    "update_page": ("city_pages", "page_id", "title", "is_public", "is_public"),
    "update_public_record": ("repository_documents", "doc_id", "title", "is_public", "is_public"),
    "update_code_section": ("code_sections", "section_id", "title", "is_published", "is_published"),
    "update_calendar_event": ("calendar_events", "event_id", "title", "is_public", "is_public"),
    "update_directory_entry": ("city_directory_entries", "entry_id", "name", "is_public", "is_public"),
    "update_faq": ("city_faqs", "faq_id", "question", "is_public", "is_public"),
    "update_form": ("city_forms", "form_id", "title", "is_public", "is_public"),
}
_TITLE_MATCHED = {"update_notice": False, "update_blog_post": True, "update_page": True}
_NEW_TITLES = {
    "create_notice": ("city_notices", "notice", "update_notice", False),
    "create_blog_post": ("blog_posts", "blog post", "update_blog_post", True),
    "create_page": ("city_pages", "page", "update_page", True),
}

PUBLIC = "Public: anyone can see this as soon as you confirm."
PRIVATE = "Not public: only staff can see this until it is published."


def with_defaults(name: str, args: dict | None) -> dict:
    """The arguments as they will run: flags as real yes/no values, and defaults spelled out."""
    out = dict(args or {})
    for key in _FLAGS & out.keys():
        value = out[key]
        if isinstance(value, str):
            word = value.strip().lower()
            out[key] = True if word in ("true", "yes", "1") else (False if word in ("false", "no", "0") else None)
        elif value is not None:
            out[key] = bool(value)
    for key, value in _ACTION_DEFAULTS.get(name, {}).items():
        if out.get(key) is None or out[key] == "":
            out[key] = value
    if name == "create_complaint" and out.get("is_anonymous") is None:
        out["is_anonymous"] = not str(out.get("complainant_name") or "").strip()
    return out


def _load_update_target(conn: Conn, name: str, args: dict) -> tuple[Any, str, bool] | None:
    """The ID, title and current visibility of the record an update tool will change."""
    table, id_arg, title_col, visible_col, _ = _UPDATE_TARGETS[name]
    where: sql.Composable = sql.SQL("id = %s")
    value = args.get(id_arg)
    if name in _TITLE_MATCHED:
        found = find_cms_record(
            conn, table, value, str(args.get("title_match") or args.get("title") or ""), has_slug=_TITLE_MATCHED[name]
        )
        if not found:
            return None
        value = found["id"]
    elif value is None:
        column = {"update_code_section": "section_number", "update_directory_entry": "name", "update_form": "slug"}.get(name)
        value = str(args.get({"name": "name_match"}.get(column or "", column or "")) or "").strip()
        if not column or not value:
            return None
        where = sql.SQL("LOWER(trim({})) = LOWER(%s)").format(sql.Identifier(column))
    else:
        value = int(value)
    rows = conn.execute(
        sql.SQL("SELECT id, {} AS title, {} AS visible FROM {} WHERE {} LIMIT 2").format(
            sql.Identifier(title_col), sql.Identifier(visible_col), sql.Identifier(table), where
        ),
        (value,),
    ).fetchall()
    if len(rows) > 1:
        raise HTTPException(status_code=409, detail=f"More than one record matches '{value}'; use {id_arg}")
    return (rows[0]["id"], str(rows[0]["title"]), bool(rows[0]["visible"])) if rows else None


def _fixed_visibility(name: str, args: dict) -> str:
    if name in _CREATE_VISIBILITY:
        return PUBLIC if args.get(_CREATE_VISIBILITY[name]) else PRIVATE
    if name == "send_permit_message":
        if args.get("is_internal"):
            return "Internal note: only staff can see this."
        return "The applicant will see this message and may be emailed a copy."
    if name == "update_urgent_alert":
        return "Public: shown at the top of the public site." if args.get("enabled") else "Removes the alert from the public site."
    if name == "create_facility":
        return "Public: people can request this facility as soon as you confirm."
    if name == "finalize_agenda":
        return "Public: the finalized agenda is published and subscribers may be notified."
    if name == "update_branding":
        return "Public: shown across the site."
    if name == "create_permit" and not args.get("accepted_terms"):
        return "Saved as a draft. It is not submitted until the application terms are accepted in My Permits."
    return ""


def resolve_action(name: str, args: dict | None, *, planned_facilities: frozenset[str] = frozenset()) -> tuple[dict, str, str]:
    """Return the final arguments, the title of the record being changed, and who will see the result.

    Raises HTTPException when the action cannot run, so the user is not asked to confirm it.
    """
    out = with_defaults(name, args)
    record, visibility = "", _fixed_visibility(name, out)
    if name == "create_permit":
        ptype, puse = rest_actions.find_permit_choice(out)
        out.update(permit_type_name=ptype["name"], permit_use_name=puse["name"])
    elif name == "create_facility_reservation":
        wanted = str(out.get("facility_name") or "").strip()
        with pool.connection() as conn:
            facility = find_active_facility(conn, wanted)
            available = [
                r["name"]
                for r in conn.execute(
                    "SELECT name FROM reservable_facilities WHERE is_active = TRUE ORDER BY sort_order, id"
                ).fetchall()
            ]
        if facility:
            out["facility_name"] = facility["name"]
        elif wanted.lower() not in planned_facilities:
            raise HTTPException(
                status_code=404,
                detail=(
                    f"Active reservable facility '{wanted}' does not exist yet. "
                    f"Available facilities: {available or 'none'}. Use one of these exact names, or "
                    f"ask the user whether they would like to create '{wanted}' as a new reservable facility first."
                ),
            )
    elif name in _NEW_TITLES:
        table, kind, update_tool, has_slug = _NEW_TITLES[name]
        require_new_title(table, str(out.get("title") or "").strip(), kind, update_tool, has_slug=has_slug)
    elif name in _UPDATE_TARGETS:
        with pool.connection() as conn:
            target = _load_update_target(conn, name, out)
        if not target:
            raise HTTPException(status_code=404, detail="Record not found. Use the matching list or search tool to find its ID or exact title.")
        out[_UPDATE_TARGETS[name][1]], record, is_visible = target
        out.pop("title_match", None)
        wanted_visible = out.get(_UPDATE_TARGETS[name][4])
        if wanted_visible is None or wanted_visible == is_visible:
            visibility = (
                "Already public: anyone can see the change as soon as you confirm."
                if is_visible
                else "Stays private: only staff can see this until it is published."
            )
        else:
            visibility = PUBLIC if wanted_visible else "Removed from public view as soon as you confirm."
    return out, record, visibility


def action_details(args: dict) -> list[dict[str, str]]:
    """Every value that will be saved, in full."""
    return [
        {"label": key.replace("_", " ").capitalize(), "value": action_value_text(value)}
        for key, value in args.items()
        if value is not None and value != "" and value != []
    ]


__all__ = ["action_details", "resolve_action", "with_defaults"]
