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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));

import { ToastProvider } from '../../../core/toast.jsx';
import DirectoryManagePage from '../DirectoryManagePage.jsx';

const rows = {
  contacts: [],
  faqs: [],
  resources: [],
  boards: [{ id: 2, board_name: 'Parks Board', seat_name: 'Chair', member_name: '', email: '', term_start: '', term_end: '', is_vacant: true, is_public: true, sort_order: 4, notes: '' }],
  locations: [{ id: 5, name: 'Old Mill', category: 'Historic Site', description: '', address: '', hours: '', phone: '', email: '', website_url: '', amenities: '', latitude: 45.5, longitude: -90.25, ada_accessible: true, sort_order: 0, is_public: true }],
};

let failing;
const calls = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method);
const show = (tab) => render(<ToastProvider><DirectoryManagePage initialTab={tab} /></ToastProvider>);

describe('DirectoryManagePage editing', () => {
  beforeEach(() => {
    failing = '';
    history.replaceState(null, '', '/app/directory-manage');
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => {
      if (opts?.method) return {};
      const list = path.split('/').pop();
      if (list === failing) throw new Error('Server unavailable');
      return rows[list];
    });
  });

  it('offers every location detail, keeps an unlisted category and saves only changes', async () => {
    show('locations');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit location Old Mill' }));
    expect(screen.getByLabelText('Category')).toHaveValue('Historic Site');
    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'mill@example.com' } });
    fireEvent.change(screen.getByLabelText(/Website URL/), { target: { value: 'https://example.com' } });
    fireEvent.change(screen.getByLabelText('Latitude'), { target: { value: '' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Location' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ email: 'mill@example.com', website_url: 'https://example.com', latitude: null });
  });

  it('lets staff order board seats and asks before removing one', async () => {
    show('boards');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Parks Board seat Chair' }));
    fireEvent.change(screen.getByLabelText('Order'), { target: { value: '1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Seat' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ sort_order: 1 });

    fireEvent.click(await screen.findByRole('button', { name: 'Delete Parks Board seat Chair' }));
    const dialog = await screen.findByRole('dialog');
    expect(calls('DELETE')).toHaveLength(0);
    fireEvent.click(within(dialog).getByRole('button', { name: /remove|delete/i }));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
  });

  it('still shows the other lists when one cannot be loaded', async () => {
    failing = 'contacts';
    show('contacts');
    expect(await screen.findByRole('alert')).toHaveTextContent('Staff & Council (Server unavailable)');
    expect(screen.queryByText('No directory entries yet.')).toBeNull();
    expect(screen.getByRole('tab', { name: 'Locations & Parks (1)' })).toBeInTheDocument();
  });
});
