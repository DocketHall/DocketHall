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

"""The table of site settings, which has one row."""
from psycopg import sql

from ..db import pool
from ..locks import AdvisoryLock
from ..rows import Conn, returned_row

SCHEMA = """
CREATE TABLE IF NOT EXISTS site_settings (
    id                        INTEGER PRIMARY KEY CHECK (id = 1),
    city_title                TEXT NOT NULL DEFAULT '',
    -- Printed on agendas and other documents.
    city_name                 TEXT NOT NULL DEFAULT '',
    city_timezone             TEXT NOT NULL DEFAULT '',
    city_logo_key             TEXT NOT NULL DEFAULT '',
    hero_image_key            TEXT NOT NULL DEFAULT '',
    backup_reminder_days      INTEGER NOT NULL DEFAULT 0,
    last_backup_at            TIMESTAMPTZ,
    alert_enabled             BOOLEAN NOT NULL DEFAULT FALSE,
    alert_level               TEXT NOT NULL DEFAULT 'danger',
    alert_title               TEXT NOT NULL DEFAULT '',
    alert_message             TEXT NOT NULL DEFAULT '',
    alert_link_url            TEXT NOT NULL DEFAULT '',
    alert_link_label          TEXT NOT NULL DEFAULT '',
    footer_text               TEXT NOT NULL DEFAULT '',
    footer_important_numbers  TEXT NOT NULL DEFAULT '',
    city_website_url          TEXT NOT NULL DEFAULT '',
    city_website_label        TEXT NOT NULL DEFAULT '',
    directory_url             TEXT NOT NULL DEFAULT '',
    directory_label           TEXT NOT NULL DEFAULT '',
    theme_primary             TEXT NOT NULL DEFAULT '#2563eb',
    theme_secondary           TEXT NOT NULL DEFAULT '#1d4ed8',
    theme_tint                TEXT NOT NULL DEFAULT '#e6f0ff',
    theme_bg                  TEXT NOT NULL DEFAULT '#f3f5f8',
    theme_surface             TEXT NOT NULL DEFAULT '#ffffff',
    theme_header_bg           TEXT NOT NULL DEFAULT '#ffffff',
    -- Blank means the footer takes a dark shade of the primary color.
    theme_footer_bg           TEXT NOT NULL DEFAULT '',
    home_heading              TEXT NOT NULL DEFAULT '',
    home_intro_body           TEXT NOT NULL DEFAULT '',
    home_blog_enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    home_blog_count           INTEGER NOT NULL DEFAULT 3,
    home_blog_style           TEXT NOT NULL DEFAULT 'cards',
    home_blog_position        TEXT NOT NULL DEFAULT 'below_services',
    home_blog_heading         TEXT NOT NULL DEFAULT '',
    home_hidden_cards         JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at                TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""

TABLES = """
CREATE TABLE site_settings (
    id                       INTEGER PRIMARY KEY CHECK (id = 1),
    city_title               TEXT NOT NULL DEFAULT '',
    -- Printed on agendas and other documents.
    city_name                TEXT NOT NULL DEFAULT '',
    city_timezone            TEXT NOT NULL DEFAULT '',
    city_logo_key            TEXT NOT NULL DEFAULT '',
    hero_image_key           TEXT NOT NULL DEFAULT '',
    backup_reminder_days     INTEGER NOT NULL DEFAULT 0,
    last_backup_at           TIMESTAMPTZ,
    alert_enabled            BOOLEAN NOT NULL DEFAULT FALSE,
    alert_level              TEXT NOT NULL DEFAULT 'danger',
    alert_title              TEXT NOT NULL DEFAULT '',
    alert_message            TEXT NOT NULL DEFAULT '',
    alert_link_url           TEXT NOT NULL DEFAULT '',
    alert_link_label         TEXT NOT NULL DEFAULT '',
    footer_text              TEXT NOT NULL DEFAULT '',
    footer_important_numbers TEXT NOT NULL DEFAULT '',
    city_website_url         TEXT NOT NULL DEFAULT '',
    city_website_label       TEXT NOT NULL DEFAULT '',
    directory_url            TEXT NOT NULL DEFAULT '',
    directory_label          TEXT NOT NULL DEFAULT '',
    theme_primary            TEXT NOT NULL DEFAULT '#2563eb',
    theme_secondary          TEXT NOT NULL DEFAULT '#1d4ed8',
    theme_tint               TEXT NOT NULL DEFAULT '#e6f0ff',
    theme_bg                 TEXT NOT NULL DEFAULT '#f3f5f8',
    theme_surface            TEXT NOT NULL DEFAULT '#ffffff',
    theme_header_bg          TEXT NOT NULL DEFAULT '#ffffff',
    -- Blank means the footer takes a dark shade of the primary color.
    theme_footer_bg          TEXT NOT NULL DEFAULT '',
    home_heading             TEXT NOT NULL DEFAULT '',
    home_intro_body          TEXT NOT NULL DEFAULT '',
    home_blog_enabled        BOOLEAN NOT NULL DEFAULT TRUE,
    home_blog_count          INTEGER NOT NULL DEFAULT 3,
    home_blog_style          TEXT NOT NULL DEFAULT 'cards',
    home_blog_position       TEXT NOT NULL DEFAULT 'below_services',
    home_blog_heading        TEXT NOT NULL DEFAULT '',
    home_hidden_cards        JSONB NOT NULL DEFAULT '[]'::jsonb,
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def bootstrap() -> None:
    """Make the table before anything reads it. Once it is there, only migrations change it."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (AdvisoryLock.SITE_SETTINGS_SCHEMA,))
        if returned_row(conn.execute("SELECT to_regclass('site_settings')"))[0] is None:
            conn.execute(SCHEMA)
            _copy_from_agenda_settings(conn)
        conn.execute("INSERT INTO site_settings (id) VALUES (1) ON CONFLICT (id) DO NOTHING")


def _copy_from_agenda_settings(conn: Conn) -> None:
    """An older city keeps these settings in ``agenda_preferences``. Migration 0014 then drops them there."""
    shared = conn.execute(
        "SELECT ours.attname FROM pg_attribute ours JOIN pg_attribute old ON old.attname = ours.attname "
        "WHERE ours.attrelid = to_regclass('site_settings') AND old.attrelid = to_regclass('agenda_preferences') "
        "AND ours.attnum > 0 AND old.attnum > 0 AND NOT ours.attisdropped AND NOT old.attisdropped"
    ).fetchall()
    if shared:
        columns = sql.SQL(", ").join(sql.Identifier(row["attname"]) for row in shared)
        conn.execute(sql.SQL("INSERT INTO site_settings ({0}) SELECT {0} FROM agenda_preferences").format(columns))
