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
import { beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import PacketNotesPage from '../PacketNotesPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const MEETING = {
  agenda_id: 9, title: 'June', body: 'City Council', meeting_date: '2026-06-09', note: 'Call Lee',
  items: [{ agenda_item_id: 4, section: 'New Business', title: 'Snow contract', recommended_motion: 'Hire Woodchuck', note: '' }],
};

beforeEach(() => {
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts = {}) => (opts.method === 'PUT' ? { note: JSON.parse(opts.body).note } : MEETING));
});

it('shows the notes of a meeting and saves the one that was written', async () => {
  render(<ToastProvider><PacketNotesPage agendaId={9} /></ToastProvider>);
  expect(await screen.findByLabelText('My Note on the whole meeting')).toHaveValue('Call Lee');
  expect(screen.getByText(/Only you see these notes/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('My Note on Snow contract'), { target: { value: 'What does it cost?' } });
  fireEvent.click(screen.getByRole('button', { name: /^Save Note\s*on Snow contract$/ }));
  expect(await screen.findByText('Note saved')).toBeInTheDocument();
  const saves = mockApi.mock.calls.filter(([, opts]) => opts?.method === 'PUT');
  expect(saves).toHaveLength(1);
  expect(saves[0][0]).toBe('/api/agendas/9/items/4/my-note');
  expect(JSON.parse(saves[0][1].body)).toEqual({ note: 'What does it cost?' });
  expect(saves[0][1].opened).toEqual({ note: '' });
});

it('keeps what was typed when it could not be saved', async () => {
  render(<ToastProvider><PacketNotesPage agendaId={9} /></ToastProvider>);
  const box = await screen.findByLabelText('My Note on the whole meeting');
  mockApi.mockImplementation(async () => { throw new Error('Offline'); });
  fireEvent.change(box, { target: { value: 'Call Patel' } });
  fireEvent.click(screen.getByRole('button', { name: /^Save Note\s*on the whole meeting$/ }));
  await waitFor(() => expect(screen.getByText('Offline')).toBeInTheDocument());
  expect(box).toHaveValue('Call Patel');
});
