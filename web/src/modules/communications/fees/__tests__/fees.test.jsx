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
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../../core/toast.jsx';
import { stubFetch } from '../../../../test/fetch.js';
import FeesPublicTab from '../FeesPublicTab.jsx';
import FeesTab from '../FeesTab.jsx';

const mockApi = vi.fn();
vi.mock('../../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

afterEach(() => vi.unstubAllGlobals());

describe('FeesPublicTab', () => {
  const groups = [
    { title: 'Facility rentals', lines: [{ name: 'Oak Hall', fee: '$75.00 per day', note: '', path: '/reserve/facility-1' }] },
    { title: 'Administration', lines: [{ name: 'Copies', fee: '25 cents per page', note: 'Black and white', path: '' }] },
  ];

  it('links a fee to where it is charged, and searches by what it is for', async () => {
    stubFetch({ '/api/fees/public': { groups } });
    render(<FeesPublicTab />);
    expect(await screen.findByRole('link', { name: 'Oak Hall' })).toHaveAttribute('href', '/reserve/facility-1');
    expect(screen.queryByRole('link', { name: 'Copies' })).toBeNull();
    fireEvent.change(screen.getByLabelText('Search fees'), { target: { value: 'administration' } });
    expect(screen.queryByText('Oak Hall')).toBeNull();
    expect(screen.getByText('25 cents per page')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Search fees'), { target: { value: 'boat' } });
    expect(screen.getByText('No fees match your search.')).toBeInTheDocument();
  });
});

describe('FeesTab', () => {
  const fee = { id: 4, category: 'Administration', name: 'Copies', fee: '$0.25', note: '', sort_order: 0, is_public: true, created_at: '2026-01-05T12:00:00+00:00', updated_at: '2026-01-05T12:00:00+00:00' };

  it('saves only what was changed', async () => {
    mockApi.mockImplementation(async (path, opts) => (opts?.method ? fee : [fee]));
    render(<ToastProvider><FeesTab /></ToastProvider>);
    fireEvent.click(await screen.findByRole('button', { name: 'Edit fee Copies' }));
    fireEvent.change(screen.getByLabelText(/^Amount/), { target: { value: '$0.50' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Fee' }));
    const sent = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'PATCH');
    await waitFor(() => expect(sent()).toHaveLength(1));
    expect(sent()[0][0]).toBe('/api/fees/4');
    expect(JSON.parse(sent()[0][1].body)).toEqual({ fee: '$0.50' });
  });
});
