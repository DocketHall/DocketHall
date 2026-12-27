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

import { api } from '../../core/api.js';
import { changedFields } from '../../core/formFields.js';
import { confirmAction, type useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { EMPTY_PHOTO_FORM, photoPayload, photoToForm } from './galleryFields.js';
import type { FormEvent } from 'react';
import type { ShowToast } from '../../core/toast.jsx';
import type { Photo } from './types.js';
import type { AlbumSelection, PhotoEditor } from './useGalleryState.js';
import { cityMoment } from '../../core/cityTime.js';

/** Upload, change and delete the photos of the open album. */
interface PhotoActionsOptions {
  selection: AlbumSelection;
  editor: PhotoEditor;
  loadAlbums: () => Promise<void>;
  loadPhotos: (albumId: number | null) => Promise<void>;
  setBusy: (busy: boolean) => void;
  showToast: ShowToast;
  askConfirm: ReturnType<typeof useConfirmDialog>['askConfirm'];
}

export type PhotoActions = ReturnType<typeof usePhotoActions>;

export function usePhotoActions({ selection, editor, loadAlbums, loadPhotos, setBusy, showToast, askConfirm }: PhotoActionsOptions) {
  const { selectedAlbumId, setUploadError } = selection;
  const {
    photoFile, setPhotoFile, setPhotoInputKey, photoForm, setPhotoForm,
    editingPhoto, setEditingPhoto, setPhotoError,
  } = editor;

  const uploadPhoto = async (e: FormEvent) => {
    e.preventDefault();
    setUploadError(null);
    if (!selectedAlbumId || !photoFile) {
      setUploadError({ message: 'Please choose an image file to upload', detail: [{ loc: ['file'], msg: 'Please choose an image file to upload' }] });
      return;
    }
    if (!photoForm.alt_text.trim()) {
      setUploadError({ message: 'Alternative (Alt) Text is required for WCAG accessibility', detail: [{ loc: ['alt_text'], msg: 'Alternative (Alt) Text is required for WCAG accessibility' }] });
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', photoFile);
      fd.append('title', photoForm.title.trim());
      fd.append('alt_text', photoForm.alt_text.trim());
      fd.append('caption', photoForm.caption.trim());
      fd.append('credit', photoForm.credit.trim());
      fd.append('is_published', photoForm.is_published ? 'true' : 'false');
      if (photoForm.publish_at) fd.append('publish_at', cityMoment(photoForm.publish_at).toISOString());
      if (photoForm.expires_at) fd.append('expires_at', photoForm.expires_at);
      fd.append('set_as_cover', photoForm.set_as_cover ? 'true' : 'false');
      await api(`/api/gallery/albums/${selectedAlbumId}/photos`, {
        method: 'POST',
        body: fd,
      });
      showToast('Photo uploaded to album', 'ok');
      setPhotoFile(null);
      setPhotoInputKey((k) => k + 1);
      setPhotoForm({ ...EMPTY_PHOTO_FORM });
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      setUploadError(err);
    } finally {
      setBusy(false);
    }
  };

  const savePhotoEdit = async (e: FormEvent) => {
    e.preventDefault();
    setPhotoError(null);
    if (!editingPhoto) return;
    if (!editingPhoto.alt_text.trim()) {
      setPhotoError({ message: 'Alternative (Alt) Text cannot be empty', detail: [{ loc: ['alt_text'], msg: 'Alternative (Alt) Text cannot be empty' }] });
      return;
    }
    setBusy(true);
    try {
      const opened = editingPhoto.original;
      await api(`/api/gallery/photos/${editingPhoto.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changedFields(photoPayload(editingPhoto), photoPayload(photoToForm(opened)))),
        opened,
      });
      showToast('Photo details updated', 'ok');
      setEditingPhoto(null);
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      setPhotoError(err);
    } finally {
      setBusy(false);
    }
  };

  const setAlbumCover = async (photoId: number) => {
    if (!selectedAlbumId) return;
    try {
      await api(`/api/gallery/albums/${selectedAlbumId}`, {
        method: 'PATCH',
        body: JSON.stringify({ cover_photo_id: photoId }),
      });
      showToast('Album cover updated', 'ok');
      await loadAlbums();
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message || 'Failed to set cover photo', 'error');
    }
  };

  const deletePhoto = async (photo: Photo) => {
    if (!(await confirmAction({ title: `Delete photo "${photo.title}"?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
    try {
      await api(`/api/gallery/photos/${photo.id}`, { method: 'DELETE' });
      showToast('Photo deleted', 'ok');
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      showToast((err as Error).message || 'Failed to delete photo', 'error');
    }
  };

  const copyMarkdown = async (photo: Photo) => {
    const md = `![${photo.alt_text}](${photo.image_url})`;
    try {
      await navigator.clipboard.writeText(md);
      showToast('Copied image Markdown for Blog Posts & Pages', 'ok');
    } catch {
      await askConfirm({
        title: 'Copy Image Markdown',
        message: 'Clipboard access is unavailable. Copy the Markdown below:',
        promptLabel: 'Image Markdown',
        promptDefault: md,
        confirmLabel: 'Done',
        cancelLabel: 'Close',
      });
    }
  };

  return { uploadPhoto, savePhotoEdit, setAlbumCover, deletePhoto, copyMarkdown };
}
