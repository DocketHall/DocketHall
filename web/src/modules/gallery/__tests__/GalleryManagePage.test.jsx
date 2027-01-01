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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import GalleryManagePage from '../GalleryManagePage.jsx';
import { addressNow, backTo, goTo, itHasAnAddress } from '../../../test/editAddress.js';
import { findRowAction } from '../../../test/rowMenu.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('photos', () => {
  const album = (id, title) => ({ id, slug: `a${id}`, title, photo_count: 1, is_public: true, allow_likes: true });
  const photo = { id: 4, title: 'Dock', alt_text: 'A dock', caption: '', credit: '', is_published: false, publish_at: '2026-01-01T12:00:00Z', expires_at: null, image_url: '/i' };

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

  it('keeps the details of a photo that is refused, and says what is missing', async () => {
    render(<ToastProvider><GalleryManagePage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage Photos: Parks' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit photo Dock' }));
    const alt = screen.getByLabelText('Alt Text (required)');
    fireEvent.change(alt, { target: { value: ' ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Photo' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Alternative (Alt) Text cannot be empty');
    expect(alt).toBeInvalid();
    expect(mockApi.mock.calls.some(([, o]) => o?.method)).toBe(false);

    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => { if (opts?.method) throw new Error('Try later'); return answer(path, opts); });
    fireEvent.change(alt, { target: { value: 'A long dock' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Photo' }));
    expect(await screen.findByText('Try later')).toBeInTheDocument();
    expect(alt).toHaveValue('A long dock');
  });

  it('uploads a picture with its details, and then empties the form', async () => {
    let refuse = true;
    const answer = mockApi.getMockImplementation();
    mockApi.mockImplementation(async (path, opts) => { if (opts?.method && refuse) throw new Error('Too large'); return answer(path, opts); });
    render(<ToastProvider><GalleryManagePage /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Manage Photos: Parks' }));
    // A press would stop at the file box, which is empty to the test's browser even with a file.
    const form = (await screen.findByRole('button', { name: '+ Upload Photo' })).closest('form');
    fireEvent.submit(form);
    expect(await screen.findByRole('alert')).toHaveTextContent('Please choose an image file to upload');
    const picture = new File(['x'], 'dock.png', { type: 'image/png' });
    fireEvent.change(screen.getByLabelText('Image File (required)'), { target: { files: [picture] } });
    fireEvent.change(screen.getByLabelText('Alternative (Alt) Text (required)'), { target: { value: ' A dock ' } });
    fireEvent.click(screen.getByLabelText('Set as Album Cover'));
    fireEvent.submit(form);
    expect(await screen.findByText('Too large')).toBeInTheDocument();
    expect(screen.getByLabelText('Alternative (Alt) Text (required)')).toHaveValue(' A dock ');

    refuse = false;
    fireEvent.submit(form);
    await waitFor(() => expect(screen.getByLabelText('Alternative (Alt) Text (required)')).toHaveValue(''));
    const [path, { body }] = mockApi.mock.calls.filter(([, o]) => o?.method === 'POST')[1];
    expect(path).toBe('/api/gallery/albums/1/photos');
    expect(Object.fromEntries(body)).toEqual({ file: picture, title: '', alt_text: 'A dock', caption: '', credit: '', is_published: 'true', set_as_cover: 'true' });
    expect(screen.getByLabelText('Set as Album Cover')).not.toBeChecked();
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

describe('albums', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('creates an album and lists it', async () => {
    const albums = [];
    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/gallery/albums' && !opts) return [...albums];
      if (path === '/api/gallery/albums' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        const created = { id: 1, slug: 'parks', photo_count: 0, ...body };
        albums.push(created);
        return created;
      }
      if (path.startsWith('/api/gallery/photos')) return [];
      return [];
    });

    render(<GalleryManagePage />);
    await waitFor(() => {
      expect(screen.getByText(/Albums \(0\)/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: '+ Add Album' }));
    fireEvent.change(screen.getByLabelText(/Album Title \(required\)/i), {
      target: { value: 'Parks & Trails' },
    });
    fireEvent.click(screen.getByRole('button', { name: /\+ Create Album/i }));

    await waitFor(() => {
      expect(screen.getByText('Parks & Trails')).toBeInTheDocument();
    });
    expect(await screen.findByRole('button', { name: 'Managing Photos: Parks & Trails' })).toBeInTheDocument();
  });

  it('saves only what was changed in an album, and keeps it when that is refused', async () => {
    const parks = { id: 1, slug: 'parks', title: 'Parks', description: 'Green', sort_order: 2, photo_count: 0, is_public: true, allow_likes: true };
    let refuse = true;
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method && refuse) throw new Error('That title is taken');
      return opts?.method ? parks : (path === '/api/gallery/albums' ? [parks] : []);
    });
    render(<GalleryManagePage />);
    fireEvent.click(await findRowAction('Edit album Parks'));
    fireEvent.change(screen.getByLabelText('Album Title (required)'), { target: { value: 'City parks' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Album' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('That title is taken');
    expect(screen.getByLabelText('Album Title (required)')).toHaveValue('City parks');
    refuse = false;
    fireEvent.click(screen.getByRole('button', { name: 'Save Album' }));
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Edit Album' })).toBeNull());
    const [path, opts] = mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH')[1];
    expect([path, JSON.parse(opts.body)]).toEqual(['/api/gallery/albums/1', { title: 'City parks' }]);
    expect(opts.opened).toEqual(parks);
  });
});

describe('forms with an address', () => {
  const album = { id: 1, slug: 'parks', title: 'Parks', photo_count: 1, is_public: true, allow_likes: true };
  const photo = { id: 4, title: 'Dock', alt_text: 'A dock', caption: '', credit: '', is_published: true, publish_at: '2026-01-01T12:00:00Z', expires_at: null, image_url: '/i' };
  const show = () => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path) => (path === '/api/gallery/albums' ? [album] : [photo]));
    render(<ToastProvider><ConfirmDialogHost /><main><GalleryManagePage /></main></ToastProvider>);
  };
  const press = (name) => async () => fireEvent.click(await screen.findByRole('button', { name }));
  afterEach(() => goTo('/'));

  itHasAnAddress({ base: '/app/gallery-manage/1', edit: 'photo-4', show, press: press('Edit photo Dock'), form: 'Photo Name' });

  it('opens an album again after a reload, and closes it on Back', async () => {
    goTo('/app/gallery-manage?edit=album-1');
    show();
    expect(await screen.findByRole('heading', { name: 'Edit Album' })).toBeInTheDocument();
    expect(screen.getByLabelText('Album Title (required)')).toHaveValue('Parks');
    backTo('/app/gallery-manage');
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Edit Album' })).toBeNull());
  });

  it('opens nothing for an album that is gone', async () => {
    goTo('/app/gallery-manage?edit=album-9');
    show();
    await screen.findByRole('button', { name: 'Manage Photos: Parks' });
    expect(screen.queryByRole('heading', { name: 'Edit Album' })).toBeNull();
  });

  it('asks before a photo takes the place of an album with unsaved typing', async () => {
    goTo('/app/gallery-manage/1');
    show();
    fireEvent.click(await findRowAction('Edit album Parks'));
    const title = screen.getByLabelText('Album Title (required)');
    fireEvent.focusIn(title);
    fireEvent.change(title, { target: { value: 'City parks' } });
    await press('Edit photo Dock')();
    fireEvent.click(await screen.findByRole('button', { name: 'Keep editing' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Keep editing' })).toBeNull());
    expect(title).toHaveValue('City parks');
    expect(addressNow()).toBe('/app/gallery-manage/1?edit=album-1');
    await press('Edit photo Dock')();
    fireEvent.click(await screen.findByRole('button', { name: 'Discard changes' }));
    expect(await screen.findByLabelText('Photo Name')).toHaveValue('Dock');
    await waitFor(() => expect(screen.queryByRole('heading', { name: 'Edit Album' })).toBeNull());
    expect(addressNow()).toBe('/app/gallery-manage/1?edit=photo-4');
  });
});
