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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import BillingManagePage from '../BillingManagePage.jsx';
import MyAccountPage from '../MyAccountPage.jsx';
import UnappliedPaymentsCard from '../UnappliedPaymentsCard.jsx';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { ApiError } from '../api.js';
import { amountToCents, remainingCents } from '../billPayments.js';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));
vi.mock('../toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../modules/permits/ContractorProfileCard.jsx', () => ({ default: () => null }));

const BILL = {
  id: 1, bill_type: 'utility', reference_number: 'UTIL-1', amount_due: '$1,100.00', amount_paid: '$40.00',
  payment_status: 'partial', due_date: '2026-12-01', payer_name: 'Pat', dispute_status: '',
};

const calls = (path) => mockApi.mock.calls.filter(([p]) => p === path).map(([, o]) => JSON.parse(o.body));
const more = async (item, bill = 'UTIL-1') => {
  fireEvent.click(await screen.findByRole('button', { name: `More actions for bill ${bill}` }));
  fireEvent.click(screen.getByRole('menuitem', { name: item }));
};
const dialog = (name) => screen.findByRole('dialog', { name });

function serve(routes) {
  mockApi.mockImplementation(async (url, opts) => {
    const key = Object.keys(routes).find((k) => url === k || url.startsWith(`${k}?`));
    const value = key ? routes[key] : [];
    return typeof value === 'function' ? value(url, opts) : value;
  });
}

function renderBilling(props = {}) {
  return render(<><ConfirmDialogHost /><BillingManagePage {...props} /></>);
}

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app/license-fees');
});

describe('bill amounts', () => {
  it('reads stored amounts as whole cents', () => {
    expect(['$1,234.50', '65', '0.1', '', null].map(amountToCents)).toEqual([123450, 6500, 10, 0, 0]);
    expect(remainingCents(BILL)).toBe(106000);
  });
});

describe('BillingManagePage', () => {
  it('starts a payment at the remaining balance and asks before an overpayment', async () => {
    const path = '/api/payments/bills/1/record-payment';
    serve({
      '/api/payments/bills': [BILL],
      [path]: (_u, o) => {
        if (!JSON.parse(o.body).allow_overpayment) {
          throw new ApiError('A payment of $2000.00 is more than the $1060.00 still owed on this bill.', 409);
        }
        return {};
      },
    });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-1' }));
    const amount = screen.getByLabelText('Payment Amount *');
    expect(amount).toHaveValue('1060.00');
    fireEvent.change(amount, { target: { value: '2000' } });
    fireEvent.click(screen.getByRole('button', { name: 'Record Payment' }));

    fireEvent.click(within(await dialog('Record an overpayment?')).getByRole('button', { name: 'Record overpayment' }));
    await waitFor(() => expect(calls(path).map((b) => Boolean(b.allow_overpayment))).toEqual([false, true]));
  });

  it('asks before marking paid or waiving', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '' }], '/api/payments/bills/1': {} });
    renderBilling();
    await more(/Mark Paid/);
    fireEvent.click(within(await dialog('Mark as paid?')).getByRole('button', { name: 'Cancel' }));
    await more(/Waive/);
    const waive = await dialog('Waive this bill?');
    expect(calls('/api/payments/bills/1')).toEqual([]);
    fireEvent.click(within(waive).getByRole('button', { name: 'Waive bill' }));
    await waitFor(() => expect(calls('/api/payments/bills/1')).toEqual([{ payment_status: 'waived' }]));
  });

  it('can reopen a settled bill and does not offer to pay or delete one', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00' }] });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for bill UTIL-1' }));
    expect(screen.queryByRole('button', { name: /Record Payment for/ })).toBeNull();
    expect(screen.queryByRole('menuitem', { name: /Delete/ })).toBeNull();
    fireEvent.click(screen.getByRole('menuitem', { name: /Reopen/ }));
    fireEvent.change(await screen.findByLabelText('Reason (required)'), { target: { value: 'Wrong bill' } });
    fireEvent.click(screen.getByRole('button', { name: 'Reopen bill' }));
    await waitFor(() => expect(calls('/api/payments/bills/1/reopen')).toEqual([{ reason: 'Wrong bill' }]));
  });

  it('cancels the debt on a full refund only when staff choose to', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00' }] });
    renderBilling();
    await more(/Refund/);
    const cancel = screen.getByLabelText(/Also cancel this bill/);
    expect(cancel).not.toBeChecked();
    fireEvent.click(cancel);
    fireEvent.change(screen.getByLabelText('Refund Amount *'), { target: { value: '10' } });
    expect(cancel).toBeDisabled();
    fireEvent.click(screen.getByRole('button', { name: 'Record Refund' }));
    await waitFor(() => expect(calls('/api/payments/bills/1/refund')).toHaveLength(1));
    expect(calls('/api/payments/bills/1/refund')[0]).not.toHaveProperty('cancel_debt');
  });

  it('previews late fees for one bill type before applying them', async () => {
    const path = '/api/payments/bills/apply-late-fees';
    serve({ [path]: (_u, o) => (JSON.parse(o.body).dry_run ? { applied: 3, fee_total_cents: 3000, emails: 0 } : { applied: 3, emailed: 0 }) });
    renderBilling({ initialTab: 'tools', fixedBillType: 'citation' });
    fireEvent.click(await screen.findByRole('button', { name: 'Apply Late Fees to Overdue Bills' }));
    const confirm = await dialog('Apply late fees?');
    expect(confirm).toHaveTextContent('totaling $30.00 to 3 overdue bill(s)');
    expect(calls(path)).toMatchObject([{ bill_type: 'citation', dry_run: true }]);
    fireEvent.click(within(confirm).getByRole('button', { name: 'Apply late fees' }));
    await waitFor(() => expect(calls(path)).toMatchObject([{ dry_run: true }, { bill_type: 'citation', dry_run: false }]));
  });

  it('requires a bill type for late fees when the page shows every type', async () => {
    serve({});
    renderBilling({ initialTab: 'tools', fixedBillType: 'license' });
    expect(await screen.findByLabelText('Bill Type *')).toBeRequired();
  });

  it('lists the rows an import rejected', async () => {
    serve({ '/api/payments/bills/import-csv': { created: 1, updated: 0, emailed: 0, errors: [{ row: 3, reference_number: 'CIT-9', error: 'Invalid due_date' }] } });
    renderBilling({ initialTab: 'tools', fixedBillType: 'license' });
    const input = await screen.findByLabelText(/^Import bills from a CSV file/);
    fireEvent.change(input, { target: { files: [new File(['x'], 'b.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText('Row 3 (CIT-9): Invalid due_date')).toBeInTheDocument();
  });

  it('shows a load failure with a retry instead of an empty ledger', async () => {
    let fail = true;
    serve({ '/api/payments/bills': () => { if (fail) throw new Error('Server unavailable'); return [BILL]; } });
    renderBilling();
    expect(await screen.findByText(/Server unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/No utility bills, citations/)).toBeNull();
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('UTIL-1')).toBeInTheDocument();
  });

  it('says when more bills exist and loads them', async () => {
    const page = Array.from({ length: 200 }, (_, i) => ({ ...BILL, id: i + 10, reference_number: `B-${i}` }));
    serve({ '/api/payments/bills': (url) => (url.includes('offset=200') ? [BILL] : page) });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'Load older bills' }));
    expect(await screen.findByRole('tab', { name: 'Bills & Ledger (201)' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Load older bills' })).toBeNull();
  });

  it('keeps permit fees in reconciliation only, with its own filters', async () => {
    serve({ '/api/payments/reconciliation': { summary: [], total_rows: 0 } });
    renderBilling({ fixedBillType: 'license' });
    expect(within(await screen.findByLabelText('Filter by bill type')).queryByRole('option', { name: 'Permit Fee' })).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: 'GL & Reconciliation' }));
    fireEvent.change(await screen.findByLabelText('Reconcile bill type'), { target: { value: 'permit' } });
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/reconciliation?bill_type=permit'));
    fireEvent.click(screen.getByRole('tab', { name: /Bills & Ledger/ }));
    expect(await screen.findByLabelText('Filter by bill type')).toHaveValue('license,misc');
  });
});

describe('UnappliedPaymentsCard', () => {
  it('applies a held payment to the bill staff choose', async () => {
    let open = [{ id: 7, item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', currency: 'usd', reason: 'bill is waived', session_id: 'cs_1' }];
    const path = '/api/payments/unapplied/7/resolve';
    serve({ '/api/payments/unapplied': () => open, [path]: () => { open = []; return {}; } });
    const onResolved = vi.fn();
    render(<UnappliedPaymentsCard onResolved={onResolved} />);
    expect(await screen.findByText('bill is waived')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Resolve payment of $50.00 for UTIL-1' }));
    fireEvent.change(screen.getByLabelText(/^Bill reference #/), { target: { value: ' UTIL-2 ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(onResolved).toHaveBeenCalled());
    expect(calls(path)).toEqual([{ action: 'apply_to_bill', note: '', reference_number: 'UTIL-2' }]);
    expect(screen.queryByText('bill is waived')).toBeNull();
  });
});

describe('MyAccountPage', () => {
  const account = {
    user: { id: 1, username: 'pat', role: 'applicant', email: 'pat@example.com', first_name: 'Pat', last_name: 'Lee' },
    enabled_modules: ['permits', 'calendar', 'communications'],
    counts: {},
    permits: [{ id: 1, permit_number: 'P-1', status: 'closed', payment_status: 'unpaid', fee_amount: '$10' }],
    reservations: [
      { id: 1, reservation_number: 'R-1', status: 'pending', payment_status: 'unpaid', fee_amount: '$20', event_date: '2026-12-24' },
      { id: 2, reservation_number: 'R-2', status: 'approved', payment_status: 'waived', fee_amount: '$20', event_date: '2026-12-24' },
    ],
    bills: [BILL, { ...BILL, id: 2, reference_number: 'UTIL-2', payment_status: 'waived' }],
    form_submissions: [{ id: 1, form_title: 'Block Party Form', form_kind: 'form', status: 'new', created_at: '2026-12-01T12:00:00Z' }],
  };

  it('lists only what can be paid, at the amount still owed, and shows submitted forms', async () => {
    mockApi.mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    expect(await screen.findByText('Action Required: Unpaid Fees (1)')).toBeInTheDocument();
    expect(screen.getByText('$1060.00')).toBeInTheDocument();
    expect(screen.getByText('Block Party Form')).toBeInTheDocument();
  });

  it('sends only the profile fields that changed', async () => {
    mockApi.mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    fireEvent.change(await screen.findByLabelText('Last Name'), { target: { value: 'Li' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Profile' }));
    await waitFor(() => expect(calls('/api/my-account/profile')).toEqual([{ last_name: 'Li' }]));
  });

  it('refreshes after a payment is confirmed', async () => {
    mockApi.mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    await screen.findByText('Action Required: Unpaid Fees (1)');
    mockApi.mockResolvedValue({ ...account, bills: [] });
    fireEvent(window, new CustomEvent('dockethall:payment-verified'));
    await waitFor(() => expect(screen.queryByText(/Action Required/)).toBeNull());
  });

  it('shows a load failure with a retry', async () => {
    mockApi.mockRejectedValueOnce(new Error('Server unavailable')).mockResolvedValue(account);
    render(<MyAccountPage onNavigate={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByText('Action Required: Unpaid Fees (1)')).toBeInTheDocument();
  });
});
