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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ComplaintsManagePage from '../ComplaintsManagePage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async () => ({
  ...(await vi.importActual('../../../core/api.js')),
  api: (...args) => mockApi(...args),
}));
vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({ default: () => null }));

const me = { username: 'officer', role: 'admin', permissions: ['complaints.manage', 'complaints.view_private'] };
const make = (id, extra = {}) => ({
  id,
  complaint_number: `COM-2026-00${id}`,
  status: 'investigating',
  enforcement_stage: 'intake',
  subject_property_address: `${id} Oak Ave`,
  conduct_description: `Conduct ${id}`,
  internal_notes: '',
  investigation_report: '',
  citation_amount: '50.00',
  documents: [],
  activity: [],
  messages: [],
  reinspections: [],
  created_at: '2026-12-01T09:00:00Z',
  ...extra,
});

let rows;
let handlers;
beforeEach(() => {
  rows = [make(11), make(22)];
  handlers = {};
  window.history.replaceState(null, '', '/app/complaints-manage');
  window.confirm = vi.fn(() => true);
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts = {}) => {
    const handler = handlers[`${opts.method || 'GET'} ${path}`];
    if (handler) return handler(opts);
    if (path === '/api/complaints') return { items: rows };
    return {};
  });
});

const open = async (id) => {
  fireEvent.click(await screen.findByRole('button', { name: `COM-2026-00${id}` }));
  await screen.findByRole('button', { name: 'Close' });
};
const bodies = (method, path) => mockApi.mock.calls
  .filter(([p, o]) => p === path && o?.method === method)
  .map(([, o]) => JSON.parse(o.body));

describe('ComplaintsManagePage', () => {
  it('saves only the fields that were edited', async () => {
    handlers['PATCH /api/complaints/11'] = ({ body }) => ({ ...rows[0], ...JSON.parse(body) });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.change(screen.getByLabelText(/Internal Staff Notes/i), { target: { value: 'Called owner' } });
    fireEvent.click(screen.getByRole('button', { name: /^Save Case/i }));
    await waitFor(() => expect(bodies('PATCH', '/api/complaints/11')).toEqual([{ internal_notes: 'Called owner' }]));
  });

  it('does not carry a typed reply to another complaint', async () => {
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    const reply = () => screen.getByLabelText(/Write an update for the complainant/i);
    fireEvent.change(reply(), { target: { value: 'For the first complainant' } });
    await open(22);
    expect(reply()).toHaveValue('');
  });

  it('keeps unsaved edits when another part of the case is saved', async () => {
    const doc = { id: 5, filename: 'photo.jpg', is_confidential: true };
    rows[0].documents = [doc];
    handlers['PATCH /api/complaints/11/documents/5'] = () => ({
      ...rows[0], status: 'resolved', documents: [{ ...doc, is_confidential: false }],
    });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.change(screen.getByLabelText(/Internal Staff Notes/i), { target: { value: 'Half-typed' } });
    fireEvent.click(screen.getByRole('button', { name: 'Make public: photo.jpg' }));
    await screen.findByRole('button', { name: 'Make confidential: photo.jpg' });
    expect(window.confirm).toHaveBeenCalled();
    expect(bodies('PATCH', '/api/complaints/11/documents/5')).toEqual([{ is_confidential: false }]);
    expect(screen.getByLabelText(/Internal Staff Notes/i)).toHaveValue('Half-typed');
  });

  it('labels each document and lets staff settle a pending one either way', async () => {
    const pending = { id: 5, filename: 'a.jpg', pending_review: true, is_confidential: false };
    rows[0].documents = [
      pending,
      { id: 6, filename: 'b.jpg', pending_review: false, is_confidential: true },
      { id: 7, filename: 'c.jpg', pending_review: false, is_confidential: false },
    ];
    handlers['PATCH /api/complaints/11/documents/5'] = () => ({
      ...rows[0], documents: [{ ...pending, pending_review: false, is_confidential: true }],
    });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    expect(['Awaiting review', 'Confidential', 'Public'].map((t) => screen.getAllByText(t).length)).toEqual([1, 1, 1]);
    expect(screen.getByRole('button', { name: 'Make public: a.jpg' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Make confidential: a.jpg' }));
    await waitFor(() => expect(screen.queryByText('Awaiting review')).not.toBeInTheDocument());
    expect(bodies('PATCH', '/api/complaints/11/documents/5')).toEqual([{ is_confidential: true }]);
  });

  it('stays closed after a case opened from a link is closed', async () => {
    window.history.replaceState(null, '', '/app/complaints-manage/11');
    const { rerender } = render(<ComplaintsManagePage me={me} initialId={11} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Close' }));
    expect(window.location.pathname).toBe('/app/complaints-manage');
    rerender(<ComplaintsManagePage me={me} initialId={null} />);
    await act(async () => { window.dispatchEvent(new Event('dockethall:ai-action')); });
    expect(screen.queryByRole('button', { name: 'Close' })).not.toBeInTheDocument();
  });

  it('opens a reinspection whose case is not in the loaded list', async () => {
    handlers['GET /api/complaints/reinspections/queue'] = () => [{ id: 77, complaint_number: 'COM-2026-0077', status: 'open', enforcement_stage: 'nov_issued' }];
    handlers['GET /api/complaints/77'] = () => make(77);
    render(<ComplaintsManagePage me={me} />);
    fireEvent.click(await screen.findByRole('tab', { name: /Reinspection/i }));
    fireEvent.click(await screen.findByRole('button', { name: /^Open/i }));
    expect(await screen.findByLabelText(/Internal Staff Notes/i)).toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/complaints-manage/77');
  });

  it('reports a failed load instead of an empty queue', async () => {
    handlers['GET /api/complaints'] = () => { throw new Error('Service unavailable'); };
    render(<ComplaintsManagePage me={me} />);
    const alert = await screen.findByRole('alert');
    expect(alert).toHaveTextContent('Service unavailable');
    expect(screen.queryByText(/No complaints match/i)).not.toBeInTheDocument();
    delete handlers['GET /api/complaints'];
    fireEvent.click(within(alert).getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('button', { name: 'COM-2026-0011' })).toBeInTheDocument();
  });

  it('issues one notice of violation for a double click', async () => {
    let finish;
    handlers['POST /api/complaints/11/nov'] = () => new Promise((resolve) => { finish = resolve; });
    render(<ComplaintsManagePage me={me} />);
    await open(11);
    fireEvent.click(screen.getByRole('button', { name: /Issue Notice of Violation/i }));
    fireEvent.change(screen.getByLabelText(/Required Compliance Action/i), { target: { value: 'Mow' } });
    const form = screen.getByRole('button', { name: /Confirm & Issue/i }).closest('form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(bodies('POST', '/api/complaints/11/nov')).toHaveLength(1);
    await act(async () => finish(rows[0]));
  });

  it('ignores an older search result that arrives last', async () => {
    const waiting = {};
    mockApi.mockImplementation((path) => (path.startsWith('/api/complaints?q=')
      ? new Promise((resolve) => { waiting[path.slice(-1)] = resolve; })
      : Promise.resolve(path === '/api/complaints' ? { items: rows } : {})));
    render(<ComplaintsManagePage me={me} />);
    await screen.findByRole('button', { name: 'COM-2026-0011' });
    const search = screen.getByLabelText(/^Search #, property/i);
    fireEvent.change(search, { target: { value: 'a' } });
    await waitFor(() => expect(waiting.a).toBeDefined());
    fireEvent.change(search, { target: { value: 'b' } });
    await waitFor(() => expect(waiting.b).toBeDefined());
    await act(async () => waiting.b({ items: [make(22)] }));
    await act(async () => waiting.a({ items: [make(11)] }));
    expect(screen.getByRole('button', { name: 'COM-2026-0022' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'COM-2026-0011' })).not.toBeInTheDocument();
  });
});
