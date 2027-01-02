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
import { serveApi } from '../../../test/api.js';
import AgendasListPage from '../AgendasListPage.jsx';
import BoardEditorsCard from '../prefs/BoardEditorsCard.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const asked = () => mockApi.mock.calls.map(([path]) => path);
let bodies;

beforeEach(() => {
  mockApi.mockReset();
  bodies = ['Parks Committee'];
  serveApi(mockApi, {
    '/api/agendas': [],
    '/api/agendas/templates': [],
    '/api/agendas/backlog': [],
    '/api/agendas/council/submissions': [],
    '/api/agendas/preferences': () => ({ bodies, sections: [], categories: [] }),
    '/api/agendas/board-editors': [{ id: 4, username: 'pat', name: 'Pat Lee', boards: ['Parks Committee', 'Old Board'] }],
    'PUT /api/agendas/board-editors/4': { id: 4, username: 'pat', name: 'Pat Lee', boards: [] },
  });
});

const list = (...permissions) => render(<ToastProvider><AgendasListPage me={{ permissions }} onNavigate={() => {}} /></ToastProvider>, { at: '/app/agendas' });

it('leaves out what the boards share for somebody with boards of their own', async () => {
  list('agendas.own_boards');
  expect(await screen.findByRole('button', { name: 'New Agenda' })).toBeInTheDocument();
  await waitFor(() => expect(screen.queryByText('Loading agendas…')).toBeNull());
  expect(screen.queryByRole('button', { name: 'Import Past Meetings' })).toBeNull();
  expect(screen.queryByText(/No board is set up for you/)).toBeNull();
  expect(asked().filter((path) => /backlog|submissions/.test(path))).toEqual([]);
});

it('says so when no board was chosen for them', async () => {
  bodies = [];
  list('agendas.own_boards');
  expect(await screen.findByText(/No board is set up for you yet/)).toBeInTheDocument();
});

it('keeps everything for agenda staff', async () => {
  list('agendas.manage');
  expect(await screen.findByRole('button', { name: 'Import Past Meetings' })).toBeInTheDocument();
  await waitFor(() => expect(asked().some((path) => path.startsWith('/api/agendas/backlog'))).toBe(true));
});

it('saves a board as soon as it is checked', async () => {
  bodies = ['City Council', 'Parks Committee'];
  render(<ToastProvider><BoardEditorsCard /></ToastProvider>);
  expect(await screen.findByLabelText('Parks Committee')).toBeChecked();
  expect(screen.getByLabelText('Old Board')).toBeChecked();
  fireEvent.click(screen.getByLabelText('City Council'));
  await waitFor(() => expect(asked()).toContain('/api/agendas/board-editors/4'));
  const [, { body }] = mockApi.mock.calls.find(([, opts]) => opts?.method === 'PUT');
  expect(JSON.parse(body)).toEqual({ boards: ['Parks Committee', 'Old Board', 'City Council'] });
});
