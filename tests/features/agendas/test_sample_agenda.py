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

import psycopg


def test_an_empty_city_gets_a_finalized_sample_agenda_of_the_person_who_asked(admin_client):
    from app.db import pool
    from app.modules.agendas.sample import add_sample

    with pool.connection() as conn, conn.transaction():
        conn.execute("TRUNCATE agendas CASCADE")  # undone below, so other tests keep theirs
        assert add_sample(conn, "admin") == {"agendas": 1}
        title, status, creator, items = conn.execute(
            "SELECT a.title, a.status, u.username, (SELECT count(*) FROM agenda_items i WHERE i.agenda_id = a.id) "
            "FROM agendas a JOIN users u ON u.id = a.created_by"
        ).fetchone()
        assert (title, status, creator, items) == ("Regular City Council Meeting (Sample)", "Finalized Agendas", "admin", 3)
        assert add_sample(conn, "admin") == {"agendas": 0}
        raise psycopg.Rollback()
