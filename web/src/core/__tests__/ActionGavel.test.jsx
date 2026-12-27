import React from 'react';
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import ActionGavel from '../ActionGavel.jsx';

const mockApi = vi.fn();

vi.mock('../api.js', async (importOriginal) => ({
  ...(await importOriginal()),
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

    const trigger = await screen.findByRole('button', { name: /Action items, 2 pending/ });
    expect(trigger).toHaveClass('danger');
    expect(screen.getByText('2')).toBeInTheDocument();

    fireEvent.click(trigger);
    expect(screen.getByRole('dialog', { name: 'Pending action items' })).toBeInTheDocument();
    expect(screen.getByText('P-2026-041 · 123 Oak St')).toBeInTheDocument();
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    // Filter to Agendas
    fireEvent.click(screen.getByRole('button', { name: 'Agendas (1)' }));
    expect(screen.queryByText('P-2026-041 · 123 Oak St')).not.toBeInTheDocument();
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();

    // Navigate via Open ->
    fireEvent.click(screen.getByRole('button', { name: /Open/ }));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/queue');

    // Reopen, switch back to All, and resolve one item
    fireEvent.click(screen.getByRole('button', { name: /Action items, 2 pending/ }));
    fireEvent.click(screen.getByRole('button', { name: 'All (2)' }));
    const resolveButtons = screen.getAllByRole('button', { name: /^Resolve / });
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    fireEvent.click(resolveButtons[0]);
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(expect.stringMatching(/P-2026-041.* cannot be put back/)));
    expect(mockApi).not.toHaveBeenCalledWith('/api/notifications/resolve-all', expect.anything());
    confirm.mockReturnValue(true);
    fireEvent.click(resolveButtons[0]);

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith('/api/notifications/resolve-all', {
        method: 'POST',
        body: JSON.stringify({ item_keys: ['permit-pay-41'] }),
      });
    });

    await waitFor(() => {
      expect(screen.queryByText('P-2026-041 · 123 Oak St')).not.toBeInTheDocument();
    });
  });

  it('clears all pending items when Resolve All is clicked', async () => {
    render(<ActionGavel me={{ id: 1, username: 'clerk', role: 'admin_staff' }} />);

    const trigger = await screen.findByRole('button', { name: /Action items, 2 pending/ });
    fireEvent.click(trigger);

    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false);
    const resolveAll = screen.getByRole('button', { name: 'Resolve All' });
    // It follows the work instead of heading it.
    expect(screen.getByText('Park Trail Grant Resolution').compareDocumentPosition(resolveAll)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    fireEvent.click(resolveAll);
    await waitFor(() => expect(confirm).toHaveBeenCalledWith(expect.stringMatching(/cannot be put back/)));
    expect(mockApi).not.toHaveBeenCalledWith('/api/notifications/resolve-all', expect.anything());

    confirm.mockReturnValue(true);
    fireEvent.click(resolveAll);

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

  it('opens item when clicking anywhere on the notification card, without opening on Resolve', async () => {
    const onNavigate = vi.fn();
    mockApi.mockImplementation((path) => {
      if (path === '/api/notifications/pending') {
        return Promise.resolve({
          items: [
            ...sampleItems,
            {
              key: 'work-order-9',
              category: 'complaints',
              badge: '311 / Work Order',
              severity: 'urgent',
              title: 'WO-2026-009 · Pothole',
              detail: '200 Elm St pothole',
              route: '#complaints-manage/work_orders',
              created_at: new Date().toISOString(),
            },
          ],
          count: 3,
        });
      }
      return Promise.resolve({ ok: true });
    });

    render(<ActionGavel me={{ id: 1, username: 'clerk', role: 'admin_staff' }} onNavigate={onNavigate} />);
    const trigger = await screen.findByRole('button', { name: /Action items, 3 pending/ });
    fireEvent.click(trigger);

    // Dynamic category pill for 311 & Complaints appears
    fireEvent.click(screen.getByRole('button', { name: '311 & Code Enforcement (1)' }));
    expect(screen.getByText('WO-2026-009 · Pothole')).toBeInTheDocument();
    expect(screen.queryByText('P-2026-041 · 123 Oak St')).not.toBeInTheDocument();

    // Clicking Resolve must NOT navigate
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    fireEvent.click(screen.getByRole('button', { name: /^Resolve WO-/ }));
    expect(onNavigate).not.toHaveBeenCalled();

    // Reopen / switch to All and click on the notification text itself
    await waitFor(() => {
      expect(screen.queryByText('WO-2026-009 · Pothole')).not.toBeInTheDocument();
    });
    fireEvent.click(screen.getByRole('button', { name: /All \(2\)/ }));
    fireEvent.click(screen.getByText('Park Trail Grant Resolution'));
    expect(onNavigate).toHaveBeenCalledWith('#agendas/queue');
  });

  it('stays open behind the question it asks, and names every kind of item', async () => {
    const billing = { ...sampleItems[0], key: 'payment-1', category: 'billing', title: 'Card refund to finish' };
    mockApi.mockImplementation((path) => Promise.resolve(path === '/api/notifications/pending' ? { items: [billing, sampleItems[1]] } : { ok: true }));
    render(<><ActionGavel me={{ id: 1, username: 'clerk', role: 'admin_staff' }} /><ConfirmDialogHost /></>);
    fireEvent.click(await screen.findByRole('button', { name: /Action items, 2 pending/ }));
    expect(screen.getByRole('button', { name: 'Billing (1)' })).toBeInTheDocument();
    const resolve = screen.getByRole('button', { name: 'Resolve Card refund to finish' });
    resolve.focus();
    fireEvent.click(resolve);
    const question = await screen.findByRole('dialog', { name: 'Resolve this action item?' });
    const yes = within(question).getByRole('button', { name: 'Resolve' });
    fireEvent.mouseDown(yes);
    fireEvent.blur(resolve, { relatedTarget: yes });
    expect(screen.getByRole('dialog', { name: 'Pending action items' })).toBeInTheDocument();
    fireEvent.click(yes);
    await waitFor(() => expect(screen.queryByText('Card refund to finish')).not.toBeInTheDocument());
    expect(screen.getByText('Park Trail Grant Resolution')).toBeInTheDocument();
  });
});
