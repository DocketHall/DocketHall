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

import { formatDate } from '../../core/api.js';
import { photoStatus, photoToForm } from './galleryFields.js';

export default function PhotoCard({ p, coverPhotoId, setEditingPhoto, actions }) {
  const { setAlbumCover, copyMarkdown, deletePhoto } = actions;
  const isCover = coverPhotoId === p.id;
  return (
    <div className="item-card" style={{ display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
      <img
        src={p.image_url}
        alt={p.alt_text}
        style={{ width: '100%', height: 150, objectFit: 'cover', borderRadius: 6 }}
      />
      <div className="between">
        <strong style={{ fontSize: '.92rem' }}>{p.title}</strong>
        {isCover && <span className="badge">Cover</span>}
      </div>
      <div className="muted" style={{ fontSize: '.78rem' }}>Alt: {p.alt_text}</div>
      {p.caption && <div style={{ fontSize: '.82rem' }}>{p.caption}</div>}
      {p.credit && <div className="muted" style={{ fontSize: '.76rem' }}>Credit: {p.credit}</div>}
      <div className="muted" style={{ fontSize: '.75rem' }}>
        👍 {p.likes_count || 0} · {photoStatus(p)}
        {p.expires_at ? ` · Stops ${formatDate(p.expires_at)}` : ''}
      </div>
      <div className="actions" style={{ marginTop: 'auto', flexWrap: 'wrap' }}>
        {!isCover && (
          <button type="button" className="btn sm" aria-label={`Set Cover: ${p.title || 'photo'}`} onClick={() => setAlbumCover(p.id)}>
            Set Cover
          </button>
        )}
        <button type="button" className="btn sm" aria-label={`Copy for Blog: ${p.title || 'photo'}`} onClick={() => copyMarkdown(p)}>
          Copy for Blog
        </button>
        <button type="button" className="btn sm" aria-label={`Edit photo ${p.title || p.id}`} onClick={() => setEditingPhoto({ ...photoToForm(p), original: p })}>
          Edit
        </button>
        <button type="button" className="btn sm danger" aria-label={`Delete photo ${p.title || p.id}`} onClick={() => deletePhoto(p)}>
          Delete
        </button>
      </div>
    </div>
  );
}
