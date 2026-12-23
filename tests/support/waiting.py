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

"""Waiting for something another thread or session does, instead of sleeping for a guessed time."""

import time


def wait_until(condition, message="what the test waits for never happened", *, timeout=15.0, required=True):
    """Return what `condition` returns as soon as it is true.

    After `timeout` seconds this fails with `message`, or, with `required=False`, returns the last value
    so that the test's own assertion can report it.
    """
    deadline = time.monotonic() + timeout
    while not (result := condition()):
        if time.monotonic() >= deadline:
            assert not required, message
            break
        time.sleep(0.02)
    return result


def blocked_sessions() -> int:
    """How many sessions on this database wait for something another one has locked."""
    from app.db import pool

    with pool.connection() as conn:
        return conn.execute("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                            "AND datname = current_database()").fetchone()[0]
