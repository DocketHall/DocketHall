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
import ImportAgendaDialog from '../ImportAgendaDialog.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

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
    const route = routes[`${opts.method || 'GET'} ${path.replace('?limit=500&offset=0', '')}`];
    return route ? route(opts) : [];
  });
});

afterEach(() => { vi.useRealTimers(); });

describe('import dialog', () => {
  it('only offers items of the selected agenda, whichever response arrives last', async () => {
    let finishFirst;
    routes['GET /api/agendas/1'] = () => new Promise((resolve) => {
      finishFirst = () => resolve({ id: 1, items: [{ id: 11, position: 1, title: 'March item', section: '' }] });
    });
    routes['GET /api/agendas/2'] = () => ({ id: 2, items: [{ id: 22, position: 1, title: 'April item', section: '' }] });
    render(<ImportAgendaDialog currentAgendaId={3} onClose={vi.fn()} />);
    await waitFor(() => expect(finishFirst).toBeTruthy());
    fireEvent.change(screen.getByLabelText('Source Agenda'), { target: { value: '2' } });
    await screen.findByText('1. April item');
    finishFirst();
    await new Promise((r) => { setTimeout(r, 0); });
    expect(screen.queryByText('1. March item')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^Move Here:/ }));
    await waitFor(() => expect(sent('POST')).toEqual([['/api/agendas/2/items/22/move', { copy: false, target_agenda_id: 3 }]]));
    // The move ends by looking after the focus, which must not happen once this page is gone.
    await waitFor(() => expect(screen.getByRole('button', { name: /^Move Here:/ })).not.toHaveAttribute('aria-disabled'));
  });
});
