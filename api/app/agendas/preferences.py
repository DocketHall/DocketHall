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
import json
import urllib.parse
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from PIL import Image as PILImage

from ..audit import record_audit
from ..auth import is_demo_mode, is_managed_hosting, require_not_demo_mode
from ..blog_utils import MAX_IMAGE_DIMENSION, MAX_IMAGE_PIXELS, strip_image_metadata

PILImage.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
from ..db import pool
from ..storage import staged_object
from ..tenancy import tenant_object_key
from .models import *  # noqa: F401,F403
from .schema import (
    MAX_LOGO_BYTES,
    _bucket,
    _read_upload_limited,
    _remove_storage_objects,
    _storage,
)
from .helpers import *  # noqa: F401,F403
from .helpers import (
    _load_preferences,
    _validate_hex_color,
)

router = APIRouter()

@router.get("/preferences")
def get_preferences(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        return _load_preferences(conn)


@router.get("/preferences/branding")
def get_preferences_branding():
    with pool.connection() as conn:
        prefs = _load_preferences(conn)
    return {
        "city_title": prefs.get("city_title", ""),
        "has_city_logo": bool(prefs.get("has_city_logo", False)),
        "has_hero_image": bool(prefs.get("has_hero_image", False)),
        "alert_enabled": bool(prefs.get("alert_enabled", False)),
        "alert_level": prefs.get("alert_level", "danger"),
        "alert_title": prefs.get("alert_title", ""),
        "alert_message": prefs.get("alert_message", ""),
        "alert_link_url": prefs.get("alert_link_url", ""),
        "alert_link_label": prefs.get("alert_link_label", ""),
        "footer_text": prefs.get("footer_text", ""),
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


@router.put("/preferences/general")
def update_general_preferences(body: GeneralPreferencesIn, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Updating site branding and general preferences")
    alert_url = _validate_optional_http_url(body.alert_link_url, "Alert link URL")
    city_url = _validate_optional_http_url(body.city_website_url, "Main city website URL")
    directory_url = _validate_optional_http_url(body.directory_url, "Contact / Directory URL")
    theme_primary = _validate_hex_color(body.theme_primary, DEFAULT_THEME_COLORS["theme_primary"], "Primary color")
    theme_secondary = _validate_hex_color(body.theme_secondary, DEFAULT_THEME_COLORS["theme_secondary"], "Secondary color")
    theme_tint = _validate_hex_color(body.theme_tint, DEFAULT_THEME_COLORS["theme_tint"], "Highlight tint color")
    theme_bg = _validate_hex_color(body.theme_bg, DEFAULT_THEME_COLORS["theme_bg"], "Page background color")
    theme_surface = _validate_hex_color(body.theme_surface, DEFAULT_THEME_COLORS["theme_surface"], "Card & sidebar color")
    theme_header_bg = _validate_hex_color(body.theme_header_bg, DEFAULT_THEME_COLORS["theme_header_bg"], "Header background color")
    if body.home_blog_count is not None and not (1 <= int(body.home_blog_count) <= 20):
        raise HTTPException(status_code=400, detail="Main page blog entry count must be between 1 and 20")
    clean_blog_heading = body.home_blog_heading.strip() if body.home_blog_heading is not None else None
    hidden_cards_json = (
        json.dumps([c.strip().lower() for c in body.home_hidden_cards if c and c.strip()])
        if body.home_hidden_cards is not None
        else None
    )
    with pool.connection() as conn:
        conn.execute(
            "INSERT INTO agenda_preferences "
            "(id, city_title, alert_enabled, alert_level, alert_title, alert_message, "
            " alert_link_url, alert_link_label, footer_text, city_website_url, city_website_label, "
            " theme_primary, theme_secondary, theme_tint, theme_bg, theme_surface, theme_header_bg, "
            " directory_url, directory_label, home_heading, home_intro_body, "
            " home_blog_enabled, home_blog_count, home_blog_style, home_blog_position, home_blog_heading, home_hidden_cards, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "        COALESCE(%s, TRUE), COALESCE(%s, 3), COALESCE(%s, 'cards'), "
            "        COALESCE(%s, 'below_services'), COALESCE(%s, ''), COALESCE(%s::jsonb, '[]'::jsonb), now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "city_title = EXCLUDED.city_title, "
            "alert_enabled = EXCLUDED.alert_enabled, "
            "alert_level = EXCLUDED.alert_level, "
            "alert_title = EXCLUDED.alert_title, "
            "alert_message = EXCLUDED.alert_message, "
            "alert_link_url = EXCLUDED.alert_link_url, "
            "alert_link_label = EXCLUDED.alert_link_label, "
            "footer_text = EXCLUDED.footer_text, "
            "city_website_url = EXCLUDED.city_website_url, "
            "city_website_label = EXCLUDED.city_website_label, "
            "theme_primary = EXCLUDED.theme_primary, "
            "theme_secondary = EXCLUDED.theme_secondary, "
            "theme_tint = EXCLUDED.theme_tint, "
            "theme_bg = EXCLUDED.theme_bg, "
            "theme_surface = EXCLUDED.theme_surface, "
            "theme_header_bg = EXCLUDED.theme_header_bg, "
            "directory_url = EXCLUDED.directory_url, "
            "directory_label = EXCLUDED.directory_label, "
            "home_heading = EXCLUDED.home_heading, "
            "home_intro_body = EXCLUDED.home_intro_body, "
            "home_blog_enabled = COALESCE(%s, agenda_preferences.home_blog_enabled), "
            "home_blog_count = COALESCE(%s, agenda_preferences.home_blog_count), "
            "home_blog_style = COALESCE(%s, agenda_preferences.home_blog_style), "
            "home_blog_position = COALESCE(%s, agenda_preferences.home_blog_position), "
            "home_blog_heading = COALESCE(%s, agenda_preferences.home_blog_heading), "
            "home_hidden_cards = COALESCE(%s::jsonb, agenda_preferences.home_hidden_cards), "
            "updated_at = now()",
            (
                body.city_title.strip(),
                bool(body.alert_enabled),
                body.alert_level,
                body.alert_title.strip(),
                body.alert_message.strip(),
                alert_url,
                body.alert_link_label.strip(),
                body.footer_text.strip(),
                city_url,
                body.city_website_label.strip(),
                theme_primary,
                theme_secondary,
                theme_tint,
                theme_bg,
                theme_surface,
                theme_header_bg,
                directory_url,
                body.directory_label.strip(),
                body.home_heading.strip(),
                body.home_intro_body.strip(),
                body.home_blog_enabled,
                int(body.home_blog_count) if body.home_blog_count is not None else None,
                body.home_blog_style,
                body.home_blog_position,
                clean_blog_heading,
                hidden_cards_json,
                body.home_blog_enabled,
                int(body.home_blog_count) if body.home_blog_count is not None else None,
                body.home_blog_style,
                body.home_blog_position,
                clean_blog_heading,
                hidden_cards_json,
            ),
        )
        actor = user.get("username", "") if isinstance(user, dict) else ""
        if actor:
            record_audit(
                actor,
                "branding.preferences_update",
                "preferences",
                "1",
                "Updated site branding and general preferences",
                conn=conn,
            )
        return _load_preferences(conn)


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


@router.post("/preferences/logo")
async def upload_preferences_logo(
    file: UploadFile = File(...),
    _: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Uploading city logo")
    raw = await _read_upload_limited(file, MAX_LOGO_BYTES, "5 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded logo file is empty")

    def _process_and_store_logo() -> dict:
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
        except Exception:
            raise HTTPException(status_code=400, detail="Uploaded file is not a valid image")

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
            except Exception:
                raise HTTPException(status_code=400, detail="Invalid or unsupported image file")
            ext = "png"
            content_type = "image/png"
        else:
            raise HTTPException(status_code=400, detail="Unsupported image format; use PNG or JPEG")

        new_key = tenant_object_key(f"preferences/city_logo_{uuid.uuid4().hex[:12]}.{ext}")
        with staged_object(
            _storage(),
            _bucket(),
            new_key,
            io.BytesIO(out_bytes),
            length=len(out_bytes),
            content_type=content_type,
        ):
            with pool.connection() as conn, conn.transaction():
                old_row = conn.execute(
                    "SELECT city_logo_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
                ).fetchone()
                old_key = old_row[0] if old_row else ""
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
                prefs = _load_preferences(conn)

        if old_key and old_key != new_key:
            _remove_storage_objects([old_key])
        return prefs

    return await run_in_threadpool(_process_and_store_logo)


@router.get("/preferences/logo")
def get_preferences_logo():
    with pool.connection() as conn:
        prefs = _load_preferences(conn)
    key = prefs.get("city_logo_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No city logo configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "png"
    media_type = _LOGO_MEDIA.get(ext, "image/png")
    from ..storage import read_object_limited

    try:
        obj = _storage().get_object(_bucket(), key)
        try:
            data = read_object_limited(obj, 10 * 1024 * 1024, detail="City logo exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=404, detail="City logo file not found")

    return Response(
        content=data,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.delete("/preferences/logo")
def delete_preferences_logo(user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting city logo")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT city_logo_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row[0] if old_row else ""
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
        prefs = _load_preferences(conn)

    _remove_storage_objects([old_key] if old_key else [])
    return prefs


_HERO_MEDIA = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


async def upload_preferences_hero(
    file: UploadFile = File(...),
    _: dict = Depends(get_staff_user),
):
    require_not_demo_mode("Uploading hero banner")
    raw = await _read_upload_limited(file, 10 * 1024 * 1024, "10 MB")
    if not raw:
        raise HTTPException(status_code=400, detail="Uploaded hero image file is empty")

    def _process_and_store_hero() -> dict:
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
        except Exception:
            raise HTTPException(status_code=400, detail="Uploaded file is not a valid image")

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
            except Exception:
                raise HTTPException(status_code=400, detail="Invalid or unsupported image file")
            ext, content_type = "png", "image/png"
        else:
            raise HTTPException(status_code=400, detail="Unsupported image format; use WebP, PNG, or JPEG")

        new_key = tenant_object_key(f"preferences/hero_banner_{uuid.uuid4().hex[:12]}.{ext}")
        with staged_object(
            _storage(),
            _bucket(),
            new_key,
            io.BytesIO(out_bytes),
            length=len(out_bytes),
            content_type=content_type,
        ):
            with pool.connection() as conn, conn.transaction():
                old_row = conn.execute(
                    "SELECT hero_image_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
                ).fetchone()
                old_key = old_row[0] if old_row else ""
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
                prefs = _load_preferences(conn)

        if old_key and old_key != new_key:
            _remove_storage_objects([old_key])
        return prefs

    return await run_in_threadpool(_process_and_store_hero)


def get_preferences_hero():
    with pool.connection() as conn:
        prefs = _load_preferences(conn)
    key = prefs.get("hero_image_key") or ""
    if not key:
        raise HTTPException(status_code=404, detail="No hero banner configured")

    ext = key.rsplit(".", 1)[-1].lower() if "." in key else "webp"
    media_type = _HERO_MEDIA.get(ext, "image/webp")
    from ..storage import read_object_limited

    try:
        obj = _storage().get_object(_bucket(), key)
        try:
            data = read_object_limited(obj, 10 * 1024 * 1024, detail="Hero banner exceeds size limit")
        finally:
            obj.close()
            obj.release_conn()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=404, detail="Hero banner file not found")

    return Response(
        content=data,
        media_type=media_type,
        headers={"X-Content-Type-Options": "nosniff"},
    )


def delete_preferences_hero(user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Deleting hero banner")
    with pool.connection() as conn, conn.transaction():
        old_row = conn.execute(
            "SELECT hero_image_key FROM agenda_preferences WHERE id = 1 FOR UPDATE"
        ).fetchone()
        old_key = old_row[0] if old_row else ""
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
        prefs = _load_preferences(conn)

    _remove_storage_objects([old_key] if old_key else [])
    return prefs


@router.put("/preferences")
def update_preferences(body: AgendaPreferencesIn, user: dict = Depends(get_staff_user)):
    require_not_demo_mode("Updating agenda preferences")
    clean_bodies: list[str] = []
    seen: set[str] = set()
    for b in body.bodies:
        name = b.strip()
        if name and name not in seen:
            clean_bodies.append(name)
            seen.add(name)
    if not clean_bodies:
        raise HTTPException(status_code=400, detail="At least one governing body is required")

    clean_sections: list[str] = []
    seen_sec: set[str] = set()
    for s in body.sections:
        sname = s.strip()
        if sname and sname not in seen_sec:
            clean_sections.append(sname)
            seen_sec.add(sname)

    clean_categories: list[dict] = []
    seen_cat: set[str] = set()
    for c in body.categories:
        cname = c.name.strip()
        if cname and cname not in seen_cat:
            clean_categories.append({"name": cname, "warn_on_leave": bool(c.warn_on_leave)})
            seen_cat.add(cname)
    if not clean_categories:
        raise HTTPException(status_code=400, detail="At least one agenda category is required")

    vals = (
        body.include_item_cover_sheets,
        body.include_page_numbers,
        body.city_name.strip(),
        body.meeting_location.strip(),
        body.meeting_time.strip(),
        body.other_notes.strip(),
        body.footer_disclosures.strip(),
        json.dumps(clean_bodies),
        json.dumps(clean_sections),
        json.dumps(clean_categories),
        max(0, int(body.posting_notice_hours)),
    )
    with pool.connection() as conn:
        in_use = conn.execute(
            "SELECT status, COUNT(*) FROM agendas WHERE status <> '' GROUP BY status"
        ).fetchall()
        for cat_name, count in in_use:
            if cat_name not in seen_cat:
                raise HTTPException(
                    status_code=400,
                    detail=f'Cannot remove category "{cat_name}" while {count} agenda(s) are assigned to it',
                )
        conn.execute(
            "INSERT INTO agenda_preferences "
            "(id, include_item_cover_sheets, include_page_numbers, "
            " city_name, meeting_location, meeting_time, other_notes, "
            " footer_disclosures, bodies, sections, categories, posting_notice_hours, updated_at) "
            "VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "include_item_cover_sheets = EXCLUDED.include_item_cover_sheets, "
            "include_page_numbers = EXCLUDED.include_page_numbers, "
            "city_name = EXCLUDED.city_name, "
            "meeting_location = EXCLUDED.meeting_location, "
            "meeting_time = EXCLUDED.meeting_time, "
            "other_notes = EXCLUDED.other_notes, "
            "footer_disclosures = EXCLUDED.footer_disclosures, "
            "bodies = EXCLUDED.bodies, "
            "sections = EXCLUDED.sections, "
            "categories = EXCLUDED.categories, "
            "posting_notice_hours = EXCLUDED.posting_notice_hours, "
            "updated_at = now()",
            vals,
        )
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
        return _load_preferences(conn)


@router.get("/templates")
def list_templates(_: dict = Depends(get_staff_user)):
    with pool.connection() as conn:
        rows = conn.execute(
            "SELECT id, name, body, meeting_time, items, created_at, updated_at "
            "FROM agenda_templates ORDER BY name, id"
        ).fetchall()
    return [
        {
            "id": r[0],
            "name": r[1],
            "body": r[2],
            "meeting_time": r[3],
            "items": list(r[4]) if r[4] else [],
            "item_count": len(r[4]) if r[4] else 0,
            "created_at": r[5].isoformat() if r[5] else None,
            "updated_at": r[6].isoformat() if r[6] else None,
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
            f"Deleted agenda template '{row[1]}'",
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
            "id": r[0],
            "name": r[1],
            "doc_kind": r[2],
            "description": r[3],
            "body_template": r[4],
            "is_system": bool(r[5]),
            "created_at": r[6].isoformat() if r[6] else None,
            "updated_at": r[7].isoformat() if r[7] else None,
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
        "id": row[0],
        "name": row[1],
        "doc_kind": row[2],
        "description": row[3],
        "body_template": row[4],
        "is_system": bool(row[5]),
        "created_at": row[6].isoformat() if row[6] else None,
        "updated_at": row[7].isoformat() if row[7] else None,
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
        new_name = body.name.strip() if body.name is not None else cur[0]
        new_kind = body.doc_kind if body.doc_kind is not None else cur[1]
        new_desc = body.description.strip() if body.description is not None else cur[2]
        new_body = body.body_template.strip() if body.body_template is not None else cur[3]
        if not new_name or not new_body:
            raise HTTPException(status_code=400, detail="Template name and body cannot be empty")
        row = conn.execute(
            "UPDATE document_templates SET name = %s, doc_kind = %s, description = %s, body_template = %s, updated_at = now() "
            "WHERE id = %s "
            "RETURNING id, name, doc_kind, description, body_template, is_system, created_at, updated_at",
            (new_name, new_kind, new_desc, new_body, tpl_id),
        ).fetchone()
    return {
        "id": row[0],
        "name": row[1],
        "doc_kind": row[2],
        "description": row[3],
        "body_template": row[4],
        "is_system": bool(row[5]),
        "created_at": row[6].isoformat() if row[6] else None,
        "updated_at": row[7].isoformat() if row[7] else None,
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
            f"Deleted document template '{row[1]}'",
            conn=conn,
        )
    return {"deleted": True, "id": tpl_id}


