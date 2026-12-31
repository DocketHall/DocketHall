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

"""The forms and polls a city offers: listing, creating and changing them."""
import json
from datetime import date

from fastapi import HTTPException
from psycopg.errors import UniqueViolation

from ....subscriptions.announcements import ask_to_make_public
from ....saving.ask_first import ask_to_delete, goes_too
from . import queries
from ....audit import record_audit
from ....auth.config import require_not_demo_mode
from ....values.civic_time import city_today
from ....values.dates import parse_optional_date
from ....db import pool
from ....db.rows import Conn, Row
from ....values.slugs import slugify
from .models import FormIn, FormPatch
from .polls import poll_results
from .questions import clean_fields, questions_on, require_usable


def _form_dict(r: Row, sub_count: int = 0, results: dict | None = None, include_staff: bool = False) -> dict:
    out = {
        "id": r["id"],
        "slug": r["slug"],
        "title": r["title"],
        "form_kind": r["form_kind"],
        "description": r["description"],
        "fields": questions_on(r),
        "allow_anonymous": bool(r["allow_anonymous"]),
        "show_poll_results": bool(r["show_poll_results"]),
        "closes_at": r["closes_at"].isoformat() if r["closes_at"] else None,
        "is_public": bool(r["is_public"]),
        "sort_order": r["sort_order"],
        "created_at": r["created_at"].isoformat() if r["created_at"] else None,
        "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        "submission_count": sub_count,
        "poll_results": results,
    }
    if include_staff:
        out["created_by"] = r["created_by"]
        out["forward_emails"] = r["forward_emails"] or ""
    return out


def shown_results(conn: Conn, form: Row) -> dict | None:
    """The results of a poll whose results the city shows, or None."""
    if form["form_kind"] != "poll" or not form["show_poll_results"]:
        return None
    return poll_results(conn, form["id"], questions_on(form))


def public_forms() -> list[dict]:
    with pool.connection() as conn:
        return [_form_dict(r, results=shown_results(conn, r)) for r in queries.open_forms(conn, city_today(conn))]


def closed_form(form_id: int) -> dict:
    """What to say to somebody who opens the link of a form or poll that has ended."""
    with pool.connection() as conn:
        form = queries.closed_form(conn, form_id, city_today(conn))
    if not form:
        raise HTTPException(status_code=404, detail="Form or poll not found")
    return {"title": form["title"], "closed_on": form["closes_at"].isoformat()}


def lock_open_form(conn: Conn, form_id: int) -> Row:
    """The form, locked until the answer is saved, while the public may answer it."""
    form = queries.lock_open_form(conn, form_id, city_today(conn))
    if not form:
        raise HTTPException(status_code=404, detail="Form or poll not found or closed")
    return form


def all_forms() -> list[dict]:
    with pool.connection() as conn:
        rows = queries.all_forms(conn)
        counts = queries.submissions_by_form(conn)
        today = city_today(conn)
        return [
            {
                **_form_dict(
                    r,
                    sub_count=counts.get(r["id"], 0),
                    results=poll_results(conn, r["id"], questions_on(r)) if r["form_kind"] == "poll" else None,
                    include_staff=True,
                ),
                "is_closed": bool(r["closes_at"]) and r["closes_at"] < today,
            }
            for r in rows
        ]


def _free_slug(conn: Conn, base: str) -> str:
    """The slug itself, or with today's date and then a number when it is taken."""
    if not queries.slug_is_taken(conn, base):
        return base
    dated = slug = f"{base}-{int(city_today(conn).strftime('%m%d'))}"
    n = 2
    while queries.slug_is_taken(conn, slug):
        slug = f"{dated}-{n}"
        n += 1
    return slug


def create(body: FormIn, username: str) -> dict:
    title = body.title
    base_slug = slugify(body.slug or title, "form", 60)
    fields = clean_fields(body.fields)
    if body.is_public:
        require_usable(fields)
    values = {
        "title": title,
        "form_kind": body.form_kind,
        "description": body.description.strip(),
        "fields": json.dumps(fields),
        "allow_anonymous": body.allow_anonymous,
        "show_poll_results": body.show_poll_results,
        "closes_at": parse_optional_date(body.closes_at, field="closes_at"),
        "is_public": body.is_public,
        "sort_order": body.sort_order,
        "created_by": username,
        "forward_emails": body.forward_emails.strip(),
    }
    with pool.connection() as conn:
        for _ in range(5):
            try:
                with conn.transaction():
                    row = queries.insert_form(conn, {"slug": _free_slug(conn, base_slug), **values}, queries.FORM_COLS)
                    if body.is_public:  # asked last, about what can be saved
                        ask_to_make_public(f"the form “{title}”")
                    record_audit(username, "form.create", "city_forms", row["id"], f"Created form '{row['title']}'", conn=conn)
                return _form_dict(row, include_staff=True)
            except UniqueViolation:  # someone took it meanwhile
                continue
        raise HTTPException(status_code=409, detail="Form slug already exists")


def _changes(body: FormPatch) -> dict[str, object]:
    """The columns to write: those that were sent. Only the closing date can be cleared."""
    fields = clean_fields(body.fields) if body.fields is not None else None
    closes: date | None = parse_optional_date(body.closes_at, field="closes_at")
    sent = {
        "title": body.title,
        "form_kind": body.form_kind,
        "description": body.description.strip() if body.description is not None else None,
        "fields": json.dumps(fields) if fields is not None else None,
        "allow_anonymous": body.allow_anonymous,
        "show_poll_results": body.show_poll_results,
        "is_public": body.is_public,
        "sort_order": body.sort_order,
        "forward_emails": body.forward_emails.strip() if body.forward_emails is not None else None,
    }
    changes: dict[str, object] = {name: value for name, value in sent.items() if value is not None}
    if "closes_at" in body.model_fields_set:
        changes["closes_at"] = closes
    return changes


def update(form_id: int, body: FormPatch, user: dict) -> dict:
    require_not_demo_mode("Updating forms")
    changes = _changes(body)
    with pool.connection() as conn:
        stored = queries.lock_form(conn, form_id)
        row = queries.update_form(conn, {"id": form_id}, changes, queries.FORM_COLS)
        if not row:
            raise HTTPException(status_code=404, detail="Form not found")
        # Checked as it would be saved; refusing here undoes the change.
        if row["is_public"]:
            require_usable(questions_on(row))
            if stored and not stored["is_public"]:
                ask_to_make_public(f"the form “{row['title']}”")
        record_audit(user["username"], "form.update", "city_forms", form_id, f"Updated form #{form_id}", conn=conn)
    return _form_dict(row, include_staff=True)


def delete(form_id: int, actor: str) -> str:
    """Delete the form with its answers. Returns its title."""
    with pool.connection() as conn:
        sent = queries.count_submissions(conn, form_id)
        title = queries.delete_form(conn, form_id)
        if title is None:
            raise HTTPException(status_code=404, detail="Form not found")
        ask_to_delete(f"the form “{title}”", because=[goes_too((sent, "submission"))])
        record_audit(actor, "form.delete", "city_forms", form_id, f"Deleted form #{form_id}: {title}", conn=conn)
    return title
