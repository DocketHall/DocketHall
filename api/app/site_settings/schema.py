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
from ..db.rows import Conn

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
    alert_level              TEXT NOT NULL DEFAULT 'danger'
        CONSTRAINT site_settings_alert_level_allowed CHECK (alert_level IN ('danger', 'warning', 'info')),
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
    home_blog_style          TEXT NOT NULL DEFAULT 'cards'
        CONSTRAINT site_settings_home_blog_style_allowed CHECK (home_blog_style IN ('cards', 'full')),
    home_blog_position       TEXT NOT NULL DEFAULT 'below_services'
        CONSTRAINT site_settings_home_blog_position_allowed CHECK (home_blog_position IN ('above_services', 'below_services')),
    home_blog_heading        TEXT NOT NULL DEFAULT '',
    home_hidden_cards        JSONB NOT NULL DEFAULT '[]'::jsonb,
    office_address           TEXT NOT NULL DEFAULT '',
    office_phone             TEXT NOT NULL DEFAULT '',
    records_law_name         TEXT NOT NULL DEFAULT '',
    updated_at               TIMESTAMPTZ NOT NULL DEFAULT now()
);
"""


def add_defaults(conn: Conn) -> None:
    conn.execute("INSERT INTO site_settings (id) VALUES (1)")
