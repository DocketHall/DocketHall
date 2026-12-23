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

import RowActions from '../../core/RowActions.jsx';

export default function AlbumCard({ alb, selectedAlbumId, setSelectedAlbumId, editor, deleteAlbum }) {
  const { setEditingAlbumId, setEditingAlbum, setAlbumForm } = editor;
  return (
    <div
      className="item-card"
      style={{
        borderColor: selectedAlbumId === alb.id ? 'var(--cd-primary)' : undefined,
        display: 'flex',
        flexDirection: 'column',
        gap: '.45rem',
      }}
    >
      {alb.cover_image_url && (
        <img
          src={alb.cover_image_url}
          alt={`${alb.title} cover`}
          style={{ width: '100%', height: 130, objectFit: 'cover', borderRadius: 6 }}
        />
      )}
      <div className="between">
        <strong>{alb.title}</strong>
        <span className="badge">{alb.photo_count} photo{alb.photo_count === 1 ? '' : 's'}</span>
      </div>
      {alb.description && <div className="muted" style={{ fontSize: '.84rem' }}>{alb.description}</div>}
      <div style={{ fontSize: '.78rem' }} className="muted">
        {alb.is_public ? 'Public' : 'Hidden'} · {alb.allow_likes ? 'Thumbs-up enabled' : 'Likes off'}
      </div>
      <div className="card-actions">
        <RowActions label={`More actions for album ${alb.title}`}>
        <button aria-pressed={selectedAlbumId === alb.id}
          type="button"
          className={`category-chip${selectedAlbumId === alb.id ? ' active' : ''}`}
          aria-label={`${selectedAlbumId === alb.id ? 'Managing Photos' : 'Manage Photos'}: ${alb.title}`}
          onClick={() => setSelectedAlbumId(alb.id)}
        >
          {selectedAlbumId === alb.id ? 'Managing Photos' : 'Manage Photos'}
        </button>
        <button
          type="button"
          className="btn sm"
          aria-label={`Edit album ${alb.title}`}
          onClick={() => {
            setEditingAlbumId(alb.id);
            setEditingAlbum(alb);
            setAlbumForm({
              title: alb.title,
              description: alb.description || '',
              sort_order: alb.sort_order || 0,
              is_public: alb.is_public,
              allow_likes: alb.allow_likes,
            });
          }}
        >
          Edit
        </button>
        <button type="button" className="btn sm danger" aria-label={`Delete album ${alb.title}`} onClick={() => deleteAlbum(alb)}>
          Delete
        </button>
        </RowActions>
      </div>
    </div>
  );
}
