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
from psycopg_pool import PoolTimeout
from starlette.concurrency import run_in_threadpool
from ..answers.refused import BUSY
from ..env import settings as env_settings
from ..auth import sessions as auth_sessions
from .. import registry, tenancy
from ..limits import rate_limit
from ..limits.rate_limit import client_rate_key
from ..refusals import Refusal
from ..storage import AGENDA_FILE, BACKUP_ARCHIVE

logger = logging.getLogger(__name__)

_MIB = 1024 * 1024
BODY_BYTES = 1 * _MIB
# A signed-in user's body on a route that takes a file: the largest kind of storage/file_types.py, and room for the form around it.
UPLOAD_BODY_BYTES = AGENDA_FILE.max_bytes + _MIB
BACKUP_IMPORT_BODY_BYTES = BACKUP_ARCHIVE.max_bytes + _MIB
# The web version of a PDF, saved by staff. Its route limits the text in characters, which can take several bytes each.
# Modules say which of their own screens save as much (``CivicModule.long_texts``).
_WEB_VERSION = re.compile(r"PUT /api/pdf/companions/[^/]+/[^/]+")
WEB_VERSION_BYTES = 4 * _MIB

# Bodies above these sizes share a small number of slots.
LARGE_UPLOAD_BYTES = 16 * _MIB
LARGE_BODY_BYTES = BODY_BYTES
MAX_LARGE_BODIES = 8
MAX_LARGE_BODIES_PER_CLIENT = 4
# Residents and visitors leave the other slots to staff.
MAX_RESIDENT_LARGE_BODIES = 4
MAX_LARGE_BODIES_PER_RESIDENT = 2

# A form keeps its text and its files under 1 MB in memory until the request ends. Those too small for a slot share this
# much, and visitors and residents leave some of it to staff.
MAX_FORM_MEMORY = 256 * _MIB
MAX_RESIDENT_FORM_MEMORY = 192 * _MIB
MAX_FORM_MEMORY_PER_CLIENT = 48 * _MIB

# A body that holds a slot, or a share of that memory, has to keep arriving: this long to start with, then at this rate on average.
# At the slowest rate a 512 MB backup takes about four and a half hours.
TRANSFER_GRACE_SECONDS = 60.0
MIN_BYTES_PER_SECOND = 32 * 1024

_SPOOL_NAME = ".upload-spool"


def configure_upload_spool() -> None:
    """Keep uploads in progress on disk: /tmp in the container is memory and counts against its limit."""
    if env_settings.tmpdir.strip() or env_settings.dockethall_test_pg.strip() == "1":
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
        self._form_memory: dict[str, int] = {}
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
            is_import = path == "/api/backup/import" and auth_sessions.is_full_admin(user)
            return BACKUP_IMPORT_BODY_BYTES if is_import else UPLOAD_BODY_BYTES
        if _is_staff(user):
            route = f"{scope['method']} {path}"
            if _WEB_VERSION.fullmatch(route):
                return WEB_VERSION_BYTES
            return registry.long_text_limit(route) or BODY_BYTES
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

    def _take_memory(self, client: str, staff: bool, size: int) -> None:
        mine = self._form_memory.get(client, 0) + size
        if mine > MAX_FORM_MEMORY_PER_CLIENT:
            raise HTTPException(
                status_code=429, detail="Too many uploads at once. Wait for one to finish.", headers={"Retry-After": "30"},
            )
        if sum(self._form_memory.values()) + size > (MAX_FORM_MEMORY if staff else MAX_RESIDENT_FORM_MEMORY):
            raise HTTPException(
                status_code=503, detail="The server is busy with other uploads. Please try again shortly.",
                headers={"Retry-After": "30"},
            )
        self._form_memory[client] = mine

    def _release_memory(self, client: str, size: int) -> None:
        left = self._form_memory.get(client, 0) - size
        if left > 0:
            self._form_memory[client] = left
        else:
            self._form_memory.pop(client, None)

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        body = _IncomingBody(self, scope, receive)
        try:
            declared = body.request.headers.get("content-length") or "0"
            try:
                await body.admit(int(declared) if declared.isdigit() else 0)
            except HTTPException as exc:
                response = JSONResponse(
                    status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers
                )
                await response(scope, receive, send)
                return
            await self.app(scope, body.receive, send)
        finally:
            body.release()


class _IncomingBody:
    """The body of one request: how large it may be, and how much of it has arrived."""

    def __init__(self, guard: BodyGuardMiddleware, scope, receive) -> None:
        self.guard = guard
        self.scope = scope
        self._receive = receive
        self.request = Request(scope)
        self.multipart = _is_multipart(self.request)
        self.public_limit = registry.public_upload_limit(scope["path"]) if self.multipart else None
        self.limit = self.public_limit or BODY_BYTES
        self.large = LARGE_UPLOAD_BYTES if self.multipart else LARGE_BODY_BYTES
        self.client = f"ip:{client_rate_key(rate_limit.get_client_ip(self.request))}"
        self.user: dict | None = None
        self.checked_user = False
        self.staff = False
        self.slot: str | None = None
        self.held = 0
        self.holder = ""
        self.received = 0
        self.waited = 0.0
        self.complete = False

    async def _raise_limit_for_user(self) -> None:
        """Someone signed in may send more. Asked once, and only when it matters."""
        self.checked_user = True
        if not tenancy.has_city():
            return
        try:
            self.user = await run_in_threadpool(auth_sessions.current_user, self.request)
        except PoolTimeout as exc:
            raise HTTPException(status_code=503, detail=BUSY, headers={"Retry-After": "10"}) from exc
        except Refusal as exc:
            # The app's handler of refusals does not reach a middleware, and FastAPI lets only this kind pass while it reads a body.
            raise HTTPException(status_code=exc.status_code, detail=exc.detail, headers=exc.headers) from exc
        if not self.user:
            return
        self.staff = _is_staff(self.user)
        self.limit = max(self.limit, self.guard._signed_in_limit(self.scope, self.user, self.multipart))
        if self.user.get("id"):
            self.client = f"user:{tenancy.get_current_tenant_slug()}:{self.user['id']}"

    async def admit(self, size: int) -> None:
        """Raise unless a body of `size` bytes is allowed; called again as an unsized body grows."""
        if size > min(self.limit, self.large) and not self.checked_user:
            await self._raise_limit_for_user()
        if size > self.limit:
            if self.multipart and not self.user and not self.public_limit:
                raise HTTPException(status_code=401, detail="Not authenticated")
            raise HTTPException(
                status_code=413, detail="File is too large" if self.public_limit else "The request is too large"
            )
        if size > self.large and self.slot is None:
            self.guard._take_slot(self.client, self.staff)
            self.slot = self.client
            self._release_memory()
        elif self.multipart and self.slot is None and size > max(self.held, BODY_BYTES):
            self.holder = self.holder or self.client
            self.guard._take_memory(self.holder, self.staff, size - self.held)
            self.held = size

    def _release_memory(self) -> None:
        if self.held:
            self.guard._release_memory(self.holder, self.held)
            self.held = 0

    async def receive(self):
        if self.complete:  # What is left to wait for is the visitor leaving.
            return await self._receive()
        allowed = TRANSFER_GRACE_SECONDS + self.received / MIN_BYTES_PER_SECOND - self.waited
        started = time.monotonic()
        try:
            with anyio.fail_after(max(allowed, 0) if self.slot is not None or self.held else None):
                message = await self._receive()
        except TimeoutError as exc:
            raise HTTPException(
                status_code=408, detail="The upload was too slow. Please try again on a faster connection.",
                headers={"Connection": "close"},
            ) from exc
        self.waited += time.monotonic() - started
        self.complete = not message.get("more_body", False)
        if message["type"] == "http.request":
            self.received += len(message.get("body") or b"")
            await self.admit(self.received)
        return message

    def release(self) -> None:
        self._release_memory()
        if self.slot is not None:
            self.guard._release_slot(self.slot, self.staff)
