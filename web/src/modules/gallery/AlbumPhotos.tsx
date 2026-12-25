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

import EmptyState from '../../core/EmptyState.jsx';
import Pagination from '../../core/Pagination.jsx';
import PhotoCard from './PhotoCard.jsx';
import PhotoEditForm from './PhotoEditForm.jsx';
import PhotoUploadForm from './PhotoUploadForm.jsx';
import type { Album, Photo } from './types.js';
import type { AlbumSelection, PhotoEditor, PhotoList } from './useGalleryState.js';
import type { PhotoActions } from './usePhotoActions.js';

/** The open album: upload form, photo being edited, and the photos. */
interface AlbumPhotosProps {
  selectedAlbum: Album;
  selection: AlbumSelection;
  photoList: PhotoList;
  editor: PhotoEditor;
  busy: boolean;
  actions: PhotoActions;
  loadPhotos: (albumId: number | null) => void;
}

export default function AlbumPhotos({ selectedAlbum, selection, photoList, editor, busy, actions, loadPhotos }: AlbumPhotosProps) {
  const { selectedAlbumId, photosHeadingRef, uploadError } = selection;
  const { photos, photosPg, photosError } = photoList;
  const { editingPhoto, setEditingPhoto } = editor;
  return (
    <div className="card">
      <h2 ref={photosHeadingRef} tabIndex={-1}>Photos in &ldquo;{selectedAlbum.title}&rdquo;</h2>
      <PhotoUploadForm editor={editor} uploadError={uploadError} busy={busy} uploadPhoto={actions.uploadPhoto} />

      {editingPhoto && (
        <PhotoEditForm editor={editor} busy={busy} savePhotoEdit={actions.savePhotoEdit} />
      )}

      {photosError ? (
        <div role="alert" className="error-msg">
          Photos could not be loaded: {photosError}{' '}
          <button type="button" className="btn sm" onClick={() => loadPhotos(selectedAlbumId)}>Try Again</button>
        </div>
      ) : photos.length === 0 ? (
        <EmptyState>No photos in this album yet.</EmptyState>
      ) : (
        <div className="card-grid">
          {photosPg.pageItems.map((p: Photo) => (
            <PhotoCard key={p.id} p={p} coverPhotoId={selectedAlbum.cover_photo_id} setEditingPhoto={setEditingPhoto} actions={actions} />
          ))}
        </div>
      )}
      <Pagination
        page={photosPg.page} totalPages={photosPg.totalPages} totalItems={photosPg.totalItems} pageSize={photosPg.pageSize}
        onPageChange={photosPg.setPage} onPageSizeChange={photosPg.setPageSize}
      />
    </div>
  );
}
