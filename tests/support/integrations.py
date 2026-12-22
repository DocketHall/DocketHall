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

"""Staff accounts, a local web server, places in a queue, and requests that overlap."""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from tests.support.payments import ok, sql, uid

SUPPORT = {"username": "support@example.com", "password": "Sup3rS3cretSupport!"}


def staff(*permissions, role="non_admin_staff"):
    """A signed-in user who holds only these permissions. `client.user_id` is their number."""
    from app.main import app
    from fastapi.testclient import TestClient

    name = f"clerk_{uid().lower()}"
    client = TestClient(app, headers={"X-Requested-With": "test"})
    ok(client.post("/api/register", json={"username": name, "email": f"{name}@example.com", "password": "TestPassword123!"}), 201)
    client.user_id = sql("UPDATE users SET role = %s, permissions = %s::jsonb WHERE username = %s RETURNING id",
                         role, json.dumps(permissions), name)[0]
    client.email = f"{name}@example.com"
    return client


def audits(prefix) -> list[tuple]:
    """(who, action, kind of thing, which one) of each entry, oldest first."""
    from app.db import pool

    with pool.connection() as conn:
        return conn.execute("SELECT actor_username, action, target_type, target_id FROM core_audit_log "
                            "WHERE action LIKE %s ORDER BY id", (prefix + "%",)).fetchall()


def stored() -> set[str]:
    from app.agendas import _bucket, _storage

    return {o.object_name for o in _storage().list_objects(_bucket(), recursive=True)}


@pytest.fixture()
def web_server():
    """A web server on this computer. `asked` lists (path, headers, body); `moved_to` makes it redirect."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self.server.asked.append((self.path, self.headers, body))
            self.send_response(302 if self.server.moved_to else 200)
            if self.server.moved_to:
                self.send_header("Location", self.server.moved_to)
            self.end_headers()

        do_POST = do_GET

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.asked, server.moved_to = [], ""
    server.address = f"http://127.0.0.1:{server.server_port}"
    server.paths = lambda: [path for path, _, _ in server.asked]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture()
def open_network(monkeypatch):
    """Lets the app call `web_server`, as if it were a public address that may use plain http."""
    from app import external_search

    monkeypatch.setenv("ALLOW_INSECURE_HTTP_WEBHOOKS", "true")
    monkeypatch.setattr(external_search, "_is_public_ip", lambda ip: ip == "127.0.0.1")


@contextmanager
def all_taken(take, give_back):
    """While this runs, every place that `take` hands out is in use."""
    count = 0
    while take():
        count += 1
    try:
        yield count
    finally:
        for _ in range(count):
            give_back()


def places_left(take, give_back) -> int:
    with all_taken(take, give_back) as count:
        return count


def during(change, params, *calls):
    """Start every call while `change` is not yet committed, then commit it and return the results."""
    from app.db import pool

    with ThreadPoolExecutor(len(calls)) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute(change, params)
            jobs = [threads.submit(call) for call in calls]
            for _ in range(400):
                waiting = sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()")[0]
                if waiting + sum(j.done() for j in jobs) >= len(jobs):
                    break
                time.sleep(0.05)
            else:
                raise AssertionError("the requests neither finished nor waited")
        return [j.result() for j in jobs]
