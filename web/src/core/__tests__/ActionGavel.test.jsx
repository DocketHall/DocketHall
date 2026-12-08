import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ActionGavel from '../ActionGavel.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', () => ({
  api: (...args) => mockApi(...args),
}));

describe('ActionGavel', () => {
  const sampleItems = [
    {
      key: 'permit-pay-41',
      category: 'permits',
      badge: 'Payment Due',
      severity: 'urgent',
      title: 'P-2026-041 · 123 Oak St',
      detail: 'Approved — fee payment required to issue permit.',
      route: '#my-permits/41',
      created_at: new Date().toISOString(),
    },
    {
      key: 'agenda-proposal-7',
      category: 'agendas',
      badge: 'Agenda Proposal',
      severity: 'action',
      title: 'Park Trail Grant Resolution',
      detail: 'Proposed by @council1 — awaiting assignment.',
      route: '#agendas/queue',
      created_at: new Date().toISOString(),
    },
  ];

  beforeEach(() => {
    mockApi.mockReset();
    mockApi.mockImplementation((path) => {
      if (path === '/api/notifications/pending') {
        return Promise.resolve({ items: sampleItems, count: sampleItems.length });
      }
      return Promise.resolve({ ok: true });
    });
  });

  it('renders nothing when signed out', () => {
    const { container } = render(<ActionGavel me={null} />);
    expect(container.firstChild).toBeNull();
  });

  it('shows red pending badge, opens popover, navigates, and resolves items', async () => {
    const onNavigate = vi.fn();
    render(<ActionGavel me={{ id: 1, username: 'clerk', role: 'admin_staff' }} onNavigate={onNavigate} />);

    const trigger = await screen.findByRole('button', { name: 'Action items (2 pending)' });
    expect(trigger).toHaveClass('has-pending');
    expect(screen.getByText('2')).toBeInTheDocument();

    fireEvent.click(trigger);
    expect(screen.getByRole('dialog', { name: 'Pending action items' })).toBeInTheDocument();
    expect(screen.getByText('P-2026-041 · 123 Oak St')).toBeInTheDocument();
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    // Filter to Agendas
    fireEvent.click(screen.getByRole('button', { name: 'Agendas' }));
    expect(screen.queryByText('P-2026-041 · 123 Oak St')).not.toBeInTheDocument();
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    // Navigate via Open ->
    fireEvent.click(screen.getByRole('button', { name: /Open/ }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/queue');

    // Reopen, switch back to All, and resolve one item
    fireEvent.click(screen.getByRole('button', { name: 'Action items (2 pending)' }));
    fireEvent.click(screen.getByRole('button', { name: 'All (2)' }));
    const resolveButtons = screen.getAllByRole('button', { name: /Resolve$/ });
    fireEvent.click(resolveButtons[0]);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/notifications/resolve', {
        method: 'POST',
        body: JSON.stringify({ item_key: 'permit-pay-41' }),
      });
    });

    await waitFor(() => {
      expect(screen.queryByText('P-2026-041 · 123 Oak St')).not.toBeInTheDocument();
    });
  });

  it('clears all pending items when Resolve All is clicked', async () => {
    render(<ActionGavel me={{ id: 1, username: 'clerk', role: 'admin_staff' }} />);

    const trigger = await screen.findByRole('button', { name: 'Action items (2 pending)' });
    fireEvent.click(trigger);

    fireEvent.click(screen.getByRole('button', { name: /Resolve All/ }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/notifications/resolve-all', {
        method: 'POST',
        body: JSON.stringify({ item_keys: ['permit-pay-41', 'agenda-proposal-7'] }),
      });
    });

    await waitFor(() => {
      expect(screen.getByText('All caught up! No pending action items.')).toBeInTheDocument();
    });
  });
});
