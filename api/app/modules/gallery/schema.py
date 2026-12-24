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

"""The tables of the Photo Gallery."""

TABLES = """
CREATE TABLE photo_albums (
    id             BIGSERIAL PRIMARY KEY,
    slug           TEXT NOT NULL UNIQUE,
    title          TEXT NOT NULL,
    description    TEXT NOT NULL DEFAULT '',
    cover_photo_id BIGINT,
    sort_order     INTEGER NOT NULL DEFAULT 0,
    is_public      BOOLEAN NOT NULL DEFAULT TRUE,
    allow_likes    BOOLEAN NOT NULL DEFAULT TRUE,
    created_by     TEXT NOT NULL DEFAULT '',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX photo_albums_public_idx ON photo_albums (is_public, sort_order, id);

CREATE TABLE photo_items (
    id           BIGSERIAL PRIMARY KEY,
    album_id     BIGINT NOT NULL REFERENCES photo_albums(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    alt_text     TEXT NOT NULL,
    caption      TEXT NOT NULL DEFAULT '',
    credit       TEXT NOT NULL DEFAULT '',
    object_key   TEXT NOT NULL,
    filename     TEXT NOT NULL DEFAULT '',
    content_type TEXT NOT NULL DEFAULT 'image/jpeg',
    size_bytes   INTEGER NOT NULL DEFAULT 0,
    is_published BOOLEAN NOT NULL DEFAULT TRUE,
    publish_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at   DATE,
    sort_order   INTEGER NOT NULL DEFAULT 0,
    likes_count  INTEGER NOT NULL DEFAULT 0,
    uploaded_by  TEXT NOT NULL DEFAULT '',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX photo_items_album_idx ON photo_items (album_id, sort_order, id);
ALTER TABLE photo_albums ADD CONSTRAINT photo_albums_cover_photo_id_fkey
    FOREIGN KEY (cover_photo_id) REFERENCES photo_items(id) ON DELETE SET NULL DEFERRABLE INITIALLY IMMEDIATE;
"""
