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

"""The city's name, time zone, alert banner, footer, colors and home page text."""
import re
import urllib.parse

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..audit import record_audit
from ..auth.config import is_demo_mode, require_not_demo_mode
from ..civic_time import city_timezone, is_valid_timezone
from ..db import pool
from ..env import is_managed_hosting
from ..rows import Conn
from .models import GeneralPreferencesIn
from .queries import DEFAULT_THEME_COLORS, load_site_settings, save_preference_columns

_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def validate_hex_color(value: str, fallback: str, label: str) -> str:
    clean = (value or "").strip()
    if not clean:
        return fallback
    if not _HEX_COLOR_RE.match(clean):
        raise HTTPException(status_code=400, detail=f"{label} must be a 6-digit hex color like #2d4a2d")
    return clean.lower()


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
        "office_address": prefs.get("office_address", ""),
        "office_phone": prefs.get("office_phone", ""),
        "records_law_name": prefs.get("records_law_name", ""),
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


def _general_preferences(conn: Conn) -> dict:
    row = conn.execute("SELECT city_timezone FROM site_settings WHERE id = 1").fetchone()
    return {
        **load_site_settings(conn),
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
    "office_address", "office_phone", "records_law_name",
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


ALERT_NEEDS_MESSAGE = "Write an alert message, or uncheck Show urgent alert banner on Public Portal"


def _refuse_blanks(conn: Conn, updates: dict) -> None:
    """Refuse a change that would silently show nothing, or rename the site."""
    saved = load_site_settings(conn)
    if updates.get("city_title") == "" and saved["city_title"].strip():
        raise HTTPException(status_code=400, detail="Enter a City Title. Without one the site is called DocketHall")
    if {"alert_enabled", "alert_message"} & updates.keys():
        after = {**saved, **updates}
        if after["alert_enabled"] and not after["alert_message"].strip():
            raise HTTPException(status_code=400, detail=ALERT_NEEDS_MESSAGE)


def update_general_preferences(body: GeneralPreferencesIn, user: dict):
    """Change only the settings that were sent, so one form never resets another's (such as an active alert)."""
    require_not_demo_mode("Updating site branding and general preferences")
    updates = _general_preference_updates(body)
    with pool.connection() as conn:
        _refuse_blanks(conn, updates)
        save_preference_columns(conn, updates)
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
            "INSERT INTO site_settings "
            "(id, home_heading, home_intro_body, home_blog_enabled, home_blog_count, "
            " home_blog_style, home_blog_position, home_blog_heading, updated_at) "
            "VALUES (1, COALESCE(%s, ''), COALESCE(%s, ''), COALESCE(%s, TRUE), COALESCE(%s, 3), "
            "        COALESCE(%s, 'cards'), COALESCE(%s, 'below_services'), COALESCE(%s, ''), now()) "
            "ON CONFLICT (id) DO UPDATE SET "
            "home_heading = COALESCE(%s, site_settings.home_heading), "
            "home_intro_body = COALESCE(%s, site_settings.home_intro_body), "
            "home_blog_enabled = COALESCE(%s, site_settings.home_blog_enabled), "
            "home_blog_count = COALESCE(%s, site_settings.home_blog_count), "
            "home_blog_style = COALESCE(%s, site_settings.home_blog_style), "
            "home_blog_position = COALESCE(%s, site_settings.home_blog_position), "
            "home_blog_heading = COALESCE(%s, site_settings.home_blog_heading), "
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
