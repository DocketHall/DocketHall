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

import { useEffect, useState } from 'react';
import { usePagination } from '../../core/Pagination.jsx';
import { useUrlItemId } from '../../core/useUrlTab.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import { EMPTY_ALBUM, EMPTY_PHOTO_FORM } from './galleryFields.js';
import type { Album, EditingPhoto, Photo } from './types.js';

export type AlbumSelection = ReturnType<typeof useAlbumSelection>;
export type PhotoList = ReturnType<typeof usePhotoList>;
export type AlbumEditor = ReturnType<typeof useAlbumEditor>;
export type PhotoEditor = ReturnType<typeof usePhotoEditor>;

/** The albums, which one is open (from the address), and the upload error for it. */
export function useAlbumSelection(initialAlbumId: number | null) {
  const [albums, setAlbums] = useState<Album[]>([]);
  const [selectedAlbumId, setSelectedAlbumId] = useUrlItemId('gallery-manage', initialAlbumId);
  const photosHeadingRef = useViewFocus(selectedAlbumId, { ready: Boolean(selectedAlbumId) });
  const [uploadError, setUploadError] = useState<unknown>(null);
  useEffect(() => { setUploadError(null); }, [selectedAlbumId]);
  return { albums, setAlbums, selectedAlbumId, setSelectedAlbumId, photosHeadingRef, uploadError, setUploadError };
}

/** The photos of the open album. */
export function usePhotoList() {
  const [photos, setPhotos] = useState<Photo[]>([]);
  const photosPg = usePagination(photos, 50);
  const [photosError, setPhotosError] = useState('');
  return { photos, setPhotos, photosPg, photosError, setPhotosError };
}

/** The album create and edit form. */
export function useAlbumEditor() {
  const [editingAlbumId, setEditingAlbumId] = useState<number | null>(null);
  const albumHeadingRef = useViewFocus(editingAlbumId);
  const [albumError, setAlbumError] = useState<unknown>(null);
  useEffect(() => { setAlbumError(null); }, [editingAlbumId]);
  const [editingAlbum, setEditingAlbum] = useState<Album | null>(null);
  const [albumForm, setAlbumForm] = useState({ ...EMPTY_ALBUM });
  const startEditAlbum = (album: Album) => {
    setEditingAlbumId(album.id);
    setEditingAlbum(album);
    setAlbumForm({
      title: album.title,
      description: album.description || '',
      sort_order: album.sort_order || 0,
      is_public: album.is_public,
      allow_likes: album.allow_likes,
    });
  };
  const closeAlbum = () => {
    setEditingAlbumId(null);
    setAlbumForm({ ...EMPTY_ALBUM });
  };
  return {
    editingAlbumId, setEditingAlbumId, albumHeadingRef, albumError, setAlbumError,
    editingAlbum, albumForm, setAlbumForm, startEditAlbum, closeAlbum,
  };
}

/** The new photo being uploaded and the photo being edited. */
export function usePhotoEditor() {
  const [photoFile, setPhotoFile] = useState<File | null>(null);
  const [photoInputKey, setPhotoInputKey] = useState(0);
  const [photoForm, setPhotoForm] = useState({ ...EMPTY_PHOTO_FORM });

  // Photo edit
  const [editingPhoto, setEditingPhoto] = useState<EditingPhoto | null>(null);
  const photoHeadingRef = useViewFocus(editingPhoto?.id);
  const [photoError, setPhotoError] = useState<unknown>(null);
  useEffect(() => { setPhotoError(null); }, [editingPhoto]);
  return {
    photoFile, setPhotoFile, photoInputKey, setPhotoInputKey, photoForm, setPhotoForm,
    editingPhoto, setEditingPhoto, photoHeadingRef, photoError, setPhotoError,
  };
}
