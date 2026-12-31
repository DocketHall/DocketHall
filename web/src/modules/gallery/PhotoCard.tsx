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
import Tag from '../../core/Tag.jsx';
import { openInstead } from '../../core/useEditAddress.js';
import { photoStatus, photoToForm } from './galleryFields.js';
import type { EditingPhoto, Photo } from './types.js';
import type { PhotoActions } from './usePhotoActions.js';

interface PhotoCardProps {
  p: Photo;
  coverPhotoId: number | null;
  setEditingPhoto: (photo: EditingPhoto) => void;
  actions: PhotoActions;
}

export default function PhotoCard({ p, coverPhotoId, setEditingPhoto, actions }: PhotoCardProps) {
  const { setAlbumCover, copyMarkdown, deletePhoto } = actions;
  const isCover = coverPhotoId === p.id;
  return (
    <div className="item-card stack-sm">
      <img
        src={p.image_url}
        alt={p.alt_text}
        className="svc-photo"
      />
      <div className="between">
        <strong className="small-text">{p.title}</strong>
        {isCover && <Tag>Cover</Tag>}
      </div>
      <div className="muted small-text">Alt: {p.alt_text}</div>
      {p.caption && <div className="small-text">{p.caption}</div>}
      {p.credit && <div className="muted small-text">Credit: {p.credit}</div>}
      <div className="muted small-text">
        👍 {p.likes_count || 0} · {photoStatus(p)}
        {p.expires_at ? ` · Stops ${formatDate(p.expires_at)}` : ''}
      </div>
      <div className="actions card-actions">
        {!isCover && (
          <button type="button" className="btn sm" aria-label={`Set Cover: ${p.title || 'photo'}`} onClick={() => setAlbumCover(p.id)}>
            Set Cover
          </button>
        )}
        <button type="button" className="btn sm" aria-label={`Copy for Blog: ${p.title || 'photo'}`} onClick={() => copyMarkdown(p)}>
          Copy for Blog
        </button>
        <button type="button" className="btn sm" aria-label={`Edit photo ${p.title || p.id}`} onClick={() => openInstead(() => setEditingPhoto({ ...photoToForm(p), original: p }))}>
          Edit
        </button>
        <button type="button" className="btn sm danger" aria-label={`Delete photo ${p.title || p.id}`} onClick={() => deletePhoto(p)}>
          Delete
        </button>
      </div>
    </div>
  );
}
