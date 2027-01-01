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

import { useOpenRecord } from '../../core/address.js';
import { listOf } from '../../core/loaded.js';
import { usePageTitle } from '../../core/pageTitle.js';
import { useApi } from '../../core/useApi.js';
import { useKeepFocus } from '../../core/useKeepFocus.js';
import { useViewFocus } from '../../core/useViewFocus.js';
import NotFoundNote from '../../core/NotFoundNote.jsx';
import type { GalleryAlbumOut } from '../../core/apiTypes/index.js';
import AlbumForm from './AlbumForm.jsx';
import AlbumList from './AlbumList.jsx';
import AlbumPhotos from './AlbumPhotos.jsx';
import type { Album } from './types.js';
import { useEditedRow } from './useEditedRow.js';

export default function GalleryManagePage() {
  const keepRef = useKeepFocus();
  const albumList = useApi<GalleryAlbumOut[]>('/api/gallery/albums', { fallback: 'Request failed' });
  const albums = listOf(albumList.data);
  const [selectedId, select] = useOpenRecord('gallery-manage');
  const selectedAlbum = albums.find((a) => a.id === selectedId) || null;
  const photosHeadingRef = useViewFocus(selectedId);
  const editing = useEditedRow<Album>('album', albums);

  usePageTitle(selectedAlbum ? `Album: ${selectedAlbum.title}` : null);

  return (
    <section ref={keepRef} id="section-gallery-manage">
      <div className="between gap-below">
        <div>
          <h1 className="flush">Albums &amp; Photos</h1>
          <p className="muted subtitle">
            Organize municipal photos into public albums with accessible alt text, captions, credits, display dates, and slideshows.
          </p>
        </div>
        <a href="/#gallery" target="_blank" rel="noreferrer" className="btn sm">
          View Public Gallery →
        <span className="sr-only"> (opens in new tab)</span></a>
      </div>

      {!albumList.asking && !albumList.error && Boolean(selectedId) && !selectedAlbum && <NotFoundNote what="album" />}
      <AlbumForm album={editing.row} headingRef={editing.headingRef} savedCount={albums.length} onClose={editing.close} onCreated={select} />

      <AlbumList selectedId={selectedId} onSelect={select} onEdit={editing.open} albums={albums} albumList={albumList} />

      {selectedAlbum && <AlbumPhotos key={selectedAlbum.id} album={selectedAlbum} headingRef={photosHeadingRef} />}
    </section>
  );
}
