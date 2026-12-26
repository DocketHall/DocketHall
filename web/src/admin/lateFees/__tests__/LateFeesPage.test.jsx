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
import { beforeEach, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../../../core/ConfirmDialog.jsx';
import LateFeesPage from '../LateFeesPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const URL = '/api/payments/automation-settings';
const SAVED = { auto_late_fees_enabled: false, grace_days: 5, flat_fee: '$1,015.00', percent_fee: 0, delinquency_notice_days: 15, send_emails: true };
let saved;
let next;
let refusal;
const button = (name) => screen.getByRole('button', { name });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const sent = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method).map(([, o]) => JSON.parse(o.body));
const show = async () => {
  render(<main><ConfirmDialogHost /><LateFeesPage /></main>);
  return screen.findByLabelText('Charge late fees automatically every day');
};

beforeEach(() => {
  saved = SAVED;
  next = { applied: 0, fee_total_cents: 0, emails: 0 };
  refusal = null;
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, options) => {
    if (options?.method === 'PUT' && refusal) throw refusal;
    if (options?.method === 'PUT') return { ...JSON.parse(options.body), flat_fee: '$15.00' };
    return path === `${URL}/preview` ? next : saved;
  });
});

it('saves without asking when nobody would be charged', async () => {
  fireEvent.click(await show());
  expect(screen.getByLabelText(/^Late Fee \(\$\)/)).toHaveValue('1015.00');
  type(/^Late Fee \(\$\)/, '15');
  type(/^Grace Period/, '10');
  type(/^First Reminder/, '20');
  fireEvent.click(button('Save Late Fees'));
  const body = { ...SAVED, auto_late_fees_enabled: true, flat_fee: '15', grace_days: 10, delinquency_notice_days: 20 };
  await waitFor(() => expect(sent('PUT')).toEqual([body]));
  expect(sent('POST')).toEqual([body]);
});

it('says who would be charged first, and saves nothing until that is confirmed', async () => {
  next = { applied: 3, fee_total_cents: 4500, emails: 2 };
  fireEvent.click(await show());
  fireEvent.click(button('Save Late Fees'));
  let dialog = await screen.findByRole('dialog', { name: 'Charge late fees automatically?' });
  expect(dialog).toHaveTextContent('totaling $45.00 to 3 bill(s) that are already overdue and email 2 payer(s)');
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(sent('PUT')).toEqual([]);

  fireEvent.click(await screen.findByRole('button', { name: 'Save Late Fees' }));
  dialog = await screen.findByRole('dialog', { name: 'Charge late fees automatically?' });
  fireEvent.click(within(dialog).getByRole('button', { name: 'Save and charge late fees' }));
  await waitFor(() => expect(sent('PUT')).toHaveLength(1));
});

it('turns automatic fees off without asking', async () => {
  saved = { ...SAVED, auto_late_fees_enabled: true };
  next = { applied: 3, fee_total_cents: 4500, emails: 2 };
  fireEvent.click(await show());
  fireEvent.click(button('Save Late Fees'));
  await waitFor(() => expect(sent('PUT')[0].auto_late_fees_enabled).toBe(false));
  expect(sent('POST')).toEqual([]);
});

it('charges only the kind of fee that is chosen', async () => {
  await show();
  type('Kind of Fee', 'percent');
  type(/^Late Fee \(%\)/, '2.5');
  fireEvent.click(button('Save Late Fees'));
  await waitFor(() => expect(sent('PUT')[0]).toMatchObject({ flat_fee: '0', percent_fee: 2.5 }));
});

it('opens on the percentage when that is what the city charges', async () => {
  saved = { ...SAVED, flat_fee: '$0.00', percent_fee: 5 };
  await show();
  expect(screen.getByLabelText('Kind of Fee')).toHaveValue('percent');
  expect(screen.getByLabelText(/^Late Fee \(%\)/)).toHaveValue(5);
});

it.each([[['Utility'], 1], [[], 0]])('names the bills that follow a rule of their own: %s', async (ownRules, shown) => {
  saved = { ...SAVED, own_rules: ownRules };
  await show();
  expect(screen.queryAllByText(/^Utility bills have a late fee rule of their own/)).toHaveLength(shown);
});

it('keeps what was typed when saving is refused', async () => {
  await show();
  refusal = new Error('Enter an amount'); // only for saving: the page also asks whether mail works, at a time of its own
  type(/^Late Fee \(\$\)/, 'ten');
  fireEvent.click(button('Save Late Fees'));
  expect(await screen.findByText('Enter an amount')).toBeInTheDocument();
  expect(screen.getByLabelText(/^Late Fee \(\$\)/)).toHaveValue('ten');
  fireEvent.input(screen.getByLabelText(/^Late Fee \(\$\)/), { target: { value: '12' } });
  expect(screen.queryByText('Enter an amount')).not.toBeInTheDocument();
});
