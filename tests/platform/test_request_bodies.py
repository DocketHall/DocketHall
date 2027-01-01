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
"""How large a request body may be, and how long it may take to arrive."""

from __future__ import annotations

import asyncio
import re

import pytest
from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient

from app import registry
from app.middleware import body_guard
from app.refusals import NotAllowed

MIB = 1024 * 1024
RESIDENT = {"id": 1, "role": "applicant", "permissions": ["permits.submit"]}
CLERK = {"id": 2, "role": "admin_staff", "permissions": ["codification.manage"]}
JSON = {"Content-Type": "application/json"}
FORM_HEAD = b'--b\r\nContent-Disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n'
FORM_END = b"\r\n--b--\r\n"


@pytest.fixture()
def visit(monkeypatch):
    """A small site behind the guard. Call it with the signed-in user, or None, to get a client."""
    app = FastAPI()
    app.add_middleware(body_guard.BodyGuardMiddleware)

    @app.post("/api/permits")
    @app.put("/api/pdf/companions/agenda/1")
    def save(body: dict = Body(...)):
        return {"fields": len(body)}

    @app.post("/api/backup/import")
    @app.post("/api/permits/1/documents")
    def upload(file: UploadFile = File(...)):
        return {"size": file.size}

    def as_user(user):
        monkeypatch.setattr(body_guard.auth_sessions, "current_user", lambda _request: user)
        return TestClient(app)

    return as_user


def _json(size):
    return b'{"text":"' + b"x" * size + b'"}'


@pytest.mark.parametrize("user", [None, RESIDENT, CLERK])
def test_a_large_json_body_is_refused_signed_in_or_not(visit, user):
    client = visit(user)
    assert client.post("/api/permits", content=_json(2 * MIB), headers=JSON).status_code == 413
    assert client.post("/api/permits", content=iter([_json(2 * MIB)]), headers=JSON).status_code == 413
    assert client.post("/api/permits", content=_json(MIB // 2), headers=JSON).status_code == 200


@pytest.mark.parametrize("in_parts", [False, True])
def test_someone_who_may_not_send_it_is_told_why(visit, monkeypatch, in_parts):
    """Such as a token that only reads, or an account that must choose a password first."""
    client = visit(None)

    def refuse(_request):
        raise NotAllowed("This personal access token is read-only.")

    monkeypatch.setattr(body_guard.auth_sessions, "current_user", refuse)
    body = _json(2 * MIB)
    refused = client.post("/api/permits", content=iter([body]) if in_parts else body, headers=JSON)
    assert (refused.status_code, refused.json()) == (403, {"detail": "This personal access token is read-only."})


def test_staff_can_save_a_long_web_version_and_residents_cannot(visit):
    url = "/api/pdf/companions/agenda/1"
    assert visit(CLERK).put(url, content=_json(3 * MIB), headers=JSON).status_code == 200
    assert visit(CLERK).put(url, content=_json(5 * MIB), headers=JSON).status_code == 413
    assert visit(RESIDENT).put(url, content=_json(3 * MIB), headers=JSON).status_code == 413


def test_only_a_form_sent_to_a_route_that_takes_a_file_may_be_large(visit):
    client = visit(RESIDENT)
    big = b"x" * (3 * MIB)
    form = {"Content-Type": "multipart/form-data; boundary=b"}
    sent = client.post("/api/permits/1/documents", files={"file": ("a.pdf", big)})
    assert (sent.status_code, sent.json()) == (200, {"size": len(big)})
    assert client.post("/api/permits", content=FORM_HEAD + big + FORM_END, headers=form).status_code == 413
    for headers in (JSON, {"Content-Type": "application/x-www-form-urlencoded"}, {"Content-Type": ""}):
        assert client.post("/api/permits/1/documents", content=big, headers=headers).status_code == 413


@pytest.mark.parametrize(("user", "path", "answer"), [
    ({"id": 3, "role": "admin", "permissions": ["*"]}, "/api/backup/import", 200),
    ({"id": 3, "role": "admin", "permissions": ["*"]}, "/api/permits/1/documents", 413),
    (CLERK, "/api/backup/import", 413),
])
def test_only_an_administrators_backup_may_be_as_large_as_a_backup(visit, monkeypatch, user, path, answer):
    monkeypatch.setattr(body_guard, "UPLOAD_BODY_BYTES", 2 * MIB)
    assert visit(user).post(path, files={"file": ("backup.zip", b"x" * (3 * MIB))}).status_code == answer


def test_every_larger_text_limit_is_for_a_route_that_exists():
    from app.main import app

    routes = [
        f"{method} {re.sub(r'{[^}]+}', '1', route.path)}"
        for route in iter_route_contexts(app.routes) for method in route.methods or ()
    ]
    patterns = [body_guard._WEB_VERSION.pattern, *(p for m in registry.get_all_registered_modules() for p, _ in m.long_texts)]
    assert len(patterns) > 3
    unused = [p for p in patterns if not any(re.fullmatch(p, route) for route in routes)]
    assert unused == []


# ------------------------------------------------------------- slots
def _status(guard, client, staff):
    try:
        guard._take_slot(client, staff)
    except HTTPException as exc:
        return exc.status_code
    return 200


def test_residents_leave_upload_slots_for_staff():
    guard = body_guard.BodyGuardMiddleware(None)
    per_resident = body_guard.MAX_LARGE_BODIES_PER_RESIDENT
    residents = [f"resident{i}" for i in range(body_guard.MAX_RESIDENT_LARGE_BODIES // per_resident)]
    assert [_status(guard, name, False) for name in residents for _ in range(per_resident)] == [200] * 4
    assert _status(guard, residents[0], False) == 429
    assert _status(guard, "another", False) == 503
    assert _status(guard, "clerk", True) == 200
    guard._release_slot(residents[0], False)
    assert _status(guard, "another", False) == 200


def test_staff_share_the_slots_and_get_them_back():
    guard = body_guard.BodyGuardMiddleware(None)
    each = body_guard.MAX_LARGE_BODIES_PER_CLIENT
    assert [_status(guard, "a", True) for _ in range(each + 1)] == [200] * each + [429]
    assert [_status(guard, "b", True) for _ in range(each)] == [200] * each
    assert _status(guard, "late", True) == 503
    guard._release_slot("a", True)
    assert _status(guard, "late", True) == 200


# ------------------------------------------------------------- slow uploads
def _send(monkeypatch, pauses, *, after=0.0):
    """Send a 20 MiB form in len(pauses) parts, waiting before each. Gives the status and the guard."""
    monkeypatch.setattr(body_guard.auth_sessions, "current_user", lambda _request: RESIDENT)
    app = FastAPI()

    @app.post("/api/permits/1/documents")
    async def upload(file: UploadFile = File(...)):
        return {"size": file.size}

    total = 20 * MIB
    body = FORM_HEAD + b"x" * (total - len(FORM_HEAD) - len(FORM_END)) + FORM_END
    step = -(-total // len(pauses))
    parts = [body[i:i + step] for i in range(0, total, step)]
    sent = []

    async def receive():
        if not parts:
            await asyncio.sleep(after)
            return {"type": "http.disconnect"}
        await asyncio.sleep(pauses[len(pauses) - len(parts)])
        return {"type": "http.request", "body": parts.pop(0), "more_body": bool(parts)}

    async def send(message):
        sent.append(message)

    async def wait_for_the_visitor_to_leave(scope, inner_receive, inner_send):
        await app(scope, inner_receive, inner_send)
        if not parts:
            assert (await inner_receive())["type"] == "http.disconnect"

    guard = body_guard.BodyGuardMiddleware(wait_for_the_visitor_to_leave)
    scope = {
        "type": "http", "method": "POST", "path": "/api/permits/1/documents", "root_path": "", "scheme": "http",
        "query_string": b"", "client": ("192.0.2.1", 1), "server": ("city.example", 80), "app": app,
        "headers": [
            (b"content-type", b"multipart/form-data; boundary=b"), (b"content-length", str(total).encode()),
        ],
    }
    asyncio.run(guard(scope, receive, send))
    return next(m["status"] for m in sent if m["type"] == "http.response.start"), guard


def test_a_large_upload_that_stalls_is_ended_and_gives_its_slot_back(monkeypatch):
    monkeypatch.setattr(body_guard, "TRANSFER_GRACE_SECONDS", 0.05)
    monkeypatch.setattr(body_guard, "MIN_BYTES_PER_SECOND", 1024 * MIB)
    status, guard = _send(monkeypatch, [0, 30])
    assert status == 408
    assert (guard._active, guard._active_residents) == ({}, 0)


def test_a_large_upload_may_take_long_if_it_keeps_arriving(monkeypatch):
    monkeypatch.setattr(body_guard, "TRANSFER_GRACE_SECONDS", 1.0)
    monkeypatch.setattr(body_guard, "MIN_BYTES_PER_SECOND", 10 * MIB)
    # 1.2 seconds in all is over the starting allowance, and the visitor may stay connected after sending.
    status, guard = _send(monkeypatch, [0.3] * 4, after=2.5)
    assert status == 200
    assert (guard._active, guard._active_residents) == ({}, 0)


# ------------------------------------------------------------- forms kept in memory
def _memory(guard, client, staff, size):
    try:
        guard._take_memory(client, staff, size)
    except HTTPException as exc:
        return exc.status_code
    return 200


def test_forms_without_a_slot_share_a_limited_amount_of_memory():
    guard = body_guard.BodyGuardMiddleware(None)
    each = body_guard.MAX_FORM_MEMORY_PER_CLIENT
    residents = [f"resident{i}" for i in range(body_guard.MAX_RESIDENT_FORM_MEMORY // each)]
    assert [_memory(guard, name, False, each) for name in residents] == [200] * len(residents)
    assert _memory(guard, residents[0], False, 1) == 429
    assert _memory(guard, "another", False, 1) == 503
    assert _memory(guard, "clerk", True, each) == 200, "Residents leave some for staff"
    guard._release_memory("clerk", each)
    guard._release_memory(residents[0], each)
    assert _memory(guard, "another", False, each) == 200


def test_the_memory_is_given_back_after_each_upload(visit, monkeypatch):
    monkeypatch.setattr(body_guard, "MAX_FORM_MEMORY_PER_CLIENT", 5 * MIB)
    client = visit(RESIDENT)
    for _ in range(3):
        res = client.post("/api/permits/1/documents", files={"file": ("a.pdf", b"x" * (3 * MIB))})
        assert res.status_code == 200
    assert client.post("/api/permits/1/documents", files={"file": ("a.pdf", b"x" * (6 * MIB))}).status_code == 429


def test_a_form_that_does_not_say_its_size_holds_only_what_has_arrived():
    guard = body_guard.BodyGuardMiddleware(None)
    body = body_guard._IncomingBody(guard, {
        "type": "http", "method": "POST", "path": "/api/permits/1/documents", "client": ("192.0.2.1", 1),
        "headers": [(b"content-type", b"multipart/form-data; boundary=b")],
    }, None)
    body.limit, body.checked_user = 8 * MIB, True

    async def arrive():
        for size in (2, 3, 5):
            await body.admit(size * MIB)
            assert sum(guard._form_memory.values()) == size * MIB

    asyncio.run(arrive())
    body.release()
    assert guard._form_memory == {}


def test_a_form_too_small_for_a_slot_must_keep_arriving_too(monkeypatch):
    monkeypatch.setattr(body_guard, "LARGE_UPLOAD_BYTES", 64 * MIB)
    monkeypatch.setattr(body_guard, "TRANSFER_GRACE_SECONDS", 0.05)
    monkeypatch.setattr(body_guard, "MIN_BYTES_PER_SECOND", 1024 * MIB)
    status, guard = _send(monkeypatch, [0, 30])
    assert status == 408
    assert (guard._active, guard._form_memory) == ({}, {})
