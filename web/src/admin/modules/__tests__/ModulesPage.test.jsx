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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, serveApi } from '../../../test/api.js';
import ModulesPage from '../ModulesPage.jsx';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));

const serve = (routes) => serveApi(mockApi, routes);
const calls = (method, path) => apiCalls(mockApi, method, path);

beforeEach(() => {
  mockApi.mockReset();
  mockConfirm.mockReset().mockResolvedValue(true);
  window.history.replaceState(null, '', '/app');
});

describe('ModulesPage', () => {
  const mods = (a, b) => [{
    id: 'permits', name: 'Permits', description: '', enabled: true,
    features: [{ key: 'a', label: 'Online payments', enabled: a }, { key: 'b', label: 'Inspections', enabled: b }],
  }];

  it('keeps both of two feature toggles whose answers arrive out of order', async () => {
    const pending = [];
    let stored = mods(true, true);
    serve({
      '/api/modules/admin': () => stored,
      'PATCH /api/modules/admin/permits': () => new Promise((resolve) => { pending.push(resolve); }),
    });
    render(<ModulesPage />);
    fireEvent.click(await screen.findByRole('button', { name: /Configure .*Permits capabilities/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Online payments/ }));
    fireEvent.click(screen.getByRole('checkbox', { name: /Inspections/ }));
    await waitFor(() => expect(pending).toHaveLength(2));
    stored = mods(false, false);
    pending[1](mods(false, false));
    pending[0](mods(false, true));
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Online payments/ })).toBeEnabled());
    await waitFor(() => expect(screen.getByRole('checkbox', { name: /Inspections/ })).toBeEnabled());
    expect(screen.getByRole('checkbox', { name: /Online payments/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Inspections/ })).not.toBeChecked();
  });

  it('asks before turning a module off', async () => {
    serve({ '/api/modules/admin': mods(true, true) });
    mockConfirm.mockResolvedValue(false);
    render(<ModulesPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Disable Permits' }));
    await waitFor(() => expect(mockConfirm).toHaveBeenCalled());
    expect(calls('PATCH', '/api/modules/admin/permits')).toHaveLength(0);
  });
});
