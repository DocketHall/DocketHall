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

import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import SpendingPage from '../SpendingPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const ROW = {
  id: 7, purpose: 'Resurface Oak Street', vendor: 'Example Paving', account_code: '101', code: 'AUTH-PW-01', ends_on: '2026-04-30', ended: true, status: 'open',
  approved_on: '2026-03-10', decided_on: '2026-03-10', reference: 'Resolution 12', limit: '$1,000.00', month_limit: '$400.00', quarter_limit: '', spent: '$1,001.00', left: '-$1.00',
  percent: 100, level: 'over', invoice_count: 1,
};
const DETAIL = {
  ...ROW,
  decisions: [{ id: 1, decided_on: '2026-03-10', reference: 'Resolution 12', limit: '$1,000.00', month_limit: '$400.00', quarter_limit: '$900.00', created_by: 'pat' }],
  invoices: [{ id: 3, number: 'A-1', invoiced_on: '2026-04-01', amount: '$1,001.00', note: 'First half', permit_number: 'P-9', past_reason: 'It could not wait', created_by: 'pat' }],
};
const CLERK = { permissions: ['spending.view', 'spending.manage'] };
const VIEWER = { permissions: ['spending.view'] };

let detail;
const sent = (method) => mockApi.mock.calls.filter(([, opts]) => opts?.method === method).map(([path, opts]) => [path, opts.body && JSON.parse(opts.body)]);
const type = (label, value, within_ = screen) => fireEvent.change(within_.getByLabelText(label), { target: { value } });
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const show = (at, me = CLERK) => render(<ToastProvider><SpendingPage me={me} /></ToastProvider>, { at });

beforeEach(() => {
  detail = DETAIL;
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, opts) => {
    if (opts?.method === 'DELETE' && path.endsWith('/7')) return { deleted: true, id: 7 };
    return opts?.method || path.endsWith('/7') ? detail : [ROW];
  });
});

describe('the list', () => {
  it('shows what is left and asks the server for each filter', async () => {
    show('/app/spending');
    const row = (await screen.findByRole('button', { name: 'Resurface Oak Street' })).closest('tr');
    for (const text of ['$1,001.00 (100%)', '-$1.00', 'Over the limit', 'Last day has passed']) expect(within(row).getByText(text)).toBeInTheDocument();
    expect(mockApi.mock.calls[0][0]).toContain('show=open');
    press('Near the Limit');
    await waitFor(() => expect(mockApi.mock.lastCall[0]).toContain('show=near'));
    expect(screen.getByRole('link', { name: 'Export CSV' })).toHaveAttribute('href', '/api/spending/approvals.csv?show=near&q=');
  });

  it('says why it is empty', async () => {
    mockApi.mockImplementation(async () => []);
    show('/app/spending');
    expect(await screen.findByText('No approvals are open.')).toBeInTheDocument();
    press('All');
    expect(await screen.findByText('No approvals yet.')).toBeInTheDocument();
    press('Closed');
    expect(await screen.findByText('No approvals match.')).toBeInTheDocument();
  });

  it('opens the form with what a decision of the council filled in', async () => {
    show('/app/spending?purpose=Snow+contract&decided_on=2026-06-09&reference=2026-14%2C+June');
    expect(await screen.findByLabelText(/^What It Is For/)).toHaveValue('Snow contract');
    expect(screen.getByLabelText(/^Date Approved/)).toHaveValue('2026-06-09');
    expect(screen.getByLabelText(/^Motion or Resolution/)).toHaveValue('2026-14, June');
    expect(screen.getByRole('button', { name: 'Close Form' })).toBeInTheDocument();
    await waitFor(() => expect(window.location.search).toBe(''));
  });

  it('sends no limit when the box is checked, also after one was typed', async () => {
    show('/app/spending');
    press('+ Add Approval');
    type(/What It Is For/, 'Salt');
    type(/Vendor/, 'Example Salt');
    type(/Date Approved/, '2026-03-10');
    type(/Motion or Resolution/, 'Motion 2');
    type(/^Limit/, '500');
    type(/^Most per Month/, '$50');
    type(/^Authorization Code/, 'AUTH-PW-02');
    fireEvent.click(screen.getByLabelText('No limit was set'));
    expect(screen.queryByLabelText(/^Limit/)).not.toBeInTheDocument();
    press('Save Approval');
    await waitFor(() => expect(sent('POST')).toEqual([['/api/spending/approvals', {
      purpose: 'Salt', vendor: 'Example Salt', account_code: '', code: 'AUTH-PW-02', ends_on: '', decided_on: '2026-03-10', reference: 'Motion 2', limit: '', no_limit: true,
      month_limit: '$50', quarter_limit: '',
    }]]));
    await waitFor(() => expect(window.location.pathname).toBe('/app/spending/7'));
  });
});

describe('one approval', () => {
  it('shows the invoices with why one went past, and the decisions', async () => {
    show('/app/spending/7', VIEWER);
    expect(await screen.findByText('Past the approval: It could not wait')).toBeInTheDocument();
    expect(screen.getByText('Recovered from permit P-9')).toBeInTheDocument();
    expect(screen.getByText(/: Resolution 12/)).toHaveTextContent('$1,000.00, at most $400.00 a month and $900.00 a quarter');
    expect(screen.getByText('AUTH-PW-01 · Example Paving')).toBeInTheDocument();
    for (const name of ['Add Invoice', 'Record Decision', 'Close Approval', 'Delete invoice A-1', 'Edit Details']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    }
  });

  it('adds an invoice and a decision, and starts both forms again', async () => {
    show('/app/spending/7');
    await screen.findByText('First half');
    type(/Invoice Number/, 'A-2');
    type(/Invoice Date/, '2026-04-02');
    type(/^Amount/, '25');
    press('Add Invoice');
    await waitFor(() => expect(sent('POST')).toEqual([['/api/spending/approvals/7/invoices', { number: 'A-2', invoiced_on: '2026-04-02', amount: '25', note: '', permit_number: '' }]]));
    await waitFor(() => expect(screen.getByLabelText(/Invoice Number/)).toHaveValue(''));
    type(/Date Decided/, '2026-05-12');
    type(/Motion or Resolution/, 'Motion 4', within(screen.getByRole('region', { name: 'Limit Decisions' })));
    type(/New Limit/, '1500');
    press('Record Decision');
    await waitFor(() => expect(sent('POST')[1]).toEqual(['/api/spending/approvals/7/decisions', { decided_on: '2026-05-12', reference: 'Motion 4', limit: '1500', no_limit: false, month_limit: '$400.00', quarter_limit: '' }]));
  });

  it('takes nothing while it is closed, and can be reopened', async () => {
    detail = { ...DETAIL, status: 'closed' };
    show('/app/spending/7');
    await screen.findByText('First half');
    expect(screen.queryByRole('button', { name: 'Add Invoice' })).not.toBeInTheDocument();
    press('Reopen Approval');
    await waitFor(() => expect(sent('PATCH')).toEqual([['/api/spending/approvals/7', { status: 'open' }]]));
  });

  it('sends only the details that were changed', async () => {
    show('/app/spending/7');
    await screen.findByText('First half');
    press('Edit Details');
    type(/Vendor/, 'Sample Roads');
    press('Save Details');
    await waitFor(() => expect(sent('PATCH')).toEqual([['/api/spending/approvals/7', { vendor: 'Sample Roads' }]]));
  });

  it('can be deleted only without invoices', async () => {
    detail = { ...DETAIL, invoices: [] };
    show('/app/spending/7');
    expect(await screen.findByText('No invoices yet.')).toBeInTheDocument();
    press('Delete Approval');
    await waitFor(() => expect(window.location.pathname).toBe('/app/spending'));
    expect(sent('DELETE')).toEqual([['/api/spending/approvals/7', undefined]]);
  });

  it('deletes one invoice', async () => {
    show('/app/spending/7');
    fireEvent.click(await screen.findByRole('button', { name: 'Delete invoice A-1' }));
    await waitFor(() => expect(sent('DELETE')).toEqual([['/api/spending/approvals/7/invoices/3', undefined]]));
    expect(screen.queryByRole('button', { name: 'Delete Approval' })).not.toBeInTheDocument();
  });
});
