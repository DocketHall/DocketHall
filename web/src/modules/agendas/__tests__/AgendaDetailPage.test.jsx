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
import AgendaDetailPage from '../AgendaDetailPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('lifecycle stages', () => {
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

  it('renders 3 lifecycle stages on AgendaDetailPage and switches Meeting & Minutes modes', async () => {
    const onNavigate = vi.fn();
    const { rerender } = render(
      <AgendaDetailPage agendaId={10} tab="edit" onNavigate={onNavigate} />
    );

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: '1. Build & Items' })).toBeInTheDocument();
    });
    expect(screen.getByRole('tab', { name: '2. Packet & Publish' })).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: '3. Meeting & Minutes' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('tab', { name: '2. Packet & Publish' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/contents');

    rerender(<AgendaDetailPage agendaId={10} tab="contents" onNavigate={onNavigate} />);
    expect(screen.getByText('Packet & Publishing')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^Full Packet PDF/i })).toBeInTheDocument();

    rerender(<AgendaDetailPage agendaId={10} tab="live" onNavigate={onNavigate} />);
    expect(screen.getByRole('button', { name: 'Live Clerk Console' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Full Minutes & PDF' }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/10/minutes');
  });
});

describe('editing and comments', () => {
  const sent = (method) => mockApi.mock.calls
    .filter(([, opts]) => opts?.method === method)
    .map(([path, opts]) => [path, typeof opts.body === 'string' ? JSON.parse(opts.body) : opts.body]);
  const item = (id, fields = {}) => ({
    id, position: id, title: `Item ${id}`, section: '', documents: [], minutes_action: '', minutes_motion_by: '',
    minutes_second_by: '', minutes_vote: '', minutes_notes: '', minutes_roll_call: [], ordinance_number: '', ...fields,
  });
  let agenda;
  let routes;

  /** Minimal server: PATCH merges into the agenda and returns a new copy of it. */
  function handle(path, opts = {}) {
    const key = `${opts.method || 'GET'} ${path}`;
    if (key in routes) return routes[key](opts);
    if (key === 'GET /api/agendas/council-members') return { members: ['Lee', 'Patel', 'Ruiz'] };
    if (key === 'GET /api/agendas/preferences') {
      return {
        bodies: ['City Council'], sections: [], posting_notice_hours: 72, meeting_time: '18:00',
        categories: [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Finalized Agendas', warn_on_leave: true }],
      };
    }
    if (key === 'GET /api/agendas/10') return agenda;
    if (opts.method === 'PATCH') {
      const body = JSON.parse(opts.body);
      const itemId = path.match(/items\/(\d+)$/)?.[1];
      agenda = itemId
        ? { ...agenda, items: agenda.items.map((i) => (i.id === Number(itemId) ? { ...i, ...body } : { ...i })) }
        : { ...agenda, ...body, items: agenda.items.map((i) => ({ ...i })) };
      return path.endsWith('/live-board') ? body : agenda;
    }
    return [];
  }

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation(async (path, opts) => handle(path, opts));
    routes = {};
    window.confirm = vi.fn(() => true);
    agenda = {
      id: 10, title: 'Regular Meeting', body: 'City Council', meeting_date: '2099-01-05', meeting_time: '18:00',
      status: 'In-Progress Agendas', minutes_attendance: '', minutes_notes: '', minutes_status: 'draft',
      activity_log: [], items: [item(1), item(2)],
    };
  });

  const fill = (label, value, scope = screen) => fireEvent.change(scope.getByLabelText(label), { target: { value } });

  const open = async () => {
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    await screen.findByLabelText('Meeting Date (required)');
  };

  it('lists public comments and asks before deleting one', async () => {
    routes['GET /api/agendas/10/comments'] = () => [{ id: 5, author_name: 'Resident A', body: 'Please fix it', status: 'approved' }];
    await open();
    expect(await screen.findByText('Please fix it')).toBeInTheDocument();
    window.confirm.mockReturnValue(false);
    fireEvent.click(screen.getByRole('button', { name: /Delete comment by/ }));
    await waitFor(() => expect(window.confirm).toHaveBeenCalled());
    expect(sent('DELETE')).toEqual([]);
    window.confirm.mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: /Delete comment by/ }));
    await waitFor(() => expect(sent('DELETE')[0][0]).toBe('/api/agendas/10/comments/5'));
  });

  it('shows a comment load failure with a retry', async () => {
    routes['GET /api/agendas/10/comments'] = () => { throw new Error('Comments offline'); };
    await open();
    const alert = (await screen.findByText('Comments offline')).closest('[role="alert"]');
    delete routes['GET /api/agendas/10/comments'];
    fireEvent.click(within(alert).getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText(/No online public comments/)).toBeInTheDocument();
  });

  it('keeps an unreadable stored time and sends only what changed', async () => {
    agenda.meeting_time = 'after the workshop';
    agenda.body = 'Retired Board';
    await open();
    expect(screen.getByText(/after the workshop/)).toBeInTheDocument();
    fill('Meeting Date (required)', '2099-02-01');
    fireEvent.click(screen.getByRole('button', { name: 'Save Details' }));
    await screen.findByText('Saved.');
    expect(sent('PATCH')).toEqual([['/api/agendas/10', { meeting_date: '2099-02-01' }]]);
  });

  it('keeps unsaved details when something else on the agenda is saved', async () => {
    await open();
    fill('Meeting Date (required)', '2099-02-01');
    fireEvent.change(screen.getAllByLabelText(/^Revision status:/)[0], { target: { value: 'revised' } });
    await waitFor(() => expect(sent('PATCH')).toHaveLength(1));
    expect(screen.getByLabelText('Meeting Date (required)')).toHaveValue('2099-02-01');
  });

  it('shows why the agenda did not load', async () => {
    routes['GET /api/agendas/10'] = () => { throw new Error('Server busy'); };
    render(<AgendaDetailPage agendaId={10} onNavigate={vi.fn()} />);
    expect(await screen.findByText('Server busy')).toBeInTheDocument();
  });

  it('gives the forms of each item their own field ids', async () => {
    await open();
    const ids = [...document.querySelectorAll('[id]')].map((el) => el.id);
    expect(ids.filter((id, i) => ids.indexOf(id) !== i)).toEqual([]);
  });

  it('names the files that failed and keeps the ones that uploaded', async () => {
    routes['POST /api/agendas/10/items/1/documents'] = ({ body }) => {
      if (body.get('file').name === 'bad.exe') throw new Error('Type not allowed');
      return { ...agenda, items: [item(1, { documents: [{ id: 9, position: 1, title: 'Good doc', filename: 'good.txt', size_bytes: 1, doc_type: 'TXT' }] }), item(2)] };
    };
    await open();
    const files = [new File(['x'], 'good.txt'), new File(['x'], 'bad.exe'), new File(['x'], 'also.txt')];
    fireEvent.drop(document.querySelector('.item-card'), { dataTransfer: { files, types: ['Files'] } });
    expect(await screen.findByText(/Uploaded 2 of 3 files\. Not uploaded: "bad\.exe": Type not allowed/)).toBeInTheDocument();
    expect(screen.getByText('Good doc')).toBeInTheDocument();
  });

  it('adds an item once when the form is submitted twice', async () => {
    routes['POST /api/agendas/10/items'] = () => agenda;
    await open();
    fill('Item Title (required)', 'New item');
    const form = screen.getByLabelText('Item Title (required)').closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    await waitFor(() => expect(screen.getByLabelText('Item Title (required)')).toHaveValue(''));
    expect(sent('POST')).toHaveLength(1);
  });
});
