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
import { expect, it, vi } from 'vitest';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => vi.fn() }));
vi.mock('../../../core/MyAccountPage.jsx', () => ({ default: () => <div>Start page</div> }));
vi.mock('../../../core/ActionItemsPage.jsx', () => ({ default: () => <div>Start page</div> }));

import CoreShell from '../../../core/CoreShell.jsx';

it.each([
  ['staff work', { does_staff_work: true, uses_staff_assistant: true }, 'staff'],
  ['a seat on the council and the permission', { browses_as_resident: true, uses_staff_assistant: true }, 'staff'], ['the tools for residents', { browses_as_resident: true }, 'public'], ['neither', {}, 'no'],
])('an account with %s gets its assistant', async (_, facts, offered) => {
  window.history.replaceState(null, '', '/app');
  mockApi.mockImplementation(async (url) => ({
    '/api/me': { id: 1, username: 'pat', permissions: [], ...facts },
    '/api/modules': { modules: [{ id: 'ai_assistant', name: 'Assistant', nav_groups: [] }], permissions_catalog: [] },
    '/api/branding': { city_title: 'Oakridge', has_city_logo: false },
    '/api/backup/status': { overdue: false },
    '/api/agendas/backlog': { items: [] },
  }[url] || {}));
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify({ enabled: true, configured: true }), { status: 200 }));
  render(<CoreShell />);
  await screen.findByText('Start page');
  // It loads by itself, after the page.
  if (offered === 'public') await screen.findByTestId('public-ai-launcher', {}, { timeout: 5000 });
  if (offered === 'staff') await screen.findByRole('button', { name: 'Open Staff Assistant' }, { timeout: 5000 });
  else expect(screen.queryByRole('button', { name: 'Open Staff Assistant' })).toBeNull();
});
