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

import { useCallback, useEffect, useRef } from 'react';
import { api } from '../../core/api.js';
import { fetchAllPages } from '../../core/fetchAllPages.js';
import { useLoad } from '../../core/useLoad.js';
import type { Album } from './types.js';
import type { AlbumSelection, PhotoList } from './useGalleryState.js';

/** Load the albums, and the photos of whichever album is open. */
interface GalleryDataOptions {
  selection: AlbumSelection;
  photoList: PhotoList;
  setEditingPhoto: (photo: null) => void;
}

export function useGalleryData({ selection, photoList, setEditingPhoto }: GalleryDataOptions) {
  const { setAlbums, selectedAlbumId, setSelectedAlbumId } = selection;
  const { setPhotos, setPhotosError } = photoList;

  const fetchAlbums = useCallback(async () => {
    const list = await api('/api/gallery/albums');
    const arr = Array.isArray(list) ? list : [];
    setAlbums(arr);
    if (selectedAlbumId && !arr.some((a: Album) => a.id === selectedAlbumId)) {
      setSelectedAlbumId(null);
    }
  }, [selectedAlbumId, setSelectedAlbumId, setAlbums]);
  const { loading, loadError: albumsError, reload: loadAlbums } = useLoad(fetchAlbums, 'Request failed');

  const photosSeqRef = useRef(0);
  const loadPhotos = useCallback(async (albumId: number | null) => {
    const seq = ++photosSeqRef.current;
    setPhotosError('');
    if (!albumId) {
      setPhotos([]);
      return;
    }
    try {
      const list = await fetchAllPages(`/api/gallery/photos?album_id=${albumId}`);
      if (seq === photosSeqRef.current) setPhotos(list);
    } catch (err) {
      if (seq !== photosSeqRef.current) return;
      setPhotos([]);
      // fetchAllPages rejects with an Error.
      setPhotosError((err as Error).message || 'Request failed');
    }
  }, [setPhotos, setPhotosError]);

  useEffect(() => {
    // Never leave another album's photos under this album's title.
    setPhotos([]);
    setEditingPhoto(null);
    loadPhotos(selectedAlbumId);
  }, [selectedAlbumId, loadPhotos, setPhotos, setEditingPhoto]);

  return { loading, albumsError, loadAlbums, loadPhotos };
}
