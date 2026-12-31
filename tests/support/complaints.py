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

"""Complaints, staff with chosen permissions, and requests that overlap."""

import io
import json
from concurrent.futures import ThreadPoolExecutor

from tests.support.payments import ok, sql, uid
from tests.support.questions import agree
from tests.support.waiting import wait_until


def file_complaint(client, path="/public", **fields) -> dict:
    return ok(client.post(f"/api/complaints{path}", json={"conduct_description": f"Tall grass {uid()}", **fields}))


def start_work():
    """Move new complaints on, as staff do, so that they show in the public log."""
    sql("UPDATE complaints SET status = 'investigating' WHERE status = 'submitted'")


def attach(client, complaint, raw=b"evidence", name="note.txt", **data):
    """Add a file, and say yes when asked whether it may be public."""
    return agree(client, "POST", f"/api/complaints/{complaint['id']}/documents", data=data,
                 files={"file": (name, raw, "application/octet-stream")})


def say(client, complaint, text="Any news?", **fields):
    return client.post(f"/api/complaints/{complaint['id']}/messages", json={"body": text, **fields})


def staff(app, *permissions, role="non_admin_staff"):
    """A signed-in staff member who holds only these permissions."""
    from fastapi.testclient import TestClient

    client = TestClient(app, headers={"X-Requested-With": "test"})
    name = f"clerk_{uid().lower()}"
    ok(client.post("/api/register", json={"first_name": "Pat", "username": name, "email": f"{name}@example.com", "password": "TestPassword123!"}), 201)
    sql("UPDATE users SET role = %s, permissions = %s::jsonb WHERE username = %s", role, json.dumps(permissions), name)
    return client


def audits(prefix) -> list[tuple]:
    """(who, action, target type, target id) of each entry, oldest first. Every entry must say what happened."""
    from app.db import pool

    with pool.connection() as conn:
        rows = conn.execute("SELECT actor_username, action, target_type, target_id, summary FROM core_audit_log "
                            "WHERE action LIKE %s ORDER BY id", (prefix + "%",)).fetchall()
    assert all(r[4] for r in rows)
    return [r[:4] for r in rows]


def stored() -> dict[str, bytes]:
    """Every file in storage, by name."""
    from app.storage import document_bucket, document_storage

    def read(name):
        obj = document_storage().get_object(document_bucket(), name)
        try:
            return obj.read()
        finally:
            obj.close()

    return {o.object_name: read(o.object_name) for o in document_storage().list_objects(document_bucket(), prefix="", recursive=True)}


def picture(fmt="JPEG", *, camera="", frames=1) -> bytes:
    """A small picture; `camera` is written into its private details and `frames` makes it move."""
    from PIL import Image

    extra = {}
    if camera:
        exif = Image.Exif()
        exif[271] = camera
        extra["exif"] = exif.tobytes()
    if frames > 1:
        extra = {"save_all": True, "append_images": [Image.new("RGB", (8, 8), (90 * i, 0, 0)) for i in range(1, frames)]}
    out = io.BytesIO()
    Image.new("RGB", (8, 8)).save(out, format=fmt, **extra)
    return out.getvalue()


def limit_rates(monkeypatch):
    """Turn rate limits on, with nothing counted yet."""
    from app.limits import rate_limit

    monkeypatch.setattr(rate_limit, "is_rate_limiting_enabled", lambda: True)
    monkeypatch.setattr(rate_limit, "rate_limiter", rate_limit.SlidingWindowLimiter())


def waiting() -> int:
    """How many requests wait for something another one has locked."""
    return sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database()")[0]


def during(change, params, *calls, meanwhile=lambda conn: None):
    """Start the calls while `change` is made but not saved, then save it and return their results.

    It is saved only once every call waits for it or has ended, so the order never depends on timing.
    `meanwhile` runs just before that, on the connection that holds the change.
    """
    from app.db import pool

    with ThreadPoolExecutor(len(calls)) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute(change, params)
            jobs = [threads.submit(call) for call in calls]
            wait_until(lambda: waiting() + sum(j.done() for j in jobs) >= len(jobs),
                       "the requests neither finished nor waited")
            meanwhile(conn)
        return [j.result(timeout=30) for j in jobs]


def count_queries(monkeypatch, call) -> int:
    """How many database queries `call` makes."""
    import psycopg

    seen, execute = [], psycopg.Connection.execute
    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", lambda self, *a, **kw: seen.append(a) or execute(self, *a, **kw))
        call()
    return len(seen)
