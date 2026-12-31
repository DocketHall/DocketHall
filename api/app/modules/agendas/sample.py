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


"""An example for a city that has nothing yet."""

from ...values.civic_time import CITY_TODAY_SQL
from ...db.rows import Conn, returned_row


def add_sample(conn: Conn, username: str) -> dict[str, int]:
    """A finalized agenda with three items, a week from now."""
    if returned_row(conn.execute("SELECT COUNT(*) FROM agendas"))[0]:
        return {"agendas": 0}
    ag = returned_row(conn.execute(
        "INSERT INTO agendas (title, body, meeting_date, meeting_time, status, finalized_at, created_by) "
        "VALUES (%s, %s, " + CITY_TODAY_SQL + " + 7, '18:30', 'Finalized Agendas', now(), (SELECT id FROM users WHERE username = %s)) RETURNING id",
        ("Regular City Council Meeting (Sample)", "City Council", username),
    ))
    for pos, sec, ttl, pres, mot, fisc in [
        (1, "Call to Order", "Call to Order & Roll Call", "Mayor", "", ""),
        (2, "New Business", "Ordinance 2026-01: Water & Sewer Utility Rate Schedule", "Public Works Director", "Move to adopt Ordinance 2026-01.", "$18,500 projected annual utility fund revenue"),
        (3, "New Business", "Approve 2026 Street Sealcoat Contract", "City Engineer", "Move to award contract to low bidder.", "$42,000 Street Improvement Fund"),
    ]:
        conn.execute(
            "INSERT INTO agenda_items (agenda_id, position, section, title, presenter, recommended_motion, fiscal_impact) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (ag[0], pos, sec, ttl, pres, mot, fisc),
        )
    return {"agendas": 1}
