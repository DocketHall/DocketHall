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
import EmptyState from '../../core/EmptyState.jsx';
import AlbumCard from './AlbumCard.jsx';
import type { Album } from './types.js';
import type { AlbumEditor, AlbumSelection } from './useGalleryState.js';

interface AlbumListProps {
  selection: AlbumSelection;
  editor: AlbumEditor;
  loading: boolean;
  albumsError: string;
  loadAlbums: () => void;
  deleteAlbum: (album: Album) => void;
}

export default function AlbumList({ selection, editor, loading, albumsError, loadAlbums, deleteAlbum }: AlbumListProps) {
  const { albums, selectedAlbumId, setSelectedAlbumId } = selection;
  return (
    <div className="card">
      <h2>Albums ({albums.length})</h2>
      {loading ? (
        <LoadingSkeleton variant="table" label="Loading albums…" />
      ) : albumsError ? (
        <div role="alert" className="error-msg">
          Albums could not be loaded: {albumsError}{' '}
          <button type="button" className="btn sm" onClick={loadAlbums}>Try Again</button>
        </div>
      ) : albums.length === 0 ? (
        <EmptyState>No photo albums yet. Create one above to start uploading pictures.</EmptyState>
      ) : (
        <div className="card-grid">
          {albums.map((alb) => (
            <AlbumCard
              key={alb.id}
              alb={alb}
              selectedAlbumId={selectedAlbumId}
              setSelectedAlbumId={setSelectedAlbumId}
              editor={editor}
              deleteAlbum={deleteAlbum}
            />
          ))}
        </div>
      )}
    </div>
  );
}
