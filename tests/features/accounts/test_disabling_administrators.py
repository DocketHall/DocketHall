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

import time
from concurrent.futures import ThreadPoolExecutor

from tests.support.payments import ok, sql


def test_administrators_disabling_each_other_wait_in_line(admin_client):
    """Each must lock every administrator in the same order, or both could wait for the other forever."""
    from app.db import pool

    me = sql("SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1")[0]
    other = sql("INSERT INTO users (username, password_hash, role, is_active) VALUES ('second_admin', 'x', 'admin', TRUE) RETURNING id")[0]
    with ThreadPoolExecutor(1) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE", (me,))
            job = threads.submit(admin_client.patch, f"/api/users/{other}", json={"is_active": False})
            for _ in range(100):
                waiting = sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                              "AND datname = current_database()")[0]
                if waiting or job.done():
                    break
                time.sleep(0.05)
            assert waiting
            conn.execute("SELECT 1 FROM users WHERE id = %s FOR UPDATE NOWAIT", (other,))
        ok(job.result(timeout=15))
    assert sql("SELECT is_active FROM users WHERE id = %s", other)[0] is False
