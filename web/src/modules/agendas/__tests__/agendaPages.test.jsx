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
import AgendaPrefsPage from '../AgendaPrefsPage.jsx';
import AgendasListPage from '../AgendasListPage.jsx';
import CouncilPage from '../CouncilPage.jsx';
import FinalizedAgendasPage from '../FinalizedAgendasPage.jsx';
import ImportAgendaDialog from '../ImportAgendaDialog.jsx';

const mockApi = vi.fn();
const toast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
}));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => toast }));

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
  toast.mockReset();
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

describe('agenda list', () => {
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

describe('council submissions', () => {
  it('keeps a saved item open for retrying failed attachments, without submitting it again', async () => {
    let fail = true;
    routes['POST /api/agendas/council/submissions'] = () => ({ id: 7, status: 'pending' });
    routes['POST /api/agendas/council/submissions/7/documents'] = ({ body }) => {
      if (fail && body.get('file').name === 'b.pdf') throw new Error('Too large');
      return {};
    };
    render(<CouncilPage />);
    await screen.findByText('No submissions yet.');
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant' } });
    fireEvent.change(document.getElementById('cs-files'), { target: { files: [new File(['a'], 'a.pdf'), new File(['b'], 'b.pdf')] } });
    const form = document.getElementById('council-submit-form');
    fireEvent.submit(form);
    fireEvent.submit(form);
    expect(await screen.findByText(/item was saved.*"b\.pdf" \(Too large\)/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Remove a.pdf' })).not.toBeInTheDocument();
    fail = false;
    mockApi.mockClear();
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await screen.findByText('Proposed agenda item updated.');
    expect(sent('POST').map(([path]) => path)).toEqual(['/api/agendas/council/submissions/7/documents']);
    expect(sent('PATCH')).toEqual([]);
  });

  it('sends only the edited fields and keeps a target that is no longer open', async () => {
    routes['GET /api/agendas/council/submissions'] = () => [{
      id: 7, title: 'Trail grant', status: 'pending', target_agenda_id: 99, target_agenda_title: 'Old meeting', documents: [],
    }];
    render(<CouncilPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit submission Trail grant' }));
    expect(screen.getByLabelText(/Requested Agenda/)).toHaveValue('99');
    fireEvent.change(screen.getByLabelText('Item Title (required)'), { target: { value: 'Trail grant 2' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Changes' }));
    await waitFor(() => expect(sent('PATCH')).toEqual([['/api/agendas/council/submissions/7', { title: 'Trail grant 2' }]]));
  });
});

describe('agenda preferences', () => {
  it('sends only what changed and keeps an unreadable meeting time', async () => {
    routes['PUT /api/agendas/preferences'] = ({ body }) => ({ ...routes['GET /api/agendas/preferences'](), ...JSON.parse(body) });
    render(<AgendaPrefsPage />);
    fireEvent.change(await screen.findByLabelText('City Name'), { target: { value: 'Newville' } });
    expect(screen.getByText(/half past six/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Save Preferences' }));
    await screen.findByText('Preferences saved.');
    expect(sent('PUT')).toEqual([['/api/agendas/preferences', { city_name: 'Newville' }]]);
  });

  it('offers no form to save when the preferences did not load', async () => {
    routes['GET /api/agendas/preferences'] = () => { throw new Error('Preferences offline'); };
    render(<AgendaPrefsPage />);
    expect(await screen.findByText('Preferences offline')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Save Preferences' })).not.toBeInTheDocument();
  });
});

describe('import dialog', () => {
  it('only offers items of the selected agenda, whichever response arrives last', async () => {
    let finishFirst;
    routes['GET /api/agendas/1'] = () => new Promise((resolve) => {
      finishFirst = () => resolve({ id: 1, items: [{ id: 11, position: 1, title: 'March item', section: '' }] });
    });
    routes['GET /api/agendas/2'] = () => ({ id: 2, items: [{ id: 22, position: 1, title: 'April item', section: '' }] });
    render(<ImportAgendaDialog open currentAgendaId={3} onClose={vi.fn()} />);
    await waitFor(() => expect(finishFirst).toBeTruthy());
    fireEvent.change(screen.getByLabelText('Source Agenda'), { target: { value: '2' } });
    await screen.findByText('1. April item');
    finishFirst();
    await new Promise((r) => { setTimeout(r, 0); });
    expect(screen.queryByText('1. March item')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Move Here:/ }));
    await waitFor(() => expect(sent('POST')).toEqual([['/api/agendas/2/items/22/move', { copy: false, target_agenda_id: 3 }]]));
  });
});

describe('finalized agendas', () => {
  it('shows a load failure instead of an empty list', async () => {
    routes['GET /api/agendas/council'] = () => { throw new Error('Offline'); };
    render(<FinalizedAgendasPage />);
    expect(await screen.findByText('Offline')).toBeInTheDocument();
    expect(screen.queryByText(/No finalized agendas/)).not.toBeInTheDocument();
  });
});
