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
"""
import logging
import os
import re
import tempfile
import time

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from .env import settings as env_settings
from .auth import sessions as auth_sessions
from . import rate_limit, registry, tenancy
from .rate_limit import client_rate_key

logger = logging.getLogger(__name__)

_MIB = 1024 * 1024
ANONYMOUS_BODY_BYTES = 2 * _MIB
SIGNED_IN_BODY_BYTES = 100 * _MIB
# The archive limit in backup/archive.py plus multipart overhead.
BACKUP_IMPORT_BODY_BYTES = 513 * _MIB
# Uploads that need no account, with the route's own file limit plus multipart overhead.
_PUBLIC_UPLOADS = (
    # Complaint evidence, sent with a short-lived upload token (25 MB files)
    (re.compile(r"^/api/complaints/[0-9]+/documents/?$"), 26 * _MIB),
    # Spot reservation attachment, sent with the order number (8 MB files)
    (re.compile(r"^/api/calendar/spots/public/orders/[^/]+/details/?$"), 9 * _MIB),
)

# Bodies above this size share a small number of slots.
LARGE_BODY_BYTES = 16 * _MIB
MAX_LARGE_BODIES = 8
MAX_LARGE_BODIES_PER_CLIENT = 4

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


class BodyGuardMiddleware:
    """Pure ASGI middleware, so the body is never buffered on its way to the route."""

    def __init__(self, app) -> None:
        self.app = app
        # Only touched from the event loop, so no lock is needed.
        self._active: dict[str, int] = {}

    def _take_slot(self, client: str) -> None:
        if self._active.get(client, 0) >= MAX_LARGE_BODIES_PER_CLIENT:
            raise HTTPException(
                status_code=429, detail="Too many large uploads at once. Wait for one to finish.",
                headers={"Retry-After": "30"},
            )
        if sum(self._active.values()) >= MAX_LARGE_BODIES:
            raise HTTPException(
                status_code=503, detail="The server is busy with other uploads. Please try again shortly.",
                headers={"Retry-After": "30"},
            )
        self._active[client] = self._active.get(client, 0) + 1

    def _release_slot(self, client: str) -> None:
        left = self._active.get(client, 0) - 1
        if left > 0:
            self._active[client] = left
        else:
            self._active.pop(client, None)

    async def __call__(self, scope, receive, send) -> None:  # noqa: C901
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        request = Request(scope)
        path = scope["path"]
        public_limit = next(
            (size for pattern, size in _PUBLIC_UPLOADS if pattern.match(path)), None
        ) or registry.public_upload_limit(path)
        limit = public_limit or ANONYMOUS_BODY_BYTES
        client = f"ip:{client_rate_key(rate_limit.get_client_ip(request))}"
        checked_user = False
        slot: str | None = None

        async def admit(size: int) -> None:
            """Raise unless a body of `size` bytes is allowed; called again as an unsized body grows."""
            nonlocal limit, client, checked_user, slot
            if size > limit and not checked_user:
                checked_user = True
                user = await run_in_threadpool(auth_sessions.current_user, request)
                if not user:
                    raise HTTPException(
                        status_code=413 if public_limit else 401,
                        detail="File is too large" if public_limit else "Not authenticated",
                    )
                is_import = path.rstrip("/") == "/api/backup/import" and user.get("role") == "admin"
                limit = BACKUP_IMPORT_BODY_BYTES if is_import else SIGNED_IN_BODY_BYTES
                if user.get("id"):
                    client = f"user:{tenancy.get_current_tenant_slug() or 'default'}:{user['id']}"
            if size > limit:
                raise HTTPException(status_code=413, detail="The request is too large")
            if size > LARGE_BODY_BYTES and slot is None:
                self._take_slot(client)
                slot = client

        received = 0

        async def guarded_receive():
            nonlocal received
            message = await receive()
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
                self._release_slot(slot)
