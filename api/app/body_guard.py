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

"""Limits on request bodies, applied before the body is read.

FastAPI reads a whole upload before it runs a route's sign-in check, so the check has to happen
here: a large body is accepted only from a signed-in user, and only a few at a time.

Only a file upload may be large, because files are kept on disk. Any other body is held in memory, and
JSON takes many times its size there once it is read.
"""
import logging
import os
import re
import tempfile
import time

import anyio
from fastapi import HTTPException, Request, params
from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts
from starlette.concurrency import run_in_threadpool
from .env import settings as env_settings
from .auth import sessions as auth_sessions
from . import rate_limit, registry, tenancy
from .rate_limit import client_rate_key

logger = logging.getLogger(__name__)

_MIB = 1024 * 1024
BODY_BYTES = 1 * _MIB
# A signed-in user's body on a route that takes a file.
UPLOAD_BODY_BYTES = 100 * _MIB
# The archive limit in backup/archive.py plus multipart overhead.
BACKUP_IMPORT_BODY_BYTES = 513 * _MIB
# Screens where staff save more text than BODY_BYTES. The routes limit the text in characters, which can
# take several bytes each.
_STAFF_BODIES = (
    (re.compile(r"PUT /api/pdf/companions/[^/]+/[^/]+"), 4 * _MIB),
    (re.compile(r"PATCH /api/agendas/[0-9]+"), 4 * _MIB),
    (re.compile(r"(POST|PATCH) /api/codification/sections(/[0-9]+(/reformat|/split)?)?"), 4 * _MIB),
    # Every section of a reviewed import.
    (re.compile(r"POST /api/codification/import-tree"), 8 * _MIB),
)

# Bodies above these sizes share a small number of slots.
LARGE_UPLOAD_BYTES = 16 * _MIB
LARGE_BODY_BYTES = BODY_BYTES
MAX_LARGE_BODIES = 8
MAX_LARGE_BODIES_PER_CLIENT = 4
# Residents and visitors leave the other slots to staff.
MAX_RESIDENT_LARGE_BODIES = 4
MAX_LARGE_BODIES_PER_RESIDENT = 2

# A body that holds a slot has to keep arriving: this long to start with, then at this rate on average.
# At the slowest rate a 512 MB backup takes about four and a half hours.
TRANSFER_GRACE_SECONDS = 60.0
MIN_BYTES_PER_SECOND = 32 * 1024

_SPOOL_NAME = ".upload-spool"


def configure_upload_spool() -> None:
    """Keep uploads in progress on disk: /tmp in the container is memory and counts against its limit."""
    if env_settings.tmpdir.strip() or env_settings.civicdesk_test_pg.strip() == "1":
        return
    records_dir = (env_settings.local_records_dir or "").strip()
    if not records_dir or not os.path.isdir(records_dir):
        return
    path = os.path.join(records_dir, _SPOOL_NAME)
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
        cutoff = time.time() - 24 * 3600
        for entry in os.scandir(path):
            if entry.is_file(follow_symlinks=False) and entry.stat(follow_symlinks=False).st_mtime < cutoff:
                os.unlink(entry.path)
    except OSError:
        logger.warning("Could not prepare the upload spool directory; using the default", exc_info=True)
        return
    if os.access(path, os.W_OK | os.X_OK):
        tempfile.tempdir = path


def _is_staff(user: dict) -> bool:
    """Anyone can register as a resident; every other role or permission is given by the city."""
    return user.get("role") not in ("applicant", "read_only") or any(
        p == "*" or p.endswith(".manage") for p in user.get("permissions") or []
    )


def _is_multipart(request: Request) -> bool:
    return (request.headers.get("content-type") or "").partition(";")[0].strip().lower() == "multipart/form-data"


class BodyGuardMiddleware:
    """Pure ASGI middleware, so the body is never buffered on its way to the route."""

    def __init__(self, app) -> None:
        self.app = app
        # Only touched from the event loop, so no lock is needed.
        self._active: dict[str, int] = {}
        self._active_residents = 0
        self._upload_routes: list[tuple[set[str], re.Pattern[str]]] | None = None

    def _takes_file(self, scope) -> bool:
        """Whether the route reads a form. A JSON route would hold a multipart body in memory."""
        if self._upload_routes is None:
            self._upload_routes = [
                (route.methods or set(), route.path_regex)
                for route in iter_route_contexts(scope["app"].routes)
                if (body := getattr(route, "body_field", None)) and isinstance(body.field_info, params.Form)
            ]
        return any(scope["method"] in methods and regex.match(scope["path"]) for methods, regex in self._upload_routes)

    def _signed_in_limit(self, scope, user: dict, multipart: bool) -> int:
        path = scope["path"].rstrip("/")
        if multipart and self._takes_file(scope):
            is_import = path == "/api/backup/import" and user.get("role") == "admin"
            return BACKUP_IMPORT_BODY_BYTES if is_import else UPLOAD_BODY_BYTES
        if _is_staff(user):
            route = f"{scope['method']} {path}"
            return next((size for pattern, size in _STAFF_BODIES if pattern.fullmatch(route)), BODY_BYTES)
        return BODY_BYTES

    def _take_slot(self, client: str, staff: bool) -> None:
        if self._active.get(client, 0) >= (MAX_LARGE_BODIES_PER_CLIENT if staff else MAX_LARGE_BODIES_PER_RESIDENT):
            raise HTTPException(
                status_code=429, detail="Too many large uploads at once. Wait for one to finish.",
                headers={"Retry-After": "30"},
            )
        if sum(self._active.values()) >= MAX_LARGE_BODIES or (
            not staff and self._active_residents >= MAX_RESIDENT_LARGE_BODIES
        ):
            raise HTTPException(
                status_code=503, detail="The server is busy with other uploads. Please try again shortly.",
                headers={"Retry-After": "30"},
            )
        self._active[client] = self._active.get(client, 0) + 1
        if not staff:
            self._active_residents += 1

    def _release_slot(self, client: str, staff: bool) -> None:
        left = self._active.get(client, 0) - 1
        if left > 0:
            self._active[client] = left
        else:
            self._active.pop(client, None)
        if not staff:
            self._active_residents -= 1

    async def __call__(self, scope, receive, send) -> None:  # noqa: C901, PLR0915
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        multipart = _is_multipart(request)
        public_limit = registry.public_upload_limit(scope["path"]) if multipart else None
        limit = public_limit or BODY_BYTES
        large = LARGE_UPLOAD_BYTES if multipart else LARGE_BODY_BYTES
        client = f"ip:{client_rate_key(rate_limit.get_client_ip(request))}"
        user: dict | None = None
        checked_user = staff = False
        slot: str | None = None

        async def admit(size: int) -> None:
            """Raise unless a body of `size` bytes is allowed; called again as an unsized body grows."""
            nonlocal limit, client, user, checked_user, staff, slot
            if size > min(limit, large) and not checked_user:
                checked_user = True
                user = await run_in_threadpool(auth_sessions.current_user, request)
                if user:
                    staff = _is_staff(user)
                    limit = max(limit, self._signed_in_limit(scope, user, multipart))
                    if user.get("id"):
                        client = f"user:{tenancy.get_current_tenant_slug() or 'default'}:{user['id']}"
            if size > limit:
                if multipart and not user and not public_limit:
                    raise HTTPException(status_code=401, detail="Not authenticated")
                raise HTTPException(
                    status_code=413, detail="File is too large" if public_limit else "The request is too large"
                )
            if size > large and slot is None:
                self._take_slot(client, staff)
                slot = client

        received = 0
        waited = 0.0
        complete = False

        async def guarded_receive():
            nonlocal received, waited, complete
            if complete:  # What is left to wait for is the visitor leaving.
                return await receive()
            allowed = TRANSFER_GRACE_SECONDS + received / MIN_BYTES_PER_SECOND - waited
            started = time.monotonic()
            try:
                with anyio.fail_after(max(allowed, 0) if slot is not None else None):
                    message = await receive()
            except TimeoutError as exc:
                raise HTTPException(
                    status_code=408, detail="The upload was too slow. Please try again on a faster connection.",
                    headers={"Connection": "close"},
                ) from exc
            waited += time.monotonic() - started
            complete = not message.get("more_body", False)
            if message["type"] == "http.request":
                received += len(message.get("body") or b"")
                await admit(received)
            return message

        try:
            declared = request.headers.get("content-length") or "0"
            try:
                await admit(int(declared) if declared.isdigit() else 0)
            except HTTPException as exc:
                response = JSONResponse(
                    status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers
                )
                await response(scope, receive, send)
                return
            await self.app(scope, guarded_receive, send)
        finally:
            if slot is not None:
                self._release_slot(slot, staff)
