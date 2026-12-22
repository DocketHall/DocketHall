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
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import ActionItemsPage from '../ActionItemsPage.jsx';
import { ToastProvider } from '../toast.jsx';

vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: vi.fn(),
}));

import { api } from '../api.js';

describe('ActionItemsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('loads, filters, navigates, and resolves action items', async () => {
    api.mockImplementation(async (path) => {
      if (path === '/api/notifications/pending') {
        return {
          items: [
            {
              key: 'permit:1:submitted',
              category: 'permits',
              severity: 'urgent',
              badge: 'Permit Pending',
              title: 'Building Permit #101',
              detail: 'Submitted by Alice',
              route: '#permits-review/1',
              created_at: new Date().toISOString(),
            },
            {
              key: 'agenda:2:proposed',
              category: 'agendas',
              severity: 'normal',
              badge: 'Agenda Proposal',
              title: 'Park Trail Grant Resolution',
              detail: 'Proposed by @council1',
              route: '#agendas/queue',
              created_at: new Date().toISOString(),
            },
          ],
          count: 2,
        };
      }
      return { ok: true };
    });

    const onNavigate = vi.fn();
    render(
      <ToastProvider>
        <ActionItemsPage me={{ id: 1, username: 'clerk', role: 'admin_staff' }} onNavigate={onNavigate} />
      </ToastProvider>
    );

    expect(await screen.findByText('Building Permit #101')).toBeInTheDocument();
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    // Filter by Urgent
    fireEvent.click(screen.getByRole('button', { name: /Urgent \(1\)/ }));
    expect(screen.getByText('Building Permit #101')).toBeInTheDocument();
    expect(screen.queryByText('Park Trail Grant Resolution')).not.toBeInTheDocument();

    // Navigate via Open ->
    fireEvent.click(screen.getByRole('button', { name: /Open/ }));
    expect(onNavigate).toHaveBeenCalledWith('#permits-review/1');

    // Reset filter and resolve one item
    fireEvent.click(screen.getByRole('button', { name: 'All Severities' }));
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    const resolveButtons = screen.getAllByRole('button', { name: /^Resolve (?!All)/ });
    fireEvent.click(resolveButtons[0]);
    await waitFor(() => {
      expect(screen.queryByText('Building Permit #101')).not.toBeInTheDocument();
    });
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();
  });
});
