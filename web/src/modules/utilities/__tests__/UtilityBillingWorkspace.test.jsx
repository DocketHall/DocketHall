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
import { sentBodies, serveApi } from '../../../test/api.js';
import { findRowAction, rowAction } from '../../../test/rowMenu.js';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import { ApiError } from '../../../core/api.js';
import UtilityBillingWorkspace from '../UtilityBillingWorkspace.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));
vi.mock('../../../core/BillingManagePage.jsx', () => ({
  default: ({ pageTitle, hideTabs }) => (
    <div data-testid="billing-manage-mock" data-hide-tabs={String(Boolean(hideTabs))}>
      <h1>{pageTitle}</h1>
    </div>
  ),
}));

const serve = (routes) => serveApi(mockApi, routes, { fallback: [], anyQuery: true });
const show = (ui, options) => render(<><ConfirmDialogHost />{ui}</>, options);

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
});

describe('utility rates', () => {
  it('cannot be saved until the current rates have loaded', async () => {
    let fail = true;
    serve({ 'GET /api/utilities/settings': () => { if (fail) throw new Error('Server unavailable'); return { water_rate_per_unit: 4.25, late_fee_mode: 'both' }; } });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.getByRole('button', { name: /Save Rates/ })).toHaveAttribute('aria-disabled', 'true');
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByDisplayValue('4.25')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Save Rates/ })).toBeEnabled();
    expect(screen.getByLabelText('Late Fee Calculation Mode')).toHaveValue('both');
  });

  it('saves only the settings that changed', async () => {
    serve({ 'GET /api/utilities/settings': { water_rate_per_unit: 4.25, late_fee_mode: 'percent' }, 'PUT /api/utilities/settings': (o) => JSON.parse(o.body) });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    await screen.findByDisplayValue('4.25');
    fireEvent.change(screen.getByLabelText('Late Fee Calculation Mode'), { target: { value: 'both' } });
    fireEvent.change(screen.getByLabelText('Flat Late Fee ($)'), { target: { value: '20' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(mockApi).toHaveBeenCalledWith('/api/utilities/settings', {
      method: 'PUT', body: JSON.stringify({ late_fee_mode: 'both', late_fee_flat: 20 }), opened: expect.objectContaining({ late_fee_mode: 'percent' }),
    }));
  });
});

describe('what was typed', () => {
  it('stays with the rates and their charges when they are refused', async () => {
    serve({ 'GET /api/utilities/settings': { water_rate_per_unit: 4.25, fixed_charges: [{ label: 'Trash', amount: 5 }] }, 'PUT /api/utilities/settings': () => { throw new Error('Try later'); } });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    await screen.findByDisplayValue('4.25');
    fireEvent.click(screen.getByRole('button', { name: '+ Add Charge' }));
    fireEvent.change(screen.getAllByLabelText(/^Charge Description/)[1], { target: { value: 'State' } });
    fireEvent.change(screen.getAllByLabelText('Amount')[1], { target: { value: '1.5' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getAllByLabelText(/^Charge Description/)[1]).toHaveValue('State');
    expect(sentBodies(mockApi, 'PUT', '/api/utilities/settings')).toEqual([{ fixed_charges: [{ label: 'Trash', amount: 5 }, { label: 'State', amount: 1.5 }] }]);
  });

  it('stays with a payment when it is refused, and the next payment starts with the same method', async () => {
    const bill = (id) => ({ id, reference_number: `UTIL-${id}`, account_number: 'A', amount_due: '$10.00', balance_due: '$10.00', payment_status: 'unpaid' });
    let refuse = true;
    serve({
      'GET /api/payments/bills': [bill(3), bill(4)],
      'POST /api/payments/bills/3/record-payment': () => { if (refuse) throw new Error('Try later'); return bill(3); },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    fireEvent.click(await screen.findByRole('button', { name: 'Record Payment for bill UTIL-3' }));
    fireEvent.change(screen.getByLabelText('Method'), { target: { value: 'cash' } });
    fireEvent.change(screen.getByLabelText('Check / Reference #'), { target: { value: 'R1' } });
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Payment' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
    expect(screen.getByLabelText('Check / Reference #')).toHaveValue('R1');
    refuse = false;
    fireEvent.click(screen.getByRole('button', { name: 'Confirm Payment' }));
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Confirm Payment' })).toBeNull());
    expect(sentBodies(mockApi, 'POST', '/api/payments/bills/3/record-payment')[1]).toEqual({ payment_amount: '10.00', payment_method: 'cash', payment_ref: 'R1' });
    fireEvent.click(screen.getByRole('button', { name: 'Record Payment for bill UTIL-4' }));
    expect(screen.getByLabelText('Method')).toHaveValue('cash');
    expect(screen.getByLabelText('Check / Reference #')).toHaveValue('');
  });
});

describe('a charge of $0', () => {
  it('is marked as correct for each set of rates', async () => {
    serve({
      'GET /api/utilities/settings': { water_rate_per_unit: 4, outside_rates: { water_rate_per_unit: 9 } },
      'PUT /api/utilities/settings': (o) => JSON.parse(o.body),
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    await screen.findByDisplayValue('9');
    const [inside, outside] = screen.getAllByLabelText('A $0 sewer charge is correct');
    fireEvent.click(inside);
    expect(inside).toBeChecked();
    expect(outside).not.toBeChecked();
    fireEvent.click(screen.getAllByLabelText('A $0 water charge is correct')[1]);
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', '/api/utilities/settings')).toEqual([
      { sewer_zero_ok: true, outside_rates: expect.objectContaining({ water_zero_ok: true, sewer_zero_ok: false }) },
    ]));
  });
});

describe('rates outside the city', () => {
  const SETTINGS = { water_rate_per_unit: 4, water_unit_divisor: 748, late_fee_mode: 'percent' };
  const outside = () => within(screen.getByRole('group', { name: 'Rates Outside the City' }));

  it('are a second set, saved whole', async () => {
    serve({ 'GET /api/utilities/settings': SETTINGS, 'PUT /api/utilities/settings': (o) => ({ ...SETTINGS, ...JSON.parse(o.body) }) });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    await screen.findByDisplayValue('4');
    expect(screen.getByText(/cannot be billed from meter readings/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: '+ Enter Outside Rates' }));
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Rates Outside the City' })).toHaveFocus());
    expect(outside().getByLabelText('Water Rate ($ per divisor)')).toHaveValue(0);
    expect(outside().getByLabelText('Water Unit Divisor')).toHaveValue(748);
    fireEvent.change(outside().getByLabelText('Water Rate ($ per divisor)'), { target: { value: '9.5' } });
    fireEvent.click(outside().getByRole('button', { name: '+ Add Charge' }));
    fireEvent.change(outside().getByLabelText(/Charge Description/), { target: { value: 'Access' } });
    fireEvent.change(outside().getByLabelText('Amount'), { target: { value: '12' } });
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', '/api/utilities/settings')).toEqual([{ outside_rates: {
      water_rate_per_unit: 9.5, water_unit_divisor: 748, water_min_charge: 0, sewer_rate_per_unit: 0, sewer_unit_divisor: 1000,
      sewer_min_charge: 0, water_tiers: [], fixed_charges: [{ label: 'Access', amount: 12 }], water_zero_ok: false, sewer_zero_ok: false,
    } }]));
  });

  it('marks the outside field when one is refused', async () => {
    serve({
      'GET /api/utilities/settings': { ...SETTINGS, outside_rates: { water_rate_per_unit: 9 } },
      'PUT /api/utilities/settings': () => {
        throw new ApiError('refused', 422, [{ loc: ['body', 'outside_rates', 'water_min_charge'], msg: 'Too small' }]);
      },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    await screen.findByDisplayValue('9');
    fireEvent.change(outside().getByLabelText('Water Minimum Charge ($)'), { target: { value: '-1' } });
    fireEvent.submit(screen.getByRole('button', { name: /Save Rates/ }).closest('form'));
    await waitFor(() => expect(outside().getByLabelText('Water Minimum Charge ($)')).toHaveFocus());
    expect(outside().getByLabelText('Water Minimum Charge ($)')).toBeInvalid();
  });

  it('can be removed', async () => {
    serve({ 'GET /api/utilities/settings': { ...SETTINGS, outside_rates: { water_rate_per_unit: 9 } }, 'PUT /api/utilities/settings': SETTINGS });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    fireEvent.click(await screen.findByRole('button', { name: 'Remove Outside Rates' }));
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', '/api/utilities/settings')).toEqual([{ outside_rates: null }]));
  });
});

describe('emails about new statements', () => {
  const batch = { batch_id: 'B2', billing_date: '2026-12-01', bill_count: 3, paid_count: 0, held_count: 2, pdf_url: '/x.pdf' };
  const posts = () => mockApi.mock.calls.filter(([url, o]) => o?.method === 'POST' && url.endsWith('/email')).map(([url]) => url);

  it('are sent for a batch when staff say so', async () => {
    let waiting = 2;
    serve({
      'GET /api/utilities/batches': () => [{ ...batch, held_count: waiting }],
      'POST /api/utilities/import-csv': { batch_id: 'B2', created_count: 3, pdf_url: '/x.pdf', errors: [] },
      'POST /api/utilities/batches/B2/email': () => { waiting = 0; return { emailed: 2 }; },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    expect(await screen.findByText('2 not sent yet')).toBeInTheDocument();
    const input = screen.getByLabelText('Meter readings CSV file');
    fireEvent.change(input, { target: { files: [new File(['x'], 'u.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText(/Nobody has been emailed yet/)).toBeInTheDocument();
    const button = screen.getByRole('button', { name: 'Email Residents (2)' });
    expect(posts()).toEqual([]);
    fireEvent.click(button);
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Emailed 2 statements', 'ok'));
    expect(posts()).toEqual(['/api/utilities/batches/B2/email']);
    await waitFor(() => expect(screen.queryByText(/Nobody has been emailed yet/)).toBeNull());
    expect(screen.queryByText('2 not sent yet')).toBeNull();
  });

  it('can be sent from the list of batches, and say why they were not', async () => {
    serve({
      'GET /api/utilities/batches': [batch, { ...batch, batch_id: 'B1', held_count: 0 }],
      'POST /api/utilities/batches/B2/email': () => { throw new ApiError('Outgoing email is not set up', 409); },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    fireEvent.click(await findRowAction('Email Residents for batch B2'));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Outgoing email is not set up', 'error'));
    expect(() => rowAction('Email Residents for batch B1')).toThrow();
  });

  it('can be sent for one bill that waits', async () => {
    const bill = { id: 3, reference_number: 'UTIL-3', account_number: 'A', amount_due: '$10.00', balance_due: '$10.00', payment_status: 'unpaid', payer_email: 'pat@example.com', notice_held: true };
    serve({
      'GET /api/payments/bills': [bill, { ...bill, id: 4, reference_number: 'UTIL-4', notice_held: false }],
      'POST /api/utilities/bills/3/email': { emailed: 1 },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    fireEvent.click(await findRowAction('Email Resident for bill UTIL-3'));
    await waitFor(() => expect(posts()).toEqual(['/api/utilities/bills/3/email']));
    expect(() => rowAction('Email Resident for bill UTIL-4')).toThrow();
  });
});

describe('utility batches', () => {
  const batch = { batch_id: 'B1', billing_date: '2026-12-01', bill_count: 450, paid_count: 0, pdf_url: '/x.pdf' };

  async function mail(results) {
    const queue = [...results];
    serve({
      'GET /api/utilities/batches': [batch],
      'POST /api/utilities/batches/B1/mail': () => queue.shift(),
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    fireEvent.click(await screen.findByRole('button', { name: 'Send via Mail Service for batch B1' }));
    await waitFor(() => expect(mockToast).toHaveBeenCalled());
    return queue;
  }

  it('mails every statement in a large batch', async () => {
    await mail([
      { sent_count: 200, failed_count: 0, remaining_count: 250 },
      { sent_count: 200, failed_count: 0, remaining_count: 50 },
      { sent_count: 50, failed_count: 0, remaining_count: 0 },
    ]);
    expect(mockToast).toHaveBeenCalledWith('Mailed 450 statements', 'ok');
  });

  it('speaks how far the mailing has got', async () => {
    let finish;
    const queue = [{ sent_count: 200, failed_count: 0, remaining_count: 250 }];
    serve({
      'GET /api/utilities/batches': [batch],
      'POST /api/utilities/batches/B1/mail': () => queue.shift() || new Promise((resolve) => { finish = resolve; }),
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    fireEvent.click(await screen.findByRole('button', { name: 'Send via Mail Service for batch B1' }));
    const progress = 'Mailing batch B1: 200 sent, 250 to go…';
    expect(await screen.findByText(progress, { selector: 'p' })).not.toHaveAttribute('role');
    await waitFor(() => expect(document.getElementById('cd-announcer-polite')).toHaveTextContent(progress));
    finish({ sent_count: 250, failed_count: 0, remaining_count: 0 });
    await waitFor(() => expect(mockToast).toHaveBeenCalled());
  });

  it('stops and reports what is left when letters fail', async () => {
    const unused = await mail([
      { sent_count: 190, failed_count: 10, remaining_count: 250 },
      { sent_count: 200, failed_count: 0, remaining_count: 50 },
    ]);
    expect(unused).toHaveLength(1);
    expect(mockToast).toHaveBeenCalledWith(expect.stringMatching(/Mailed 190 .*10 failed.*250 not sent yet/), 'error');
  });

  it.each([
    ['in_transit', 'In Transit', 'info'], ['delivered', 'Delivered', 'ok'], ['returned', 'Returned', 'danger'],
  ])('says in words that a mailed bill is %s', async (mail_status, words, tone) => {
    serve({ 'GET /api/payments/bills': [{ id: 3, reference_number: 'UTIL-3', amount_due: '$5.00', payment_status: 'unpaid', mail_status }] });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    expect(await screen.findByText(words)).toHaveClass(tone);
  });

  it('starts a payment at the remaining balance and lists rejected import rows', async () => {
    serve({
      'GET /api/payments/bills': [{ id: 3, reference_number: 'UTIL-3', account_number: 'A', amount_due: '$1,100.00', balance_due: '$1,000.00', amount_paid: '$100.00', payment_status: 'partial' },
        { id: 4, reference_number: 'UTIL-4', account_number: 'A', amount_due: '$5.00', balance_due: '$0.00', payment_status: 'rolled_over' },
        { id: 5, reference_number: 'UTIL-5', account_number: 'A', amount_due: '$0.00', amount_paid: '$0.00', balance_due: '$0.00', payment_status: 'paid' }],
      'POST /api/utilities/import-csv': { batch_id: 'B2', created_count: 1, errors: [{ row: 4, account_number: 'A-9', error: 'Invalid due_date' }] },
    });
    show(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
    const record = await screen.findByRole('button', { name: 'Record Payment for bill UTIL-3' });
    record.focus();
    fireEvent.click(record);
    expect(screen.getByLabelText(/^Amount \(\$\)/)).toHaveValue('1000.00');
    await waitFor(() => expect(screen.getByRole('heading', { name: /^Record Payment — UTIL-3/ })).toHaveFocus());
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.getByRole('button', { name: 'Record Payment for bill UTIL-3' })).toHaveFocus());
    expect(screen.queryByRole('button', { name: 'Record Payment for bill UTIL-4' })).toBeNull();
    // A statement for nothing takes a payment, which becomes credit.
    expect(screen.getByRole('button', { name: 'Record Payment for bill UTIL-5' })).toBeInTheDocument();

    const input = screen.getByLabelText('Meter readings CSV file');
    fireEvent.change(input, { target: { files: [new File(['x'], 'u.csv', { type: 'text/csv' })] } });
    fireEvent.submit(input.closest('form'));
    expect(await screen.findByText('Row 4 (A-9): Invalid due_date')).toBeInTheDocument();
  });
});

describe('sub-views and city rules', () => {
  beforeEach(() => {
    mockApi.mockReset();
    mockToast.mockReset();
  });

  it('renders UtilityBillingWorkspace sub-views without duplicate right-hand tabs and saves city rules', async () => {
    mockApi.mockImplementation(async (url, opts) => {
      if (url === '/api/utilities/settings' && !opts) {
        return {
          utility_name: 'Oakridge Water',
          late_fee_mode: 'percent',
          late_penalty_pct: 5,
          late_fee_flat: 15,
          late_fee_grace_days: 5,
          tax_cert_min_balance: 50,
          tax_cert_cutoff_month: 11,
          tax_cert_admin_fee: 25,
          tax_cert_county_name: 'Oak County Auditor',
        };
      }
      if (url === '/api/utilities/batches') return [];
      if (url === '/api/utilities/settings' && opts?.method === 'PUT') return JSON.parse(opts.body);
      return {};
    });

    const { container } = render(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    expect(container.querySelector('.tabs')).toBeNull();

    expect(await screen.findByDisplayValue('Oakridge Water')).toBeInTheDocument();
    expect(screen.getByDisplayValue('Oak County Auditor')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Save Rates & Statement Settings' }));
    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/utilities/settings',
        expect.objectContaining({ method: 'PUT' }),
      );
    });
  });
});
