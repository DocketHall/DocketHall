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

"""Reads and writes the site settings."""
from __future__ import annotations

import hashlib
from datetime import datetime

from ..db.request_memory import forget
from ..db.rows import Conn, Row
from ..saving.writes import NOW, update_row

DEFAULT_THEME_COLORS = {
    "theme_primary": "#2563eb",
    "theme_secondary": "#1d4ed8",
    "theme_tint": "#e6f0ff",
    "theme_bg": "#f3f5f8",
    "theme_surface": "#ffffff",
    "theme_header_bg": "#ffffff",
    "theme_footer_bg": "",
}


def _picture_version(key: str) -> str:
    """Changes with each upload, so that a browser asks again for a picture whose address stays the same."""
    return hashlib.sha256(key.encode()).hexdigest()[:12] if key else ""


def load_site_settings(conn: Conn) -> dict:
    row = conn.execute(
        "SELECT city_title, city_logo_key, hero_image_key, "
        "       alert_enabled, alert_level, alert_title, alert_message, alert_link_url, alert_link_label, "
        "       footer_text, footer_important_numbers, city_website_url, city_website_label, "
        "       theme_primary, theme_secondary, theme_tint, theme_bg, theme_surface, theme_header_bg, theme_footer_bg, "
        "       directory_url, directory_label, home_heading, home_intro_body, "
        "       home_blog_enabled, home_blog_count, home_blog_style, home_blog_position, home_blog_heading, "
        "       home_hidden_cards, office_address, office_phone, records_law_name "
        "FROM site_settings WHERE id = 1"
    ).fetchone()
    if not row:
        return {
            "city_title": "",
            "alert_enabled": False,
            "alert_level": "danger",
            "alert_title": "",
            "alert_message": "",
            "alert_link_url": "",
            "alert_link_label": "",
            "office_address": "",
            "office_phone": "",
            "records_law_name": "",
            "footer_text": "",
            "footer_important_numbers": "",
            "city_website_url": "",
            "city_website_label": "",
            "directory_url": "",
            "directory_label": "",
            "home_heading": "",
            "home_intro_body": "",
            "home_blog_enabled": True,
            "home_blog_count": 3,
            "home_blog_style": "cards",
            "home_blog_position": "below_services",
            "home_blog_heading": "",
            "home_hidden_cards": [],
            **DEFAULT_THEME_COLORS,
            "city_logo_key": "",
            "has_city_logo": False,
            "logo_version": "",
            "hero_image_key": "",
            "has_hero_image": False,
            "hero_version": "",
        }
    logo_key = row["city_logo_key"] or ""
    hero_key = row["hero_image_key"] or ""
    blog_count = max(1, min(20, int(row["home_blog_count"]) if row["home_blog_count"] is not None else 3))
    blog_style = row["home_blog_style"] if row["home_blog_style"] in ("cards", "full") else "cards"
    blog_pos = row["home_blog_position"] if row["home_blog_position"] in ("above_services", "below_services") else "below_services"
    return {
        "city_title": row["city_title"] or "",
        "alert_enabled": bool(row["alert_enabled"]),
        "alert_level": row["alert_level"] or "danger",
        "alert_title": row["alert_title"] or "",
        "alert_message": row["alert_message"] or "",
        "alert_link_url": row["alert_link_url"] or "",
        "alert_link_label": row["alert_link_label"] or "",
        "office_address": row["office_address"],
        "office_phone": row["office_phone"],
        "records_law_name": row["records_law_name"],
        "footer_text": row["footer_text"] or "",
        "footer_important_numbers": row["footer_important_numbers"] or "",
        "city_website_url": row["city_website_url"] or "",
        "city_website_label": row["city_website_label"] or "",
        "theme_primary": row["theme_primary"] or DEFAULT_THEME_COLORS["theme_primary"],
        "theme_secondary": row["theme_secondary"] or DEFAULT_THEME_COLORS["theme_secondary"],
        "theme_tint": row["theme_tint"] or DEFAULT_THEME_COLORS["theme_tint"],
        "theme_bg": row["theme_bg"] or DEFAULT_THEME_COLORS["theme_bg"],
        "theme_surface": row["theme_surface"] or DEFAULT_THEME_COLORS["theme_surface"],
        "theme_header_bg": row["theme_header_bg"] or DEFAULT_THEME_COLORS["theme_header_bg"],
        "theme_footer_bg": row["theme_footer_bg"] or "",
        "directory_url": row["directory_url"] or "",
        "directory_label": row["directory_label"] or "",
        "home_heading": row["home_heading"] or "",
        "home_intro_body": row["home_intro_body"] or "",
        "home_blog_enabled": True if row["home_blog_enabled"] is None else bool(row["home_blog_enabled"]),
        "home_blog_count": blog_count,
        "home_blog_style": blog_style,
        "home_blog_position": blog_pos,
        "home_blog_heading": row["home_blog_heading"] or "",
        "home_hidden_cards": list(row["home_hidden_cards"]) if row["home_hidden_cards"] else [],
        "city_logo_key": logo_key,
        "has_city_logo": bool(logo_key),
        "logo_version": _picture_version(logo_key),
        "hero_image_key": hero_key,
        "has_hero_image": bool(hero_key),
        "hero_version": _picture_version(hero_key),
    }


def load_city_title(conn: Conn) -> str:
    """The city's name as residents see it, or "" when it is not set."""
    row = conn.execute("SELECT city_title FROM site_settings WHERE id = 1").fetchone()
    return (row["city_title"] or "").strip() if row else ""


def load_city_name(conn: Conn) -> str:
    """The name printed on agendas and other documents, or "" when it is not set."""
    row = conn.execute("SELECT city_name FROM site_settings WHERE id = 1").fetchone()
    return row["city_name"] if row else ""


def load_city_title_or_name(conn: Conn) -> str:
    """The city's title or, without one, the name printed on its agendas."""
    row = conn.execute(
        "SELECT COALESCE(NULLIF(trim(city_title), ''), NULLIF(trim(city_name), ''), '') AS title "
        "FROM site_settings WHERE id = 1"
    ).fetchone()
    return row["title"] if row else ""


def set_first_city_title(conn: Conn, title: str) -> None:
    """Name a new city, unless it already has a title."""
    conn.execute(
        "INSERT INTO site_settings (id, city_title) VALUES (1, %s) "
        "ON CONFLICT (id) DO UPDATE SET city_title = CASE "
        "WHEN site_settings.city_title = '' THEN EXCLUDED.city_title "
        "ELSE site_settings.city_title END",
        (title,),
    )


def hidden_home_cards(conn: Conn) -> list:
    """The service cards left off the public home page, as saved."""
    row = conn.execute("SELECT home_hidden_cards FROM site_settings WHERE id = 1").fetchone()
    return (row[0] or []) if row else []


def load_backup_reminder(conn: Conn) -> Row | None:
    return conn.execute(
        "SELECT backup_reminder_days, last_backup_at FROM site_settings WHERE id = 1"
    ).fetchone()


def save_preference_columns(conn: Conn, updates: dict) -> None:
    """Write only the named columns. Keys come from the request models, never from raw input."""
    conn.execute("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")
    if updates:
        forget("timezone")
        forget("hidden_home_cards")
        update_row(conn, "site_settings", {**updates, "updated_at": NOW}, {"id": 1}, logged=("preferences", 1), shown=lambda _: load_site_settings(conn))


def record_backup_time(conn: Conn) -> None:
    conn.execute("UPDATE site_settings SET last_backup_at = now() WHERE id = 1")


def keep_latest_backup_time(conn: Conn, before: datetime | None, made: datetime | None) -> None:
    """After a restore: the city's last backup is the latest of what is saved now and these two."""
    conn.execute(
        "UPDATE site_settings SET last_backup_at = GREATEST(last_backup_at, %s::timestamptz, %s::timestamptz) "
        "WHERE id = 1",
        (before, made),
    )
