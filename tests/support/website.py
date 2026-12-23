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

"""Pictures, stored files, the audit log and outgoing mail, for tests of the public website and records."""

import io
import struct
import time
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor

from tests.support.payments import ok, sql

SECRET = b"SecretCamera"


def picture(fmt="PNG", size=(8, 8), *, private=False, frames=1) -> bytes:
    """A small valid picture; `private` hides SECRET in its metadata and `frames` makes it move."""
    from PIL import Image

    extra = {}
    if private and fmt == "GIF":
        extra["comment"] = SECRET
    elif private:
        exif = Image.Exif()
        exif[271] = SECRET.decode()
        extra["exif"] = exif.tobytes()
    if frames > 1:
        extra |= {"save_all": True, "append_images": [Image.new("RGB", size, (90 * i, 0, 0)) for i in range(1, frames)]}
    out = io.BytesIO()
    Image.new("RGB" if frames > 1 or private else "1", size).save(out, format=fmt, **extra)
    return out.getvalue()


def png_claiming(width, height) -> bytes:
    """A PNG that says it is this big and has no usable picture data."""
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", b"junk")


def stored() -> set[str]:
    from app.agendas import _bucket, _storage

    return {o.object_name for o in _storage().list_objects(_bucket())}


def read_stored(key) -> bytes:
    from app.agendas import _bucket, _storage

    obj = _storage().get_object(_bucket(), key)
    try:
        return obj.read()
    finally:
        obj.close()


def overwrite_stored(key, data: bytes) -> None:
    from app.agendas import _bucket, _storage

    _storage().put_object(_bucket(), key, io.BytesIO(data), length=len(data))


def audits(prefix) -> list[tuple]:
    """(who, action, target type, target id) of each entry, oldest first. Every entry must say what happened."""
    from app.db import pool

    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT actor_username, action, target_type, target_id, summary FROM core_audit_log "
            "WHERE action LIKE %s ORDER BY id", (prefix + "%",)
        ).fetchall()
    assert all(r[4] for r in rows)
    return [r[:4] for r in rows]


def staff_client(admin, *permissions):
    from fastapi.testclient import TestClient

    name = f"clerk_{uuid.uuid4().hex[:8]}"
    made = ok(admin.post("/api/users", json={
        "username": name, "role": "non_admin_staff", "email": f"{name}@example.com", "permissions": list(permissions)}), 201)
    client = TestClient(admin.app, headers={"X-Requested-With": "test"})
    ok(client.post("/api/login", json={"username": name, "password": made["generated_password"]}))
    return client


def outgoing_mail(monkeypatch) -> list[dict]:
    """Subscriber mail switched on and collected, delivered as soon as each request has answered."""
    from app import integrations, subscriptions
    from tests.support.outbox import deliver_after_requests

    sent = []
    monkeypatch.setattr(subscriptions, "_get_smtp_config", lambda conn: ("smtp.example.com", 587, "city@example.com", "pw", ""))
    monkeypatch.setattr(integrations, "_send_smtp_mail",
                        lambda h, p, s, pw, to, subject, body, **_: sent.append({"to": to, "subject": subject, "body": body}))
    deliver_after_requests(monkeypatch)
    return sent


def subscribe(topic, email=None) -> str:
    email = email or f"{uuid.uuid4().hex[:8]}@example.com"
    sql("INSERT INTO public_subscriptions (email, topic, token) VALUES (%s, %s, %s)", email, topic, uuid.uuid4().hex)
    return email


def at_the_same_moment(hold, *calls) -> list:
    """Run the calls together while `hold` (SQL and its parameters) keeps them all waiting, then let them go."""
    from app.db import pool

    with ThreadPoolExecutor(len(calls)) as threads:
        with pool.connection() as conn, conn.transaction():
            conn.execute(*hold)
            jobs = [threads.submit(c) for c in calls]
            for _ in range(200):
                waiting = sql("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock' "
                              "AND datname = current_database()")[0]
                if waiting == len(calls):
                    break
                time.sleep(0.05)
            assert waiting == len(calls)
        return [j.result() for j in jobs]
