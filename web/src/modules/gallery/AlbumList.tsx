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

import LoadingSkeleton from '../../core/LoadingSkeleton.jsx';
import LoadError from '../../core/LoadError.jsx';
import EmptyState from '../../core/EmptyState.jsx';
import AlbumCard from './AlbumCard.jsx';
import type { Album } from './types.js';
import { api } from '../../core/api.js';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { refresh, type Loaded } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { GalleryAlbumOut } from '../../core/apiTypes/index.js';

interface AlbumListProps {
  selectedId: number | null;
  onSelect: (id: number | null) => void;
  onEdit: (album: Album) => void;
  albums: Album[];
  albumList: Loaded<GalleryAlbumOut[]>;
}

export default function AlbumList({ selectedId, onSelect, onEdit, albums, albumList }: AlbumListProps) {
  const showToast = useToast();

  const deleteAlbum = async (album: Album) => {
    if (!(await confirmAction({ title: `Delete album "${album.title}" and all its photos?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
    try {
      await api(`/api/gallery/albums/${album.id}`, { method: 'DELETE' });
      showToast('Album deleted', 'ok');
      if (selectedId === album.id) onSelect(null);
      await refresh('/api/gallery');
    } catch (err) {
      // api() rejects with an Error.
      showToast((err as Error).message || 'Failed to delete album', 'error');
    }
  };

  return (
    <div className="card">
      <h2>Albums ({albums.length})</h2>
      {albumList.loading ? (
        <LoadingSkeleton variant="table" label="Loading albums…" />
      ) : albumList.error ? (
        <LoadError what="Albums" message={albumList.error} onRetry={albumList.reload} />
      ) : albums.length === 0 ? (
        <EmptyState>No photo albums yet. Create one above to start uploading pictures.</EmptyState>
      ) : (
        <div className="card-grid">
          {albums.map((alb) => (
            <AlbumCard
              key={alb.id}
              alb={alb}
              selectedAlbumId={selectedId}
              setSelectedAlbumId={onSelect}
              onEdit={onEdit}
              deleteAlbum={deleteAlbum}
            />
          ))}
        </div>
      )}
    </div>
  );
}
