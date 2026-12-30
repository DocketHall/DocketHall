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

"""The server scripts do not report success for work they did not do. Docker and the firewall are stubs."""

import psycopg


def test_nobody_gets_an_error_for_a_connection_the_database_closed(api_client):
    from app import db

    with db.pool.connection() as conn:
        closed = conn.execute("SELECT pg_backend_pid()").fetchone()[0]
    with psycopg.connect(db.conninfo(), autocommit=True) as other:
        other.execute("SELECT pg_terminate_backend(%s, 5000)", (closed,))
    # Each connection of the pool has its turn, so the closed one comes up too.
    for _ in range(db._raw_pool.max_size + 1):
        with db.pool.connection() as conn:
            assert conn.execute("SELECT pg_backend_pid()").fetchone()[0] != closed
