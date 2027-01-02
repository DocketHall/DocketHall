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

"""Fixtures shared by every backend test. See tests/README.md."""

import os
import tempfile
from pathlib import Path

import pytest

from tests.support.connections import nested, on_the_event_loop, refuse_connections, watch_connections
from tests.support.database import create_worker_database
from tests.support.email_links import watch_email_links
from tests.support.row_reads import by_position, watch_row_reads
from tests.support.shards import split


def pytest_configure(config):
    """Give each pytest-xdist worker its own database, so parallel tests cannot see each other's rows.

    What stays shared is the server: the dockethall_app login, which every worker prepares
    the same way, and advisory locks, which PostgreSQL already keeps per database.
    """
    worker = getattr(config, "workerinput", {}).get("workerid")
    if worker and _postgres_configured():
        os.environ["POSTGRES_DB"] = create_worker_database(worker)


def pytest_collection_modifyitems(config, items):
    """Mark every test that reaches the running app, so `-m "not db"` is the quick, database-free run.

    With TEST_SHARD="2/3", also keep only the second of three parts, for CI jobs that run side by side.
    """
    for item in items:
        if "api_app" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.db)

    shard = os.environ.get("TEST_SHARD")
    if shard:
        kept, dropped = split(items, shard)
        items[:] = kept
        config.hook.pytest_deselected(items=dropped)


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_runtest_setup(item):
    """Refuse the database to a test that does not ask for the running app.

    Otherwise it passes only when another test of the same process has started the app first. This comes before the
    fixtures of its module and class. `_no_database_unless_asked` ends it.
    """
    refuse_connections(None if "api_app" in getattr(item, "fixturenames", ()) else item.nodeid)
    try:
        return (yield)
    except BaseException:
        refuse_connections(None)
        raise


def _postgres_configured() -> bool:
    return bool(
        os.environ.get("DOCKETHALL_TEST_PG")
        or (os.environ.get("POSTGRES_HOST") and os.environ.get("POSTGRES_DB"))
    )


@pytest.fixture(scope="session")
def test_storage_dir():
    """Isolated temporary storage directory for local object storage tests."""
    with tempfile.TemporaryDirectory(prefix="dockethall_test_storage_") as tmpdir:
        os.environ["STORAGE_BACKEND"] = "local"
        os.environ["LOCAL_RECORDS_DIR"] = tmpdir
        yield Path(tmpdir)


@pytest.fixture(scope="session", autouse=True)
def production_password_rounds(test_storage_dir):
    """Hash passwords cheaply: thousands of tests sign in, and the real work factor is meant to be slow.

    A stored hash records its own round count, so signing in runs the same code. Gives the real count.
    """
    from app.auth import passwords

    real = passwords.PBKDF2_ITERATIONS
    passwords.PBKDF2_ITERATIONS = 1_000
    yield real
    passwords.PBKDF2_ITERATIONS = real


@pytest.fixture(scope="session", autouse=True)
def _modules(test_storage_dir):
    """The app's modules, also for tests that never start it: shared code asks them what they supply."""
    from app.modules import register_builtin_modules

    register_builtin_modules()


@pytest.fixture(scope="session", autouse=True)
def _watched_pool(_modules):
    """Before the first test, so that one that forgot to ask for the database is refused it in any order."""
    watch_connections()


@pytest.fixture(scope="session")
def api_app(test_storage_dir):
    """Return FastAPI app instance when Postgres integration testing is enabled."""
    if not _postgres_configured():
        pytest.skip("Postgres test environment not configured (set DOCKETHALL_TEST_PG=1)")
    os.environ.setdefault("DAILY_DIGEST_ENABLED", "false")
    os.environ.setdefault("APP_BASE_URL", "http://testserver")
    from app.answers import Answer
    from app.main import app  # noqa: WPS433

    Answer.strict = True  # an answer that is not what its model says fails the test
    watch_row_reads()
    watch_email_links()
    return app


@pytest.fixture(scope="session")
def api_client(api_app):
    """Session-scoped FastAPI TestClient running app lifespan against test Postgres."""
    from fastapi.testclient import TestClient  # noqa: WPS433

    with TestClient(api_app, headers={"X-Requested-With": "test"}) as client:
        yield client


@pytest.fixture(scope="session")
def _baseline(api_client):
    """The database as the app leaves it after first start."""
    from app import registry
    from app.db import pool
    from tests.support.database import Baseline

    # A new city starts with the optional programs off and no city's own modules; the tests start with everything on.
    with pool.connection() as conn:
        conn.execute("UPDATE core_modules SET enabled = TRUE, features = '{}'::jsonb")
        for module in registry.get_all_registered_modules():
            if module.city_only:
                registry.give_module(conn, module.id)
    baseline = Baseline()
    yield baseline
    # So a run on the same database later does not take the last test's rows for the installed state.
    baseline.restore()


@pytest.fixture(autouse=True)
def _no_database_unless_asked():
    """Only until the test ends: what wider fixtures tidy up afterwards may belong to other tests."""
    yield
    refuse_connections(None)


@pytest.fixture(autouse=True)
def _one_connection_at_a_time():
    """Requests that hold one database connection and wait for another stop each other when many come at once."""
    nested.clear()
    yield
    assert not nested, "Pass the connection on, or use pool.reading() for a short read:\n" + "\n".join(nested)


@pytest.fixture(autouse=True)
def _no_database_on_the_event_loop():
    """While an async function waits for the database, the server answers nobody."""
    on_the_event_loop.clear()
    yield
    assert not on_the_event_loop, "Make the route a plain function (`def`), or use run_in_threadpool:\n" + "\n".join(sorted(set(on_the_event_loop)))


@pytest.fixture(autouse=True)
def _columns_by_name():
    """A row read by position gives the wrong value, without an error, once a column is added before it."""
    by_position.clear()
    yield
    assert not by_position, "Read these columns by name:\n" + "\n".join(sorted(set(by_position)))


@pytest.fixture(autouse=True)
def _isolated_database(request):
    """Every test starts from a freshly installed city, whatever ran before it."""
    from app.ai_assistant.providers import ADDRESS_SPENDING
    from app.limits import rate_limit
    from app.limits.lookup_guard import forget_wrong_guesses

    forget_wrong_guesses()
    rate_limit.login_tracker.reset()
    rate_limit.rate_limiter.reset()
    ADDRESS_SPENDING.reset()
    if "api_app" in request.fixturenames:
        request.getfixturevalue("_baseline").restore()
        # Stored files too: a record that gets a used number again must not find the earlier test's files.
        for path in request.getfixturevalue("test_storage_dir").rglob("*"):
            if path.is_file():
                path.unlink()


@pytest.fixture()
def sample_city(api_client):
    """Adds the permit types, uses and locations that a demo site starts with."""
    from app.db import pool
    from app.modules.communications.directory import schema as directory
    from app.modules.permits import schema as permits

    with pool.connection() as conn:
        permits.add_demo_data(conn)
        directory.add_demo_data(conn)


@pytest.fixture()
def admin_client(api_client, api_app):
    """Authenticated TestClient logged in as the seeded admin user."""
    from fastapi.testclient import TestClient  # noqa: WPS433

    username = os.environ.get("DOCKETHALL_TEST_ADMIN_USER", "admin")
    password = os.environ.get("DOCKETHALL_TEST_ADMIN_PASS", "admin")
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    res = client.post("/api/login", json={"username": username, "password": password})
    assert res.status_code == 200, f"Admin login failed: {res.status_code} {res.text}"
    return client


@pytest.fixture()
def anon_client(api_client, api_app):
    """Fresh unauthenticated TestClient."""
    from fastapi.testclient import TestClient  # noqa: WPS433

    return TestClient(api_app, headers={"X-Requested-With": "test"})


@pytest.fixture()
def applicant_client(api_client, api_app):
    """Authenticated TestClient registered as a low-privilege applicant user."""
    import uuid

    from fastapi.testclient import TestClient  # noqa: WPS433

    uname = f"test_applicant_{uuid.uuid4().hex[:8]}"
    client = TestClient(api_app, headers={"X-Requested-With": "test"})
    res = client.post(
        "/api/register",
        json={"first_name": "Pat", "username": uname, "email": f"{uname}@example.com", "password": "TestPassword123!"},
    )
    assert res.status_code == 201, f"Applicant register failed: {res.status_code} {res.text}"
    return client


@pytest.fixture
def one_connection(api_client, monkeypatch):
    """The busiest moment there can be: every other connection is taken."""
    from psycopg_pool import ConnectionPool

    from app import db

    with ConnectionPool(
        db._pool_conninfo, connection_class=db._Connection, min_size=1, max_size=1, timeout=3, kwargs={"row_factory": db.named_rows}, open=True
    ) as only:
        monkeypatch.setattr(db, "_raw_pool", only)
        yield
