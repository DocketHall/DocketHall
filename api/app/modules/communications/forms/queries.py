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

"""The SQL behind forms, polls and their answers. The assistant uses it too. The rules are in ``forms``."""
from __future__ import annotations

from datetime import date, timedelta

from psycopg import sql

from ....registry.notification_items import Bell
from ....text.search_words import each_word
from ....values.slugs import is_id
from ....db.rows import Conn, Row, returned_row
from ....saving.writes import NOW, insert_row, insert_row_if_new, update_row

FORM_COLS = (
    "id, slug, title, form_kind, description, fields, allow_anonymous, "
    "show_poll_results, closes_at, is_public, sort_order, created_by, created_at, updated_at, forward_emails"
)
_IS_OPEN = "is_public = TRUE AND (closes_at IS NULL OR closes_at >= %s)"


# ------------------------------------------------------------------ forms


def count_forms(conn: Conn) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM city_forms"))["n"]


def open_forms(conn: Conn, today: date) -> list[Row]:
    """The forms the public may answer today."""
    return conn.execute(
        sql.SQL("SELECT {} FROM city_forms WHERE {} ORDER BY sort_order ASC, id ASC").format(sql.SQL(FORM_COLS), sql.SQL(_IS_OPEN)),
        (today,),
    ).fetchall()


def closed_form(conn: Conn, key: str, today: date) -> Row | None:
    """A public form that took answers until a day that has passed, by its number or its name in the address."""
    number, name = (int(key), None) if is_id(key) else (None, key)
    return conn.execute(
        "SELECT title, closes_at FROM city_forms WHERE (id = %s OR slug = %s) AND is_public AND closes_at < %s", (number, name, today)
    ).fetchone()


def lock_open_form(conn: Conn, form_id: int, today: date) -> Row | None:
    return conn.execute(
        sql.SQL("SELECT {} FROM city_forms WHERE id = %s AND {} FOR UPDATE").format(sql.SQL(FORM_COLS), sql.SQL(_IS_OPEN)),
        (form_id, today),
    ).fetchone()


def all_forms(conn: Conn) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM city_forms ORDER BY sort_order ASC, id ASC").format(sql.SQL(FORM_COLS))
    ).fetchall()


def find_forms(conn: Conn, search: str, *, open_on: date | None, limit: int) -> list[Row]:
    """Forms with this text in the title or description, for the assistant. With `open_on`, only those the public may answer that day."""
    is_open = f"AND {_IS_OPEN}" if open_on is not None else ""
    return conn.execute(
        f"SELECT {FORM_COLS} FROM city_forms WHERE concat_ws(' ', title, description) ILIKE ALL(%s) {is_open} "
        "ORDER BY sort_order ASC, id ASC LIMIT %s",
        (each_word(search), *([] if open_on is None else [open_on]), limit),
    ).fetchall()


def title_and_fields(conn: Conn, form_id: int) -> Row | None:
    return conn.execute("SELECT title, fields FROM city_forms WHERE id = %s", (form_id,)).fetchone()


def slug_is_taken(conn: Conn, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM city_forms WHERE slug = %s", (slug,)).fetchone() is not None


def lock_form(conn: Conn, form_id: int) -> Row | None:
    return conn.execute("SELECT is_public FROM city_forms WHERE id = %s FOR UPDATE", (form_id,)).fetchone()


def insert_form(conn: Conn, values: dict, returning: str = "id") -> Row:
    return insert_row(conn, "city_forms", values, returning)


def update_form(conn: Conn, where: dict, changes: dict, returning: str) -> Row | None:
    return update_row(conn, "city_forms", {**changes, "updated_at": NOW}, where, returning)


def insert_example(conn: Conn, values: dict) -> None:
    """Add a form unless one has its slug."""
    insert_row_if_new(conn, "city_forms", "slug", values)


def delete_form(conn: Conn, form_id: int) -> str | None:
    """Returns the title, or None when there is no such form."""
    row = conn.execute("DELETE FROM city_forms WHERE id = %s RETURNING title", (form_id,)).fetchone()
    return row["title"] if row else None


# ------------------------------------------------------------------ answers


def count_submissions(conn: Conn, form_id: int) -> int:
    return returned_row(conn.execute("SELECT COUNT(*) AS n FROM city_form_submissions WHERE form_id = %s", (form_id,)))["n"]


def count_unarchived_submissions(conn: Conn, form_id: int) -> int:
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM city_form_submissions WHERE form_id = %s AND status <> 'archived'", (form_id,)
    ))["n"]


def submissions_by_form(conn: Conn) -> dict[int, int]:
    rows = conn.execute("SELECT form_id, COUNT(*) AS submissions FROM city_form_submissions GROUP BY form_id").fetchall()
    return {r["form_id"]: r["submissions"] for r in rows}


def answer_counts(conn: Conn, form_id: int, keys: list[str]) -> list[Row]:
    """How often each answer to these questions was given."""
    return conn.execute(
        "SELECT kv.key, BTRIM(COALESCE(kv.value, '')) AS answer, COUNT(*) AS votes "
        "FROM city_form_submissions s, LATERAL jsonb_each_text(s.responses) AS kv(key, value) "
        "WHERE s.form_id = %s AND jsonb_typeof(s.responses) = 'object' AND kv.key = ANY(%s) "
        "GROUP BY kv.key, BTRIM(COALESCE(kv.value, ''))",
        (form_id, keys),
    ).fetchall()


def has_voted(conn: Conn, form_id: int, user_key: str, email_key: str) -> bool:
    return conn.execute(
        "SELECT 1 FROM city_form_submissions "
        "WHERE form_id = %s AND (voter_user_key = %s OR (%s <> '' AND voter_email_key = %s)) LIMIT 1",
        (form_id, user_key, email_key, email_key),
    ).fetchone() is not None


def insert_submission(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_form_submissions", values, "id, created_at")


def submissions_page(conn: Conn, form_id: int, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        "SELECT id, form_id, submitter_name, submitter_email, submitter_phone, responses, status, staff_notes, created_at, forward_status "
        "FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
        (form_id, limit, offset),
    ).fetchall()


def submissions_to_export(conn: Conn, form_id: int, limit: int) -> list[Row]:
    return conn.execute(
        "SELECT id, submitter_name, submitter_email, submitter_phone, responses, status, staff_notes, created_at "
        "FROM city_form_submissions WHERE form_id = %s ORDER BY id DESC LIMIT %s",
        (form_id, limit),
    ).fetchall()


def submission_with_form(conn: Conn, sub_id: int) -> Row | None:
    return conn.execute(
        "SELECT s.id, s.submitter_name, s.submitter_email, s.submitter_phone, s.responses, s.status, s.created_at, "
        "       f.title, f.form_kind, f.fields "
        "FROM city_form_submissions s JOIN city_forms f ON f.id = s.form_id WHERE s.id = %s",
        (sub_id,),
    ).fetchone()


def update_submission(conn: Conn, sub_id: int, status: str | None, staff_notes: str | None) -> Row | None:
    """Change what is given; None leaves a column as it is."""
    given = {name: value for name, value in (("status", status), ("staff_notes", staff_notes)) if value is not None}
    return update_row(conn, "city_form_submissions", given, {"id": sub_id}, "id, status, staff_notes")


def set_forward_status(conn: Conn, sub_ids: list[int], status: str) -> None:
    conn.execute("UPDATE city_form_submissions SET forward_status = %s WHERE id = ANY(%s)", (status, sub_ids))


def forms_with_waiting_answers(conn: Conn) -> list[Row]:
    return conn.execute(
        sql.SQL("SELECT {} FROM city_forms WHERE id IN "
                "(SELECT form_id FROM city_form_submissions WHERE forward_status = 'waiting') ORDER BY id").format(sql.SQL(FORM_COLS))
    ).fetchall()


def give_up_forwarding(conn: Conn, older_than: timedelta) -> None:
    conn.execute(
        "UPDATE city_form_submissions SET forward_status = 'not_sent' "
        "WHERE forward_status = 'waiting' AND created_at < now() - %s",
        (older_than,),
    )


def submission_to_forward(conn: Conn, sub_id: int) -> Row | None:
    return conn.execute(
        "SELECT id, submitter_name, submitter_email, submitter_phone, responses FROM city_form_submissions WHERE id = %s", (sub_id,)
    ).fetchone()


def lock_waiting_submissions(conn: Conn, form_id: int, limit: int) -> list[Row]:
    """The answers that have waited longest to be forwarded."""
    return conn.execute(
        "SELECT id, submitter_name, submitter_email, submitter_phone, responses FROM city_form_submissions "
        "WHERE form_id = %s AND forward_status = 'waiting' ORDER BY id LIMIT %s FOR UPDATE",
        (form_id, limit),
    ).fetchall()


def new_submissions(bell: Bell) -> list[Row]:
    """The latest answers nobody has reviewed."""
    return bell.rows_waiting(
        """
        SELECT s.id, s.form_id, f.title, s.submitter_name, s.submitter_email, s.created_at
        FROM city_form_submissions s
        JOIN city_forms f ON f.id = s.form_id
        WHERE s.status = 'new'
        ORDER BY s.id DESC
        """
    )
