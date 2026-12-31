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

import { act, renderHook, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { serveApi } from '../../test/api.js';
import { refresh } from '../loaded.js';
import { useWorkspaceData } from '../shell/useWorkspaceData.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const ME = { id: 1, username: 'pat', role: 'admin', permissions: ['*'], first_name: 'Pat', email: 'pat@example.org' };
const proposal = (id) => ({ id, title: `Bench ${id}`, status: 'pending', documents: [] });
let routes;

beforeEach(() => {
  mockApi.mockReset();
  routes = {
    '/api/me': ME,
    '/api/modules': { modules: [{ id: 'agendas', name: 'Agendas', enabled_features: { council_submissions: true } }], permissions_catalog: [] },
    '/api/branding': { city_title: ' Oakridge ', has_city_logo: true, logo_version: 'a1', demo_mode: false },
    '/api/backup/status': { overdue: true, reminder_days: 7, days_since_backup: 9, last_backup_at: null },
    '/api/agendas/council/submissions': [proposal(1)],
  };
  serveApi(mockApi, routes);
});

const open = async (until = 'ready') => {
  const { result } = renderHook(() => useWorkspaceData());
  await waitFor(() => expect(result.current.startup).toBe(until));
  return result;
};

it('has what the shell draws, and follows a change made on any page', async () => {
  const shell = await open();
  await waitFor(() => expect(shell.current.badges).toEqual({ council_submissions: 1 }));
  expect(shell.current.branding).toEqual({ cityTitle: 'Oakridge', hasLogo: true, logoVersion: 'a1', demoMode: false });
  expect(shell.current.overdueBackup).toMatchObject({ days_since_backup: 9 });
  Object.assign(routes, {
    '/api/agendas/council/submissions': [proposal(1), proposal(2)],
    '/api/branding': { ...routes['/api/branding'], logo_version: 'b2' },
    '/api/me': { ...ME, first_name: 'Sam' },
  });
  await act(async () => { await refresh('/api/agendas', '/api/branding', '/api/me'); });
  expect(shell.current.badges).toEqual({ council_submissions: 2 });
  expect(shell.current.branding.logoVersion).toBe('b2');
  expect(shell.current.me.first_name).toBe('Sam');
});

it('opens without the city name, and says nothing about a backup it could not ask about', async () => {
  Object.assign(routes, { '/api/branding': new Error('Busy'), '/api/backup/status': new Error('Busy') });
  const shell = await open();
  expect(shell.current.branding.cityTitle).toBe('');
  expect(shell.current.overdueBackup).toBeNull();
});

it('waits for a first password before it asks for the rest', async () => {
  Object.assign(routes, { '/api/me': { ...ME, must_change_password: true }, '/api/modules': new Error('Change your password first') });
  const { result: shell } = renderHook(() => useWorkspaceData());
  await waitFor(() => expect(shell.current.me?.must_change_password).toBe(true));
  Object.assign(routes, { '/api/me': ME, '/api/modules': { modules: [], permissions_catalog: [] } });
  await act(async () => { await refresh('/api/me'); });
  await waitFor(() => expect(shell.current.startup).toBe('ready'));
});

it('says that it could not open, and opens on another try', async () => {
  routes['/api/modules'] = new Error('Busy');
  const shell = await open('error');
  routes['/api/modules'] = { modules: [], permissions_catalog: [] };
  await act(async () => { await shell.current.startWorkspace(); });
  await waitFor(() => expect(shell.current.startup).toBe('ready'));
});
