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

"""The SQL behind notices and the responses to them."""
from __future__ import annotations

from psycopg import sql

from ....civic_time import city_today
from .categories import off_notice_categories
from ....rows import Conn, Cursor, Row, returned_row
from ....writes import NOW, insert_row, update_row

NOTICE_COLS = (
    "id, title, category, summary, body, department, contact_info, attachment_url, "
    "publish_at, expires_at, deadline_at, is_pinned, is_published, created_by, created_at, updated_at, "
    "attachment_alt, attachment_filename, attachment_size_bytes, notify_subscribers"
)
RESPONSE_COLS = (
    "id, notice_id, response_type, applicant_name, applicant_email, applicant_phone, organization, cover_note, created_at"
)
_PUBLIC = "is_published = TRUE AND publish_at <= now() AND (expires_at IS NULL OR expires_at >= %s)"


# ------------------------------------------------------------------ notices


def _visible(conn: Conn, *, public_only: bool) -> tuple[list[sql.Composable], list]:
    """Conditions, with their parameters, for the notices the public can see now, or that staff can.

    Nobody sees the categories the city does not use.
    """
    clauses: list[sql.Composable] = [sql.SQL("NOT (category = ANY(%s))")]
    params: list = [off_notice_categories()]
    if public_only:
        clauses.append(sql.SQL(_PUBLIC))
        params.append(city_today(conn))
    return clauses, params


def notices_page(conn: Conn, *, public_only: bool, category: str | None, search: str, limit: int, offset: int) -> list[Row]:
    """Pinned notices first, then the newest."""
    clauses, params = _visible(conn, public_only=public_only)
    if category:
        clauses.append(sql.SQL("category = %s"))
        params.append(category)
    if search:
        clauses.append(sql.SQL("(title ILIKE %s OR summary ILIKE %s OR body ILIKE %s OR department ILIKE %s)"))
        params.extend([f"%{search}%"] * 4)
    return conn.execute(
        sql.SQL(
            "SELECT {} FROM city_notices WHERE {} "
            "ORDER BY is_pinned DESC, publish_at DESC, id DESC LIMIT %s OFFSET %s"
        ).format(sql.SQL(NOTICE_COLS), sql.SQL(" AND ").join(clauses)),
        (*params, limit, offset),
    ).fetchall()


def latest_notices(conn: Conn, *, public_only: bool, published: bool | None = None, search: str = "", limit: int) -> list[Row]:
    """The last ones added, for the assistant. `published` picks drafts or published notices; None is both."""
    clauses, params = _visible(conn, public_only=public_only)
    if published is not None:
        clauses.append(sql.SQL("is_published = %s"))
        params.append(published)
    if search:
        clauses.append(sql.SQL("(title ILIKE %s OR summary ILIKE %s)"))
        params.extend([f"%{search}%"] * 2)
    return conn.execute(
        sql.SQL(
            "SELECT id, title, category, summary, is_published, publish_at FROM city_notices WHERE {} ORDER BY id DESC LIMIT %s"
        ).format(sql.SQL(" AND ").join(clauses)),
        (*params, limit),
    ).fetchall()


def notices_mentioning(conn: Conn, words: list[str], *, public_only: bool, limit: int) -> list[Row]:
    """The last notices added with any of these words in them, for the assistant."""
    clauses, params = _visible(conn, public_only=public_only)
    return conn.execute(
        sql.SQL(
            "SELECT id, title, summary, body FROM city_notices "
            "WHERE {} AND (title ILIKE ANY(%s) OR summary ILIKE ANY(%s) OR body ILIKE ANY(%s)) ORDER BY id DESC LIMIT %s"
        ).format(sql.SQL(" AND ").join(clauses)),
        (*params, *[[f"%{word}%" for word in words]] * 3, limit),
    ).fetchall()


def notice(conn: Conn, notice_id: int) -> Row | None:
    return conn.execute(f"SELECT {NOTICE_COLS} FROM city_notices WHERE id = %s", (notice_id,)).fetchone()


def public_attachment(conn: Conn, notice_id: int) -> Row | None:
    """The attachment, if any, of a notice the public can see now; None for any other notice."""
    clauses, params = _visible(conn, public_only=True)
    return conn.execute(
        sql.SQL("SELECT attachment_key, attachment_filename FROM city_notices WHERE id = %s AND {}").format(
            sql.SQL(" AND ").join(clauses)
        ),
        (notice_id, *params),
    ).fetchone()


def stored_attachment(conn: Conn, notice_id: int) -> Row | None:
    """The attachment of any notice, for staff."""
    return conn.execute(
        "SELECT attachment_key, attachment_filename FROM city_notices WHERE id = %s", (notice_id,),
    ).fetchone()


def insert_notice(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_notices", values, NOTICE_COLS)


def lock_notice(conn: Conn, notice_id: int) -> Row | None:
    """Whether it is published or scheduled, whether it emails subscribers, and its attachment. Locked until the transaction ends."""
    return conn.execute(
        "SELECT is_published, scheduled_publish_at, notify_subscribers, attachment_key, attachment_filename, attachment_alt "
        "FROM city_notices WHERE id = %s FOR UPDATE",
        (notice_id,),
    ).fetchone()


def update_notice(conn: Conn, notice_id: int, changes: dict) -> Row | None:
    return update_row(conn, "city_notices", {**changes, "updated_at": NOW}, {"id": notice_id}, NOTICE_COLS)


def publish_due_notices(conn: Conn) -> list[Row]:
    """Publish the drafts whose scheduled time has come."""
    return conn.execute(
        "UPDATE city_notices SET is_published = TRUE, "
        "publish_at = COALESCE(scheduled_publish_at, now()), "
        "scheduled_publish_at = NULL, updated_at = now() "
        "WHERE is_published = FALSE AND scheduled_publish_at IS NOT NULL "
        "AND scheduled_publish_at <= now() "
        f"RETURNING {NOTICE_COLS}"
    ).fetchall()


def delete_notice(conn: Conn, notice_id: int) -> Row | None:
    return conn.execute(
        "DELETE FROM city_notices WHERE id = %s RETURNING id, title, attachment_key", (notice_id,)
    ).fetchone()


def published_state(conn: Conn, notice_id: int) -> Row | None:
    return conn.execute("SELECT is_published FROM city_notices WHERE id = %s", (notice_id,)).fetchone()


# ------------------------------------------------------------------ responses


def lock_posting(conn: Conn, notice_id: int) -> Row | None:
    """What decides whether a response is taken. Locked until the response is saved."""
    today = city_today(conn)
    return conn.execute(
        "SELECT id, category, is_published, title, "
        "(publish_at <= now()) AS is_due, (expires_at IS NULL OR expires_at >= %s) AS unexpired, "
        "(deadline_at IS NOT NULL AND deadline_at < %s) AS deadline_passed "
        "FROM city_notices WHERE id = %s FOR UPDATE",
        (today, today, notice_id),
    ).fetchone()


def count_responses(conn: Conn, notice_id: int, client_key: str | None = None) -> int:
    """How many responses a posting has, or how many came from one connection."""
    return returned_row(conn.execute(
        "SELECT COUNT(*) AS n FROM city_notice_responses "
        "WHERE notice_id = %(notice_id)s AND (%(client_key)s::text IS NULL OR client_key = %(client_key)s)",
        {"notice_id": notice_id, "client_key": client_key},
    ))["n"]


def insert_response(conn: Conn, values: dict) -> Row:
    return insert_row(conn, "city_notice_responses", values, RESPONSE_COLS)


def responses_page(conn: Conn, notice_id: int, limit: int, offset: int) -> list[Row]:
    return conn.execute(
        f"SELECT {RESPONSE_COLS} FROM city_notice_responses WHERE notice_id = %s ORDER BY id DESC LIMIT %s OFFSET %s",
        (notice_id, limit, offset),
    ).fetchall()


def recent_responses(cur: Cursor) -> list[Row]:
    return cur.execute(
        """
        SELECT r.id, r.notice_id, n.title, r.response_type, r.applicant_name, r.created_at
        FROM city_notice_responses r
        JOIN city_notices n ON n.id = r.notice_id
        WHERE r.created_at > now() - interval '14 days'
        ORDER BY r.id DESC
        LIMIT 20
        """
    ).fetchall()
