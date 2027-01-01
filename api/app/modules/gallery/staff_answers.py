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

"""What the endpoints for signed-in people answer. See ``app/answers/__init__.py``."""

from __future__ import annotations

from ...answers import Answer


class GalleryAlbumOut(Answer):
    id: int
    slug: str
    title: str
    description: str
    cover_photo_id: int | None
    cover_image_url: str
    sort_order: int
    is_public: bool
    allow_likes: bool
    created_at: str
    updated_at: str
    photo_count: int
    created_by: str


class GalleryPhotoOut(Answer):
    id: int
    album_id: int
    album_title: str
    title: str
    alt_text: str
    caption: str
    credit: str
    filename: str
    content_type: str
    size_bytes: int
    is_published: bool
    publish_at: str
    expires_at: str | None
    sort_order: int
    likes_count: int
    created_at: str
    updated_at: str
    image_url: str
    uploaded_by: str
