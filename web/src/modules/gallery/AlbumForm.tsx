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
import Field from '../../core/Field.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import type { Ref } from 'react';
import { api } from '../../core/api.js';
import { useAppForm } from '../../core/form.js';
import { changedFields } from '../../core/formFields.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { GalleryAlbumOut } from '../../core/apiTypes/index.js';
import { EMPTY_ALBUM, albumPayload, needed } from './galleryFields.js';
import type { Album } from './types.js';

interface AlbumFormProps {
  /** Null for a new album. */
  album: Album | null;
  headingRef: Ref<HTMLHeadingElement>;
  savedCount: number;
  onClose: () => void;
  onCreated: (id: number) => void;
}

export default function AlbumForm({ album, headingRef, savedCount, onClose, onCreated }: AlbumFormProps) {
  const showToast = useToast();
  const form = useAppForm({
    values: album ? { ...EMPTY_ALBUM, ...albumPayload(album) } : EMPTY_ALBUM,
    record: album?.id ?? null,
    blankAfter: !album,
    send: async (values) => {
      if (!values.title.trim()) throw needed('title', 'Album title is required');
      const payload = albumPayload(values);
      if (!album) return api<GalleryAlbumOut>('/api/gallery/albums', { method: 'POST', body: JSON.stringify(payload) });
      const changes = changedFields(payload, albumPayload(album));
      return api<GalleryAlbumOut>(`/api/gallery/albums/${album.id}`, { method: 'PATCH', body: JSON.stringify(changes), opened: album });
    },
    done: async (saved) => {
      showToast(album ? 'Album updated' : 'Album created', 'ok');
      if (!album) onCreated(saved.id);
      onClose();
      await refresh('/api/gallery');
    },
  });
  return (
    <CreatePanel label="+ Add Album" editing={Boolean(album)} savedCount={savedCount}>
      <div className="card">
        <h2 ref={headingRef} tabIndex={-1}>{album ? 'Edit Album' : 'Create Photo Album'}</h2>
        <Form of={form}>
          <div className="row">
            <Field label="Album Title" className="field-main" required>
              <input
                id="gal-album-title" placeholder="e.g. Summer Concert Series 2026"
                {...form.register('title')}
              />
            </Field>
            <div className="field input-xs">
              <label htmlFor="gal-album-sort">Sort Order</label>
              <input
                id="gal-album-sort"
                type="number"
                {...form.register('sort_order')}
              />
            </div>
          </div>
          <div className="field">
            <label htmlFor="gal-album-desc">Description</label>
            <input
              id="gal-album-desc"
              placeholder="Short summary shown under the album title"
              {...form.register('description')}
            />
          </div>
          <div className="cluster-section">
            <label className="icon-label">
              <input
                type="checkbox"
                {...form.register('is_public')}
              />
              Show on Public Gallery
            </label>
            <label className="icon-label">
              <input
                type="checkbox"
                {...form.register('allow_likes')}
              />
              Allow Thumbs-Up Favorites
            </label>
          </div>
          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={form.busy}>
              {album ? 'Save Album' : '+ Create Album'}
            </BusyButton>
            {album && (
              <button
                type="button"
                className="btn"
                onClick={onClose}
              >
                Cancel
              </button>
            )}
          </div>
        </Form>
      </div>
    </CreatePanel>
  );
}
