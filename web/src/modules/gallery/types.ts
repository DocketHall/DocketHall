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

import type {
  GalleryAlbumOut,
  GalleryPhotoOut,
  PublicAlbumOut,
  PublicAlbumPageOut,
  PublicPhotoOut,
} from '../../core/apiTypes/index.js';

/** What the gallery routes send. See api/app/modules/gallery/routes.py. */

export type Album = GalleryAlbumOut;

export type Photo = GalleryPhotoOut;

export type PublicAlbum = PublicAlbumOut;

export type PublicPhoto = PublicPhotoOut;

/** One public album, with a page of its photos. */
export type AlbumDetail = PublicAlbumPageOut;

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
