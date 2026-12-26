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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import { ToastProvider } from '../../../core/toast.jsx';
import RenewalsPage from '../RenewalsPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const UPCOMING = '/api/permits/renewals/upcoming';
const GENERATE = '/api/permits/renewals/generate';
const license = {
  category: 'business_license', category_label: 'Annual License', source_id: 5, reference: 'LIC-5', bill_reference: 'REN-LIC-5-2026',
  entity_name: 'Oakridge Cafe', email: 'cafe@example.com', address: '1 Elm St', expires_at: '2026-12-31', days_remaining: 45,
  bill_exists: false, payment_status: '',
};
const rental = {
  ...license, category: 'compliance_program', category_label: 'Rental Inspection', source_id: 6, reference: 'COMP-6', bill_reference: 'REN-COMP-6-2026',
  entity_name: 'Pat', address: '', expires_at: '2026-11-01', days_remaining: -12,
};
const contractor = {
  ...license, category: 'contractor', category_label: 'Contractor Registration', source_id: 7, reference: 'GC-7', bill_reference: 'REN-CTR-7-2026',
  entity_name: 'Sam Electric', address: '', email: '', days_remaining: 3, bill_exists: true, payment_status: 'paid',
};
const upcoming = (items, days = 60) => ({
  days_ahead: days,
  summary: { total: items.length, business_licenses: 11, compliance_programs: 22, contractors: 33 },
  items,
});

const serve = (routes) => serveApi(mockApi, { [`${UPCOMING}?days=60`]: upcoming([rental, contractor, license]), ...routes });
const show = () => render(<ToastProvider><RenewalsPage /></ToastProvider>);
const message = (text) => waitFor(() => expect(document.getElementById('toast-container')).toHaveTextContent(text));
const generate = () => screen.getByRole('button', { name: 'Generate Renewal Bills & Notices' });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const cells = (row) => within(row).getAllByRole('cell').map((c) => c.textContent);
const answer = async (name) => fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name }));

beforeEach(() => { mockApi.mockReset(); });

describe('upcoming renewals', () => {
  it.each([
    ['everything is billed', [contractor], 'Everything that expires within 60 days already has a renewal bill.'],
    ['nothing expires', [], 'Nothing expires within 60 days, so there is nothing to bill.'],
  ])('says why no bill can be made when %s', async (_, items, words) => {
    serve({ [`${UPCOMING}?days=60`]: upcoming(items) });
    show();
    expect(await screen.findByText(words)).toBeInTheDocument();
    expect(generate()).toHaveAttribute('aria-disabled', 'true');
    expect(generate()).toHaveAccessibleDescription(words);
  });

  it('does not guess the status of a bill it was not told about', async () => {
    serve({ [`${UPCOMING}?days=60`]: upcoming([{ ...contractor, payment_status: '' }]) });
    show();
    expect(await screen.findByText('REN-CTR-7-2026')).toBeInTheDocument();
  });

  it('shows what expires, when, and whether it has been billed', async () => {
    serve({});
    show();
    expect(screen.queryByText(/already has a renewal bill|nothing to bill/)).toBeNull();
    const [, first, second, third] = within(await screen.findByRole('table')).getAllByRole('row');
    expect(cells(first)).toEqual(['Rental Inspection', 'COMP-6', 'Patcafe@example.com', '1 Nov 2026', 'Expired (12d)', 'Not generated']);
    expect(cells(second)).toEqual(['Contractor Registration', 'GC-7', 'Sam Electric—', '31 Dec 2026', 'In 3d', 'REN-CTR-7-2026 (paid)']);
    expect(cells(third)).toEqual(['Annual License', 'LIC-5', 'Oakridge Cafe1 Elm St', '31 Dec 2026', 'In 45d', 'Not generated']);
    for (const [label, count] of [['Total Upcoming (60d)', '3'], ['Annual Licenses', '11'], ['Rental / Fire Inspections', '22'], ['Contractor Registrations', '33']]) {
      expect(screen.getByText(label).closest('.card')).toHaveTextContent(`${label}${count}`);
    }
  });

  it('looks further ahead when a longer window is chosen', async () => {
    serve({ [`${UPCOMING}?days=90`]: upcoming([], 90) });
    show();
    await screen.findByRole('table');
    type('Lookahead Window', '90');
    expect(await screen.findByText('No licenses, inspections, or contractor registrations expiring within 90 days.')).toBeInTheDocument();
  });

  it('shows why the list could not be loaded and loads it on Try Again', async () => {
    let result = new Error('Database is down');
    serve({ [`${UPCOMING}?days=60`]: () => result });
    show();
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
    result = upcoming([license]);
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByText('Oakridge Cafe')).toBeInTheDocument();
  });

  it('makes no bills from the list of another window', async () => {
    serve({ [`${UPCOMING}?days=90`]: new Error('Database is down') });
    show();
    await screen.findByRole('table');
    expect(generate()).toBeEnabled();
    expect(generate()).not.toHaveAttribute('aria-disabled', 'true');
    type('Lookahead Window', '90');
    expect(await screen.findByRole('alert')).toHaveTextContent('Database is down');
    expect(generate()).toHaveAttribute('aria-disabled', 'true');
  });

  it('keeps the newest window when an older one answers late', async () => {
    let answerLate;
    serve({ [`${UPCOMING}?days=60`]: () => new Promise((resolve) => { answerLate = resolve; }), [`${UPCOMING}?days=90`]: upcoming([rental], 90) });
    show();
    type('Lookahead Window', '90');
    await screen.findByText('COMP-6');
    await act(async () => { answerLate(upcoming([license])); });
    expect(screen.queryByText('LIC-5')).not.toBeInTheDocument();
    expect(screen.getByText('COMP-6')).toBeInTheDocument();
  });

  it('shows new renewals on Refresh', async () => {
    let result = upcoming([]);
    serve({ [`${UPCOMING}?days=60`]: () => result });
    show();
    await screen.findByText(/^No licenses/);
    result = upcoming([license]);
    fireEvent.click(screen.getByRole('button', { name: 'Refresh' }));
    expect(await screen.findByText('Oakridge Cafe')).toBeInTheDocument();
  });
});

describe('generating renewal bills', () => {
  it('asks first, then bills with the fees shown and lists the new bills', async () => {
    let items = [rental, contractor, license];
    serve({
      [`${UPCOMING}?days=60`]: () => upcoming(items),
      [`POST ${GENERATE}`]: () => {
        items = items.map((i) => (i.bill_exists ? i : { ...i, bill_exists: true, payment_status: 'unpaid' }));
        return { created_bills: 2, skipped_existing: 1, emailed: 1, items };
      },
    });
    show();
    await screen.findByRole('table');
    type('Default License Fee ($)', '120.00');
    type('Default Inspection Fee ($)', '80.00');
    type('Default Contractor Fee ($)', '90.00');
    fireEvent.click(generate());
    expect(await screen.findByRole('dialog')).toHaveTextContent('Create 2 renewal bill(s) and email a notice for each one that has an address?');
    await answer('Cancel');
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(apiCalls(mockApi, 'POST', GENERATE)).toHaveLength(0);

    fireEvent.click(generate());
    await answer('Generate Bills');
    expect(await screen.findByText('REN-LIC-5-2026 (unpaid)')).toBeInTheDocument();
    expect(sentBodies(mockApi, 'POST', GENERATE)).toEqual([{
      days_ahead: 60, default_license_fee: '120.00', default_compliance_fee: '80.00', default_contractor_fee: '90.00', send_emails: true,
    }]);
    await message('Generated 2 renewal bill(s) and sent 1 notice(s)');
    expect(generate()).toHaveAttribute('aria-disabled', 'true');
  });

  it('can bill the chosen window without sending email', async () => {
    serve({ [`${UPCOMING}?days=30`]: upcoming([license], 30), [`POST ${GENERATE}`]: { created_bills: 1, emailed: 0 } });
    show();
    await screen.findByRole('table');
    type('Lookahead Window', '30');
    await screen.findByText('Total Upcoming (30d)');
    await waitFor(() => expect(generate()).not.toHaveAttribute('aria-disabled'));
    fireEvent.click(screen.getByRole('checkbox', { name: 'Send Email Notices' }));
    fireEvent.click(generate());
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Create 1 renewal bill(s)?');
    expect(dialog).not.toHaveTextContent('email');
    await answer('Generate Bills');
    await waitFor(() => expect(sentBodies(mockApi, 'POST', GENERATE)).toEqual([expect.objectContaining({ days_ahead: 30, send_emails: false })]));
    await message('Generated 1 renewal bill(s) and sent 0 notice(s)');
  });

  it('does nothing when every renewal already has a bill', async () => {
    serve({ [`${UPCOMING}?days=60`]: upcoming([contractor]) });
    show();
    await screen.findByRole('table');
    fireEvent.click(generate());
    expect(generate()).toHaveAttribute('aria-disabled', 'true');
    expect(screen.queryByRole('dialog')).toBeNull();
  });

  it('shows why it was refused and keeps the fees', async () => {
    serve({ [`POST ${GENERATE}`]: new Error('Fee must be a positive dollar amount (e.g. 100.00)') });
    show();
    await screen.findByRole('table');
    type('Default License Fee ($)', 'free');
    fireEvent.click(generate());
    await answer('Generate Bills');
    expect(await screen.findByRole('alert')).toHaveTextContent('Fee must be a positive dollar amount (e.g. 100.00)');
    expect(screen.getByLabelText('Default License Fee ($)')).toHaveValue('free');
    expect(generate()).not.toHaveAttribute('aria-disabled');
  });
});
