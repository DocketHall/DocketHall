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
import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import AgendaPrefsPage from '../AgendaPrefsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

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
