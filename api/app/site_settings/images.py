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

"""The city logo and the home page banner."""
import io
import uuid

from fastapi import HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from PIL import Image as PILImage

from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..images import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, strip_image_metadata
from ..db import pool
from ..storage import (
    StoredFileResponse, document_bucket, document_storage, open_stored_file, read_upload_limited, remove_storage_objects,
    staged_object,
)
from ..tenancy import tenant_object_key
from .queries import load_site_settings

PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

MAX_LOGO_BYTES = 5 * 1024 * 1024
_LOGO_MEDIA = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


def _image_format(raw: bytes) -> str:
    """What kind of picture the upload really is."""
    try:
        with PILImage.open(io.BytesIO(raw)) as im:
            fmt = (im.format or "").upper()
            w, h = im.size
            if (
                w <= 0
                or h <= 0
                or w > MAX_IMAGE_DIMENSION
                or h > MAX_IMAGE_DIMENSION
                or (w * h) > MAX_IMAGE_PIXELS
            ):
                raise HTTPException(status_code=400, detail="Image dimensions exceed maximum allowed size")
            im.verify()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Uploaded file is not a valid image") from exc
    return fmt


def _without_metadata(raw: bytes, ext: str) -> bytes:
    try:
        return strip_image_metadata(raw, ext, strict=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _as_png(raw: bytes) -> bytes:
    try:
        with PILImage.open(io.BytesIO(raw)) as im:
            if getattr(im, "is_animated", False):
                raise HTTPException(status_code=400, detail="Animated images are not permitted")
            buf = io.BytesIO()
            im.convert("RGBA").save(buf, format="PNG")
            return buf.getvalue()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid or unsupported image file") from exc


def _logo_file(raw: bytes) -> tuple[bytes, str, str]:
    """What to store for an uploaded logo: the bytes, extension and content type. PDFs take only PNG and JPEG."""
    fmt = _image_format(raw)
    if fmt == "JPEG":
        return _without_metadata(raw, "jpg"), "jpg", "image/jpeg"
    if fmt == "PNG":
        return _without_metadata(raw, "png"), "png", "image/png"
    if fmt in ("GIF", "WEBP", "BMP", "TIFF"):
        return _as_png(raw), "png", "image/png"
    raise HTTPException(status_code=400, detail="Unsupported image format; use PNG or JPEG")


def _hero_file(raw: bytes) -> tuple[bytes, str, str]:
    """What to store for an uploaded banner: the bytes, extension and content type."""
    fmt = _image_format(raw)
    if fmt in ("JPEG", "PNG", "WEBP"):
        ext = "jpg" if fmt == "JPEG" else fmt.lower()
        content_type = "image/jpeg" if fmt == "JPEG" else f"image/{ext}"
        return _without_metadata(raw, ext), ext, content_type
    if fmt in ("GIF", "BMP", "TIFF"):
        return _as_png(raw), "png", "image/png"
    raise HTTPException(status_code=400, detail="Unsupported image format; use WebP, PNG, or JPEG")


def _store_logo(out_bytes: bytes, ext: str, content_type: str, user: dict) -> dict:
    new_key = tenant_object_key(f"preferences/city_logo_{uuid.uuid4().hex[:12]}.{ext}")
    with staged_object(  # noqa: SIM117
        document_storage(),
        document_bucket(),
        new_key,
        io.BytesIO(out_bytes),
        length=len(out_bytes),
        content_type=content_type,
    ):
        with pool.connection() as conn, conn.transaction():
            old_row = conn.execute(
                "SELECT city_logo_key FROM site_settings WHERE id = 1 FOR UPDATE"
            ).fetchone()
            old_key = old_row["city_logo_key"] if old_row else ""
            conn.execute(
                "UPDATE site_settings SET city_logo_key = %s, updated_at = now() WHERE id = 1",
                (new_key,),
            )
            actor = user.get("username", "") if isinstance(user, dict) else ""
            if actor:
                record_audit(
                    actor,
                    "branding.logo_upload",
                    "preferences",
                    "1",
                    "Uploaded city logo",
                    conn=conn,
                )
            prefs = load_site_settings(conn)

    if old_key and old_key != new_key:
        remove_storage_objects([old_key])
    return prefs


async def upload_preferences_logo(file: UploadFile, _: dict):
    require_not_demo_mode("Uploading city logo")
    raw = await read_upload_limited(file, MAX_LOGO_BYTES, "5 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded logo file is empty")
    return await run_in_threadpool(lambda: _store_logo(*_logo_file(raw), _))


def get_preferences_logo():
    with pool.connection() as conn:
        prefs = load_site_settings(conn)
    key = prefs.get("city_logo_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No city logo configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    media_type = _LOGO_MEDIA.get(ext, "image/png")

    try:
        stored = open_stored_file(key, 10 * 1024 * 1024, missing="City logo file not found", too_large="City logo exceeds size limit")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="City logo file not found") from exc

    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


def delete_preferences_logo(user: dict):
    require_not_demo_mode("Deleting city logo")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT city_logo_key FROM site_settings WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row["city_logo_key"] if old_row else ""
        conn.execute(
            "UPDATE site_settings SET city_logo_key = '', updated_at = now() WHERE id = 1"
        )
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "branding.logo_delete",
                "preferences",
                "1",
                "Deleted city logo",
                conn=conn,
            )
        prefs = load_site_settings(conn)

    remove_storage_objects([old_key] if old_key else [])
    return prefs


_HERO_MEDIA = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


def _store_hero(out_bytes: bytes, ext: str, content_type: str, user: dict) -> dict:
    new_key = tenant_object_key(f"preferences/hero_banner_{uuid.uuid4().hex[:12]}.{ext}")
    with staged_object(  # noqa: SIM117
        document_storage(),
        document_bucket(),
        new_key,
        io.BytesIO(out_bytes),
        length=len(out_bytes),
        content_type=content_type,
    ):
        with pool.connection() as conn, conn.transaction():
            old_row = conn.execute(
                "SELECT hero_image_key FROM site_settings WHERE id = 1 FOR UPDATE"
            ).fetchone()
            old_key = old_row["hero_image_key"] if old_row else ""
            conn.execute(
                "UPDATE site_settings SET hero_image_key = %s, updated_at = now() WHERE id = 1",
                (new_key,),
            )
            actor = user.get("username", "") if isinstance(user, dict) else ""
            if actor:
                record_audit(
                    actor,
                    "branding.hero_upload",
                    "preferences",
                    "1",
                    "Uploaded hero banner",
                    conn=conn,
                )
            prefs = load_site_settings(conn)

    if old_key and old_key != new_key:
        remove_storage_objects([old_key])
    return prefs


async def upload_preferences_hero(
    file: UploadFile,
    _: dict,
):
    require_not_demo_mode("Uploading hero banner")
    raw = await read_upload_limited(file, 10 * 1024 * 1024, "10 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded hero image file is empty")
    return await run_in_threadpool(lambda: _store_hero(*_hero_file(raw), _))


def get_preferences_hero():
    with pool.connection() as conn:
        prefs = load_site_settings(conn)
    key = prefs.get("hero_image_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No hero banner configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "webp"
    media_type = _HERO_MEDIA.get(ext, "image/webp")

    try:
        stored = open_stored_file(key, 10 * 1024 * 1024, missing="Hero banner file not found", too_large="Hero banner exceeds size limit")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Hero banner file not found") from exc

    return StoredFileResponse(
        stored,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


def delete_preferences_hero(user: dict):
    require_not_demo_mode("Deleting hero banner")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT hero_image_key FROM site_settings WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row["hero_image_key"] if old_row else ""
        conn.execute(
            "UPDATE site_settings SET hero_image_key = '', updated_at = now() WHERE id = 1"
        )
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "branding.hero_delete",
                "preferences",
                "1",
                "Deleted hero banner",
                conn=conn,
            )
        prefs = load_site_settings(conn)

    remove_storage_objects([old_key] if old_key else [])
    return prefs
