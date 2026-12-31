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
import { refresh } from '../../core/loaded.js';
import { confirmAction, useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import type { Photo } from './types.js';

export type PhotoActions = Omit<ReturnType<typeof usePhotoActions>, 'confirmDialog'>;

/** What the buttons under a photo of the album do. */
export function usePhotoActions(albumId: number) {
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();

  const setAlbumCover = async (photoId: number) => {
    try {
      await api(`/api/gallery/albums/${albumId}`, {
        method: 'PATCH',
        body: JSON.stringify({ cover_photo_id: photoId }),
      });
      showToast('Album cover updated', 'ok');
      await refresh('/api/gallery');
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
      await refresh('/api/gallery');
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

  return { setAlbumCover, deletePhoto, copyMarkdown, confirmDialog };
}
