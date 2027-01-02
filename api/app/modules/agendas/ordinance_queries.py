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

"""The SQL behind the ordinances that the city is working on. An item of a meeting belongs to one by its number."""
from __future__ import annotations

from datetime import date

from ...db.rows import Conn, Row
from ...saving.writes import NOW, insert_row, update_row

DAYS = (
    "first_reading_on", "hearing_on", "hearing_notice_on", "hearing_proof_on", "adopted_on", "summary_approved_on",
    "published_on", "publication_proof_on", "code_updated_on", "effective_on",
)
_COLUMNS = (
    "id, number, title, code_section, summary, first_reading_on, hearing_on, hearing_notice_on, hearing_proof_on, adopted_on, "
    "publish_as, summary_approved_on, published_on, publication_proof_on, code_updated_on, effective_on, outcome, notes"
)
_UNDER_WAY = (
    "outcome = '' AND (adopted_on IS NULL OR published_on IS NULL OR publication_proof_on IS NULL "
    "OR (code_section <> '' AND code_updated_on IS NULL))"
)


def _as_dict(row: Row | None) -> dict | None:
    return dict(zip(row.keys(), row, strict=True)) if row else None


def ordinances(conn: Conn, *, under_way: bool, limit: int, offset: int) -> list[dict]:
    rows = conn.execute(
        f"SELECT {_COLUMNS} FROM agenda_ordinances WHERE (NOT %s OR ({_UNDER_WAY})) "
        "ORDER BY COALESCE(adopted_on, hearing_on) DESC NULLS FIRST, id DESC LIMIT %s OFFSET %s",
        (under_way, limit, offset),
    ).fetchall()
    return [dict(zip(row.keys(), row, strict=True)) for row in rows]


def ordinance(conn: Conn, ordinance_id: int) -> dict | None:
    return _as_dict(conn.execute(f"SELECT {_COLUMNS} FROM agenda_ordinances WHERE id = %s", (ordinance_id,)).fetchone())


def lock_ordinance(conn: Conn, ordinance_id: int) -> dict | None:
    return _as_dict(conn.execute(f"SELECT {_COLUMNS} FROM agenda_ordinances WHERE id = %s FOR UPDATE", (ordinance_id,)).fetchone())


def add_ordinance(conn: Conn, values: dict) -> int:
    return insert_row(conn, "agenda_ordinances", values)["id"]


def update_ordinance(conn: Conn, ordinance_id: int, changes: dict) -> None:
    update_row(conn, "agenda_ordinances", {**changes, "updated_at": NOW}, {"id": ordinance_id})


def delete_ordinance(conn: Conn, ordinance_id: int) -> None:
    conn.execute("DELETE FROM agenda_ordinances WHERE id = %s", (ordinance_id,))


def meetings_about(conn: Conn, numbers: list[str]) -> list[Row]:
    """The items of meetings with one of these ordinance numbers, oldest first."""
    return conn.execute(
        "SELECT LOWER(TRIM(i.ordinance_number)) AS number, i.id AS item_id, i.title, i.minutes_action, i.minutes_vote, i.minutes_roll_call, "
        "       a.id AS agenda_id, a.title AS agenda_title, a.body, a.meeting_date "
        "FROM agenda_items i JOIN agendas a ON a.id = i.agenda_id "
        "WHERE LOWER(TRIM(i.ordinance_number)) = ANY(%s) AND a.cancelled_at IS NULL ORDER BY a.meeting_date NULLS LAST, i.id",
        ([number.lower() for number in numbers],),
    ).fetchall()


def heard_on(conn: Conn, day: date | None, numbers: list[str]) -> list[Row]:
    """Those of these ordinances whose hearing is on this day."""
    return conn.execute(
        f"SELECT {_COLUMNS} FROM agenda_ordinances WHERE hearing_on = %s AND LOWER(number) = ANY(%s) AND outcome = '' ORDER BY id",
        (day, [number.strip().lower() for number in numbers]),
    ).fetchall()


def note_code_updated(conn: Conn, number: str, day: date) -> None:
    """The text of this ordinance was put in the city code. A day that staff entered stays."""
    conn.execute(
        "UPDATE agenda_ordinances SET code_updated_on = %s, updated_at = now() WHERE LOWER(number) = LOWER(%s) AND code_updated_on IS NULL",
        (day, number.strip()),
    )


def numbers(conn: Conn) -> list[str]:
    """The number of every ordinance on the checklist."""
    return [row["number"] for row in conn.execute("SELECT TRIM(number) AS number FROM agenda_ordinances").fetchall()]
