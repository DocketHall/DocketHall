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

import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { reply, serveFetch } from '../../../test/fetch.js';
import GalleryPublicTab from '../GalleryPublicTab.jsx';

const album = (id, title) => ({ id, slug: `a${id}`, title, photo_count: 1, is_public: true, allow_likes: true });

describe('GalleryPublicTab', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('says when albums or an album cannot be loaded', async () => {
    let ok = false;
    vi.stubGlobal('fetch', vi.fn(async (url) => {
      if (!ok || url.endsWith('/a1')) return { ok: false, status: 503, json: async () => ({ detail: 'Busy' }) };
      return { ok: true, status: 200, json: async () => [album(1, 'Parks')] };
    }));
    render(<GalleryPublicTab />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Busy');
    ok = true;
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    fireEvent.click(await screen.findByRole('button', { name: /Open Album: Parks/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('This album could not be loaded');
  });

  it('opens an album under its address, and shows more of its photos and their likes', async () => {
    const photo = (id) => ({ id, title: `Photo ${id}`, alt_text: 'A park', image_url: `/p/${id}`, likes_count: 0 });
    const page = (...photos) => () => reply({ ...album(1, 'Parks'), photo_count: 2, photos });
    const routes = {
      'GET /api/gallery/public/albums': () => reply([{ ...album(1, 'Parks'), photo_count: 2 }]),
      'GET /api/gallery/public/albums/a1': page(photo(1)),
      'GET /api/gallery/public/albums/a1?offset=1': () => reply({ detail: 'Busy' }, 503),
      'POST /api/gallery/public/photos/1/like': () => reply({ likes_count: 4 }),
    };
    const calls = serveFetch(routes);
    const onSlugChange = vi.fn();
    const { rerender } = render(<GalleryPublicTab onSlugChange={onSlugChange} />);
    fireEvent.click(await screen.findByRole('button', { name: /Open Album: Parks/ }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Parks' })).toHaveFocus());
    expect(onSlugChange.mock.calls).toEqual([['a1']]);
    rerender(<GalleryPublicTab onSlugChange={onSlugChange} initialAlbumSlug="a1" />);

    fireEvent.click(screen.getByRole('button', { name: 'Like Photo 1 (0)' }));
    expect(await screen.findByRole('button', { name: 'Like Photo 1 (4)' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Show More Photos (1 of 2 shown)' }));
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('More photos could not be loaded: Busy');
    expect(screen.getByRole('heading', { name: 'Parks' })).toBeInTheDocument();
    routes['GET /api/gallery/public/albums/a1?offset=1'] = page(photo(2));
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Photo 2')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Show More Photos/ })).not.toBeInTheDocument();
    expect(calls.filter((c) => c.key === 'GET /api/gallery/public/albums/a1')).toHaveLength(1);

    fireEvent.click(screen.getByRole('button', { name: /All Albums/ }));
    expect(onSlugChange).toHaveBeenLastCalledWith('');
    rerender(<GalleryPublicTab onSlugChange={onSlugChange} />);
    expect(await screen.findByRole('button', { name: /Open Album: Parks/ })).toBeInTheDocument();
  });

  it('says when there is no such album', async () => {
    serveFetch({ 'GET /api/gallery/public/albums': () => reply([]) }, reply({ detail: 'Not found' }, 404));
    render(<GalleryPublicTab initialAlbumSlug="gone" />);
    expect(await screen.findByText('That album was not found.')).toBeInTheDocument();
    expect(screen.queryByText(/could not be loaded/)).not.toBeInTheDocument();
  });
});
