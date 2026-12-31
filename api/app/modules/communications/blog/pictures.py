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

"""The picture of a blog category or post."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import io
import os
import re
from typing import NamedTuple
import uuid

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from ....saving.ask_first import ask_to_delete, ask_to_replace
from . import queries
from .helpers import row_to_category, row_to_post
from ....audit import record_audit
from ....registry.file_use import remove_unused_files
from ....db import pool
from ....storage.images import clean_picture
from ....db.rows import Conn, require_row
from ....storage import WEB_PICTURE, document_bucket, document_storage, read_upload, staged_object
from ....tenancy import tenant_object_key

_SAFE_FILE_RE = re.compile(r"[^A-Za-z0-9._-]+")


class Picture(NamedTuple):
    key: str
    filename: str
    media_type: str
    data: bytes


async def read_picture(file: UploadFile, prefix: str) -> Picture:
    """An uploaded picture without its metadata, and where to store it."""
    raw = await read_upload(file, WEB_PICTURE)
    ext, media_type, data = await run_in_threadpool(clean_picture, raw)
    filename = _SAFE_FILE_RE.sub("_", os.path.basename(file.filename or f"image.{ext}")) or f"image.{ext}"
    return Picture(tenant_object_key(f"{prefix}/{uuid.uuid4().hex[:12]}-{filename}"), filename, media_type, data)


@contextmanager
def _stored(picture: Picture) -> Iterator[Conn]:
    """A transaction with the picture in storage. The file is removed again if the transaction fails."""
    with (
        staged_object(
            document_storage(), document_bucket(), picture.key, io.BytesIO(picture.data),
            length=len(picture.data), content_type=picture.media_type,
        ),
        pool.connection() as conn,
        conn.transaction(),
    ):
        yield conn


def require_category(category_id: int) -> None:
    with pool.connection() as conn:
        if not queries.category_exists(conn, category_id):
            raise HTTPException(status_code=404, detail="Blog category not found")


def set_category_picture(category_id: int, picture: Picture, actor: str) -> dict:
    with _stored(picture) as conn:
        locked = queries.lock_category(conn, category_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Blog category not found")
        ask_to_replace(locked["image_filename"] if locked["image_key"] else "", picture.filename)
        changes = {"image_key": picture.key, "image_filename": picture.filename}
        row = require_row(queries.update_category(conn, category_id, changes))
        record_audit(actor, "blog.category_image", "blog_categories", category_id, f"Uploaded {picture.filename} to category #{category_id}", conn=conn)
    if locked["image_key"]:
        remove_unused_files([locked["image_key"]])
    return row_to_category(row)


def remove_category_picture(category_id: int, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        locked = queries.lock_category(conn, category_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Blog category not found")
        if locked["image_key"]:
            ask_to_delete(f"the picture {locked['image_filename']}")
        row = require_row(queries.update_category(conn, category_id, {"image_key": "", "image_filename": ""}))
        record_audit(actor, "blog.category_image_delete", "blog_categories", category_id, f"Removed image from category #{category_id}", conn=conn)
    if locked["image_key"]:
        remove_unused_files([locked["image_key"]])
    return row_to_category(row)


def require_post(post_id: int) -> None:
    with pool.connection() as conn:
        if not queries.post_exists(conn, post_id):
            raise HTTPException(status_code=404, detail="Blog post not found")


def set_post_picture(post_id: int, picture: Picture, alt: str | None, decorative: bool | None, actor: str) -> dict:
    changes: dict = {"image_key": picture.key, "image_filename": picture.filename}
    with _stored(picture) as conn:
        locked = queries.lock_post(conn, post_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Blog post not found")
        old_key = locked["image_key"]
        ask_to_replace(locked["image_filename"] if old_key else "", picture.filename)
        if alt is not None or decorative is not None:
            changes |= {"image_alt": (alt or "").strip(), "image_decorative": bool(decorative)}
        elif old_key:
            # A replaced picture needs a new description; a first one keeps what was just saved.
            changes |= {"image_alt": "", "image_decorative": False}
        queries.update_post(conn, post_id, changes)
        row = queries.post(conn, post_id)
        record_audit(actor, "blog.post_image", "blog_posts", post_id, f"Uploaded {picture.filename} to blog post #{post_id}", conn=conn)
    if old_key:
        remove_unused_files([old_key])
    return row_to_post(row)


def remove_post_picture(post_id: int, actor: str) -> dict:
    with pool.connection() as conn, conn.transaction():
        locked = queries.lock_post(conn, post_id)
        if not locked:
            raise HTTPException(status_code=404, detail="Blog post not found")
        if locked["image_key"]:
            ask_to_delete(f"the picture {locked['image_filename']}")
        queries.update_post(conn, post_id, {"image_key": "", "image_filename": "", "image_alt": "", "image_decorative": False})
        row = queries.post(conn, post_id)
        record_audit(actor, "blog.post_image_delete", "blog_posts", post_id, f"Removed image from blog post #{post_id}", conn=conn)
    if locked["image_key"]:
        remove_unused_files([locked["image_key"]])
    return row_to_post(row)
