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
from fastapi.responses import Response
from PIL import Image as PILImage

from .. import storage
from ..audit import record_audit
from ..auth.config import require_not_demo_mode
from ..blog_utils import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, strip_image_metadata
from ..db import pool
from ..storage import document_bucket, document_storage, read_upload_limited, remove_storage_objects, staged_object
from ..tenancy import tenant_object_key
from .queries import load_site_settings

PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS

MAX_LOGO_BYTES = 5 * 1024 * 1024
_LOGO_MEDIA = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


async def upload_preferences_logo(file: UploadFile, _: dict):  # noqa: C901, PLR0915
    require_not_demo_mode("Uploading city logo")
    raw = await read_upload_limited(file, MAX_LOGO_BYTES, "5 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded logo file is empty")

    def _process_and_store_logo() -> dict:  # noqa: C901, PLR0912, PLR0915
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

        if fmt == "JPEG":
            ext = "jpg"
            content_type = "image/jpeg"
            try:
                out_bytes = strip_image_metadata(raw, ext, strict=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        elif fmt == "PNG":
            ext = "png"
            content_type = "image/png"
            try:
                out_bytes = strip_image_metadata(raw, ext, strict=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        elif fmt in ("GIF", "WEBP", "BMP", "TIFF"):
            try:
                with PILImage.open(io.BytesIO(raw)) as im:
                    if getattr(im, "is_animated", False):
                        raise HTTPException(status_code=400, detail="Animated images are not permitted")
                    buf = io.BytesIO()
                    im.convert("RGBA").save(buf, format="PNG")
                    out_bytes = buf.getvalue()
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=400, detail="Invalid or unsupported image file") from exc
            ext = "png"
            content_type = "image/png"
        else:
            raise HTTPException(status_code=400, detail="Unsupported image format; use PNG or JPEG")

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
                    "SELECT city_logo_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
                ).fetchone()
                old_key = old_row["city_logo_key"] if old_row else ""
                conn.execute(
                    "UPDATE agenda_preferences SET city_logo_key = %s, updated_at = now() WHERE id = 1",
                    (new_key,),
                )
                actor = _.get("username", "") if isinstance(_, dict) else ""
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

    return await run_in_threadpool(_process_and_store_logo)


def get_preferences_logo():
    with pool.connection() as conn:
        prefs = load_site_settings(conn)
    key = prefs.get("city_logo_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No city logo configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    media_type = _LOGO_MEDIA.get(ext, "image/png")

    try:
        obj = document_storage().get_object(document_bucket(), key)
        try:
            data = storage.read_object_limited(obj, 10 * 1024 * 1024, detail="City logo exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="City logo file not found") from exc

    return Response(
        content=data,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


def delete_preferences_logo(user: dict):
    require_not_demo_mode("Deleting city logo")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT city_logo_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row["city_logo_key"] if old_row else ""
        conn.execute(
            "UPDATE agenda_preferences SET city_logo_key = '', updated_at = now() WHERE id = 1"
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


async def upload_preferences_hero(  # noqa: C901, PLR0915
    file: UploadFile,
    _: dict,
):
    require_not_demo_mode("Uploading hero banner")
    raw = await read_upload_limited(file, 10 * 1024 * 1024, "10 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded hero image file is empty")

    def _process_and_store_hero() -> dict:  # noqa: C901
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

        if fmt in ("JPEG", "PNG", "WEBP"):
            ext = "jpg" if fmt == "JPEG" else fmt.lower()
            content_type = "image/jpeg" if fmt == "JPEG" else f"image/{ext}"
            try:
                out_bytes = strip_image_metadata(raw, ext, strict=True)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        elif fmt in ("GIF", "BMP", "TIFF"):
            try:
                with PILImage.open(io.BytesIO(raw)) as im:
                    if getattr(im, "is_animated", False):
                        raise HTTPException(status_code=400, detail="Animated images are not permitted")
                    buf = io.BytesIO()
                    im.convert("RGBA").save(buf, format="PNG")
                    out_bytes = buf.getvalue()
            except HTTPException:
                raise
            except Exception as exc:
                raise HTTPException(status_code=400, detail="Invalid or unsupported image file") from exc
            ext, content_type = "png", "image/png"
        else:
            raise HTTPException(status_code=400, detail="Unsupported image format; use WebP, PNG, or JPEG")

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
                    "SELECT hero_image_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
                ).fetchone()
                old_key = old_row["hero_image_key"] if old_row else ""
                conn.execute(
                    "UPDATE agenda_preferences SET hero_image_key = %s, updated_at = now() WHERE id = 1",
                    (new_key,),
                )
                actor = _.get("username", "") if isinstance(_, dict) else ""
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

    return await run_in_threadpool(_process_and_store_hero)


def get_preferences_hero():
    with pool.connection() as conn:
        prefs = load_site_settings(conn)
    key = prefs.get("hero_image_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No hero banner configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "webp"
    media_type = _HERO_MEDIA.get(ext, "image/webp")

    try:
        obj = document_storage().get_object(document_bucket(), key)
        try:
            data = storage.read_object_limited(obj, 10 * 1024 * 1024, detail="Hero banner exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=404, detail="Hero banner file not found") from exc

    return Response(
        content=data,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


def delete_preferences_hero(user: dict):
    require_not_demo_mode("Deleting hero banner")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT hero_image_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row["hero_image_key"] if old_row else ""
        conn.execute(
            "UPDATE agenda_preferences SET hero_image_key = '', updated_at = now() WHERE id = 1"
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
