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
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../../core/api.js';
import NoticesManagePage from '../NoticesManagePage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async () => ({
  ...(await vi.importActual('../../../core/api.js')),
  api: (...args) => mockApi(...args),
}));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

const notice = (id, extra = {}) => ({ id, title: `Notice ${id}`, category: 'news', is_published: true, publish_at: '2026-12-01T09:00:00Z', ...extra });
let handlers;
beforeEach(() => {
  handlers = { 'GET /api/notices': () => [notice(1), notice(2)] };
  window.history.replaceState(null, '', '/app/notices-manage');
  window.scrollTo = vi.fn();
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts = {}) => {
    const handler = handlers[`${opts.method || 'GET'} ${path}`];
    return handler ? handler(opts) : {};
  });
});
const writes = () => mockApi.mock.calls.filter(([, o]) => o?.method).map(([p, o]) => [
  `${o.method} ${p}`, o.body instanceof FormData ? o.body.get('file').name : JSON.parse(o.body),
]);
const file = () => new File(['x'], 'specs.docx');
const choose = () => fireEvent.change(screen.getByLabelText('Upload notice attachment'), { target: { files: [file()] } });

describe('NoticesManagePage', () => {
  it('drops a chosen file when another post is opened', async () => {
    handlers['PATCH /api/notices/2'] = () => notice(2);
    render(<NoticesManagePage me={{ role: 'admin' }} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit notice Notice 1' }));
    choose();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit notice Notice 2' }));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Renamed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await screen.findByRole('button', { name: 'Edit notice Notice 2' });
    expect(writes()).toEqual([['PATCH /api/notices/2', { title: 'Renamed' }]]);
  });

  it('keeps a new post as a draft until its file is accepted, and retries the same post', async () => {
    let accept = false;
    handlers['POST /api/notices'] = ({ body }) => notice(9, JSON.parse(body));
    handlers['POST /api/notices/9/attachment'] = () => {
      if (!accept) throw new ApiError('Strict PDF accessibility policy blocks publishing', 422);
      return notice(9, { attachment_url: '/files/9' });
    };
    handlers['PATCH /api/notices/9'] = () => notice(9);
    render(<NoticesManagePage me={{ role: 'admin_staff' }} />);
    await screen.findByText('Notice 1');
    fireEvent.click(screen.getByRole('tab', { name: '+ Create Post' }));
    fireEvent.change(screen.getByLabelText('Title (required)'), { target: { value: 'Paving bid' } });
    choose();
    fireEvent.click(screen.getByRole('button', { name: 'Publish Post' }));
    const save = await screen.findByRole('button', { name: 'Save Changes' });
    expect(writes()[0][1].is_published).toBe(false);
    accept = true;
    await waitFor(() => expect(save).toBeEnabled());
    fireEvent.click(save);
    await waitFor(() => expect(writes()).toHaveLength(4));
    expect(writes().map(([k]) => k)).toEqual([
      'POST /api/notices', 'POST /api/notices/9/attachment', 'POST /api/notices/9/attachment', 'PATCH /api/notices/9',
    ]);
    expect(writes()[3][1]).toEqual({ is_published: true });
  });

  it('stays closed after a post opened from a link is cancelled', async () => {
    window.history.replaceState(null, '', '/app/notices-manage/2');
    const { rerender } = render(<NoticesManagePage initialNoticeId={2} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    expect(window.location.pathname).toBe('/app/notices-manage');
    rerender(<NoticesManagePage initialNoticeId={null} />);
    await act(async () => { window.dispatchEvent(new Event('dockethall:ai-action')); });
    expect(screen.queryByLabelText('Title (required)')).not.toBeInTheDocument();
  });

  it('reports a failed load', async () => {
    handlers['GET /api/notices'] = () => { throw new ApiError('Service unavailable', 503); };
    render(<NoticesManagePage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Service unavailable');
    expect(screen.queryByText(/No posts yet/)).not.toBeInTheDocument();
  });
});
