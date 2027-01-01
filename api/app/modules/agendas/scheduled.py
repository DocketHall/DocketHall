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

"""What joins an agenda that is set to publish by itself.

Its files were checked when the time was set, and at that time nobody is there to ask: a notice deadline does not wait.
So a file that comes later has the checks of a public one when it comes.
"""
from ...pdf_accessibility import companions as pdf_companions
from ...db.rows import Conn
from .helpers import require_document_accessibility, require_image_descriptions


def require_ready_if_scheduled(conn: Conn, agenda_id: int, user: dict, item_ids: list[int] | None = None) -> None:
    """Refuse files that could not be published, on these items or on all. Call it in the transaction that puts them there."""
    row = conn.execute("SELECT scheduled_publish_at FROM agendas WHERE id = %s", (agenda_id,)).fetchone()
    if not row or row["scheduled_publish_at"] is None:
        return
    require_image_descriptions(conn, agenda_id, item_ids)
    accepted = require_document_accessibility(conn, agenda_id, user, item_ids)
    pdf_companions.record_publish_overrides(conn, user, "agenda_document", accepted)
