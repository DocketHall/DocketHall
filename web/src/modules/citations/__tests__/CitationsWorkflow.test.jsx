import React from 'react';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import CitationsContestsTab from '../CitationsContestsTab.jsx';
import citationsModule from '../index.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({
  ...(await importOriginal()),
  api: (...args) => mockApi(...args),
  formatDate: (d) => d || '—',
  formatDateOnly: (d) => d || '—',
  hasPermission: () => true,
}));

vi.mock('../../../core/toast.jsx', () => ({
  useToast: () => mockToast,
}));

vi.mock('../../../core/ModuleNotificationsCard.jsx', () => ({
  default: () => <div data-testid="citation-notifications-card" />,
}));

vi.mock('../../../core/BillingManagePage.jsx', () => ({
  default: ({ pageTitle, initialTab, hideTabs }) => (
    <div data-testid="billing-manage-mock" data-tab={initialTab} data-hide-tabs={String(Boolean(hideTabs))}>
      <h1>{pageTitle}</h1>
    </div>
  ),
}));

describe('Citations module workflows', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  it('loads contested citations and resolves hearing outcome (uphold & dismiss)', async () => {
    const bills = [
      {
        id: 11,
        reference_number: 'CIT-2026-0011',
        payer_name: 'Jordan Driver',
        payer_email: 'jordan@example.com',
        description: 'Overnight Parking',
        amount_due: '50.00',
        dispute_status: 'contested',
        dispute_notes: 'Pass fell off mirror.',
      },
    ];

    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/payments/bills?bill_type=citation&dispute_status=contested&limit=200') return bills;
      if (url === '/api/payments/bills/11' && opts?.method === 'PATCH') return {};
      return {};
    });

    render(<CitationsContestsTab />);

    expect(await screen.findByText('CIT-2026-0011')).toBeInTheDocument();
    expect(screen.getByText('Pass fell off mirror.')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Review \/ Resolve/i }));
    expect(screen.getByText(/Hearing Review: CIT-2026-0011/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/Adjusted Fine Amount/), { target: { value: '25.00' } });
    fireEvent.change(screen.getByLabelText(/Hearing Decision & Notes/), { target: { value: 'Reduced to $25' } });
    fireEvent.click(screen.getByRole('button', { name: 'Uphold Citation' }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/bills/11',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({
            dispute_status: 'upheld',
            dispute_notes: 'Reduced to $25',
            amount_due: '25.00',
          }),
        }),
      );
    });

    // Also test Dismiss & Waive outcome
    fireEvent.click(screen.getByRole('button', { name: /Review \/ Resolve/i }));
    fireEvent.click(screen.getByRole('button', { name: /Dismiss & Waive Citation/i }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/payments/bills/11',
        expect.objectContaining({
          method: 'PATCH',
          body: JSON.stringify({
            dispute_status: 'dismissed',
            dispute_notes: 'Pass fell off mirror.',
            payment_status: 'waived',
          }),
        }),
      );
    });
  });

  it('routes all 5 citations-manage left-menu sub-views without duplicate tabs', () => {
    const route = citationsModule.routes[0];
    expect(route.match('citations-manage')).toEqual({ initialTab: 'ledger' });
    expect(route.match('citations-manage/create')).toEqual({ initialTab: 'create' });
    expect(route.match('citations-manage/contests')).toEqual({ initialTab: 'contests' });
    expect(route.match('citations-manage/tools')).toEqual({ initialTab: 'tools' });
    expect(route.match('citations-manage/reconciliation')).toEqual({ initialTab: 'reconciliation' });

    const Comp = route.component;
    render(<Comp initialTab="create" />);
    const el = screen.getByTestId('billing-manage-mock');
    expect(el).toHaveAttribute('data-tab', 'create');
    expect(el).toHaveAttribute('data-hide-tabs', 'true');
  });
});
