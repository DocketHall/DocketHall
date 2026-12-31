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
import { useConfirmDialog } from '../../core/ConfirmDialog.jsx';
import { useToast } from '../../core/toast.jsx';
import { usePageTitle } from '../../core/pageTitle.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import AlbumForm from './AlbumForm.jsx';
import AlbumList from './AlbumList.jsx';
import AlbumPhotos from './AlbumPhotos.jsx';
import { useAlbumActions } from './useAlbumActions.js';
import { useGalleryData } from './useGalleryData.js';
import { useAlbumEditor, useAlbumSelection, usePhotoEditor, usePhotoList } from './useGalleryState.js';
import { usePhotoActions } from './usePhotoActions.js';
import { photoToForm } from './galleryFields.js';
import { useEditAddress } from '../../core/useEditAddress.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';

export default function GalleryManagePage({ initialAlbumId = null }: { initialAlbumId?: number | null }) {
  const keepRef = useKeepFocus();
  const showToast = useToast();
  const { askConfirm, confirmDialog } = useConfirmDialog();
  const selection = useAlbumSelection(initialAlbumId);
  const photoList = usePhotoList();
  const [busy, setBusy] = useState(false);
  const albumEditor = useAlbumEditor();
  const photoEditor = usePhotoEditor();
  const { loading, albumsError, loadAlbums, loadPhotos } = useGalleryData({
    selection, photoList, setEditingPhoto: photoEditor.setEditingPhoto,
  });
  const { albums, selectedAlbumId } = selection;
  const { editingPhoto, setEditingPhoto } = photoEditor;
  useEditAddress('album', {
    rows: albums, editingId: albumEditor.editingAlbumId, open: albumEditor.startEditAlbum, close: albumEditor.closeAlbum,
  });
  // The photos are those of the open album, which has an address of its own.
  useEditAddress('photo', {
    rows: photoList.photos, editingId: editingPhoto?.id,
    open: (p) => setEditingPhoto({ ...photoToForm(p), original: p }), close: () => setEditingPhoto(null),
  });

  const selectedAlbum = albums.find((a) => a.id === selectedAlbumId) || null;

  const { saveAlbum, deleteAlbum } = useAlbumActions({
    selection, editor: albumEditor, loadAlbums, setBusy, showToast,
  });
  const photoActions = usePhotoActions({
    selection, editor: photoEditor, loadAlbums, loadPhotos, setBusy, showToast, askConfirm,
  });

  usePageTitle(selectedAlbum ? `Album: ${selectedAlbum.title}` : null);

  return (
    <section ref={keepRef} id="section-gallery-manage">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Albums &amp; Photos</h1>
          <p className="muted subtitle">
            Organize municipal photos into public albums with accessible alt text, captions, credits, display dates, and slideshows.
          </p>
        </div>
        <a href="/#gallery" target="_blank" rel="noreferrer" className="btn sm">
          View Public Gallery →
        <span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {!loading && !albumsError && Boolean(selectedAlbumId) && !selectedAlbum && <NotFoundNote what="album" />}
      <AlbumForm editor={albumEditor} savedCount={albums.length} busy={busy} saveAlbum={saveAlbum} />

      <AlbumList
        selection={selection}
        editor={albumEditor}
        loading={loading}
        albumsError={albumsError}
        loadAlbums={loadAlbums}
        deleteAlbum={deleteAlbum}
      />

      {selectedAlbum && (
        <AlbumPhotos
          selectedAlbum={selectedAlbum}
          selection={selection}
          photoList={photoList}
          editor={photoEditor}
          busy={busy}
          actions={photoActions}
          loadPhotos={loadPhotos}
        />
      )}
      {confirmDialog}
    </section>
  );
}
