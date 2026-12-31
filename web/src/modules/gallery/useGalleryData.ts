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

import { usePagination } from '../../core/Pagination.jsx';
import { listOf } from '../../core/loaded.js';
import { useApi, useRows } from '../../core/useApi.js';
import type { GalleryAlbumOut, GalleryPhotoOut } from '../../core/apiTypes/index.js';

export type GalleryData = ReturnType<typeof useGalleryData>;

/** The albums, and the photos of whichever album is open. */
export function useGalleryData(selectedAlbumId: number | null) {
  const albumList = useApi<GalleryAlbumOut[]>('/api/gallery/albums', { fallback: 'Request failed' });
  const photoList = useRows<GalleryPhotoOut>(selectedAlbumId ? `/api/gallery/photos?album_id=${selectedAlbumId}` : null, { fallback: 'Request failed' });
  const photos = listOf(photoList.data);
  const photosPg = usePagination(photos, 50);
  return { albumList, albums: listOf(albumList.data), photoList, photos, photosPg };
}
