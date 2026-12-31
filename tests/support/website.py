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
import uuid
import zlib
from concurrent.futures import ThreadPoolExecutor

from tests.support.accounts import choose_own_password
from tests.support.payments import ok, sql
from tests.support.waiting import blocked_sessions, wait_until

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
    from app.storage import document_bucket, document_storage

    return {o.object_name for o in document_storage().list_objects(document_bucket())}


def read_stored(key) -> bytes:
    from app.storage import document_bucket, document_storage

    obj = document_storage().get_object(document_bucket(), key)
    try:
        return obj.read()
    finally:
        obj.close()


def overwrite_stored(key, data: bytes) -> None:
    from app.storage import document_bucket, document_storage

    document_storage().put_object(document_bucket(), key, io.BytesIO(data), length=len(data))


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
    choose_own_password(client, name, made["generated_password"])
    return client


def outgoing_mail(monkeypatch) -> list[dict]:
    """Subscriber mail switched on and collected, delivered as soon as each request has answered."""
    from app import subscriptions
    from app.messages import mail_server
    from tests.support.outbox import deliver_after_requests

    sent = []
    for module in (subscriptions, mail_server):
        monkeypatch.setattr(module, "get_smtp_config", lambda conn: ("smtp.example.com", 587, "city@example.com", "pw", ""))
    monkeypatch.setattr(mail_server, "send_smtp_mail",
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
            wait_until(lambda: blocked_sessions() == len(calls), "the calls were not all held")
        return [j.result() for j in jobs]


def limit_visitors(monkeypatch) -> None:
    """Turn rate limits on, with nothing counted yet."""
    from collections import defaultdict, deque

    from app.limits import rate_limit

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setattr(rate_limit.rate_limiter, "_hits", defaultdict(deque))


def from_address(monkeypatch, address) -> None:
    """Count what is sent from now on against this internet address."""
    monkeypatch.setattr("app.limits.public_limits.get_client_ip", lambda request: address)
