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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import HelpDocsPage from '../HelpDocsPage.jsx';
import { ToastProvider } from '../toast.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const admin = { username: 'admin', role: 'admin', permissions: ['*'] };
const guide = {
  id: 7, slug: 'intro', title: 'Intro guide', category: 'General', audience: 'all', sort_order: 0, body: 'Hello', is_published: true,
};

describe('HelpDocsPage', () => {
  const show = () => render(<ToastProvider><HelpDocsPage me={admin} /></ToastProvider>);

  beforeEach(() => { mockApi.mockReset(); });

  it('shows a guide with a non-breaking space after a heading marker', async () => {
    mockApi.mockResolvedValue([{ ...guide, body: '##\u00a0Pasted heading\nText' }]);
    show();
    expect((await screen.findByText('Pasted heading')).tagName).toBe('H3');
    expect(screen.getByText('Text')).toBeInTheDocument();
  });

  it('updates the open guide after a new guide was cancelled, and keeps order 0', async () => {
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? guide : [guide]));
    show();
    await screen.findByText('Hello');
    fireEvent.click(screen.getByRole('button', { name: '+ New Guide' }));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Edit' }));
    fireEvent.click(screen.getByRole('button', { name: 'Save Guide' }));
    await waitFor(() => expect(mockApi.mock.calls.some(([, o]) => o?.method)).toBe(true));
    const [path, opts] = mockApi.mock.calls.find(([, o]) => o?.method);
    expect([path, opts.method]).toEqual(['/api/docs/7', 'PUT']);
    expect(JSON.parse(opts.body).sort_order).toBe(0);
  });

  it('offers a retry when the guides cannot be loaded', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable')).mockResolvedValue([guide]);
    show();
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Server unavailable');
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Hello')).toBeInTheDocument();
  });
});
