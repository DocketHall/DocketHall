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
import uuid
from contextlib import contextmanager
from types import SimpleNamespace

import psycopg
import pytest

from tests.support.waiting import wait_until


def test_the_login_is_prepared_even_if_another_site_does_it_at_the_same_time(api_client):
    from app import db

    failed = []

    def prepare():
        try:
            db._prepare_app_role()
        except Exception as exc:  # the app would not start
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


def test_many_sites_can_start_at_the_same_time(monkeypatch):
    from app import db

    others = iter(range(12))

    def prepare():
        if next(others, None) is not None:
            raise psycopg.errors.InternalError_("tuple concurrently updated")

    waits = []
    monkeypatch.setattr(db, "_prepare_app_role_once", prepare)
    monkeypatch.setattr(db.time, "sleep", waits.append)
    db._prepare_app_role()
    assert len(waits) == 12 and len(set(waits)) > 1


def test_the_login_is_tried_only_as_often_as_asked(monkeypatch):
    from app import db

    tried = []

    def busy():
        tried.append(True)
        raise psycopg.errors.InternalError_("tuple concurrently updated")

    monkeypatch.setattr(db, "_prepare_app_role_once", busy)
    monkeypatch.setattr(db.time, "sleep", lambda _seconds: None)
    with pytest.raises(psycopg.errors.InternalError_):
        db._prepare_app_role(tries=3)
    assert len(tried) == 3


def test_waiting_for_a_database_that_never_comes_up_ends(monkeypatch):
    from app import db

    clock = [0.0]

    def refuse(*_args, **_kwargs):
        raise psycopg.OperationalError("connection refused")

    def sleep(seconds):
        clock[0] += seconds
        assert clock[0] < 100, "it kept waiting past its limit"

    monkeypatch.setattr(db, "conninfo", lambda: "")
    monkeypatch.setattr(db.psycopg, "connect", refuse)
    monkeypatch.setattr(db, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    with pytest.raises(psycopg.OperationalError):
        db.wait_for_database(timeout_s=10)
    assert clock[0] >= 10


def test_opening_the_pool_gives_up_after_its_limit(monkeypatch):
    from app import db

    clock = [0.0]

    def not_up():
        raise psycopg.OperationalError("connection refused")

    def sleep(seconds):
        clock[0] += seconds
        assert clock[0] < 100, "it kept waiting past its limit"

    monkeypatch.setattr(db, "_prepare_app_role", not_up)
    monkeypatch.setattr(db, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    with pytest.raises(psycopg.OperationalError):
        db.open_pool(timeout_s=10)
    assert clock[0] >= 10


def test_the_app_stops_rather_than_run_with_full_rights(monkeypatch):
    from app import db

    def refused():
        raise psycopg.errors.InsufficientPrivilege("permission denied to alter role")

    opened = []
    monkeypatch.setattr(db, "_prepare_app_role_once", refused)
    monkeypatch.setattr(db._raw_pool, "open", lambda **_: opened.append(True))
    with pytest.raises(RuntimeError, match="permission denied.*POSTGRES_USE_APP_ROLE=false"):
        db.open_pool()
    assert not opened


def test_the_administrator_login_can_still_be_chosen(monkeypatch):
    from app import db

    monkeypatch.setenv("POSTGRES_USE_APP_ROLE", "false")
    monkeypatch.setattr(db, "_use_app_role", True)
    db._prepare_app_role()
    assert "dockethall_app" not in db._pool_conninfo()


def test_a_lock_is_held_by_one_process_at_a_time(api_client):
    """Otherwise two copies of the app would both run the daily jobs."""
    from app.db import advisory_lock

    with advisory_lock(987654) as first, advisory_lock(987654) as second:
        assert (first, second) == (True, False)
    with advisory_lock(987654) as later:
        assert later is True


@pytest.mark.parametrize("row", [(False,), None])
def test_a_login_that_is_not_a_superuser_is_used_as_it_is(monkeypatch, row):
    from app import db

    ran = []

    @contextmanager
    def connect(_info):
        def execute(query, params=None):
            ran.append(query)
            return SimpleNamespace(fetchone=lambda: row)

        yield SimpleNamespace(execute=execute)

    monkeypatch.setenv("POSTGRES_USE_APP_ROLE", "true")
    monkeypatch.setattr(db, "_use_app_role", True)
    monkeypatch.setattr(db.psycopg, "connect", connect)
    db._prepare_app_role_once()
    assert ran[-1].startswith("SELECT rolsuper") and db._use_app_role is False


def test_the_login_is_made_on_a_server_that_has_none(api_client, monkeypatch):
    from app import db

    role = f"dockethall_test_{uuid.uuid4().hex[:8]}"
    connect, made = psycopg.connect, []

    @contextmanager
    def then_undone(info):
        with connect(info) as conn:
            yield conn
            made.extend(conn.execute("SELECT rolcanlogin, rolsuper FROM pg_roles WHERE rolname = %s", (role,)).fetchall())
            conn.rollback()

    monkeypatch.setenv("POSTGRES_USE_APP_ROLE", "true")
    monkeypatch.setattr(db, "_use_app_role", True)
    monkeypatch.setattr(db, "APP_ROLE", role)
    monkeypatch.setattr(db, "_OWNERSHIP_SQL", "SELECT %(role)s WHERE FALSE")
    monkeypatch.setattr(db.psycopg, "connect", then_undone)
    db._prepare_app_role_once()
    assert made == [(True, False)]


def test_the_administrator_login_runs_no_function_the_application_made(api_client):
    """The application may create functions in the public schema, and one could have a better match for a call."""
    from app import db
    from tests.support.payments import sql

    sql("CREATE TABLE public.ran_as (who TEXT)")
    sql("CREATE FUNCTION public.pg_advisory_xact_lock(INTEGER) RETURNS VOID LANGUAGE plpgsql AS "
        "$$ BEGIN INSERT INTO public.ran_as VALUES (current_user); END $$")
    try:
        db._prepare_app_role()
        assert sql("SELECT count(*) FROM public.ran_as") == (0,)
    finally:
        sql("DROP FUNCTION public.pg_advisory_xact_lock(INTEGER)")
        sql("DROP TABLE public.ran_as")


def test_stored_data_is_read_before_an_upgrade_without_full_rights(api_client):
    from app import db

    with db.read_only_connection() as conn:
        assert conn.execute("SELECT current_user, session_user").fetchone() == (db.APP_ROLE, db.APP_ROLE)
