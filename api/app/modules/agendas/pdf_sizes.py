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

"""How large the PDFs of published agendas are, so that residents see it before they open one.

A size is noted when a PDF is made, uploaded, or opened by the public. The table is left out of backups:
a size that is missing is noted again when somebody opens the PDF.
"""

from typing import Literal

from ...db.rows import Conn

PdfKind = Literal["summary", "packet", "minutes"]


def remember(conn: Conn, agenda_id: int, kind: PdfKind, size_bytes: int | None) -> None:
    """Note a size. Nothing is written when it is already known, because this runs for every public download."""
    if not size_bytes:
        return
    conn.execute(
        "INSERT INTO agenda_pdf_sizes (agenda_id, kind, size_bytes) "
        "SELECT a.id, %(kind)s, %(size)s FROM agendas a WHERE a.id = %(agenda)s AND NOT EXISTS ("
        "  SELECT 1 FROM agenda_pdf_sizes s WHERE s.agenda_id = a.id AND s.kind = %(kind)s AND s.size_bytes = %(size)s) "
        "ON CONFLICT (agenda_id, kind) DO UPDATE SET size_bytes = EXCLUDED.size_bytes",
        {"agenda": agenda_id, "kind": kind, "size": size_bytes},
    )


def forget(conn: Conn, agenda_id: int, kind: PdfKind) -> None:
    conn.execute("DELETE FROM agenda_pdf_sizes WHERE agenda_id = %s AND kind = %s", (agenda_id, kind))
