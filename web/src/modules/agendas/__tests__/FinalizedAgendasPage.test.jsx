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
import { render, screen } from '@testing-library/react';
import { FeaturesContext } from '../../../core/features.js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import FinalizedAgendasPage from '../FinalizedAgendasPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const CATEGORIES = [{ name: 'In-Progress Agendas', warn_on_leave: false }, { name: 'Published Agendas', warn_on_leave: true }];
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

describe('finalized agendas', () => {
  it('shows a load failure instead of an empty list', async () => {
    routes['GET /api/agendas/council'] = () => { throw new Error('Offline'); };
    render(<FinalizedAgendasPage />);
    expect(await screen.findByText('Offline')).toBeInTheDocument();
    expect(screen.queryByText(/No published agendas/)).not.toBeInTheDocument();
  });

  it.each([
    ['may propose items', ['agendas.view', 'agendas.submit'], {}, true],
    ['may only read agendas', ['agendas.view'], {}, false],
    ['works for a city without proposals', ['agendas.view', 'agendas.submit'], { agendas: { council_submissions: false } }, false],
  ])('offers to propose an item only to someone who can: %s', async (_who, permissions, features, offered) => {
    routes['GET /api/agendas/council'] = () => [];
    render(
      <FeaturesContext.Provider value={features}>
        <FinalizedAgendasPage me={{ permissions }} onNavigate={vi.fn()} />
      </FeaturesContext.Provider>,
    );
    await screen.findByText(/No published agendas/);
    expect(screen.queryAllByRole('button', { name: /Propose Agenda Item/ })).toHaveLength(offered ? 1 : 0);
  });
});
