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
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { EMPTY_PHOTO_FORM, photoPayload, photoToForm } from './galleryFields.js';

/** Upload, change and delete the photos of the open album. */
export function usePhotoActions({ selection, editor, loadAlbums, loadPhotos, setBusy, showToast, askConfirm }) {
  const { selectedAlbumId, setUploadError } = selection;
  const {
    photoFile, setPhotoFile, setPhotoInputKey, photoForm, setPhotoForm,
    editingPhoto, setEditingPhoto, setPhotoError,
  } = editor;

  const uploadPhoto = async (e) => {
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
      if (photoForm.publish_at) fd.append('publish_at', new Date(photoForm.publish_at).toISOString());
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

  const savePhotoEdit = async (e) => {
    e.preventDefault();
    setPhotoError(null);
    if (!editingPhoto) return;
    if (!editingPhoto.alt_text.trim()) {
      setPhotoError({ message: 'Alternative (Alt) Text cannot be empty', detail: [{ loc: ['alt_text'], msg: 'Alternative (Alt) Text cannot be empty' }] });
      return;
    }
    setBusy(true);
    try {
      await api(`/api/gallery/photos/${editingPhoto.id}`, {
        method: 'PATCH',
        body: JSON.stringify(changedFields(photoPayload(editingPhoto), photoPayload(photoToForm(editingPhoto.original)))),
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

  const setAlbumCover = async (photoId) => {
    if (!selectedAlbumId) return;
    try {
      await api(`/api/gallery/albums/${selectedAlbumId}`, {
        method: 'PATCH',
        body: JSON.stringify({ cover_photo_id: photoId }),
      });
      showToast('Album cover updated', 'ok');
      await loadAlbums();
    } catch (err) {
      showToast(err.message || 'Failed to set cover photo', 'error');
    }
  };

  const deletePhoto = async (photo) => {
    if (!(await confirmAction(`Delete photo "${photo.title}"?`))) return;
    try {
      await api(`/api/gallery/photos/${photo.id}`, { method: 'DELETE' });
      showToast('Photo deleted', 'ok');
      await Promise.all([loadPhotos(selectedAlbumId), loadAlbums()]);
    } catch (err) {
      showToast(err.message || 'Failed to delete photo', 'error');
    }
  };

  const copyMarkdown = async (photo) => {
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
