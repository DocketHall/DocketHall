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
import LoadError from '../../core/LoadError.jsx';
import Pagination, { usePagination } from '../../core/Pagination.jsx';
import PhotoCard from './PhotoCard.jsx';
import PhotoEditForm from './PhotoEditForm.jsx';
import PhotoUploadForm from './PhotoUploadForm.jsx';
import type { Album, Photo } from './types.js';
import type { Ref } from 'react';
import { listOf } from '../../core/loaded.js';
import { useRows } from '../../core/useApi.js';
import type { GalleryPhotoOut } from '../../core/apiTypes/index.js';
import { useEditedRow } from './useEditedRow.js';
import { usePhotoActions } from './usePhotoActions.js';

interface AlbumPhotosProps {
  album: Album;
  headingRef: Ref<HTMLHeadingElement>;
}

/** The open album: upload form, photo being edited, and the photos. Give it another `key` for another album. */
export default function AlbumPhotos({ album, headingRef }: AlbumPhotosProps) {
  const photoList = useRows<GalleryPhotoOut>(`/api/gallery/photos?album_id=${album.id}`, { fallback: 'Request failed' });
  const photos = listOf(photoList.data);
  const photosPg = usePagination(photos, 50);
  const editing = useEditedRow<Photo>('photo', photos);
  const { confirmDialog, ...actions } = usePhotoActions(album.id);
  return (
    <div className="card">
      <h2 ref={headingRef} tabIndex={-1}>Photos in &ldquo;{album.title}&rdquo;</h2>
      <PhotoUploadForm albumId={album.id} />

      {editing.row && <PhotoEditForm photo={editing.row} headingRef={editing.headingRef} onClose={editing.close} />}

      {photoList.error ? (
        <LoadError what="Photos" message={photoList.error} onRetry={photoList.reload} />
      ) : photos.length === 0 ? (
        <EmptyState>No photos in this album yet.</EmptyState>
      ) : (
        <div className="card-grid">
          {photosPg.pageItems.map((p: Photo) => (
            <PhotoCard key={p.id} p={p} coverPhotoId={album.cover_photo_id} onEdit={editing.open} actions={actions} />
          ))}
        </div>
      )}
      <Pagination
        page={photosPg.page} totalPages={photosPg.totalPages} totalItems={photosPg.totalItems} pageSize={photosPg.pageSize}
        onPageChange={photosPg.setPage} onPageSizeChange={photosPg.setPageSize}
      />
      {confirmDialog}
    </div>
  );
}
