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

import { useEffect, useState } from 'react';
import type { ApiError } from '../../core/http.js';
import { useLoadedPages } from '../../core/loaded.js';
import { publicFetch } from '../../core/publicFetch.js';
import type { AlbumDetail, PublicPhoto } from './types.js';
import type { PublicAlbumPageOut } from '../../core/apiTypes/index.js';

/** An album with a page of its photos, or null when there is no such album. */
type AlbumPage = PublicAlbumPageOut | null;

/** The server does not say how long its pages are. Only one without photos is surely past the end. */
const PAGES = { rowsOf: (page: AlbumPage): PublicPhoto[] => page?.photos ?? [], moreAfter: (page: AlbumPage) => Boolean(page?.photos.length) };

async function loadPage(address: string): Promise<AlbumPage> {
  try {
    return await publicFetch<PublicAlbumPageOut>(address);
  } catch (err) {
    // Only publicFetch's ApiError carries a status; a network failure has none.
    if ((err as ApiError).status === 404 && !address.includes('?')) return null;
    throw err;
  }
}

/** The album that the visitor opened or that the address names, with as many of its photos as were asked for. */
export function useOpenAlbum(initialAlbumSlug: string, onSlugChange?: (slug: string) => void) {
  // `tell`: the address does not name this album yet. It does once the album is there.
  const [wanted, setWanted] = useState({ ref: initialAlbumSlug, tell: false });
  const pages = useLoadedPages(wanted.ref ? `/api/gallery/public/albums/${encodeURIComponent(wanted.ref)}` : null, PAGES, loadPage);
  const { first, items: photos, hasMore, reload, loadMore, change } = pages;
  const [moreBusy, setMoreBusy] = useState(false);

  useEffect(() => { setWanted({ ref: initialAlbumSlug, tell: false }); }, [initialAlbumSlug]);

  const slug = first ? first.slug || String(first.id) : '';
  useEffect(() => {
    if (!wanted.tell || !slug) return;
    setWanted((now) => ({ ...now, tell: false }));
    onSlugChange?.(slug);
  }, [wanted.tell, slug, onSlugChange]);

  function openAlbum(ref: string) {
    if (ref && ref === wanted.ref) void reload(); // it could not be loaded, and was pressed again
    setWanted({ ref, tell: Boolean(ref) });
    if (!ref) onSlugChange?.('');
  }

  async function loadMorePhotos() {
    setMoreBusy(true);
    await loadMore();
    setMoreBusy(false);
  }

  // The count is of when the album was opened, so the last page has the last word.
  const album: AlbumDetail | null = first ? { ...first, photos, photo_count: hasMore ? first.photo_count : photos.length } : null;
  let problem: { message: string; retry: () => unknown } | null = null;
  if (pages.error) problem = { message: `This album could not be loaded: ${pages.error}`, retry: reload };
  else if (pages.moreError) problem = { message: `More photos could not be loaded: ${pages.moreError}`, retry: loadMorePhotos };

  const setLikes = (photoId: number, likes: number) => change((page) => page && {
    ...page, photos: page.photos.map((p) => (p.id === photoId ? { ...p, likes_count: likes } : p)),
  });

  return { album, photos, missing: first === null, problem, openAlbum, moreBusy, loadMorePhotos, setLikes };
}
