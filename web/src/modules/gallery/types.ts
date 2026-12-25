/*
 * Copyright 2026 Ryan Hankins
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Affero General Public License as
 * published by the Free Software Foundation, either version 3 of the
 * License, or (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU Affero General Public License for more details.
 *
 * You should have received a copy of the GNU Affero General Public License
 * along with this program.  If not, see <https://www.gnu.org/licenses/>.
 */

/** What the gallery routes send. See api/app/modules/gallery/routes.py. */

export interface Album {
  id: number;
  slug: string;
  title: string;
  description: string;
  cover_photo_id: number | null;
  cover_image_url: string;
  sort_order: number;
  is_public: boolean;
  allow_likes: boolean;
  created_at: string;
  updated_at: string;
  photo_count: number;
  /** The username of who made it. Staff routes only. */
  created_by?: string;
}

export interface Photo {
  id: number;
  album_id: number;
  album_title: string;
  title: string;
  alt_text: string;
  caption: string;
  credit: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  is_published: boolean;
  publish_at: string;
  expires_at: string | null;
  sort_order: number;
  likes_count: number;
  created_at: string;
  updated_at: string;
  image_url: string;
  /** The username of who added it. Staff routes only. */
  uploaded_by?: string;
}

/** What POST /api/gallery/public/photos/{id}/like answers. */
export interface PhotoLikes {
  id: number;
  likes_count: number;
}

/** One public album, with a page of its photos. */
export interface AlbumDetail extends Album {
  photos: Photo[];
}

export interface AlbumFields {
  title: string;
  description: string;
  /** The number input holds text while it is edited. */
  sort_order: number | string;
  is_public: boolean;
  allow_likes: boolean;
}

/** The fields of a photo as the forms hold them. */
export interface PhotoFields {
  title: string;
  alt_text: string;
  caption: string;
  credit: string;
  is_published: boolean;
  publish_at: string;
  expires_at: string;
}

export interface NewPhotoFields extends PhotoFields {
  set_as_cover: boolean;
}

export interface EditingPhoto extends PhotoFields {
  id: number;
  original: Photo;
}
