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
import { changedFields } from '../../core/formFields.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { albumPayload } from './galleryFields.js';
import type { FormEvent } from 'react';
import type { ShowToast } from '../../core/toast.jsx';
import type { Album } from './types.js';
import type { AlbumEditor, AlbumSelection } from './useGalleryState.js';
import type { GalleryAlbumOut } from '../../core/apiTypes/index.js';

/** Create, change and delete albums. */
interface AlbumActionsOptions {
  selection: AlbumSelection;
  editor: AlbumEditor;
  setBusy: (busy: boolean) => void;
  showToast: ShowToast;
}

export function useAlbumActions({ selection, editor, setBusy, showToast }: AlbumActionsOptions) {
  const { selectedAlbumId, setSelectedAlbumId } = selection;
  const {
    editingAlbumId, editingAlbum, albumForm, closeAlbum, setAlbumError,
  } = editor;

  const saveAlbum = async (e: FormEvent) => {
    e.preventDefault();
    setAlbumError(null);
    if (!albumForm.title.trim()) {
      setAlbumError({ message: 'Album title is required', detail: [{ loc: ['title'], msg: 'Album title is required' }] });
      return;
    }
    setBusy(true);
    try {
      const payload = albumPayload(albumForm);
      if (editingAlbumId) {
        const opened = editingAlbum!; // set together with editingAlbumId
        await api(`/api/gallery/albums/${editingAlbumId}`, {
          method: 'PATCH',
          body: JSON.stringify(changedFields(payload, albumPayload(opened))),
          opened,
        });
        showToast('Album updated', 'ok');
      } else {
        const created = await api<GalleryAlbumOut>('/api/gallery/albums', {
          method: 'POST',
          body: JSON.stringify(payload),
        });
        showToast('Album created', 'ok');
        if (created?.id) setSelectedAlbumId(created.id);
      }
      closeAlbum();
      await refresh('/api/gallery');
    } catch (err) {
      setAlbumError(err);
    } finally {
      setBusy(false);
    }
  };

  const deleteAlbum = async (album: Album) => {
    if (!(await confirmAction({ title: `Delete album "${album.title}" and all its photos?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
    setBusy(true);
    try {
      await api(`/api/gallery/albums/${album.id}`, { method: 'DELETE' });
      showToast('Album deleted', 'ok');
      if (selectedAlbumId === album.id) setSelectedAlbumId(null);
      await refresh('/api/gallery');
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message || 'Failed to delete album', 'error');
    } finally {
      setBusy(false);
    }
  };

  return { saveAlbum, deleteAlbum };
}
