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
import AgendasListPage from '../AgendasListPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('filters', () => {
  const sampleAgenda = {
    id: 10,
    title: 'City Council Regular Meeting',
    body: 'City Council',
    meeting_date: '2026-12-15',
    meeting_time: '18:00',
    status: 'In-Progress Agendas',
    items: [
      { id: 1, position: 1, title: 'Call to Order', documents: [], minutes_roll_call: [] },
    ],
    activity_log: [],
  };
  const samplePrefs = {
    bodies: ['City Council'],
    sections: ['Call to Order', 'New Business'],
    categories: [
      { name: 'In-Progress Agendas', warn_on_leave: false },
      { name: 'Finalized Agendas', warn_on_leave: true },
    ],
  };

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation((path) => {
      if (path === '/api/agendas/10') return Promise.resolve(sampleAgenda);
      if (path === '/api/agendas') {
        return Promise.resolve([
          { id: 10, title: 'Draft Council Meeting', body: 'City Council', meeting_date: '2026-12-15', status: 'In-Progress Agendas', item_count: 1 },
          { id: 11, title: 'Published Council Meeting', body: 'City Council', meeting_date: '2026-12-20', status: 'Finalized Agendas', finalized_at: '2026-12-10T00:00:00Z', item_count: 3 },
        ]);
      }
      if (path === '/api/agendas/preferences') return Promise.resolve(samplePrefs);
      if (path === '/api/agendas/10/comments') return Promise.resolve([]);
      return Promise.resolve([]);
    });
  });

  it('filters agendas by status pills and links to Boards & Templates on AgendasListPage', async () => {
    const onNavigate = vi.fn();
    render(<AgendasListPage onNavigate={onNavigate} />);

    await waitFor(() => {
      expect(screen.getByText('Draft Council Meeting')).toBeInTheDocument();
      expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /Finalized \(1\)/ }));
    expect(screen.queryByText('Draft Council Meeting')).not.toBeInTheDocument();
    expect(screen.getByText('Published Council Meeting')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Boards & Templates' }));
    expect(onNavigate).toHaveBeenCalledWith('#preferences-agenda');
  });
});

describe('finalizing, loading and due dates', () => {
  const sent = (method) => mockApi.mock.calls
    .filter(([, opts]) => opts?.method === method)
    .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
  const CATEGORIES = [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }];
  const agendas = [
    { id: 1, title: 'March Meeting', body: 'City Council', meeting_date: '2020-03-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
    { id: 2, title: 'April Meeting', body: 'City Council', meeting_date: '2099-04-01', meeting_time: '18:00', status: 'In-Progress Agendas', item_count: 1 },
  ];
  let routes;

  beforeEach(() => {
    mockApi.mockReset();
    window.confirm = vi.fn(() => true);
    routes = {
      'GET /api/agendas': () => agendas,
      'GET /api/agendas/preferences': () => ({
        bodies: ['City Council'], sections: ['Consent'], categories: CATEGORIES, posting_notice_hours: 72,
        meeting_time: 'half past six', city_name: 'Testville', include_page_numbers: true,
      }),
    };
    mockApi.mockImplementation(async (path, opts = {}) => {
      const route = routes[`${opts.method || 'GET'} ${path}`];
      return route ? route(opts) : [];
    });
  });

  afterEach(() => { vi.useRealTimers(); });

  const finalizeFromList = async (title) => {
    render(<AgendasListPage onNavigate={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText(`Category for ${title}`), { target: { value: 'Finalized Agendas' } });
    await waitFor(() => expect(window.confirm).toHaveBeenCalled());
    return window.confirm.mock.calls[0][0];
  };

  it('asks before finalizing and warns about the posting notice', async () => {
    window.confirm.mockReturnValue(false);
    const message = await finalizeFromList('March Meeting');
    expect(message).toMatch(/notifies subscribers.*Open-Meeting Posting Warning.*72-hour/);
    expect(sent('PATCH')).toEqual([]);
  });

  it('finalizes after confirmation, without a notice warning when there is enough time', async () => {
    expect(await finalizeFromList('April Meeting')).not.toMatch(/Posting Warning/);
    await waitFor(() => expect(sent('PATCH')).toEqual([['/api/agendas/2', { status: 'Finalized Agendas' }]]));
  });

  it('shows a load failure with a retry instead of an empty list', async () => {
    routes['GET /api/agendas'] = () => { throw new Error('Agendas offline'); };
    render(<AgendasListPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Agendas offline')).toBeInTheDocument();
    expect(screen.queryByText('No agendas in this category.')).not.toBeInTheDocument();
    routes['GET /api/agendas'] = () => agendas;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByLabelText('Category for March Meeting')).toBeInTheDocument();
  });

  it('counts due todos by the local date', async () => {
    vi.useFakeTimers({ now: new Date(2026, 11, 20, 20, 0), toFake: ['Date'] });
    const utcDay = new Date().toISOString().slice(0, 10);
    routes['GET /api/agendas/backlog'] = () => [
      { id: 1, title: 'Today', target_date: '2026-12-20', documents: [] },
      { id: 2, title: 'Tomorrow', target_date: '2026-12-21', documents: [] },
    ];
    render(<AgendasListPage onNavigate={vi.fn()} />);
    await screen.findByLabelText('Category for March Meeting');
    expect(screen.getByRole('tab', { name: /Backlog & Proposals/ })).toHaveTextContent(/Proposals1$/);
    if (new Date().getTimezoneOffset() > 240) expect(utcDay).toBe('2026-12-21');
  });
});
