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

import CreatePanel from '../../core/CreatePanel.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import { EMPTY_ALBUM } from './galleryFields.js';

export default function AlbumForm({ editor, savedCount, busy, saveAlbum }) {
  const { editingAlbumId, setEditingAlbumId, albumHeadingRef, albumError, albumForm, setAlbumForm } = editor;
  return (
    <CreatePanel label="+ Add Album" editing={Boolean(editingAlbumId)} savedCount={savedCount}>
      <div className="card u-mb-100">
        <h2 ref={albumHeadingRef} tabIndex={-1} className="u-mt-0">{editingAlbumId ? 'Edit Album' : 'Create Photo Album'}</h2>
        <form onSubmit={saveAlbum}>
          <FormError error={albumError} fields={{ title: 'gal-album-title', sort_order: 'gal-album-sort', description: 'gal-album-desc' }} />
          <div className="row">
            <div className="field u-flex-2 u-minw-220px">
              <label htmlFor="gal-album-title">Album Title (required)</label>
              <input
                id="gal-album-title"
                required
                placeholder="e.g. Summer Concert Series 2026"
                value={albumForm.title}
                onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, title: value })); }}
              />
            </div>
            <div className="field u-w-120px">
              <label htmlFor="gal-album-sort">Sort Order</label>
              <input
                id="gal-album-sort"
                type="number"
                value={albumForm.sort_order}
                onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, sort_order: value })); }}
              />
            </div>
          </div>
          <div className="field">
            <label htmlFor="gal-album-desc">Description</label>
            <input
              id="gal-album-desc"
              placeholder="Short summary shown under the album title"
              value={albumForm.description}
              onChange={(e) => { const { value } = e.target; setAlbumForm((f) => ({ ...f, description: value })); }}
            />
          </div>
          <div className="u-display-flex u-gap-125 u-wrap-wrap u-mb-75">
            <label className="u-display-inline-flex u-items-center u-gap-35">
              <input
                type="checkbox"
                className="u-w-auto"
                checked={albumForm.is_public}
                onChange={(e) => { const { checked } = e.target; setAlbumForm((f) => ({ ...f, is_public: checked })); }}
              />
              Show on Public Gallery
            </label>
            <label className="u-display-inline-flex u-items-center u-gap-35">
              <input
                type="checkbox"
                className="u-w-auto"
                checked={albumForm.allow_likes}
                onChange={(e) => { const { checked } = e.target; setAlbumForm((f) => ({ ...f, allow_likes: checked })); }}
              />
              Allow Thumbs-Up Favorites
            </label>
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy}>
              {editingAlbumId ? 'Save Album' : '+ Create Album'}
            </BusyButton>
            {editingAlbumId && (
              <button
                type="button"
                className="btn"
                onClick={() => {
                  setEditingAlbumId(null);
                  setAlbumForm({ ...EMPTY_ALBUM });
                }}
              >
                Cancel
              </button>
            )}
          </div>
        </form>
      </div>
    </CreatePanel>
  );
}
