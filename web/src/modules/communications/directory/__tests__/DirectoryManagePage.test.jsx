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
import { fireEvent, goTo, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../../core/toast.jsx';
import DirectoryManagePage from '../DirectoryManagePage.jsx';
import { findRowAction } from '../../../../test/rowMenu.js';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

describe('editing', () => {
  const rows = {
    contacts: [],
    faqs: [],
    resources: [],
    boards: [{ id: 2, board_name: 'Parks Board', seat_name: 'Chair', member_name: '', email: '', term_start: '', term_end: '', is_vacant: true, is_public: true, sort_order: 4, notes: '' }],
    locations: [{ id: 5, name: 'Old Mill', category: 'Historic Site', description: '', address: '', hours: '', phone: '', email: '', website_url: '', amenities: '', latitude: 45.5, longitude: -90.25, ada_accessible: true, sort_order: 0, is_public: true }],
  };
  let failing;
  const calls = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method);
  const show = (tab = '') => {
    history.replaceState(null, '', `/app/directory-manage/${tab}`);
    render(<ToastProvider><DirectoryManagePage /></ToastProvider>);
  };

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

  it('marks the terms that end soon or have ended', async () => {
    const before = rows.boards;
    const seat = { ...before[0], is_vacant: false, term_state: '' };
    rows.boards = [
      { ...seat, id: 2, member_name: 'Ann' },
      { ...seat, id: 3, member_name: 'Ben', term_end: '2099-01-01', term_state: 'ending' },
      { ...seat, id: 4, member_name: 'Cam', term_end: '2001-01-01', term_state: 'ended' },
    ];
    show('boards');
    const row = async (name) => (await screen.findByText(name)).closest('tr');
    expect(await row('Ben')).toHaveTextContent('Term Ends Soon');
    expect(await row('Cam')).toHaveTextContent('Term Ended');
    expect(await row('Ann')).not.toHaveTextContent('Term End');
    rows.boards = before;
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

  it('keeps what was typed when the save is refused, and not for the next record', async () => {
    show('locations');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit location Old Mill' }));
    fireEvent.change(screen.getByLabelText('Hours'), { target: { value: 'Always' } });
    mockApi.mockRejectedValueOnce(new Error('Not allowed'));
    fireEvent.click(screen.getByRole('button', { name: 'Save Location' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed');
    expect(screen.getByLabelText('Hours')).toHaveValue('Always');

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Location' }));
    expect(screen.queryByText('Not allowed')).toBeNull();
    expect(screen.getByLabelText('Hours')).toHaveValue('');
  });

  it('is blank again after adding a contact', async () => {
    show('contacts');
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Person' }));
    fireEvent.change(screen.getByLabelText('Name (required)'), { target: { value: ' Pat Lee ' } });
    fireEvent.click(screen.getByRole('checkbox', { name: /^Elected Official/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Add Contact' }));
    await waitFor(() => expect(calls('POST')).toHaveLength(1));
    expect(JSON.parse(calls('POST')[0][1].body)).toEqual({
      name: 'Pat Lee', title_role: '', department: '', email: '', phone: '', office_hours: '', notes: '', is_elected: true, sort_order: 0, is_public: true,
    });
    await waitFor(() => expect(screen.getByLabelText('Name (required)')).toHaveValue(''));
  });

  it('lets staff order board seats and remove one', async () => {
    show('boards');
    fireEvent.click(await screen.findByRole('button', { name: 'Edit Parks Board seat Chair' }));
    fireEvent.change(screen.getByLabelText('Order'), { target: { value: '1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Seat' }));
    await waitFor(() => expect(calls('PATCH')).toHaveLength(1));
    expect(JSON.parse(calls('PATCH')[0][1].body)).toEqual({ sort_order: 1 });

    fireEvent.click(await findRowAction('Delete Parks Board seat Chair'));
    await waitFor(() => expect(calls('DELETE')).toHaveLength(1));
  });

  it('asks for the member of a new seat, or for the seat when it is vacant', async () => {
    show('boards');
    fireEvent.click(await screen.findByRole('button', { name: '+ Add Board Member' }));
    expect(screen.getByLabelText('Member Name (required)')).toBeRequired();
    expect(screen.getByLabelText('Seat / Role')).not.toBeRequired();
    fireEvent.click(screen.getByRole('checkbox', { name: /^Vacant Seat/ }));
    expect(screen.getByLabelText('Member Name')).not.toBeRequired();
    expect(screen.getByLabelText('Seat / Role (required)')).toBeRequired();
  });

  it('still shows the other lists when one cannot be loaded', async () => {
    failing = 'contacts';
    show('contacts');
    expect(await screen.findByRole('alert')).toHaveTextContent('Staff & Council (Server unavailable)');
    expect(screen.queryByText('No directory entries yet.')).toBeNull();
    expect(screen.getByRole('tab', { name: 'Locations & Parks (1)' })).toBeInTheDocument();
  });
});

describe('adding an FAQ', () => {
  beforeEach(() => {
    mockApi.mockReset();
    window.history.replaceState(null, '', '/app/directory-manage');
  });

  it('opens directly to Boards & Commissions and Public FAQs and creates an FAQ', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/directory/contacts') return [];
      if (url === '/api/directory/faqs' && !opts) {
        return [{ id: 1, question: 'When are meetings?', answer: 'First Tuesday.', category: 'General', sort_order: 1, is_public: true }];
      }
      if (url === '/api/directory/faqs' && opts?.method === 'POST') {
        return { id: 2 };
      }
      if (url === '/api/directory/resources') return [];
      if (url === '/api/directory/boards') {
        return [{ id: 1, board_name: 'Planning Commission', seat_name: 'Chair', member_name: 'Pat Lee', is_vacant: false, is_public: true }];
      }
      if (url === '/api/directory/locations') return [];
      return {};
    });

    history.replaceState(null, '', '/app/directory-manage/boards');
    render(<DirectoryManagePage />);
    expect(await screen.findByText('Planning Commission')).toBeInTheDocument();

    goTo('/app/directory-manage/faqs');
    expect(await screen.findByText('When are meetings?')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: '+ Add FAQ' }));
    fireEvent.change(screen.getByPlaceholderText(/When is brush pickup/i), {
      target: { value: 'Where do I pay water bills?' },
    });
    fireEvent.change(screen.getByPlaceholderText(/Clear answer for residents/i), {
      target: { value: 'Use the online Pay Bills portal.' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Add FAQ/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/directory/faqs',
        expect.objectContaining({ method: 'POST' }),
      );
    });
  });
});
