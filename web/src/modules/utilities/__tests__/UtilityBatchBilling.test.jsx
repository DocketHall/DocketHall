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
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { sentBodies, serveApi } from '../../../test/api.js';
import { findRowAction, rowAction } from '../../../test/rowMenu.js';
import { settingsPayload, EMPTY_SETTINGS } from '../billing/constants.js';
import statementParts from '../billing/statementParts.js';
import UtilityBillingWorkspace from '../UtilityBillingWorkspace.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

const bill = (id, more) => ({
  id, reference_number: `UTIL-${id}`, account_number: 'A', amount_due: '$10.00', balance_due: '$10.00', payment_status: 'unpaid', ...more,
});

function show(routes) {
  serveApi(mockApi, { 'GET /api/payments/config': { enabled: true }, ...routes }, { fallback: [], anyQuery: true });
  render(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/batch' });
}

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
});

describe('what staff can do with a utility bill', () => {
  const offered = (action, id) => { try { return Boolean(rowAction(`${action} for bill UTIL-${id}`)); } catch { return false; } };

  it('goes by what is still owed on it', async () => {
    show({ 'GET /api/payments/bills': [
      bill(1), bill(2, { payment_status: 'partial' }), bill(3, { payment_status: 'paid', balance_due: '$0.00', amount_paid: '$10.00' }),
      bill(4, { payment_status: 'waived' }),
    ] });
    await screen.findByText('UTIL-1');
    expect([1, 2, 3, 4].map((id) => offered('Pay Online', id))).toEqual([true, true, false, false]);
    expect([1, 2, 3, 4].map((id) => offered('Record Payment', id))).toEqual([true, true, false, false]);
    expect(screen.getByText('Paid: $10.00')).toBeInTheDocument();
  });

  it('has no payment online where the city takes none', async () => {
    show({ 'GET /api/payments/config': { enabled: false }, 'GET /api/payments/bills': [bill(1)] });
    await screen.findByText('UTIL-1');
    expect(offered('Record Payment', 1)).toBe(true);
    expect(offered('Pay Online', 1)).toBe(false);
  });

  it('has an email only for a notice that waits and somebody to send it to', async () => {
    show({ 'GET /api/payments/bills': [
      bill(1, { notice_held: true, payer_email: 'pat@example.com' }), bill(2, { notice_held: true }), bill(3, { payer_email: 'pat@example.com' }),
      bill(4, { notice_held: true, payer_email: 'pat@example.com', payment_status: 'paid' }),
    ] });
    await screen.findByText('UTIL-1');
    expect([1, 2, 3, 4].map((id) => offered('Email Resident', id))).toEqual([true, false, false, false]);
  });
});

describe('paying online for a resident', () => {
  const assign = vi.fn();
  beforeEach(() => assign.mockReset());
  afterEach(() => vi.unstubAllGlobals());

  const pay = async (answer) => {
    show({ 'GET /api/payments/bills': [bill(1), bill(2)], 'POST /api/payments/checkout': answer });
    const payOnline = await findRowAction('Pay Online for bill UTIL-2');
    vi.stubGlobal('location', { origin: window.location.origin, href: window.location.href, assign });
    fireEvent.click(payOnline);
    await waitFor(() => expect(sentBodies(mockApi, 'POST', '/api/payments/checkout')).toEqual([{ item_type: 'bill', item_id: 2 }]));
  };

  it('goes to the payment page of that bill', async () => {
    await pay({ checkout_url: 'https://pay.example.com/c/1' });
    await waitFor(() => expect(assign.mock.calls).toEqual([['https://pay.example.com/c/1']]));
  });

  it('says why it cannot, and stays', async () => {
    await pay(() => { throw new Error('The bill was just paid'); });
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('The bill was just paid', 'error'));
    expect(assign).not.toHaveBeenCalled();
  });
});

describe('the list of bills', () => {
  it('says when there are older ones that it leaves out', async () => {
    show({ 'GET /api/payments/bills': Array.from({ length: 200 }, (_, i) => bill(i + 1)) });
    expect(await screen.findByRole('heading', { name: 'Utility Bills (200+)' })).toBeInTheDocument();
    expect(screen.getByText(/Showing the newest 200 bills/)).toBeInTheDocument();
  });

  it('says when there are none', async () => {
    show({});
    expect(await screen.findByText(/No utility bills generated yet/)).toBeInTheDocument();
    expect(screen.queryByText(/Showing the newest/)).toBeNull();
  });

  it('does not say that there are none when they cannot be loaded', async () => {
    show({ 'GET /api/payments/bills': () => { throw new Error('Server unavailable'); } });
    expect(await screen.findByRole('alert')).toHaveTextContent('Server unavailable');
    expect(screen.queryByText(/No utility bills generated yet/)).toBeNull();
  });
});

describe('mailing a batch', () => {
  const batch = { batch_id: 'B 1', billing_date: '2026-12-01', bill_count: 450, paid_count: 0, pdf_url: '/x.pdf' };
  const asked = () => mockApi.mock.calls.map(([url]) => url).filter((url) => url.includes('/mail'));
  const mail = async (...answers) => {
    show({ 'GET /api/utilities/batches': [batch], 'POST /api/utilities/batches/B%201/mail': () => {
      const answer = answers.shift();
      if (answer instanceof Error) throw answer;
      return answer;
    } });
    fireEvent.click(await findRowAction('Send via Mail Service for batch B 1'));
    await waitFor(() => expect(mockToast).toHaveBeenCalled());
  };

  it('goes on from what the server says is left, so that no letter goes twice', async () => {
    await mail({ sent_count: 200, remaining_count: 250 }, { sent_count: 250, remaining_count: 0 });
    expect(asked()).toEqual(['/api/utilities/batches/B%201/mail', '/api/utilities/batches/B%201/mail?remaining=250']);
    expect(mockToast.mock.calls).toEqual([['Mailed 450 statements', 'ok']]);
  });

  it('says how many letters went out before it broke off', async () => {
    await mail({ sent_count: 200, remaining_count: 250 }, new Error('The mail service is down'));
    expect(mockToast.mock.calls).toEqual([['The mail service is down (200 statements were mailed first)', 'error']]);
  });

  it('says only why when nothing was mailed', async () => {
    await mail(new Error('The mail service is down'));
    expect(mockToast.mock.calls).toEqual([['The mail service is down', 'error']]);
  });

  it('stops when the server mails nothing more', async () => {
    await mail({ sent_count: 0, remaining_count: 250 }, { sent_count: 1, remaining_count: 0 });
    expect(asked()).toHaveLength(1);
    expect(mockToast.mock.calls).toEqual([['Mailed 0 statements; 250 not sent yet. Send again to continue.', 'error']]);
  });
});

describe('an upload of meter readings', () => {
  const upload = (...files) => {
    const input = screen.getByLabelText('Meter readings CSV file');
    if (files.length) fireEvent.change(input, { target: { files } });
    fireEvent.submit(input.closest('form'));
  };
  const file = new File(['x'], 'u.csv', { type: 'text/csv' });

  it.each([
    ['all rows', { created_count: 2 }, ['Generated 2 utility statements (B2)', 'ok']],
    ['a row that was refused', { created_count: 1, errors: [{ row: 4, account_number: 'A-9', error: 'Bad date' }], new_accounts: ['A-7'] },
      ['Generated 1 utility statement (B2); 1 row not billed; 1 new account created', 'error']],
  ])('says what it made of %s', async (_, answer, said) => {
    show({ 'POST /api/utilities/import-csv': { batch_id: 'B2', pdf_url: '/x.pdf', errors: [], ...answer } });
    await screen.findByText(/No utility bills generated yet/);
    upload(file);
    await waitFor(() => expect(mockToast.mock.calls).toEqual([said]));
    if (answer.new_accounts) expect(screen.getByText(/New customer accounts created: A-7\./)).toBeInTheDocument();
    else expect(screen.queryByText(/New customer accounts created/)).toBeNull();
  });

  it('asks for a file first', async () => {
    show({});
    await screen.findByText(/No utility bills generated yet/);
    upload();
    expect(await screen.findByRole('alert')).toHaveTextContent('Choose a CSV file to upload');
    expect(mockApi.mock.calls.filter(([, init]) => init?.method === 'POST')).toEqual([]);
  });
});

describe('the PDFs of a batch', () => {
  it.each([
    [200, [{ href: '/b.pdf', range: '' }]],
    [201, [{ href: '/b.pdf?limit=200&offset=0', range: '1 to 200' }, { href: '/b.pdf?limit=200&offset=200', range: '201 to 201' }]],
    [400, [{ href: '/b.pdf?limit=200&offset=0', range: '1 to 200' }, { href: '/b.pdf?limit=200&offset=200', range: '201 to 400' }]],
  ])('hold every statement once: %s statements', (count, parts) => {
    expect(statementParts('/b.pdf', count)).toEqual(parts);
  });
});

describe('the rates that are sent', () => {
  it('are numbers, with a divisor that is never nothing', () => {
    expect(settingsPayload({ ...EMPTY_SETTINGS, water_rate_per_unit: '4.25', water_unit_divisor: '', sewer_min_charge: '' }))
      .toMatchObject({ water_rate_per_unit: 4.25, water_unit_divisor: 1000, sewer_min_charge: 0, outside_rates: null });
  });

  it('leave out a charge without a name', () => {
    const fixed_charges = [{ label: ' Trash ', amount: '5.50' }, { label: ' ', amount: '9' }, { label: 'State', amount: '' }];
    const sent = [{ label: 'Trash', amount: 5.5 }, { label: 'State', amount: 0 }];
    expect(settingsPayload({ ...EMPTY_SETTINGS, fixed_charges, outside_rates: { water_unit_divisor: '', fixed_charges } }))
      .toMatchObject({ fixed_charges: sent, outside_rates: { water_unit_divisor: 1000, water_rate_per_unit: 0, fixed_charges: sent } });
  });

  it('no longer have a charge that was removed', async () => {
    const saved = { fixed_charges: [{ label: 'Trash', amount: 5 }, { label: 'State', amount: 1 }] };
    serveApi(mockApi, { 'GET /api/utilities/settings': saved, 'PUT /api/utilities/settings': (o) => JSON.parse(o.body) }, { fallback: [], anyQuery: true });
    render(<UtilityBillingWorkspace />, { at: '/app/utilities-manage/rates' });
    fireEvent.click(await screen.findByRole('button', { name: 'Remove fixed charge Trash' }));
    fireEvent.click(screen.getByRole('button', { name: /Save Rates/ }));
    await waitFor(() => expect(sentBodies(mockApi, 'PUT', '/api/utilities/settings')).toEqual([{ fixed_charges: [{ label: 'State', amount: 1 }] }]));
  });
});
