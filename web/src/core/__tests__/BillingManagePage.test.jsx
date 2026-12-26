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
import { serveApi } from '../../test/api.js';
import BillingManagePage from '../BillingManagePage.jsx';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { ApiError, todayIso } from '../api.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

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
const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });

function renderBilling(props = {}) {
  return render(<><ConfirmDialogHost /><BillingManagePage {...props} /></>);
}

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/license-fees');
});

describe('BillingManagePage', () => {
  it('starts a payment at the remaining balance and asks before an overpayment', async () => {
    const path = '/api/payments/bills/1/record-payment';
    serve({
      '/api/payments/bills': [BILL],
      [`POST ${path}`]: (o) => {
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
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '' }] });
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

  it.each([
    ['check', '', false],
    ['card', '', true],
    ['check', 'stripe', true],
  ])('says a %s refund of a bill paid by %j sends no money to a card: %s', async (method, paidBy, warned) => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00', payment_method: paidBy }] });
    renderBilling();
    await more(/Refund/);
    fireEvent.change(screen.getByLabelText('Method'), { target: { value: method } });
    expect(Boolean(screen.queryByText(/No money goes back to the card/))).toBe(warned);
  });

  it('previews late fees for one bill type before applying them', async () => {
    const path = '/api/payments/bills/apply-late-fees';
    serve({ [`POST ${path}`]: (o) => (JSON.parse(o.body).dry_run ? { applied: 3, fee_total_cents: 3000, emails: 0 } : { applied: 3, emailed: 0 }) });
    renderBilling({ initialTab: 'tools', fixedBillType: 'citation' });
    fireEvent.click(await screen.findByRole('button', { name: 'Apply Late Fees to Overdue Bills' }));
    const confirm = await dialog('Apply late fees?');
    expect(confirm).toHaveTextContent('totaling $30.00 to 3 overdue bill(s)');
    expect(calls(path)).toMatchObject([{ bill_type: 'citation', dry_run: true }]);
    fireEvent.click(within(confirm).getByRole('button', { name: 'Apply late fees' }));
    await waitFor(() => expect(calls(path)).toMatchObject([{ dry_run: true }, { bill_type: 'citation', dry_run: false }]));
  });

  it('starts a new bill with the payer of an earlier one', async () => {
    const LICENSE = { ...BILL, bill_type: 'license', reference_number: 'LIC-1', account_number: 'DOG-7', payer_email: 'pat@example.com', service_address: '12 Elm St' };
    serve({ '/api/payments/bills': [LICENSE], 'POST /api/payments/bills': { reference_number: 'LIC-2' } });
    renderBilling({ fixedBillType: 'license' });
    await more('New Bill for This Payer', 'LIC-1');
    expect(await screen.findByLabelText('Payer Name')).toHaveValue('Pat');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Create License Bill or Fee' })).toHaveFocus());
    expect(screen.getByLabelText('Total Amount Due *')).toHaveValue('');
    fireEvent.change(screen.getByLabelText('Total Amount Due *'), { target: { value: '75' } });
    fireEvent.click(within(screen.getByRole('tabpanel')).getByRole('button', { name: 'Create License Bill or Fee' }));
    const created = () => mockApi.mock.calls.find(([path, opts]) => path === '/api/payments/bills' && opts?.method === 'POST');
    await waitFor(() => expect(created()).toBeTruthy());
    expect(JSON.parse(created()[1].body)).toMatchObject({
      bill_type: 'license', account_number: 'DOG-7', payer_name: 'Pat', payer_email: 'pat@example.com', service_address: '12 Elm St', amount_due: '75',
    });
  });

  it('does not tie a new citation to the code case of the earlier one, nor clear a half-typed bill unasked', async () => {
    window.history.replaceState(null, '', '/app/citations-manage');
    serve({ '/api/payments/bills': [{ ...BILL, bill_type: 'citation', reference_number: 'CIT-1', account_number: 'CMP-1' }] });
    renderBilling({ fixedBillType: 'citation', sectionKey: 'citations-manage' });
    await more('New Bill for This Payer', 'CIT-1');
    expect(await screen.findByLabelText('Payer Name')).toHaveValue('Pat');
    expect(screen.getByLabelText('Account # (optional)')).toHaveValue('');
    fireEvent.click(screen.getByRole('tab', { name: /Bills & Ledger/ }));
    const createTab = screen.getByRole('tab', { name: /Issue Citation/ });
    createTab.focus();
    fireEvent.click(createTab);
    await waitFor(() => expect(createTab).toHaveFocus());
    fireEvent.click(screen.getByRole('tab', { name: /Bills & Ledger/ }));
    await more('New Bill for This Payer', 'CIT-1');
    expect(await dialog('Replace the bill you started?')).toBeInTheDocument();
  });

  it('asks every bill for a due date that has not passed, and only a citation for its violation', async () => {
    window.history.replaceState(null, '', '/app/citations-manage/create');
    serve({});
    const { unmount } = renderBilling({ initialTab: 'create', fixedBillType: 'citation', sectionKey: 'citations-manage' });
    expect(await screen.findByLabelText('Description *')).toBeRequired();
    expect(screen.getByLabelText('Due Date')).toHaveAttribute('min', todayIso());
    expect(screen.getByText(/property address\.$/)).toBeInTheDocument();
    unmount();
    window.history.replaceState(null, '', '/app/license-fees/create');
    renderBilling({ initialTab: 'create', fixedBillType: 'license' });
    expect(await screen.findByLabelText('Description')).not.toBeRequired();
    expect(screen.getByLabelText('Due Date')).toHaveAttribute('min', todayIso());
    expect(screen.queryByText(/property address\.$/)).not.toBeInTheDocument();
  });

  it('requires a bill type for late fees when the page shows every type', async () => {
    serve({});
    renderBilling({ initialTab: 'tools', fixedBillType: 'license' });
    expect(await screen.findByLabelText('Bill Type *')).toBeRequired();
  });

  it('lists the rows an import rejected', async () => {
    serve({ 'POST /api/payments/bills/import-csv': { created: 1, updated: 0, emailed: 0, errors: [{ row: 3, reference_number: 'CIT-9', error: 'Invalid due_date' }] } });
    renderBilling({ initialTab: 'tools', fixedBillType: 'license' });
    const input = await screen.findByLabelText(/^Import bills from a CSV file/);
    fireEvent.change(input, { target: { files: [new File(['x'], 'b.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText('Row 3 (CIT-9): Invalid due_date')).toBeInTheDocument();
  });

  describe('an import that changes existing bills', () => {
    const path = '/api/payments/bills/import-csv';
    const changes = [{ row: 2, reference_number: 'CIT-9', changes: [{ field: 'Payer', before: 'Pat', after: '' }] }];
    const sent = () => mockApi.mock.calls.filter(([p]) => p === path).map(([, o]) => o.body.get('confirm'));

    const choose = async () => {
      serve({ [`POST ${path}`]: (o) => {
        if (o.body.get('confirm') === 'abc') return { created: 0, updated: 1, emailed: 0, errors: [] };
        throw new ApiError('This file changes 1 bill(s)', 409, { message: 'This file changes 1 bill(s)', confirm: 'abc', changes });
      } });
      renderBilling({ initialTab: 'tools', fixedBillType: 'license' });
      const input = await screen.findByLabelText(/^Import bills from a CSV file/);
      // The page reads the chosen file again when staff agree.
      Object.defineProperty(input, 'files', { value: [new File(['x'], 'b.csv', { type: 'text/csv' })] });
      fireEvent.submit(input.closest('form'));
      expect(await screen.findByText('Row 2, CIT-9: Payer: Pat → blank')).toBeInTheDocument();
      expect(screen.getByRole('alert')).toHaveTextContent('Nothing has been imported yet.');
    };

    it('is saved only after staff agree to those changes', async () => {
      await choose();
      expect(sent()).toEqual([null]);
      fireEvent.click(screen.getByRole('button', { name: 'Import and Change These Bills' }));
      await waitFor(() => expect(screen.queryByText(/CIT-9/)).toBeNull());
      expect(sent()).toEqual([null, 'abc']);
    });

    it('can be given up', async () => {
      await choose();
      fireEvent.click(screen.getByRole('button', { name: 'Do Not Import' }));
      expect(screen.queryByText(/CIT-9/)).toBeNull();
      expect(sent()).toEqual([null]);
    });
  });

  it.each([
    [{ payer_email: 'pat@example.com' }, true],
    [{ payer_email: 'pat@example.com', notice_held: true }, false],
    [{}, false],
  ])('says whether waiving a bill with %j emails the payer', async (over, emailed) => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '', ...over }] });
    renderBilling();
    await more(/Waive/);
    const text = (await dialog('Waive this bill?')).textContent;
    expect(text.includes('pat@example.com will be emailed')).toBe(emailed);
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
    serve({ '/api/payments/bills': (_opts, url) => (url.includes('offset=200') ? [BILL] : page) });
    renderBilling();
    fireEvent.change(await screen.findByLabelText('Rows per page'), { target: { value: '100' } });
    fireEvent.click(screen.getByRole('button', { name: /Next/ }));
    fireEvent.click(screen.getByRole('button', { name: /Next/ }));
    expect(await screen.findByRole('tab', { name: 'Bills & Ledger (201)' })).toBeInTheDocument();
    expect(await screen.findByText('Showing 201–201 of 201')).toBeInTheDocument();
  });

  it('keeps permit fees in reconciliation only, with its own filters', async () => {
    serve({ '/api/payments/reconciliation': { summary: [], total_rows: 0 } });
    renderBilling({ fixedBillType: 'license' });
    expect(within(await screen.findByLabelText('Filter by bill type')).queryByRole('option', { name: 'Permit Fee' })).toBeNull();
    fireEvent.click(screen.getByRole('tab', { name: 'GL & Reconciliation' }));
    fireEvent.change(await screen.findByLabelText('Bill type'), { target: { value: 'permit' } });
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/reconciliation?bill_type=permit'));
    fireEvent.click(screen.getByRole('tab', { name: /Bills & Ledger/ }));
    expect(await screen.findByLabelText('Filter by bill type')).toHaveValue('license,misc');
  });
});
