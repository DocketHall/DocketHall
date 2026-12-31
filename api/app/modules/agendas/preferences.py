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

"""Staff agenda management and supporting document object storage."""
"""Agenda preferences and templates routes."""

from collections.abc import Iterator
from contextlib import contextmanager
from fastapi import APIRouter, Depends, HTTPException
from psycopg.errors import UniqueViolation
from psycopg.types.json import Jsonb

from ...saving.ask_first import ask_first, ask_to_delete
from ...audit import record_audit
from ...registry.offers import MeetingDefaults
from ...site_settings.queries import save_preference_columns
from ...auth.config import require_not_demo_mode

from ...db import pool
from .helpers import load_preferences, get_staff_user
from .queries import save_agenda_settings
from .services import require_clock_time
from .models import (
    AgendaPreferencesIn,
    DocTemplateIn,
    DocTemplatePatch,
)
from ...db.rows import Conn, returned_row
from ...saving.two_editors import ask_before_overwriting
from ...text.words import counted
from ...answers import DeletedOut
from .staff_answers import AgendaPreferencesOut, AgendaTemplateOut, DocTemplateOut

router = APIRouter()

@router.get("/preferences", response_model=AgendaPreferencesOut, response_model_exclude_unset=True)
def get_preferences(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return load_preferences(conn)


def _first_of_each(names: list[str]) -> list[str]:
    """Names that differ only in capitals are one name."""
    first: dict[str, str] = {}
    for name in names:
        first.setdefault(name.lower(), name)
    return list(first.values())


def _clean_names(field: str, value: list[str]) -> list[str]:
    names = _first_of_each([v.strip() for v in value if v.strip()])
    if field == "bodies" and not names:
        raise HTTPException(status_code=400, detail="At least one governing body is required")
    return names


def _proposal_bodies_among(bodies: list[str], before: dict) -> list[str]:
    """Which of the new bodies take proposals when nobody said: those that did, and a new one that is a council.

    So a council that is taken off the list and added under another name still gets its proposals.
    """
    known, taking = ({name.lower() for name in before[field]} for field in ("bodies", "proposal_bodies"))
    return [b for b in bodies if b.lower() in taking or (b.lower() not in known and "council" in b.lower())]


def _clean_categories(value: list) -> list[dict]:
    warns = {c.name.strip(): bool(c.warn_on_leave) for c in reversed(value)}  # The first of two with one name counts.
    clean_categories = [
        {"name": name, "warn_on_leave": warns[name]} for name in _first_of_each([c.name.strip() for c in value if c.name.strip()])
    ]
    if not clean_categories:
        raise HTTPException(status_code=400, detail="At least one agenda category is required")
    return clean_categories


def _require_categories_in_use(conn: Conn, kept: set[str]) -> None:
    """Refuse to remove a category that agendas are still in."""
    in_use = conn.execute(
        "SELECT status, COUNT(*) AS agendas FROM agendas WHERE status <> '' GROUP BY status"
    ).fetchall()
    for r in in_use:
        cat_name, count = r["status"], r["agendas"]
        if cat_name not in kept:
            raise HTTPException(
                status_code=400,
                detail=f'Cannot remove category "{cat_name}" while {counted(count, "agenda is", "agendas are")} assigned to it',
            )


@router.put("/preferences", response_model=AgendaPreferencesOut, response_model_exclude_unset=True)
def update_preferences(body: AgendaPreferencesIn, user: dict = Depends(get_staff_user)):
    """Change only the agenda settings that were sent."""
    require_not_demo_mode("Updating agenda preferences")
    updates: dict = {}
    category_names: set[str] = set()
    for field in body.model_fields_set:
        value = getattr(body, field)
        if field in ("bodies", "proposal_bodies", "sections"):
            updates[field] = Jsonb(_clean_names(field, value))
        elif field == "categories":
            categories = _clean_categories(value)
            category_names = {c["name"] for c in categories}
            updates[field] = Jsonb(categories)
        else:
            updates[field] = value.strip() if isinstance(value, str) else value

    with pool.connection() as conn:
        if "meeting_time" in updates and updates["meeting_time"] != load_preferences(conn)["meeting_time"]:
            require_clock_time(updates["meeting_time"])
        if "categories" in updates:
            _require_categories_in_use(conn, category_names)
        if "bodies" in updates and "proposal_bodies" not in updates:
            updates["proposal_bodies"] = Jsonb(_proposal_bodies_among(updates["bodies"].obj, load_preferences(conn)))
        if "city_name" in updates:
            save_preference_columns(conn, {"city_name": updates.pop("city_name")})
        save_agenda_settings(conn, updates, shown=lambda _: load_preferences(conn))
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "agenda.preferences_update",
                "preferences",
                "1",
                "Updated agenda preferences",
                conn=conn,
            )
        return load_preferences(conn)


def _save_meeting_defaults(values: dict[str, str], user: dict) -> None:
    update_preferences(AgendaPreferencesIn.model_validate(values), user)


MEETING_DEFAULTS = MeetingDefaults(save=_save_meeting_defaults)


@router.get("/templates", response_model=list[AgendaTemplateOut], response_model_exclude_unset=True)
def list_templates(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, body, meeting_time, items, created_at, updated_at "
            "FROM agenda_templates ORDER BY name, id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "body": r["body"],
            "meeting_time": r["meeting_time"],
            "items": list(r["items"]) if r["items"] else [],
            "item_count": len(r["items"]) if r["items"] else 0,
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rows
    ]


@router.delete("/templates/{template_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_template(template_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda templates")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_templates WHERE id = %s RETURNING id, name", (template_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Template not found")
        ask_to_delete(f"the meeting template “{row['name']}”", because=["Meetings made from it stay as they are."])
        record_audit(
            user["username"],
            "agenda.template_deleted",
            "agenda_templates",
            template_id,
            f"Deleted agenda template '{row['name']}'",
            conn=conn,
        )
    return {"deleted": True, "id": template_id}


@router.get("/doc-templates", response_model=list[DocTemplateOut], response_model_exclude_unset=True)
def list_doc_templates(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, doc_kind, description, body_template, is_system, created_at, updated_at "
            "FROM document_templates ORDER BY is_system DESC, doc_kind, name, id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "doc_kind": r["doc_kind"],
            "description": r["description"],
            "body_template": r["body_template"],
            "is_system": bool(r["is_system"]),
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rows
    ]


@contextmanager
def _refuse_taken_name(name: str) -> Iterator[None]:
    try:
        yield
    except UniqueViolation:
        raise HTTPException(status_code=409, detail=f"A document template named '{name}' already exists. Use another name.") from None


@router.post("/doc-templates", status_code=201, response_model=DocTemplateOut, response_model_exclude_unset=True)
def create_doc_template(body: DocTemplateIn, _: dict = Depends(get_staff_user)):
    name = body.name
    tpl = body.body_template
    with _refuse_taken_name(name), pool.connection() as conn:
        row = returned_row(conn.execute(
            "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
            "VALUES (%s, %s, %s, %s, FALSE) "
            "RETURNING id, name, doc_kind, description, body_template, is_system, created_at, updated_at",
            (name, body.doc_kind, body.description.strip(), tpl),
        ))
    return {
        "id": row["id"],
        "name": row["name"],
        "doc_kind": row["doc_kind"],
        "description": row["description"],
        "body_template": row["body_template"],
        "is_system": bool(row["is_system"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.patch("/doc-templates/{tpl_id}", response_model=DocTemplateOut, response_model_exclude_unset=True)
def update_doc_template(tpl_id: int, body: DocTemplatePatch, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT name, doc_kind, description, body_template FROM document_templates WHERE id = %s",
            (tpl_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Document template not found")
        ask_before_overwriting(conn, "document_templates", body.model_dump(exclude_none=True), {"id": tpl_id})
        new_name = body.name if body.name is not None else cur["name"]
        new_kind = body.doc_kind if body.doc_kind is not None else cur["doc_kind"]
        new_desc = body.description.strip() if body.description is not None else cur["description"]
        new_body = body.body_template if body.body_template is not None else cur["body_template"]
        if new_body != cur["body_template"]:
            ask_first(
                "template_text", f"Replace the text of the template “{cur['name']}”?", button="Replace Text", danger=True,
                because="Everyone who starts a document from it gets the new text. The old text is not kept.",
            )
        with _refuse_taken_name(new_name):
            row = conn.execute(
                "UPDATE document_templates SET name = %s, doc_kind = %s, description = %s, body_template = %s, updated_at = now() "
                "WHERE id = %s "
                "RETURNING id, name, doc_kind, description, body_template, is_system, created_at, updated_at",
                (new_name, new_kind, new_desc, new_body, tpl_id),
            ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Document template not found")
    return {
        "id": row["id"],
        "name": row["name"],
        "doc_kind": row["doc_kind"],
        "description": row["description"],
        "body_template": row["body_template"],
        "is_system": bool(row["is_system"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.delete("/doc-templates/{tpl_id}", response_model=DeletedOut, response_model_exclude_unset=True)
def delete_doc_template(tpl_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting document templates")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM document_templates WHERE id = %s AND is_system = FALSE RETURNING id, name",
            (tpl_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Custom document template not found")
        ask_to_delete(f"the document template “{row['name']}”", because=["Documents made from it stay as they are."])
        record_audit(
            user["username"],
            "agenda.doc_template_deleted",
            "document_templates",
            tpl_id,
            f"Deleted document template '{row['name']}'",
            conn=conn,
        )
    return {"deleted": True, "id": tpl_id}
