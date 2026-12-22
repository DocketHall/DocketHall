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
import UtilityAccountsTab from '../UtilityAccountsTab.jsx';
import UtilityBillingWorkspace from '../UtilityBillingWorkspace.jsx';
import UtilityDelinquencyTab from '../UtilityDelinquencyTab.jsx';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { ApiError } from '../../../core/api.js';

const mockApi = vi.fn();
const mockToast = vi.fn();

vi.mock('../../../core/api.js', async (importOriginal) => ({ ...(await importOriginal()), api: (...args) => mockApi(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({ default: () => null }));

function serve(routes) {
  mockApi.mockImplementation(async (url, opts) => {
    const key = `${opts?.method || 'GET'} ${url}`;
    const match = Object.keys(routes).find((k) => key === k || key.startsWith(`${k}?`));
    const value = match ? routes[match] : [];
    return typeof value === 'function' ? value(url, opts) : value;
  });
}

const show = (ui) => render(<><ConfirmDialogHost />{ui}</>);
const posts = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'POST').map(([p]) => p);

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
});

describe('utility rates', () => {
  it('cannot be saved until the current rates have loaded', async () => {
    let fail = true;
    serve({ 'GET /api/utilities/settings': () => { if (fail) throw new Error('Server unavailable'); return { water_rate_per_unit: 4.25, late_fee_mode: 'both' }; } });
    show(<UtilityBillingWorkspace initialTab="rates" />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.getByRole('button', { name: /Save Rates/ })).toHaveAttribute('aria-disabled', 'true');
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByDisplayValue('4.25')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Save Rates/ })).toBeEnabled();
    expect(screen.getByLabelText('Late Fee Calculation Mode')).toHaveValue('both');
  });

  it('saves only the settings that changed', async () => {
    serve({ 'GET /api/utilities/settings': { water_rate_per_unit: 4.25, late_fee_mode: 'percent' }, 'PUT /api/utilities/settings': (_u, o) => JSON.parse(o.body) });
    show(<UtilityBillingWorkspace initialTab="rates" />);
    await screen.findByDisplayValue('4.25');
    fireEvent.change(screen.getByLabelText('Late Fee Calculation Mode'), { target: { value: 'both' } });
    fireEvent.change(screen.getByLabelText('Flat Late Fee ($)'), { target: { value: '20' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/utilities/settings', {
      method: 'PUT', body: JSON.stringify({ late_fee_mode: 'both', late_fee_flat: 20 }),
    }));
  });
});

describe('utility batches', () => {
  const batch = { batch_id: 'B1', billing_date: '2026-12-01', bill_count: 450, paid_count: 0, pdf_url: '/x.pdf' };
  const preview = { configured: true, vendor: 'PostalCo', mailable_count: 450, skipped_already_mailed: 0, skipped_paperless: 0, skipped_missing_address: 0 };

  async function mail(results) {
    const queue = [...results];
    serve({
      'GET /api/utilities/batches': [batch],
      'GET /api/utilities/batches/B1/mail-preview': preview,
      'POST /api/utilities/batches/B1/mail': () => queue.shift(),
    });
    show(<UtilityBillingWorkspace initialTab="batch" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Send via Mail Service for batch B1' }));
    fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Confirm' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalled());
    return queue;
  }

  it('mails every statement in a large batch', async () => {
    await mail([
      { sent_count: 200, failed_count: 0, remaining_count: 250 },
      { sent_count: 200, failed_count: 0, remaining_count: 50 },
      { sent_count: 50, failed_count: 0, remaining_count: 0 },
    ]);
    expect(mockToast).toHaveBeenCalledWith('Mailed 450 statement(s) via PostalCo', 'ok');
  });

  it('stops and reports what is left when letters fail', async () => {
    const unused = await mail([
      { sent_count: 190, failed_count: 10, remaining_count: 250 },
      { sent_count: 200, failed_count: 0, remaining_count: 50 },
    ]);
    expect(unused).toHaveLength(1);
    expect(mockToast).toHaveBeenCalledWith(expect.stringMatching(/Mailed 190 .*10 failed.*250 not sent yet/), 'error');
  });

  it('starts a payment at the remaining balance and lists rejected import rows', async () => {
    serve({
      'GET /api/payments/bills': [{ id: 3, reference_number: 'UTIL-3', account_number: 'A', amount_due: '$1,100.00', amount_paid: '$100.00', payment_status: 'partial' },
        { id: 4, reference_number: 'UTIL-4', account_number: 'A', amount_due: '$5.00', payment_status: 'rolled_over' }],
      'POST /api/utilities/import-csv': { batch_id: 'B2', created_count: 1, errors: [{ row: 4, account_number: 'A-9', error: 'Invalid due_date' }] },
    });
    show(<UtilityBillingWorkspace initialTab="batch" />);
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-3' }));
    expect(screen.getByLabelText(/^Amount \(\$\)/)).toHaveValue('1000.00');
    expect(screen.queryByRole('button', { name: 'Record Payment for bill UTIL-4' })).toBeNull();

    const input = screen.getByLabelText('Upload meter readings CSV file');
    fireEvent.change(input, { target: { files: [new File(['x'], 'u.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText('Row 4 (A-9): Invalid due_date')).toBeInTheDocument();
  });
});

describe('utility accounts and delinquency', () => {
  it('lets staff approve an application when the prior account still owes money', async () => {
    serve({
      'GET /api/utilities/accounts': [{ id: 2, account_number: 'APP-2', customer_name: 'Bo', status: 'pending' }],
      'POST /api/utilities/accounts/2/approve': (url) => {
        if (!url.includes('force_close_with_balance=true')) throw new ApiError('The prior active account U-1 has an unpaid balance of $30.00.', 409);
        return {};
      },
    });
    show(<UtilityAccountsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve utility account APP-2' }));
    const confirm = await screen.findByRole('dialog', { name: 'Close the prior account?' });
    expect(confirm).toHaveTextContent('$30.00');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Close it and approve' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Approved APP-2', 'ok'));
  });

  it('asks before closing another customer\'s account', async () => {
    serve({
      'GET /api/utilities/accounts': [{ id: 2, account_number: 'APP-2', customer_name: 'Bo', status: 'pending' }],
      'POST /api/utilities/accounts/2/approve': (url) => {
        if (!url.includes('confirm_close_existing=true')) throw new ApiError('Approving this application will close active account U-1 (Ann).', 409);
        return {};
      },
    });
    show(<UtilityAccountsTab />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve utility account APP-2' }));
    const confirm = await screen.findByRole('dialog', { name: 'Close the prior account?' });
    expect(confirm).toHaveTextContent('U-1 (Ann)');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Close it and approve' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Approved APP-2', 'ok'));
  });

  it('previews late fees and does nothing when staff cancel', async () => {
    serve({ 'POST /api/utilities/apply-late-fees': { applied: 4, fee_total_cents: 8050, emails: 2 } });
    show(<UtilityDelinquencyTab settings={{ late_fee_mode: 'both', late_fee_flat: 15, late_penalty_pct: 5 }} />);
    expect(await screen.findByText(/\$15\.00 \+ 5\.00% of unpaid balance/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Apply Late Fees/ }));
    const confirm = await screen.findByRole('dialog', { name: 'Apply late fees?' });
    expect(confirm).toHaveTextContent('totaling $80.50 to 4 overdue utility bill(s) and email 2 customer(s)');
    fireEvent.click(within(confirm).getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.getByRole('button', { name: /Apply Late Fees/ })).toBeEnabled());
    expect(posts()).toEqual(['/api/utilities/apply-late-fees?dry_run=true']);
  });

  it('links to the certified roll after certification', async () => {
    serve({ 'GET /api/utilities/tax-certification': { items: [], count: 0, total_certified: 0, certified_count: 2, certified_total: 330 } });
    show(<UtilityDelinquencyTab settings={null} />);
    const link = await screen.findByRole('link', { name: 'Certified roll CSV' });
    expect(link.getAttribute('href')).toMatch(/roll=certified$/);
  });
});
