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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));

import { ToastProvider } from '../../../core/toast.jsx';
import GalleryManagePage from '../GalleryManagePage.jsx';
import GalleryPublicTab from '../GalleryPublicTab.jsx';

const album = (id, title) => ({ id, slug: `a${id}`, title, photo_count: 1, is_public: true, allow_likes: true });
const photo = { id: 4, title: 'Dock', alt_text: 'A dock', caption: '', credit: '', is_published: false, publish_at: '2026-01-01T12:00:00Z', expires_at: null, image_url: '/i' };

describe('GalleryManagePage', () => {
  let failPhotos;
  beforeEach(() => {
    failPhotos = false;
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return photo;
      if (path === '/api/gallery/albums') return [album(1, 'Parks'), album(2, 'Events')];
      if (failPhotos) throw new Error('Server unavailable');
      return path.includes('album_id=1&') ? [photo] : [];
    });
  });

  it('publishes a draft photo without touching its other details', async () => {
    render(<ToastProvider><GalleryManagePage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage Photos: Parks' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit photo Dock' }));
    fireEvent.click(screen.getByLabelText('Show This Photo to the Public'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Photo' }));
    await waitFor(() => expect(mockApi.mock.calls.some(([, o]) => o?.method === 'PATCH')).toBe(true));
    const [path, opts] = mockApi.mock.calls.find(([, o]) => o?.method === 'PATCH');
    expect(path).toBe('/api/gallery/photos/4');
    expect(JSON.parse(opts.body)).toEqual({ is_published: true });
  });

  it('does not keep one album\'s photos under another title', async () => {
    render(<ToastProvider><GalleryManagePage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage Photos: Parks' }));
    await screen.findByRole('button', { name: 'Edit photo Dock' });
    failPhotos = true;
    fireEvent.click(screen.getByRole('button', { name: 'Manage Photos: Events' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.queryByRole('button', { name: 'Edit photo Dock' })).toBeNull();
  });
});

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
});
