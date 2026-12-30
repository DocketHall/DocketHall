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


"""People who sign in, and requests that arrive at the same moment."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import Request

from tests.support.payments import ok, sql
from tests.support.waiting import wait_until

PASSWORD = "Correct-Horse-Battery-9"


def browser():
    from app.main import app
    from fastapi.testclient import TestClient

    return TestClient(app, headers={"X-Requested-With": "test"})


def make_user(role="applicant", *, password=PASSWORD, **fields) -> dict:
    """An account straight in the database, for roles and states the API does not hand out."""
    from app.auth.passwords import hash_password

    name = f"user_{uuid.uuid4().hex[:8]}"
    user = {"username": name, "email": f"{name}@example.com", "role": role, "password_hash": hash_password(password), **fields}
    row = sql(
        f"INSERT INTO users ({', '.join(user)}) VALUES ({', '.join(['%s'] * len(user))}) RETURNING id", *user.values()
    )
    return {**user, "id": row[0]}


def sign_in(username, password=PASSWORD, **extra):
    client = browser()
    ok(client.post("/api/login", json={"username": username, "password": password, **extra}))
    return client


def token_browser(user, *scopes, access_mode="read_write"):
    """A browser that sends only a personal access token of this user, which may do no more than `scopes`.

    The caller turns the experimental features on.
    """
    from app.auth import tokens
    from app.db import pool

    sql("UPDATE users SET permissions = %s::jsonb WHERE id = %s", json.dumps(["tokens.use", *scopes]), user["id"])
    with pool.connection() as conn:
        _, secret = tokens.create_token(conn, user, name="t", scopes=list(scopes), access_mode=access_mode, expires_in_days=7)
    client = browser()
    client.headers["Authorization"] = f"Bearer {secret}"
    assert ok(client.get("/api/me"))["auth_method"] == "pat"
    return client


def choose_own_password(client, username, temporary):
    """Sign in with the password an administrator was shown, and replace it, as the person must before anything else."""
    ok(client.post("/api/login", json={"username": username, "password": temporary}))
    ok(client.post("/api/change-password", json={"current_password": temporary, "new_password": PASSWORD}))
    return client


def user_field(user_id, column):
    return sql(f"SELECT {column} FROM users WHERE id = %s", user_id)[0]


def request_to(host="testserver", **headers) -> Request:
    raw = [(k.encode(), v.encode()) for k, v in {"host": host, **headers}.items()]
    return Request({"type": "http", "method": "POST", "path": "/", "query_string": b"", "headers": raw, "client": ("127.0.0.1", 1)})


def while_changing(change, params, *calls):
    """Run `calls` while another transaction holds an unfinished `change`, then let that finish.

    Each call has reached the held row (or ended) before the change is committed, so the order is
    the same every time. Returns what the calls returned.
    """
    import psycopg
    from app.db import conninfo

    waiting = (
        "SELECT count(*) FROM pg_stat_activity WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    with ThreadPoolExecutor(len(calls)) as threads, psycopg.connect(conninfo(), autocommit=True) as watcher:
        with psycopg.connect(conninfo()) as other:
            other.execute(change, params)
            results = [threads.submit(call) for call in calls]
            wait_until(lambda: watcher.execute(waiting).fetchone()[0] >= sum(not r.done() for r in results),
                       "the calls never reached the held row")
        return [r.result(timeout=30) for r in results]
