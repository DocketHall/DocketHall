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
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import ActionItemsPage from '../ActionItemsPage.jsx';
import { ToastProvider } from '../toast.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

describe('ActionItemsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('loads, filters, navigates, and resolves action items', async () => {
    mockApi.mockImplementation(async (path) => {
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
              severity: 'standard',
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
    fireEvent.click(screen.getByRole('button', { name: 'All Severities (2)' }));
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    const resolveButtons = screen.getAllByRole('button', { name: /^Resolve (?!All)/ });
    fireEvent.click(resolveButtons[0]);
    const dialog = await screen.findByRole('dialog', { name: 'Resolve this action item?' });
    expect(screen.getByText('Building Permit #101')).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Resolve' }));
    await waitFor(() => {
      expect(screen.queryByText('Building Permit #101')).not.toBeInTheDocument();
    });
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();
  });
});

describe('ActionItemsPage focus', () => {
  afterEach(() => {
    mockApi.mockReset();
    history.replaceState(null, '', '/');
  });

  it('puts the focus in the search box when the filters are cleared', async () => {
    mockApi.mockResolvedValue({ items: [{ key: 'a:1', category: 'agendas', severity: 'standard', badge: 'Agenda', title: 'Trail grant', route: '#x' }], count: 1 });
    render(<ToastProvider><ActionItemsPage me={{ id: 1 }} /></ToastProvider>);
    const search = await screen.findByRole('searchbox');
    fireEvent.change(search, { target: { value: 'zzz' } });
    fireEvent.click(await screen.findByRole('button', { name: 'Clear Filters' }));
    expect(search).toHaveValue('');
    expect(search).toHaveFocus();
  });

  it('moves focus to the next row when the pressed row is removed', async () => {
    const items = [1, 2].map((n) => ({ key: `k${n}`, title: `Item ${n}`, category: 'a', badge: 'B', route: '#x' }));
    mockApi.mockImplementation((path) => Promise.resolve(path === '/api/notifications/pending' ? { items } : {}));
    render(<ToastProvider><ActionItemsPage me={{ id: 1 }} /></ToastProvider>);
    const first = await screen.findByRole('button', { name: 'Resolve Item 1' });
    first.focus();
    fireEvent.click(first);
    fireEvent.click(within(await screen.findByRole('dialog', { name: 'Resolve this action item?' })).getByRole('button', { name: 'Resolve' }));
    await waitFor(() => expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Resolve Item 2' })));
  });
});

describe('ActionItemsPage Resolve All', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    mockApi.mockReset();
  });

  it('is a plain button after the items, and asks first', async () => {
    const items = [{ key: 'a:1', category: 'agendas', severity: 'standard', badge: 'Agenda', title: 'Trail grant', route: '#x' }];
    mockApi.mockImplementation((path) => Promise.resolve(path === '/api/notifications/pending' ? { items } : {}));
    render(<ToastProvider><ActionItemsPage me={{ id: 1, username: 'clerk' }} /></ToastProvider>);

    const item = await screen.findByText('Trail grant');
    const resolveAll = screen.getByRole('button', { name: 'Resolve All' });
    expect(resolveAll).not.toHaveClass('primary');
    expect(item.compareDocumentPosition(resolveAll)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    fireEvent.click(resolveAll);
    // ToastProvider mounts the dialog that asks.
    const dialog = await screen.findByRole('dialog', { name: 'Resolve the 1 action item shown here?' });
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
    expect(mockApi).not.toHaveBeenCalledWith('/api/notifications/resolve-all', expect.anything());
  });
});
