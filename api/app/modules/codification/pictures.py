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

"""Pictures in the text of code sections: storing and reading them, their descriptions, and drawing them in a PDF."""
from __future__ import annotations

import base64
import io
import logging
import re
import uuid

from fastapi import HTTPException

from ...audit import record_audit
from ...images import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, detect_safe_image_type, strip_image_metadata
from ...db import pool
from ...pdf.ua import NO_DESCRIPTION_ALT, esc, is_placeholder_alt
from ...storage import StoredFile, document_bucket, document_storage, open_stored_file, staged_object
from ...tenancy import tenant_object_key
from . import queries

logger = logging.getLogger(__name__)

MAX_PICTURE_BYTES = 10 * 1024 * 1024
MEDIA_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "gif": "image/gif",
    "webp": "image/webp",
}
_FILE_NAME_RE = re.compile(r"^[a-f0-9]{12}\.(png|jpg|gif|webp)$")
_URL_RE = re.compile(r"^/api/codification/images/(\d+)/([a-f0-9]{12}\.(?:png|jpg|gif|webp))$")
# Neither part holds "[", so that a text full of them does not take a time that grows with its square.
_MD_IMAGE_RE = re.compile(r"!\[([^\[\]]*)\]\(([^)\s\[]+)\)")


def neutralise_placeholder_alts(body: str | None) -> str:
    """Never publish alt text such as "alternative text" or a file name as if it described a picture."""
    return _MD_IMAGE_RE.sub(
        lambda m: f"![{NO_DESCRIPTION_ALT}]({m.group(2)})" if is_placeholder_alt(m.group(1)) else m.group(0),
        body or "",
    )


def image_alt_warnings(body: str | None) -> list[str]:
    bad = [m.group(1).strip() for m in _MD_IMAGE_RE.finditer(body or "") if is_placeholder_alt(m.group(1))]
    if not bad:
        return []
    shown = ", ".join(f'"{alt}"' if alt else "(empty)" for alt in bad[:5])
    return [f"{len(bad)} image(s) need a real description of what they show. Current text: {shown}"]


def _read_storage_limited(obj, max_bytes: int) -> bytes:
    """Read a MinIO/S3 object up to max_bytes while guaranteeing connection release."""
    try:
        data = obj.read(max_bytes + 1)
    finally:
        obj.close()
        obj.release_conn()
    if len(data) > max_bytes:
        raise ValueError("Stored object exceeds size limit")
    return data


def _object_key(section_id: int | str, filename: str) -> str:
    return tenant_object_key(f"codification/images/{section_id}/{filename}")


def file_extension(filename: str) -> str | None:
    """The type of a stored picture, or None when no picture could have this name."""
    match = _FILE_NAME_RE.match(filename or "")
    return match.group(1) if match else None


def read_picture(section_id: int | str, filename: str) -> bytes:
    """The stored picture. Raises when it cannot be read or is too big."""
    return _read_storage_limited(document_storage().get_object(document_bucket(), _object_key(section_id, filename)), MAX_PICTURE_BYTES)


def open_picture(section_id: int | str, filename: str) -> StoredFile:
    """The stored picture, to send. Raises when it cannot be read or is too big."""
    return open_stored_file(_object_key(section_id, filename), MAX_PICTURE_BYTES, missing="Image not found")


def _as_png(data: bytes) -> bytes | None:
    """The picture as a PNG, or None when it is too big to draw."""
    # Imported here: slow to load.
    from PIL import Image as PILImage

    PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    with PILImage.open(io.BytesIO(data)) as im:
        w, h = im.size
        if w <= 0 or h <= 0 or w > MAX_IMAGE_DIMENSION or h > MAX_IMAGE_DIMENSION or (w * h) > MAX_IMAGE_PIXELS:
            return None
        out = io.BytesIO()
        im.convert("RGBA").save(out, format="PNG")
        return out.getvalue()


def picture_html(url: str, alt_text: str) -> str | None:
    """A stored picture as part of a PDF's HTML, or None when it cannot be drawn."""
    match = _URL_RE.match(url)
    if not match:
        return None
    try:
        data = read_picture(match.group(1), match.group(2))
        png = _as_png(data) if data else None
        if png is None:
            return None
        b64 = base64.b64encode(png).decode("ascii")
        alt = esc(NO_DESCRIPTION_ALT if is_placeholder_alt(alt_text) else alt_text)
        return f'<figure style="text-align:center;margin:8pt 0;"><img src="data:image/png;base64,{b64}" alt="{alt}" style="max-width:6.2in;max-height:5.5in;" /></figure>'
    except Exception:
        logger.warning("Could not place a picture in the PDF", exc_info=True)
        return None


def store_picture(section_id: int, data: bytes, user: dict) -> dict:
    """Keep a picture for this section, without its metadata, and record it."""
    with pool.connection() as conn:
        if not queries.section_exists(conn, section_id):
            raise HTTPException(status_code=404, detail="Section not found")
    detected = detect_safe_image_type(data)
    if not detected:
        raise HTTPException(status_code=400, detail="Unsupported image format. Upload PNG, JPEG, GIF, or WEBP.")
    ext, mime = detected
    try:
        cleaned = strip_image_metadata(data, ext, strict=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    filename = f"{uuid.uuid4().hex[:12]}.{ext}"
    key = _object_key(section_id, filename)
    with (
        staged_object(document_storage(), document_bucket(), key, io.BytesIO(cleaned), length=len(cleaned), content_type=mime),
        pool.connection() as conn,
        conn.transaction(),
    ):
        if not queries.section_exists(conn, section_id, for_share=True):
            raise HTTPException(status_code=404, detail="Section not found")
        record_audit(user["username"], "codification.section_image_uploaded", "code_sections", section_id, f"Uploaded image {filename} for section #{section_id}", conn=conn)
    return {
        "url": f"/api/codification/images/{section_id}/{filename}",
        "filename": filename,
        "content_type": mime,
    }


def collect_section_image_keys(section_ids: list[int]) -> list[str]:
    """List inline image object keys stored under codification/images/{section_id}/."""
    if not section_ids:
        return []
    client = document_storage()
    bucket = document_bucket()
    out: list[str] = []
    for sid in section_ids:
        try:
            for obj in client.list_objects(bucket, prefix=tenant_object_key(f"codification/images/{sid}/"), recursive=True):
                key = getattr(obj, "object_name", "")
                if key:
                    out.append(key)
        except Exception:
            logger.warning("Failed listing codification images for section %s", sid, exc_info=True)
    return out
