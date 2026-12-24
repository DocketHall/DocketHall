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

"""Photo Gallery module definition."""
from ...module_parts import StoredFiles
from ...registry import CivicModule
from . import routes, schema

BACKUP_TABLES: list[tuple[str, list[str], set[str], bool]] = [
    (
        "photo_albums",
        [
            "id", "slug", "title", "description", "cover_photo_id",
            "sort_order", "is_public", "allow_likes", "created_by",
            "created_at", "updated_at",
        ],
        set(),
        True,
    ),
    (
        "photo_items",
        [
            "id", "album_id", "title", "alt_text", "caption", "credit",
            "object_key", "filename", "content_type", "size_bytes",
            "is_published", "publish_at", "expires_at", "sort_order",
            "likes_count", "uploaded_by", "created_at", "updated_at",
        ],
        set(),
        True,
    ),
]

MODULE = CivicModule(
    id="gallery",
    position=130,
    public_cards=("gallery",),
    public_paths={"gallery": "/gallery"},
    name="Photo Gallery",
    description="Organize municipal photos into albums with alt text, captions, display schedules, likes, and slideshow viewing, and insert photos into blog posts and pages.",
    routers=[routes.router],
    bootstrap=routes.bootstrap,
    tables=schema.TABLES,
    permissions=[
        {"key": "gallery.manage", "label": "Manage Photo Albums & Gallery Pictures"},
    ],
    features=[],
    nav_groups=[
        {
            "id": "gallery-staff",
            "label": "Photo Gallery",
            "section_title": "Staff",
            "permission": "gallery.manage",
            "items": [
                {"section": "gallery-manage", "label": "Albums & Photos", "permission": "gallery.manage"},
            ],
        },
    ],
    backup_tables=BACKUP_TABLES,
    rate_limits=[
        ("GET", "/api/gallery/public/albums", 60, 60),
        ("GET", "/api/gallery/public/photos/*/image", 60, 60),
        ("POST", "/api/gallery/public/photos/*/like", 60, 60),
    ],
    stored_files=[
        StoredFiles("photo_items", "object_key", "Photo gallery: {label}", "COALESCE(NULLIF(filename, ''), NULLIF(title, ''), id::text)"),
    ],
)
