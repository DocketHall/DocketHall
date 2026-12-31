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

"""Starting a meeting's agenda: a new one, from a template, or as a copy of an earlier one."""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ...audit import record_audit
from ...values.civic_time import city_today
from ...db import pool
from ...db.rows import Conn
from . import queries
from .helpers import load_preferences, log_agenda_event
from .models import AgendaIn
from .services import ask_about_meeting_day, loaded_agenda, rental_warning, require_clock_time, require_configured_body

# What a template or a copy keeps of each item.
ITEM_TEXTS = ("title", "description", "section", "presenter", "recommended_motion", "fiscal_impact")


def first_category(prefs: dict) -> str:
    return prefs["categories"][0]["name"] if prefs.get("categories") else "In-Progress Agendas"


def _template_item(item: dict, position: int) -> dict:
    texts = {name: str(item.get(name, "")).strip() for name in ITEM_TEXTS}
    return {**texts, "title": texts["title"] or f"Item {position}", "position": position}


def with_rental_warning(conn: Conn, agenda_id: int, day: date | None, meeting_time: str) -> dict:
    return {**loaded_agenda(conn, agenda_id), "rental_warning": rental_warning(conn, day, meeting_time)}


def start_agenda(body: AgendaIn, user: dict) -> dict:
    title, governing_body = body.title.strip(), body.body.strip()
    with pool.connection() as conn:
        prefs = load_preferences(conn)
        require_configured_body(prefs, governing_body)
        meeting_time = prefs["meeting_time"] if body.meeting_time is None else body.meeting_time.strip()
        if body.meeting_time is not None:
            require_clock_time(meeting_time)
        ask_about_meeting_day(conn, body.meeting_date)
        agenda_id = queries.insert_agenda(conn, {
            "title": title, "body": governing_body, "meeting_date": body.meeting_date,
            "meeting_time": meeting_time,
            "status": first_category(prefs), "created_by": user["id"],
        })["id"]
        note = ""
        if body.template_id is not None:
            template = queries.template(conn, body.template_id)
            if not template:
                raise HTTPException(status_code=404, detail="Template not found")
            note = f"From template: {template['name']}"
            for position, item in enumerate(template["items"] or [], start=1):
                queries.insert_item(conn, {"agenda_id": agenda_id, **_template_item(item, position)})
        log_agenda_event(conn, agenda_id, "created", user["username"], note)
        agenda = with_rental_warning(conn, agenda_id, body.meeting_date, meeting_time)
        record_audit(user["username"], "agenda.created", "agendas", str(agenda_id), f"Created agenda '{agenda['title']}'", conn=conn)
    return agenda


def clone_agenda(agenda_id: int, user: dict) -> dict:
    """Copy an agenda and its items as a draft. Its files stay with the original, and so does a day that has passed."""
    with pool.connection() as conn, conn.transaction():
        source = queries.agenda_details(conn, agenda_id)
        if not source:
            raise HTTPException(status_code=404, detail="Agenda not found")
        day = source["meeting_date"]
        if day and day < city_today(conn):
            day = None
        copy_id = queries.insert_agenda(conn, {
            "title": f"Copy of {source['title']}", "body": source["body"], "meeting_date": day,
            "meeting_time": source["meeting_time"], "status": first_category(load_preferences(conn)),
            "created_by": user["id"],
        })["id"]
        for item in queries.agenda_items(conn, agenda_id):
            texts = {name: item[name] for name in ITEM_TEXTS}
            queries.insert_item(conn, {"agenda_id": copy_id, "position": item["position"], **texts})
        log_agenda_event(conn, copy_id, "cloned", user["username"], f"Cloned from agenda #{agenda_id}")
        copy = with_rental_warning(conn, copy_id, day, source["meeting_time"])
        record_audit(user["username"], "agenda.cloned", "agendas", copy_id, f"Cloned agenda #{agenda_id} as '{source['title']}'", conn=conn)
        return {**copy, "files_left": queries.count_files(conn, agenda_id)}


def save_as_template(agenda_id: int, name: str, username: str) -> dict:
    with pool.connection() as conn:
        source = queries.agenda_details(conn, agenda_id)
        if not source:
            raise HTTPException(status_code=404, detail="Agenda not found")
        items = [{text: item[text] for text in ITEM_TEXTS} for item in queries.agenda_items(conn, agenda_id)]
        try:
            template_id = queries.insert_template(
                conn, name=name, body=source["body"], meeting_time=source["meeting_time"], items=items
            )
        except UniqueViolation:
            raise HTTPException(status_code=409, detail=f"A meeting template named '{name}' already exists. Use another name.") from None
        record_audit(username, "agenda.template_saved", "agendas", agenda_id, f"Saved agenda #{agenda_id} as template '{name}'", conn=conn)
    return {"id": template_id, "name": name, "item_count": len(items)}
