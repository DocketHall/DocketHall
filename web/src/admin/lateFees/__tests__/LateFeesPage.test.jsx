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
import { beforeEach, expect, it, vi } from 'vitest';
import { ToastProvider } from '../../../core/toast.jsx';
import LateFeesPage from '../LateFeesPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const SAVED = { auto_late_fees_enabled: false, grace_days: 5, flat_fee: '$1,015.00', percent_fee: 0, delinquency_notice_days: 15, send_emails: true };
let saved;
let refusal;
const button = (name) => screen.getByRole('button', { name });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const sent = (method) => mockApi.mock.calls.filter(([, o]) => o?.method === method).map(([, o]) => JSON.parse(o.body));
const show = async () => {
  render(<main><LateFeesPage /></main>);
  return screen.findByLabelText('Charge late fees automatically every day');
};

beforeEach(() => {
  saved = SAVED;
  refusal = null;
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, options) => {
    if (path === '/api/notifications/mail-status') return { configured: true, has_site_address: true };
    if (options?.method === 'PUT' && refusal) throw refusal;
    if (options?.method === 'PUT') return { ...JSON.parse(options.body), flat_fee: '$15.00' };
    return saved;
  });
});

it('saves what was typed, in one request', async () => {
  fireEvent.click(await show());
  expect(screen.getByLabelText(/^Late Fee \(\$\)/)).toHaveValue('1015.00');
  type(/^Late Fee \(\$\)/, '15');
  type(/^Grace Period/, '10');
  type(/^First Reminder/, '20');
  fireEvent.click(button('Save Late Fees'));
  const body = { ...SAVED, auto_late_fees_enabled: true, flat_fee: '15', grace_days: 10, delinquency_notice_days: 20 };
  await waitFor(() => expect(sent('PUT')).toEqual([body]));
  expect(sent('POST')).toEqual([]);
});

it('says what the settings were, and after a save what was saved', async () => {
  const opened = () => mockApi.mock.calls.filter(([, o]) => o?.method === 'PUT').map(([, o]) => o.opened);
  await show();
  type(/^Late Fee \(\$\)/, '15');
  fireEvent.click(button('Save Late Fees'));
  await waitFor(() => expect(screen.getByLabelText(/^Late Fee \(\$\)/)).toHaveValue('15.00'));
  expect(opened()).toEqual([SAVED]);
  await waitFor(() => expect(button('Save Late Fees')).toBeEnabled());
  fireEvent.click(button('Save Late Fees'));
  await waitFor(() => expect(opened()).toHaveLength(2));
  expect(opened()[1].flat_fee).toBe('$15.00');
});

it('turns automatic fees off', async () => {
  saved = { ...SAVED, auto_late_fees_enabled: true };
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

it('does not charge a percentage as well when the city changes to a flat fee', async () => {
  saved = { ...SAVED, flat_fee: '$0.00', percent_fee: 5 };
  await show();
  type('Kind of Fee', 'flat');
  type(/^Late Fee \(\$\)/, '15');
  fireEvent.click(button('Save Late Fees'));
  await waitFor(() => expect(sent('PUT')[0]).toMatchObject({ flat_fee: '15', percent_fee: 0 }));
});

it.each([['$15.00', 5], ['$0.00', 0]])('opens on the flat fee when it is %s and the percentage is %s', async (flat_fee, percent_fee) => {
  saved = { ...SAVED, flat_fee, percent_fee };
  await show();
  expect(screen.getByLabelText('Kind of Fee')).toHaveValue('flat');
});

it('shows why the settings did not load, and no form to save over them', async () => {
  let fail = true;
  mockApi.mockImplementation(async (path) => {
    if (path !== '/api/payments/automation-settings') return {};
    if (fail) throw new Error('Database is busy');
    return SAVED;
  });
  render(<main><LateFeesPage /></main>);
  expect(screen.getByText('Loading…')).toBeInTheDocument();
  expect(await screen.findByRole('alert')).toHaveTextContent('Database is busy');
  expect(screen.queryByRole('button', { name: 'Save Late Fees' })).toBeNull();
  expect(screen.queryByText('Loading…')).toBeNull();
  fail = false;
  fireEvent.click(button('Try Again'));
  expect(await screen.findByRole('button', { name: 'Save Late Fees' })).toBeEnabled();
  expect(screen.queryByRole('alert')).toBeNull();
});

it.each([[true, 'Saved. Late fees are charged automatically.'], [false, 'Saved. Automatic late fees are off.']])('says after a save whether fees are charged automatically: %s', async (auto_late_fees_enabled, said) => {
  saved = { ...SAVED, auto_late_fees_enabled };
  render(<ToastProvider><LateFeesPage /></ToastProvider>);
  fireEvent.click(await screen.findByRole('button', { name: 'Save Late Fees' }));
  expect(await screen.findByText(said)).toBeInTheDocument();
});
