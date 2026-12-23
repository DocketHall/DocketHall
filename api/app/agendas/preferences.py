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

"""Staff agenda management and supporting document object storage."""
"""Agenda preferences, branding, logos, and templates routes."""
import io
import urllib.parse
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from PIL import Image as PILImage
from psycopg import sql
from psycopg.types.json import Jsonb

from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..env import is_managed_hosting
from ..auth.sessions import require_permission
from ..blog_utils import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, strip_image_metadata

PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
from ..civic_time import city_timezone, is_valid_timezone
from ..db import pool
from ..storage import staged_object
from ..tenancy import tenant_object_key
from .helpers import DEFAULT_THEME_COLORS, load_preferences, validate_hex_color, get_staff_user
from .models import (
    AgendaPreferencesIn,
    DocTemplateIn,
    DocTemplatePatch,
    GeneralPreferencesIn,
)
from .schema import (
    MAX_LOGO_BYTES,
    document_bucket,
    read_upload_limited,
    remove_storage_objects,
    document_storage,
)
from .. import storage

router = APIRouter()

@router.get("/preferences")
def get_preferences(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return load_preferences(conn)


def get_preferences_branding():
    with pool.connection() as conn:
        prefs = _general_preferences(conn)
    return {
        "city_title": prefs.get("city_title", ""),
        "city_timezone": prefs["city_timezone"],
        "city_timezone_effective": prefs["city_timezone_effective"],
        "has_city_logo": bool(prefs.get("has_city_logo", False)),
        "has_hero_image": bool(prefs.get("has_hero_image", False)),
        "alert_enabled": bool(prefs.get("alert_enabled", False)),
        "alert_level": prefs.get("alert_level", "danger"),
        "alert_title": prefs.get("alert_title", ""),
        "alert_message": prefs.get("alert_message", ""),
        "alert_link_url": prefs.get("alert_link_url", ""),
        "alert_link_label": prefs.get("alert_link_label", ""),
        "footer_text": prefs.get("footer_text", ""),
        "footer_important_numbers": prefs.get("footer_important_numbers", ""),
        "city_website_url": prefs.get("city_website_url", ""),
        "city_website_label": prefs.get("city_website_label", ""),
        "directory_url": prefs.get("directory_url", ""),
        "directory_label": prefs.get("directory_label", ""),
        "home_heading": prefs.get("home_heading", ""),
        "home_intro_body": prefs.get("home_intro_body", ""),
        "home_blog_enabled": bool(prefs.get("home_blog_enabled", True)),
        "home_blog_count": int(prefs.get("home_blog_count", 3)),
        "home_blog_style": prefs.get("home_blog_style", "cards"),
        "home_blog_position": prefs.get("home_blog_position", "below_services"),
        "home_blog_heading": prefs.get("home_blog_heading", ""),
        "home_hidden_cards": list(prefs.get("home_hidden_cards") or []),
        "demo_mode": is_demo_mode(),
        "managed_hosting": is_managed_hosting(),
        "theme_primary": prefs.get("theme_primary", DEFAULT_THEME_COLORS["theme_primary"]),
        "theme_secondary": prefs.get("theme_secondary", DEFAULT_THEME_COLORS["theme_secondary"]),
        "theme_tint": prefs.get("theme_tint", DEFAULT_THEME_COLORS["theme_tint"]),
        "theme_bg": prefs.get("theme_bg", DEFAULT_THEME_COLORS["theme_bg"]),
        "theme_surface": prefs.get("theme_surface", DEFAULT_THEME_COLORS["theme_surface"]),
        "theme_header_bg": prefs.get("theme_header_bg", DEFAULT_THEME_COLORS["theme_header_bg"]),
        "theme_footer_bg": prefs.get("theme_footer_bg", ""),
    }


def _validate_optional_http_url(url: str, field_label: str) -> str:
    if any(ord(c) < 32 or c == "\x7f" for c in url) or "\\" in url or "%5c" in url.lower():
        raise HTTPException(status_code=400, detail=f"{field_label} contains invalid characters")
    clean = url.strip()
    if not clean:
        return ""
    if len(clean) > 500 or any(c.isspace() for c in clean):
        raise HTTPException(status_code=400, detail=f"{field_label} must be a valid http:// or https:// URL")
    parsed = urllib.parse.urlsplit(clean)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        raise HTTPException(status_code=400, detail=f"{field_label} must start with http:// or https://")
    return clean


def _general_preferences(conn) -> dict:
    row = conn.execute("SELECT city_timezone FROM agenda_preferences WHERE id = 1").fetchone()
    return {
        **load_preferences(conn),
        "city_timezone": (row["city_timezone"] if row else "") or "",
        # What dates and deadlines use now, including the default when none is chosen.
        "city_timezone_effective": city_timezone(conn).key,
    }


def _clean_timezone(value: str) -> str:
    clean = (value or "").strip()
    if clean and not is_valid_timezone(clean):
        raise HTTPException(status_code=400, detail="Time zone must be a name such as America/Chicago")
    return clean


_GENERAL_TEXT_FIELDS = (
    "city_title", "alert_title", "alert_message", "alert_link_label", "footer_text", "footer_important_numbers",
    "city_website_label", "directory_label", "home_heading", "home_intro_body", "home_blog_heading",
)
_GENERAL_URL_FIELDS = {
    "alert_link_url": "Alert link URL",
    "city_website_url": "Main city website URL",
    "directory_url": "Contact / Directory URL",
}
_GENERAL_COLOR_FIELDS = {
    "theme_primary": "Primary color",
    "theme_secondary": "Secondary color",
    "theme_tint": "Highlight tint color",
    "theme_bg": "Page background color",
    "theme_surface": "Card & sidebar color",
    "theme_header_bg": "Header background color",
    "theme_footer_bg": "Footer background color",
}


def _general_preference_updates(body: GeneralPreferencesIn) -> dict:
    """Validated column values for the fields that were sent; omitted or null fields are left out."""
    sent = {f: getattr(body, f) for f in body.model_fields_set if getattr(body, f) is not None}
    out: dict = {}
    for field, value in sent.items():
        if field in _GENERAL_TEXT_FIELDS:
            out[field] = value.strip()
        elif field in _GENERAL_URL_FIELDS:
            out[field] = _validate_optional_http_url(value, _GENERAL_URL_FIELDS[field])
        elif field in _GENERAL_COLOR_FIELDS:
            out[field] = validate_hex_color(value, DEFAULT_THEME_COLORS[field], _GENERAL_COLOR_FIELDS[field])
        elif field == "city_timezone":
            out[field] = _clean_timezone(value)
        elif field == "home_hidden_cards":
            out[field] = Jsonb([c.strip().lower() for c in value if c and c.strip()])
        elif field == "home_blog_count":
            if not 1 <= int(value) <= 20:
                raise HTTPException(status_code=400, detail="Main page blog entry count must be between 1 and 20")
            out[field] = int(value)
        else:
            out[field] = value
    return out


def _save_preference_columns(conn, updates: dict) -> None:
    """Write only the named columns. Keys come from the request models, never from raw input."""
    conn.execute("INSERT INTO agenda_preferences (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    if updates:
        assignments = sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(col)) for col in updates)
        conn.execute(
            sql.SQL("UPDATE agenda_preferences SET {}, updated_at = now() WHERE id = 1").format(assignments),
            tuple(updates.values()),
        )


def update_general_preferences(body: GeneralPreferencesIn, user: dict):
    """Change only the settings that were sent, so one form never resets another's (such as an active alert)."""
    require_not_demo_mode("Updating site branding and general preferences")
    updates = _general_preference_updates(body)
    with pool.connection() as conn:
        _save_preference_columns(conn, updates)
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "branding.preferences_update",
                "preferences",
                "1",
                f"Updated site branding and general preferences ({', '.join(sorted(updates)) or 'no changes'})",
                conn=conn,
            )
        return _general_preferences(conn)


def update_home_text(
    home_heading: str | None = None,
    home_intro_body: str | None = None,
    *,
    home_blog_enabled: bool | None = None,
    home_blog_count: int | None = None,
    home_blog_style: str | None = None,
    home_blog_position: str | None = None,
    home_blog_heading: str | None = None,
    actor: str = "",
) -> dict:
    """Update custom portal welcome text and/or main-page blog feed display preferences."""
    require_not_demo_mode("Updating portal home text")
    if home_blog_count is not None and not (1 <= int(home_blog_count) <= 20):
        raise HTTPException(status_code=400, detail="Main page blog entry count must be between 1 and 20")
    clean_heading = home_heading.strip() if home_heading is not None else None
    clean_intro = home_intro_body.strip() if home_intro_body is not None else None
    clean_blog_heading = home_blog_heading.strip() if home_blog_heading is not None else None
    count_val = int(home_blog_count) if home_blog_count is not None else None
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO agenda_preferences "
            "(id, home_heading, home_intro_body, home_blog_enabled, home_blog_count, "
            " home_blog_style, home_blog_position, home_blog_heading, updated_at) "
            "VALUES (1, COALESCE(%s, ''), COALESCE(%s, ''), COALESCE(%s, TRUE), COALESCE(%s, 3), "
            "        COALESCE(%s, 'cards'), COALESCE(%s, 'below_services'), COALESCE(%s, ''), now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "home_heading = COALESCE(%s, agenda_preferences.home_heading), "
            "home_intro_body = COALESCE(%s, agenda_preferences.home_intro_body), "
            "home_blog_enabled = COALESCE(%s, agenda_preferences.home_blog_enabled), "
            "home_blog_count = COALESCE(%s, agenda_preferences.home_blog_count), "
            "home_blog_style = COALESCE(%s, agenda_preferences.home_blog_style), "
            "home_blog_position = COALESCE(%s, agenda_preferences.home_blog_position), "
            "home_blog_heading = COALESCE(%s, agenda_preferences.home_blog_heading), "
            "updated_at = now()",
            (
                clean_heading,
                clean_intro,
                home_blog_enabled,
                count_val,
                home_blog_style,
                home_blog_position,
                clean_blog_heading,
                clean_heading,
                clean_intro,
                home_blog_enabled,
                count_val,
                home_blog_style,
                home_blog_position,
                clean_blog_heading,
            ),
        )
        if actor:
            record_audit(
                actor,
                "branding.home_text_update",
                "preferences",
                "1",
                "Updated portal home text and blog settings",
                conn=conn,
            )
    return get_preferences_branding()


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
                prefs = load_preferences(conn)

        if old_key and old_key != new_key:
            remove_storage_objects([old_key])
        return prefs

    return await run_in_threadpool(_process_and_store_logo)


def get_preferences_logo():
    with pool.connection() as conn:
        prefs = load_preferences(conn)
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
        prefs = load_preferences(conn)

    remove_storage_objects([old_key] if old_key else [])
    return prefs


_HERO_MEDIA = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


async def upload_preferences_hero(  # noqa: C901, PLR0915
    file: UploadFile = File(...),
    _: dict = Depends(require_permission("settings.manage")),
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
                prefs = load_preferences(conn)

        if old_key and old_key != new_key:
            remove_storage_objects([old_key])
        return prefs

    return await run_in_threadpool(_process_and_store_hero)


def get_preferences_hero():
    with pool.connection() as conn:
        prefs = load_preferences(conn)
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


def delete_preferences_hero(user: dict = Depends(require_permission("settings.manage"))):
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
        prefs = load_preferences(conn)

    remove_storage_objects([old_key] if old_key else [])
    return prefs


@router.put("/preferences")
def update_preferences(body: AgendaPreferencesIn, user: dict = Depends(get_staff_user)):  # noqa: C901, PLR0912
    """Change only the agenda settings that were sent."""
    require_not_demo_mode("Updating agenda preferences")
    updates: dict = {}
    seen_cat: set[str] = set()
    for field in body.model_fields_set:
        value = getattr(body, field)
        if field in ("bodies", "sections"):
            names = list(dict.fromkeys(v.strip() for v in value if v.strip()))
            if field == "bodies" and not names:
                raise HTTPException(status_code=400, detail="At least one governing body is required")
            updates[field] = Jsonb(names)
        elif field == "categories":
            clean_categories: list[dict] = []
            for c in value:
                cname = c.name.strip()
                if cname and cname not in seen_cat:
                    clean_categories.append({"name": cname, "warn_on_leave": bool(c.warn_on_leave)})
                    seen_cat.add(cname)
            if not clean_categories:
                raise HTTPException(status_code=400, detail="At least one agenda category is required")
            updates[field] = Jsonb(clean_categories)
        elif field == "posting_notice_hours":
            updates[field] = max(0, int(value))
        else:
            updates[field] = value.strip() if isinstance(value, str) else value

    with pool.connection() as conn:
        if "categories" in updates:
            in_use = conn.execute(
                "SELECT status, COUNT(*) AS agendas FROM agendas WHERE status <> '' GROUP BY status"
            ).fetchall()
            for r in in_use:
                cat_name, count = r["status"], r["agendas"]
                if cat_name not in seen_cat:
                    raise HTTPException(
                        status_code=400,
                        detail=f'Cannot remove category "{cat_name}" while {count} agenda(s) are assigned to it',
                    )
        _save_preference_columns(conn, updates)
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "agendas.preferences_update",
                "preferences",
                "1",
                "Updated agenda preferences",
                conn=conn,
            )
        return load_preferences(conn)


@router.get("/templates")
def list_templates(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, body, meeting_time, items, created_at, updated_at "
            "FROM agenda_templates ORDER BY name, id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "body": r["body"],
            "meeting_time": r["meeting_time"],
            "items": list(r["items"]) if r["items"] else [],
            "item_count": len(r["items"]) if r["items"] else 0,
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rows
    ]


@router.delete("/templates/{template_id}")
def delete_template(template_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting agenda templates")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM agenda_templates WHERE id = %s RETURNING id, name", (template_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Template not found")
        record_audit(
            user["username"],
            "agenda.template_deleted",
            "agenda_templates",
            template_id,
            f"Deleted agenda template '{row['name']}'",
            conn=conn,
        )
    return {"deleted": True, "id": template_id}


@router.get("/doc-templates")
def list_doc_templates(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, doc_kind, description, body_template, is_system, created_at, updated_at "
            "FROM document_templates ORDER BY is_system DESC, doc_kind, name, id"
        ).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "doc_kind": r["doc_kind"],
            "description": r["description"],
            "body_template": r["body_template"],
            "is_system": bool(r["is_system"]),
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "updated_at": r["updated_at"].isoformat() if r["updated_at"] else None,
        }
        for r in rows
    ]


@router.post("/doc-templates", status_code=201)
def create_doc_template(body: DocTemplateIn, _: dict = Depends(get_staff_user)):
    name = body.name.strip()
    tpl = body.body_template.strip()
    if not name or not tpl:
        raise HTTPException(status_code=400, detail="Template name and body are required")
    with pool.connection() as conn:
        row = conn.execute(
            "INSERT INTO document_templates (name, doc_kind, description, body_template, is_system) "
            "VALUES (%s, %s, %s, %s, FALSE) "
            "RETURNING id, name, doc_kind, description, body_template, is_system, created_at, updated_at",
            (name, body.doc_kind, body.description.strip(), tpl),
        ).fetchone()
    return {
        "id": row["id"],
        "name": row["name"],
        "doc_kind": row["doc_kind"],
        "description": row["description"],
        "body_template": row["body_template"],
        "is_system": bool(row["is_system"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.patch("/doc-templates/{tpl_id}")
def update_doc_template(tpl_id: int, body: DocTemplatePatch, _: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        cur = conn.execute(
            "SELECT name, doc_kind, description, body_template FROM document_templates WHERE id = %s",
            (tpl_id,),
        ).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="Document template not found")
        new_name = body.name.strip() if body.name is not None else cur["name"]
        new_kind = body.doc_kind if body.doc_kind is not None else cur["doc_kind"]
        new_desc = body.description.strip() if body.description is not None else cur["description"]
        new_body = body.body_template.strip() if body.body_template is not None else cur["body_template"]
        if not new_name or not new_body:
            raise HTTPException(status_code=400, detail="Template name and body cannot be empty")
        row = conn.execute(
            "UPDATE document_templates SET name = %s, doc_kind = %s, description = %s, body_template = %s, updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, name, doc_kind, description, body_template, is_system, created_at, updated_at",
            (new_name, new_kind, new_desc, new_body, tpl_id),
        ).fetchone()
    return {
        "id": row["id"],
        "name": row["name"],
        "doc_kind": row["doc_kind"],
        "description": row["description"],
        "body_template": row["body_template"],
        "is_system": bool(row["is_system"]),
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


@router.delete("/doc-templates/{tpl_id}")
def delete_doc_template(tpl_id: int, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting document templates")
    with pool.connection() as conn:
        row = conn.execute(
            "DELETE FROM document_templates WHERE id = %s AND is_system = FALSE RETURNING id, name",
            (tpl_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Custom document template not found")
        record_audit(
            user["username"],
            "agenda.doc_template_deleted",
            "document_templates",
            tpl_id,
            f"Deleted document template '{row['name']}'",
            conn=conn,
        )
    return {"deleted": True, "id": tpl_id}
