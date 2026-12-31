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
});
