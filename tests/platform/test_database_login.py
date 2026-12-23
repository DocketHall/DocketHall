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

"""Requests that need a utility account and its bills take the account first, so they cannot block each other forever."""
"""The app's limited database login belongs to the whole server, so sites with their own database can prepare it together."""

import threading

import psycopg

from tests.support.waiting import wait_until


def test_the_login_is_prepared_even_if_another_site_does_it_at_the_same_time(api_client):
    from app import db

    failed = []

    def prepare():
        try:
            db._prepare_app_role()
        except Exception as exc:  # the app would go on with full database rights
            failed.append(exc)

    with psycopg.connect(db.conninfo()) as other_site, psycopg.connect(db.conninfo(), autocommit=True) as watcher:
        other_site.execute("ALTER ROLE dockethall_app CONNECTION LIMIT -1")
        start = threading.Thread(target=prepare)
        start.start()
        waits = ("SELECT 1 FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND query LIKE 'ALTER ROLE%%' "
                 "AND datname = current_database()")
        wait_until(lambda: watcher.execute(waits).fetchone() or not start.is_alive(), "it never waited for the other site")
        assert start.is_alive(), "it never waited for the other site"
        other_site.commit()
        start.join(timeout=30)
    assert failed == []
