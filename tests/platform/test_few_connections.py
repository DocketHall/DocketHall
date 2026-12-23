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

"""Many visitors at once share few database connections."""

import contextvars
from concurrent.futures import ThreadPoolExecutor

import pytest


@pytest.fixture
def one_connection(api_client, monkeypatch):
    """The busiest moment there can be: every other connection is taken."""
    from app import db

    before = db._raw_pool.min_size, db._raw_pool.max_size
    monkeypatch.setattr(db._raw_pool, "timeout", 3)
    db._raw_pool.resize(1, 1)
    yield
    db._raw_pool.resize(*before)


@pytest.mark.parametrize("path", [
    "/api/calendar/public", "/api/public/search?q=water", "/api/public/transparency", "/api/public/performance",
    "/api/permits/public/catalog", "/api/calendar/facilities/public", "/api/calendar/spots/public",
    "/api/notifications/pending", "/api/my-account/summary", "/api/sla/alerts",
])
def test_a_page_needs_only_one_connection(admin_client, one_connection, path):
    res = admin_client.get(path)
    assert res.status_code == 200, res.text


def test_visitors_at_the_same_moment_are_all_answered(api_client, one_connection):
    with ThreadPoolExecutor(20) as crowd:
        answers = list(crowd.map(lambda _: api_client.get("/api/calendar/public").status_code, range(20)))
    assert answers == [200] * 20


def test_a_read_inside_a_change_sees_the_change(api_client):
    from app.db import pool

    with pool.connection() as conn:
        conn.execute("UPDATE core_modules SET enabled = false WHERE module_id = 'calendar'")
        with pool.reading() as same:
            assert same is conn
            assert not same.execute("SELECT enabled FROM core_modules WHERE module_id = 'calendar'").fetchone()[0]
        conn.rollback()
    with pool.reading() as other:
        assert other.execute("SELECT enabled FROM core_modules WHERE module_id = 'calendar'").fetchone()[0]


def test_a_background_job_does_not_share_its_starters_connection(api_client):
    from app.db import pool

    def read():
        with pool.reading() as conn:
            return conn

    with pool.connection() as conn, ThreadPoolExecutor(1) as other_thread:
        assert other_thread.submit(contextvars.copy_context().run, read).result() is not conn
