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
    <div className="item-card u-display-flex u-dir-column u-gap-35">
      <img
        src={p.image_url}
        alt={p.alt_text}
        className="u-w-full u-h-150px u-object-fit-cover u-radius-6px"
      />
      <div className="between">
        <strong className="u-fs-92">{p.title}</strong>
        {isCover && <span className="badge">Cover</span>}
      </div>
      <div className="muted u-fs-78">Alt: {p.alt_text}</div>
      {p.caption && <div className="u-fs-82">{p.caption}</div>}
      {p.credit && <div className="muted u-fs-76">Credit: {p.credit}</div>}
      <div className="muted u-fs-75">
        👍 {p.likes_count || 0} · {photoStatus(p)}
        {p.expires_at ? ` · Stops ${formatDate(p.expires_at)}` : ''}
      </div>
      <div className="actions u-mt-auto u-wrap-wrap">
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
