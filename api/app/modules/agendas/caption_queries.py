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

"""The SQL for the caption file of a meeting's recording."""
from __future__ import annotations

from ...db.rows import Conn, Row


def lock_captions_name(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute("SELECT media_captions_name FROM agendas WHERE id = %s FOR UPDATE", (agenda_id,)).fetchone()


def save_captions(conn: Conn, agenda_id: int, text: str, name: str) -> bool:
    """False if the agenda has no recording. On an unpublished agenda the new file still has to be checked."""
    return conn.execute(
        "UPDATE agendas SET media_captions_vtt = %s, media_captions_name = %s, "
        "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
        "WHERE id = %s AND media_url <> '' RETURNING id",
        (text, name, agenda_id),
    ).fetchone() is not None


def remove_captions(conn: Conn, agenda_id: int) -> bool:
    """False if there is no such agenda."""
    return conn.execute(
        "UPDATE agendas SET media_captions_vtt = '', media_captions_name = '', "
        "media_captions_confirmed = media_captions_confirmed AND finalized_at IS NOT NULL, updated_at = now() "
        "WHERE id = %s RETURNING id",
        (agenda_id,),
    ).fetchone() is not None


def confirmed_captions(conn: Conn, agenda_id: int) -> Row | None:
    return conn.execute(
        "SELECT media_captions_vtt FROM agendas WHERE id = %s AND media_captions_confirmed", (agenda_id,)
    ).fetchone()
