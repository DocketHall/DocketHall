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

import { useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../api.js';
import { fetchAllPages } from '../fetchAllPages.js';
import type { GalleryPhoto } from '../componentTypes.js';
import type { GalleryAlbumOut, GalleryPhotoOut } from '../apiTypes/index.js';

/** The gallery picker's state, kept while it is closed. */
export type { GalleryPhoto };

export function useGalleryPicker(insertImageMarkdown: (url: string, alt?: string, caption?: string) => void) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const [pickerLoading, setPickerLoading] = useState(false);
  const [galleryPhotos, setGalleryPhotos] = useState<GalleryPhoto[]>([]);
  const [galleryAlbums, setGalleryAlbums] = useState<{ id: number; title?: string }[]>([]);
  const [galleryQuery, setGalleryQuery] = useState('');
  const [galleryUnavailable, setGalleryUnavailable] = useState(false);
  const [quickUploadFile, setQuickUploadFile] = useState<File | null>(null);
  const [quickAlbumId, setQuickAlbumId] = useState('');
  const [quickAlt, setQuickAlt] = useState('');
  const [quickBusy, setQuickBusy] = useState(false);
  const [quickErr, setQuickErr] = useState('');

  const openPhotoPicker = async () => {
    setPickerOpen(true);
    setQuickUploadFile(null);
    setQuickAlt('');
    setPickerLoading(true);
    setQuickErr('');
    setGalleryUnavailable(false);
    try {
      const [photoList, albumList] = await Promise.all([
        fetchAllPages<GalleryPhotoOut>('/api/gallery/photos', { firstPageBare: true }),
        api<GalleryAlbumOut[]>('/api/gallery/albums').catch(() => []),
      ]);
      setGalleryPhotos(Array.isArray(photoList) ? photoList : []);
      const albs = Array.isArray(albumList) ? albumList : [];
      setGalleryAlbums(albs);
      if (albs.length > 0 && !quickAlbumId) setQuickAlbumId(String(albs[0].id));
    } catch {
      setGalleryUnavailable(true);
    } finally {
      setPickerLoading(false);
    }
  };

  const handleQuickUpload = async (e: FormEvent) => {
    e.preventDefault();
    if (!quickAlbumId || !quickUploadFile) {
      setQuickErr('Select an album and an image file.');
      return;
    }
    if (!quickAlt.trim()) {
      setQuickErr('Alternative (Alt) Text is required.');
      return;
    }
    setQuickBusy(true);
    setQuickErr('');
    try {
      const fd = new FormData();
      fd.append('file', quickUploadFile);
      fd.append('alt_text', quickAlt.trim());
      fd.append('title', quickAlt.trim().slice(0, 60));
      const created = await api<GalleryPhotoOut>(`/api/gallery/albums/${quickAlbumId}/photos`, {
        method: 'POST',
        body: fd,
      });
      if (created?.image_url) {
        insertImageMarkdown(created.image_url, created.alt_text, created.caption);
        setPickerOpen(false);
      }
    } catch (err) {
      setQuickErr((err as Error).message || 'Upload failed');
    } finally {
      setQuickBusy(false);
    }
  };

  return {
    pickerOpen, setPickerOpen, pickerLoading, galleryPhotos, galleryAlbums, galleryQuery, setGalleryQuery,
    galleryUnavailable, setQuickUploadFile, quickAlbumId, setQuickAlbumId, quickAlt, setQuickAlt,
    quickBusy, quickErr, openPhotoPicker, handleQuickUpload,
  };
}
