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

"""When an agenda or its minutes are final, and what may still change then.

A final agenda keeps its items, their sections and their order, because the public has read and printed them. Their
wording can still be corrected, which marks the agenda as amended. Only an administrator reopens it, or changes
minutes that are approved.
"""
from fastapi import HTTPException
from psycopg import sql

from ...auth.sessions import is_full_admin
from ...db.rows import Conn, Row

# What people who do not manage agendas may see. Both name the agendas table "a".
AGENDA_IS_FINALIZED = "(a.finalized_at IS NOT NULL OR STARTS_WITH(LOWER(a.status), 'finalized'))"
MINUTES_ARE_APPROVED = "COALESCE(a.minutes_status, 'draft') = 'approved'"


# The opposite of `is_final`, for choosing among many agendas. Takes the `final_category_names`.
AGENDA_IS_OPEN = "finalized_at IS NULL AND LOWER(status) NOT LIKE 'finalized%%' AND status <> ALL(%s::text[])"


def is_council_finalized(conn: Conn, agenda_id: int) -> bool:
    """Whether the public can read it. An agenda whose category was only later marked as final is locked, but not public."""
    row = conn.execute(
        sql.SQL("SELECT 1 FROM agendas a WHERE a.id = %s AND {}").format(
            sql.SQL(AGENDA_IS_FINALIZED)
        ),
        (agenda_id,),
    ).fetchone()
    return row is not None


def named_finalized(status: str | None) -> bool:
    return (status or "").lower().startswith("finalized")


def is_public(agenda: Row | dict) -> bool:
    """`AGENDA_IS_FINALIZED` for an agenda that was read, with at least its status and finalized_at."""
    return agenda["finalized_at"] is not None or named_finalized(agenda["status"])


def final_category_names(conn: Conn) -> list[str]:
    """Return the configured category names that mean an agenda is final."""
    row = conn.execute("SELECT categories FROM agenda_preferences WHERE id = 1").fetchone()
    return [
        c["name"]
        for c in (row["categories"] if row and isinstance(row["categories"], list) else [])
        if isinstance(c, dict) and (c.get("warn_on_leave") or c.get("is_final")) and c.get("name")
    ]


def means_final(status: str | None, final_names: list[str]) -> bool:
    """Whether a category is a final one: by its name, or because the city marked it."""
    return named_finalized(status) or (status or "") in final_names


def is_final(conn: Conn, agenda: Row | dict) -> bool:
    """Whether an agenda is closed to changes. `agenda` has at least its status and finalized_at."""
    return agenda["finalized_at"] is not None or means_final(agenda["status"], final_category_names(conn))


def require_agenda_not_finalized(
    conn: Conn,
    agenda_id: int,
    not_found_detail: str = "Agenda not found",
    conflict_detail: str = "This agenda is published and cannot be changed. An administrator can reopen it.",
) -> None:
    """Raise 404 if agenda does not exist, or 400 if it is finalized. Locks the agenda row."""
    agenda = conn.execute("SELECT status, finalized_at FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,)).fetchone()
    if not agenda:
        raise HTTPException(status_code=404, detail=not_found_detail)
    if is_final(conn, agenda):
        raise HTTPException(status_code=400, detail=conflict_detail)


def minutes_locked(agenda: Row | dict, user: dict) -> bool:
    """Whether the minutes are approved and this person is no administrator."""
    return agenda["minutes_status"] == "approved" and not is_full_admin(user)


def require_minutes_unlocked(agenda: Row | dict, user: dict, change: str = "modify") -> None:
    if minutes_locked(agenda, user):
        raise HTTPException(status_code=403, detail=f"Only an administrator can {change} approved minutes")


def require_minutes_editable(conn: Conn, agenda_id: int, user: dict) -> None:
    """The same, for a caller that has not read the agenda."""
    row = conn.execute("SELECT minutes_status FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    if row:
        require_minutes_unlocked(row, user)
