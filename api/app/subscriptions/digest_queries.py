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

"""The SQL on city digests."""
from __future__ import annotations

from datetime import date

from ..db.rows import Conn, Row, returned_row


def slug_taken(conn: Conn, slug: str) -> bool:
    return conn.execute("SELECT 1 FROM newsletter_issues WHERE slug = %s", (slug,)).fetchone() is not None


def list_digests(conn: Conn, limit: int) -> list[Row]:
    return conn.execute(
        "SELECT * FROM newsletter_issues ORDER BY window_start DESC, id DESC LIMIT %s", (limit,)
    ).fetchall()


def digest(conn: Conn, issue_id: int) -> Row | None:
    return conn.execute("SELECT * FROM newsletter_issues WHERE id = %s", (issue_id,)).fetchone()


def lock_digest(conn: Conn, issue_id: int) -> Row | None:
    return conn.execute("SELECT * FROM newsletter_issues WHERE id = %s FOR UPDATE", (issue_id,)).fetchone()


def sent_digest(conn: Conn, slug: str) -> Row | None:
    return conn.execute(
        "SELECT * FROM newsletter_issues WHERE slug = %s AND status = 'sent'",
        (slug,),
    ).fetchone()


def insert_draft(
    conn: Conn, *, slug: str, topic: str, subject: str, subtitle: str, window_start: date, window_end: date,
    sections_json: str, created_by: str,
) -> Row:
    return returned_row(conn.execute(
        "INSERT INTO newsletter_issues (slug, topic, subject, subtitle, window_start, window_end, sections_json, created_by) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s) RETURNING *",
        (slug, topic, subject, subtitle, window_start, window_end, sections_json, created_by),
    ))


def update_draft(conn: Conn, issue_id: int, *, subject: str, subtitle: str, topic: str, sections_json: str) -> Row:
    return returned_row(conn.execute(
        "UPDATE newsletter_issues SET subject = %s, subtitle = %s, topic = %s, sections_json = %s::jsonb, "
        "updated_at = now() WHERE id = %s RETURNING *",
        (subject, subtitle, topic, sections_json, issue_id),
    ))


def mark_sent(conn: Conn, issue_id: int, *, sent_by: str, recipient_count: int, html: str, text: str) -> None:
    conn.execute(
        "UPDATE newsletter_issues SET status = 'sent', sent_at = now(), sent_by = %s, recipient_count = %s, "
        "rendered_html = %s, rendered_text = %s, updated_at = now() WHERE id = %s",
        (sent_by, recipient_count, html, text, issue_id),
    )
