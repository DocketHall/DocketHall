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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { serveApi } from '../../../test/api.js';
import AuditLogPage from '../AuditLogPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const serve = (routes) => serveApi(mockApi, routes);

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('AuditLogPage', () => {
  it('loads older events and shows a failed load', async () => {
    const ev = (id) => ({ id, action: `act.${id}`, actor_username: 'admin', summary: `Event ${id} on 2026-03-05`, target_type: '', target_id: '' });
    serve({
      '/api/audit': { items: [ev(9), ev(8)], target_types: [], has_more: true },
      '/api/audit?before_id=8': { items: [ev(7)], target_types: [], has_more: false },
    });
    const { unmount } = render(<AuditLogPage />);
    expect(await screen.findByText('Showing 1–2 of 2+')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Next/ }));
    expect(await screen.findByText('Event 7 on 5 Mar 2026')).toBeInTheDocument();
    expect(screen.getByText('Showing 1–3 of 3')).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: /Next/ })).toHaveAttribute('aria-disabled', 'true');
    unmount();
    serve({ '/api/audit': new Error('No connection') });
    render(<AuditLogPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('No connection');
    expect(screen.queryByText(/No audit events/)).not.toBeInTheDocument();
  });

  it('names a category as the server does', async () => {
    const ev = { id: 1, action: 'ai.save', actor_username: 'admin', summary: 'Saved', target_type: 'ai_config', target_id: '' };
    serve({ '/api/audit': { items: [ev, { ...ev, id: 2, target_type: 'city_pages' }], target_types: ['ai_config', 'city_pages'], category_names: { ai_config: 'AI Settings' }, has_more: false } });
    render(<AuditLogPage />);
    expect(await screen.findByRole('option', { name: 'AI Settings' })).toBeInTheDocument();
    expect(screen.getByRole('option', { name: 'City Pages' })).toBeInTheDocument();
    expect(screen.getByRole('cell', { name: 'AI Settings' })).toBeInTheDocument();
  });
});
