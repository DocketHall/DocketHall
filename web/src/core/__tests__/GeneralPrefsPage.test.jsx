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
import { apiCalls, sentBodies, serveApi } from '../../test/api.js';
import GeneralPrefsPage from '../GeneralPrefsPage.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const serve = (routes) => serveApi(mockApi, routes);
const calls = (method, path) => apiCalls(mockApi, method, path);
const sentBody = (method, path) => sentBodies(mockApi, method, path).at(-1);

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('GeneralPrefsPage', () => {
  it('sends only the changed setting', async () => {
    serve({ '/api/branding': { city_title: 'Millbrook', city_timezone: '', footer_text: 'Keep me' }, 'PUT /api/branding': { city_title: 'Newtown' } });
    render(<GeneralPrefsPage />);
    const title = await screen.findByDisplayValue('Millbrook');
    fireEvent.change(title, { target: { value: 'Newtown' } });
    fireEvent.submit(title.closest('form'));
    await waitFor(() => expect(calls('PUT', '/api/branding')).toHaveLength(1));
    expect(sentBody('PUT', '/api/branding')).toEqual({ city_title: 'Newtown' });
  });

  it('cannot be saved when the current settings did not load', async () => {
    serve({ '/api/branding': new Error('Offline') });
    render(<GeneralPrefsPage />);
    expect(await screen.findByText(/Offline/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Save/ })).toHaveAttribute('aria-disabled', 'true');
  });
});
