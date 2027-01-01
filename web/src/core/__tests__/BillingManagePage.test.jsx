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
import { serveApi, sentBody } from '../../test/api.js';
import BillingManagePage from '../BillingManagePage.jsx';
import { ToastProvider } from '../toast.jsx';
import { todayIso } from '../api.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const BILL = {
  id: 1, bill_type: 'utility', reference_number: 'UTIL-1', amount_due: '$1,100.00', balance_due: '$1,060.00', amount_paid: '$40.00',
  payment_status: 'partial', due_date: '2026-12-01', payer_name: 'Pat', dispute_status: '',
};
const calls = (path) => mockApi.mock.calls.filter(([p]) => p === path).map(([, o]) => sentBody(o));
const more = async (item, bill = 'UTIL-1') => {
  fireEvent.click(await screen.findByRole('button', { name: `More actions for bill ${bill}` }));
  fireEvent.click(screen.getByRole('menuitem', { name: item }));
};
const dialog = (name) => screen.findByRole('dialog', { name });
const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });

function renderBilling(props = {}) {
  return render(<ToastProvider><BillingManagePage {...props} /></ToastProvider>);
}

beforeEach(() => {
  mockApi.mockReset();
  window.history.replaceState(null, '', '/app/license-fees');
});

describe('BillingManagePage', () => {
  it('records a payment on a statement for nothing, and not on another paid bill', async () => {
    const paid = { ...BILL, payment_status: 'paid', balance_due: '$0.00' };
    serve({ '/api/payments/bills': [
      { ...paid, amount_due: '$0.00', amount_paid: '$0.00' }, { ...paid, id: 2, reference_number: 'UTIL-2', amount_paid: '$1,100.00' },
    ] });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-1' }));
    expect(screen.getByLabelText('Payment Amount (required)')).toHaveValue('0.00');
    expect(screen.queryByRole('button', { name: 'Record Payment for bill UTIL-2' })).toBeNull();
  });

  it.each([['$40.00', true], ['$0.00', false]])('offers a refund on a waived bill with %s paid: %s', async (amount_paid, offered) => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'waived', amount_paid }] });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for bill UTIL-1' }));
    expect(Boolean(screen.queryByRole('menuitem', { name: 'Refund' }))).toBe(offered);
  });

  it('starts a payment at the remaining balance', async () => {
    const path = '/api/payments/bills/1/record-payment';
    serve({ '/api/payments/bills': [BILL], [`POST ${path}`]: {} });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-1' }));
    const amount = screen.getByLabelText('Payment Amount (required)');
    expect(amount).toHaveValue('1060.00');
    fireEvent.click(screen.getByRole('button', { name: 'Record Payment' }));
    await waitFor(() => expect(calls(path)).toHaveLength(1));
    expect(calls(path)[0].payment_amount).toBe('1060.00');
  });

  it.each([[/Mark Paid/, 'paid', 'pat@example.com was emailed.', '\\. pat@example.com was emailed'], [/Waive/, 'waived', '', '$']])('%s says whether the payer was emailed, as the server answers', async (item, payment_status, told, said) => {
    serve({
      '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '', balance_due: '$1,100.00' }],
      'PATCH /api/payments/bills/1': { ...BILL, payment_status, told },
    });
    renderBilling();
    await more(item);
    expect(await screen.findByText(new RegExp(`UTIL-1 marked ${payment_status}${said}`))).toBeInTheDocument();
    expect(mockApi.mock.calls.find(([path]) => path === '/api/payments/bills/1')[1].body).toMatchObject({ payment_status });
  });

  it('can reopen a settled bill and does not offer to pay or delete one', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00', balance_due: '$0.00' }] });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'More actions for bill UTIL-1' }));
    expect(screen.queryByRole('button', { name: /Record Payment for/ })).toBeNull();
    expect(screen.queryByRole('menuitem', { name: /Delete/ })).toBeNull();
    fireEvent.click(screen.getByRole('menuitem', { name: /Reopen/ }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/payments/bills/1/reopen', { method: 'POST' }));
  });

  it('says that a refund on a waived bill is not owed again', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'waived', amount_paid: '$40.00', balance_due: '$0.00' }] });
    renderBilling();
    await more(/Refund/);
    expect(screen.getByText(/The refunded amount is not owed again/)).toBeInTheDocument();
    expect(screen.queryByText(/Otherwise the refunded amount/)).toBeNull();
    expect(screen.queryByLabelText(/Also cancel this bill/)).toBeNull();
  });

  it('cancels the debt on a full refund only when staff choose to', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00', balance_due: '$0.00' }] });
    renderBilling();
    await more(/Refund/);
    const cancel = screen.getByLabelText(/Also cancel this bill/);
    expect(cancel).not.toBeChecked();
    fireEvent.click(cancel);
    fireEvent.change(screen.getByLabelText('Refund Amount (required)'), { target: { value: '10' } });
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
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00', balance_due: '$0.00', payment_method: paidBy }] });
    renderBilling();
    await more(/Refund/);
    fireEvent.change(screen.getByLabelText('Method'), { target: { value: method } });
    expect(Boolean(screen.queryByText(/No money goes back to the card/))).toBe(warned);
  });

  it.each([[3, 'Applied late fees to 3 overdue bills (2 emailed)'], [0, 'No overdue bills of type "Municipal Citation" need a late fee']])('says what applying late fees did to %s bills', async (applied, said) => {
    const path = '/api/payments/bills/apply-late-fees';
    serve({ [`POST ${path}`]: { applied, emailed: 2 } });
    window.history.replaceState(null, '', '/app/license-fees/tools');
    renderBilling({ fixedBillType: 'citation' });
    fireEvent.click(await screen.findByRole('button', { name: 'Apply Late Fees to Overdue Bills' }));
    expect(await screen.findByText(said)).toBeInTheDocument();
    expect(mockApi.mock.calls.find(([p]) => p === path)[1].body).toEqual({ bill_type: 'citation', flat_fee: expect.any(String), send_emails: false });
  });

  it('says which overdue statements were left out when nothing was charged', async () => {
    const left_out = '1 overdue statement is left out until emailed to the customer.';
    serve({ 'POST /api/payments/bills/apply-late-fees': { applied: 0, emailed: 0, left_out } });
    window.history.replaceState(null, '', '/app/license-fees/tools');
    renderBilling({ fixedBillType: 'citation' });
    fireEvent.click(await screen.findByRole('button', { name: 'Apply Late Fees to Overdue Bills' }));
    expect(await screen.findByText(`No overdue bills of type "Municipal Citation" need a late fee. ${left_out}`)).toBeInTheDocument();
  });

  it('starts a new bill with the payer of an earlier one', async () => {
    const LICENSE = { ...BILL, bill_type: 'license', reference_number: 'LIC-1', account_number: 'DOG-7', payer_email: 'pat@example.com', service_address: '12 Elm St' };
    serve({ '/api/payments/bills': [LICENSE], 'POST /api/payments/bills': { reference_number: 'LIC-2' } });
    renderBilling({ fixedBillType: 'license' });
    await more('New Bill for This Payer', 'LIC-1');
    expect(await screen.findByLabelText('Payer Name')).toHaveValue('Pat');
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Create License Bill or Fee' })).toHaveFocus());
    expect(screen.getByLabelText('Total Amount Due (required)')).toHaveValue('');
    fireEvent.change(screen.getByLabelText('Total Amount Due (required)'), { target: { value: '75' } });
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
    serve({});
    window.history.replaceState(null, '', '/app/citations-manage/create');
    const { unmount } = renderBilling({ fixedBillType: 'citation', sectionKey: 'citations-manage' });
    expect(await screen.findByLabelText('Description (required)')).toBeRequired();
    expect(screen.getByLabelText('Due Date')).toHaveAttribute('min', todayIso());
    expect(screen.getByText(/property address\.$/)).toBeInTheDocument();
    unmount();
    window.history.replaceState(null, '', '/app/license-fees/create');
    renderBilling({ fixedBillType: 'license' });
    expect(await screen.findByLabelText('Description')).not.toBeRequired();
    expect(screen.getByLabelText('Due Date')).toHaveAttribute('min', todayIso());
    expect(screen.queryByText(/property address\.$/)).not.toBeInTheDocument();
  });

  it('requires a bill type for late fees when the page shows every type', async () => {
    serve({});
    window.history.replaceState(null, '', '/app/license-fees/tools');
    renderBilling({ fixedBillType: 'license' });
    expect(await screen.findByLabelText('Bill Type (required)')).toBeRequired();
  });

  it('lists the rows an import rejected', async () => {
    serve({ 'POST /api/payments/bills/import-csv': { created: 1, updated: 0, emailed: 0, errors: [{ row: 3, reference_number: 'CIT-9', error: 'Invalid due_date' }] } });
    window.history.replaceState(null, '', '/app/license-fees/tools');
    renderBilling({ fixedBillType: 'license' });
    const input = await screen.findByLabelText(/^Import bills from a CSV file/);
    fireEvent.change(input, { target: { files: [new File(['x'], 'b.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText('Row 3 (CIT-9): Invalid due_date')).toBeInTheDocument();
  });

  it('sends the chosen file, and emails the notices only when that is ticked', async () => {
    const path = '/api/payments/bills/import-csv';
    serve({ [`POST ${path}`]: { created: 2, updated: 1, emailed: 2, errors: [] } });
    renderBilling({ fixedBillType: 'citation' });
    fireEvent.click(await screen.findByRole('tab', { name: 'CSV Import & Late Fees' }));
    const input = await screen.findByLabelText(/^Import citations from a CSV file/);
    const sent = () => mockApi.mock.calls.filter(([url]) => url === path).map(([, { body }]) => [body.get('file').name, body.get('send_emails')]);
    const send = (name) => {
      fireEvent.change(input, { target: { files: [new File(['x'], name, { type: 'text/csv' })] } });
      fireEvent.submit(input.closest('form'));
    };
    expect(screen.getByLabelText('Email notices')).not.toBeChecked();
    send('one.csv');
    expect(await screen.findByText('Imported CSV: 2 created, 1 updated, 2 emailed')).toBeInTheDocument();
    expect(sent()).toEqual([['one.csv', 'false']]);
    fireEvent.click(screen.getByLabelText('Email notices'));
    send('two.csv');
    await waitFor(() => expect(sent()).toEqual([['one.csv', 'false'], ['two.csv', 'true']]));
  });

  it.each([['license', /Saving emails the bill to pat@example.com, if outgoing email is set up/], ['utility', /Saving emails nobody/]])('says before a %s bill is saved whether it is emailed', async (fixedBillType, said) => {
    serve({});
    window.history.replaceState(null, '', '/app/license-fees/create');
    renderBilling({ fixedBillType });
    expect(screen.queryByText(/^Saving emails/)).toBeNull();
    fireEvent.change(await screen.findByLabelText(/^Payer Email/), { target: { value: 'pat@example.com' } });
    expect(screen.getByText(said)).toBeInTheDocument();
  });

  it('shows a load failure with a retry instead of an empty ledger', async () => {
    let fail = true;
    serve({ '/api/payments/bills': () => { if (fail) throw new Error('Server unavailable'); return [BILL]; } });
    renderBilling();
    expect(await screen.findByText(/Server unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/No utility bills, citations/)).toBeNull();
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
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

  it('sums each account for the chosen dates and status, and exports the same', async () => {
    const path = '/api/payments/reconciliation';
    serve({ [path]: { summary: [{ gl_account_code: '100-4200', count: 3, billed: '$90.00', collected: '$60.00', outstanding: '$30.00' }], total_rows: 3 } });
    renderBilling({ fixedBillType: 'utility' });
    fireEvent.click(await screen.findByRole('tab', { name: 'GL & Reconciliation' }));
    const row = (await screen.findByText('100-4200')).closest('tr');
    expect(within(row).getAllByRole('cell').map((cell) => cell.textContent)).toEqual(['100-4200', '3', '$90.00', '$60.00', '$30.00']);
    expect(screen.getByText(/3 matching records/)).toBeInTheDocument();
    expect(screen.queryByLabelText('Bill type')).toBeNull();
    fireEvent.change(screen.getByLabelText('Payment status'), { target: { value: 'paid' } });
    fireEvent.change(screen.getByLabelText('From date'), { target: { value: '2026-01-01' } });
    fireEvent.change(screen.getByLabelText('To date'), { target: { value: '2026-01-31' } });
    const asked = '?bill_type=utility&payment_status=paid&date_from=2026-01-01&date_to=2026-01-31';
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith(`${path}${asked}`));
    expect(screen.getByRole('link', { name: 'Export Reconciliation CSV' })).toHaveAttribute('href', `/api/payments/reconciliation.csv${asked}`);
  });

  it('does not take failed totals for no bills', async () => {
    const routes = { '/api/payments/reconciliation': new Error('Database is busy') };
    serve(routes);
    renderBilling();
    fireEvent.click(await screen.findByRole('tab', { name: 'GL & Reconciliation' }));
    expect(await screen.findByText(/Database is busy/)).toBeInTheDocument();
    expect(screen.queryByText('No billing records match the selected filters.')).toBeNull();
    routes['/api/payments/reconciliation'] = { summary: [], total_rows: 0 };
    fireEvent.click(screen.getByRole('button', { name: /Try again|Retry/i }));
    expect(await screen.findByText('No billing records match the selected filters.')).toBeInTheDocument();
    expect(screen.queryByText(/Database is busy/)).toBeNull();
  });

  it('cancels the debt when staff choose to on a full refund', async () => {
    const path = '/api/payments/bills/1/refund';
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'paid', amount_paid: '$1,100.00', balance_due: '$0.00' }], [`POST ${path}`]: {} });
    renderBilling();
    await more(/Refund/);
    expect(screen.getByLabelText('Refund Amount (required)')).toHaveValue('1100.00');
    fireEvent.click(screen.getByLabelText(/Also cancel this bill/));
    fireEvent.change(screen.getByLabelText('Refund Reason (optional)'), { target: { value: ' Paid twice ' } });
    fireEvent.change(screen.getByLabelText(/^Check # or Receipt/), { target: { value: ' 1042 ' } });
    fireEvent.click(screen.getByRole('button', { name: 'Record Refund' }));
    expect(await screen.findByText('Recorded refund on UTIL-1')).toBeInTheDocument();
    expect(calls(path)).toEqual([{ refund_amount: '1100.00', refund_method: 'check', refund_ref: '1042', reason: 'Paid twice', cancel_debt: true }]);
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('says before a payment is saved who gets a receipt, and not about a refund', async () => {
    serve({ '/api/payments/bills': [{ ...BILL, payer_email: 'pat@example.com' }] });
    renderBilling();
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-1' }));
    const payment = await dialog('Record Payment — UTIL-1');
    expect(payment).toHaveTextContent('Amount Due: $1,100.00 · Paid: $40.00');
    expect(within(payment).getByText(/Saving emails a receipt to pat@example.com/)).toBeInTheDocument();
    expect(within(payment).queryByText(/No money goes back to the card/)).toBeNull();
    expect(within(payment).queryByLabelText(/Refund Reason/)).toBeNull();
    fireEvent.click(within(payment).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    await more(/Refund/);
    expect(await dialog('Record Refund — UTIL-1')).toBeInTheDocument();
    expect(screen.queryByText(/Saving emails a receipt/)).toBeNull();
  });

  it('shows why a bill could not be deleted', async () => {
    serve({
      '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '' }],
      'DELETE /api/payments/bills/1': new Error('A payment is on its way'),
    });
    renderBilling();
    await more('Delete');
    expect(await screen.findByText('A payment is on its way')).toBeInTheDocument();
    expect(screen.queryByText('Deleted UTIL-1')).toBeNull();
  });

  it('narrows the ledger by words, type and status, and keeps each while another changes', async () => {
    serve({});
    renderBilling({ fixedBillType: 'license' });
    const asked = () => new URLSearchParams(mockApi.mock.calls.map(([path]) => path).filter((path) => path.startsWith('/api/payments/bills')).at(-1).split('?')[1]);
    expect(await screen.findByText(/^No .* yet\.$/)).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('Filter by bill type'), { target: { value: 'misc' } });
    fireEvent.change(screen.getByLabelText('Filter by payment status'), { target: { value: 'unpaid' } });
    fireEvent.change(screen.getByLabelText('Search bills and citations'), { target: { value: ' Elm ' } });
    await waitFor(() => expect(Object.fromEntries(asked())).toMatchObject({ bill_type: 'misc', payment_status: 'unpaid', q: 'Elm' }));
    await waitFor(() => expect(screen.queryByText(/^No .* yet\.$/)).toBeNull());
  });

  it('shows held and reversed payments with the ledger only, and the late fee tab only where late fees are on', async () => {
    const held = { item_type: 'bill', item_id: 1, reference_number: 'UTIL-1', amount: '$50.00', currency: 'usd', reason: '' };
    serve({
      '/api/payments/unapplied': [{ ...held, id: 7, session_id: 'cs_1' }],
      '/api/payments/reversals': [{ ...held, id: 4, kind: 'refund', stripe_id: 're_1' }],
      '/api/payments/reconciliation': { summary: [], total_rows: 0 },
    });
    renderBilling({ lateFeesOn: false });
    expect(await screen.findByRole('heading', { name: 'Online Payments Needing Attention (1)' })).toBeInTheDocument();
    expect(await screen.findByRole('heading', { name: 'Disputed and Refunded Payments (1)' })).toBeInTheDocument();
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(['Bills & Ledger (0)', 'GL & Reconciliation']);
    fireEvent.click(screen.getByRole('tab', { name: 'GL & Reconciliation' }));
    expect(await screen.findByText('No billing records match the selected filters.')).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: /Payments/ })).toBeNull();
    expect(screen.queryByLabelText('Search bills and citations')).toBeNull();
  });

  it('sends each line of a new bill as its words and its amount', async () => {
    serve({ 'POST /api/payments/bills': { reference_number: 'LIC-2', told: '' } });
    window.history.replaceState(null, '', '/app/license-fees/create');
    renderBilling({ fixedBillType: 'license' });
    fireEvent.change(await screen.findByLabelText('Type (required)'), { target: { value: 'misc' } });
    fireEvent.change(screen.getByLabelText('Total Amount Due (required)'), { target: { value: '85' } });
    fireEvent.change(screen.getByLabelText('Line Items (optional)'), { target: { value: ' Permit: late: $75.00 \n\nProcessing\n:5' } });
    fireEvent.click(within(screen.getByRole('tabpanel')).getByRole('button', { name: 'Create License Bill or Fee' }));
    expect(await screen.findByText('Created LIC-2')).toBeInTheDocument();
    expect(calls('/api/payments/bills').at(-1)).toMatchObject({
      bill_type: 'misc', amount_due: '85', line_items: [{ label: 'Permit: late', amount: '$75.00' }, { label: 'Processing', amount: '' }, { label: ':5', amount: '' }],
    });
    // The ledger is shown next, and the form starts empty again.
    fireEvent.click(await screen.findByRole('tab', { name: 'Create License Bill or Fee' }));
    expect(screen.getByLabelText('Total Amount Due (required)')).toHaveValue('');
  });

  it.each([
    ['Mark Paid', 'PATCH', '', {}, { payment_status: 'paid', payment_method: 'cash_or_check' }, 'UTIL-1 marked paid'],
    ['Waive', 'PATCH', '', {}, { payment_status: 'waived' }, 'UTIL-1 marked waived'],
    ['Reopen', 'POST', '/reopen', { payment_status: 'paid' }, undefined, 'UTIL-1 reopened'],
    ['Delete', 'DELETE', '', {}, undefined, 'Deleted UTIL-1'],
  ])('%s sends what it says, and says what was done', async (item, method, path, fields, body, said) => {
    const url = `/api/payments/bills/1${path}`;
    serve({ '/api/payments/bills': [{ ...BILL, payment_status: 'unpaid', amount_paid: '', ...fields }], [`${method} ${url}`]: {} });
    renderBilling();
    await more(item);
    expect(await screen.findByText(said)).toBeInTheDocument();
    expect(mockApi.mock.calls.filter(([, o]) => o?.method).map(([at, o]) => [at, o.method, o.body])).toEqual([[url, method, body]]);
  });

  it.each([['Cancel', false], ['Replace it', true]])('a half-typed bill is replaced only when staff say so: %s', async (answer, replaced) => {
    const LICENSE = { ...BILL, bill_type: 'misc', reference_number: 'LIC-1', gl_account_code: '100-4200' };
    serve({ '/api/payments/bills': [LICENSE] });
    window.history.replaceState(null, '', '/app/license-fees/create');
    renderBilling({ fixedBillType: 'license' });
    fireEvent.change(await screen.findByLabelText('Payer Name'), { target: { value: 'Sam' } });
    fireEvent.click(screen.getByRole('tab', { name: /Bills & Ledger/ }));
    await more('New Bill for This Payer', 'LIC-1');
    const asked = within(await dialog('Replace the bill you started?'));
    fireEvent.click(asked.getByRole('button', { name: answer }));
    if (!replaced) fireEvent.click(screen.getByRole('tab', { name: 'Create License Bill or Fee' }));
    await waitFor(() => expect(screen.getByLabelText('Payer Name')).toHaveValue(replaced ? 'Pat' : 'Sam'));
    expect(screen.getByLabelText('GL Account Code')).toHaveValue(replaced ? '100-4200' : '');
    expect(screen.getByLabelText('Type (required)')).toHaveValue(replaced ? 'misc' : 'license');
    expect(Boolean(screen.queryByText(/details are copied from LIC-1/))).toBe(replaced);
  });

  it.each([
    ['utility', ['Bills & Ledger (0)', 'Late Fees', 'GL & Reconciliation'], 'No utility bills yet.'],
    ['license', ['Bills & Ledger (0)', 'Create License Bill or Fee', 'CSV Import & Late Fees', 'GL & Reconciliation'], 'No license bills or fees yet.'],
  ])('the %s ledger has its own tabs, and says when it is empty', async (fixedBillType, tabs, empty) => {
    serve({});
    renderBilling({ fixedBillType });
    expect(await screen.findByText(empty)).toBeInTheDocument();
    expect(screen.getAllByRole('tab').map((tab) => tab.textContent)).toEqual(tabs);
    fireEvent.change(screen.getByLabelText('Filter by payment status'), { target: { value: 'paid' } });
    expect(await screen.findByText('Nothing matches these filters.')).toBeInTheDocument();
  });

  it('a utility bill is not created or imported here', async () => {
    serve({});
    window.history.replaceState(null, '', '/app/license-fees/tools');
    renderBilling({ fixedBillType: 'utility' });
    expect(await screen.findByRole('button', { name: 'Apply Late Fees to Overdue Bills' })).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Import/)).toBeNull();
    expect(screen.queryByLabelText('Bill Type (required)')).toBeNull();
  });
});
