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
import axe from 'axe-core';
import { fireEvent, render, renderHook, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import MyAccountPage from '../MyAccountPage.jsx';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { ApiError } from '../api.js';
import { useApi } from '../useApi.js';
import { itHasAnAddress } from '../../test/editAddress.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const HOME = { id: 7, label: 'Home', line1: '12 Oak St', line2: '', city: 'Oakridge', state: 'MN', zip_code: '55000', connection: 'owner', is_mailing: true };
const CABIN = { ...HOME, id: 8, label: 'Lake cabin', line1: '4 Shore Rd', connection: 'other', is_mailing: false };
let answers;

function open(addresses, user = {}) {
  mockApi.mockImplementation((path, options) => (path === '/api/my-account/summary'
    ? Promise.resolve({
      user: { id: 1, username: 'pat', role: 'applicant', email: 'pat@example.com', phone: '', ...user, addresses },
      enabled_modules: [], counts: {}, bills: [], subscriptions: [],
    })
    : answers(path, options)));
  render(<main><MyAccountPage onNavigate={vi.fn()} /><ConfirmDialogHost /></main>);
  return screen.findByRole('heading', { name: 'My addresses' });
}
const button = (name) => screen.getByRole('button', { name });
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const writes = () => mockApi.mock.calls.filter(([, o]) => o?.method).map(([path, o]) => [o.method, path, o.body && JSON.parse(o.body)]);

beforeEach(() => {
  mockApi.mockReset();
  answers = vi.fn();
  window.history.replaceState(null, '', '/app/my-account');
});

it('adds an address, tells the rest of the app, and returns to the button', async () => {
  await open([]);
  renderHook(() => useApi('/api/me'));
  const asked = () => answers.mock.calls.filter(([path]) => path === '/api/me').length;
  const before = asked();
  type('Phone (optional)', '651-555-0142');
  button('Add an address').focus();
  fireEvent.click(button('Add an address'));
  expect(screen.getByRole('heading', { name: 'Add an address' })).toHaveFocus();
  type(/^Name for this address/, ' Home ');
  type(/^Your connection to it/, 'owner');
  type(/^Street address/, '12 Oak St');
  type(/^City/, 'Oakridge');
  type(/^State/, 'MN');
  type(/^ZIP code/, '55000');
  fireEvent.click(screen.getByLabelText(/^This is my mailing address/));
  answers.mockResolvedValue({ addresses: [HOME] });
  fireEvent.click(button('Save Address'));

  expect(await screen.findByText('12 Oak St, Oakridge, MN 55000')).toBeInTheDocument();
  const { id: _, ...sent } = HOME;
  expect(writes()).toEqual([['POST', '/api/my-account/addresses', sent]]);
  await waitFor(() => expect(asked()).toBe(before + 1));
  await waitFor(() => expect(button('Add an address')).toHaveFocus());
  expect(screen.getByLabelText('Phone (optional)')).toHaveValue('651-555-0142');
});

it('changes an address and says which field was refused', async () => {
  await open([HOME, CABIN]);
  button('Edit Lake cabin').focus();
  fireEvent.click(button('Edit Lake cabin'));
  expect(screen.getByRole('heading', { name: 'Change Lake cabin' })).toHaveFocus();
  type(/^ZIP code/, '5');
  answers.mockRejectedValueOnce(new ApiError('x', 422, [{ loc: ['body', 'zip_code'], msg: 'Value error, Enter a ZIP code' }]));
  fireEvent.click(button('Save Address'));
  await waitFor(() => expect(screen.getByLabelText(/^ZIP code/)).toHaveFocus());
  expect(screen.getByLabelText(/^ZIP code/)).toHaveAttribute('aria-invalid', 'true');

  type(/^ZIP code/, '54000');
  answers.mockResolvedValue({ addresses: [HOME, { ...CABIN, zip_code: '54000' }] });
  fireEvent.click(button('Save Address'));
  expect(await screen.findByText('4 Shore Rd, Oakridge, MN 54000')).toBeInTheDocument();
  expect(writes().at(-1).slice(0, 2)).toEqual(['PUT', '/api/my-account/addresses/8']);
  await waitFor(() => expect(button('Edit Lake cabin')).toHaveFocus());
});

it('asks before it deletes, and keeps focus on the page', async () => {
  const heading = await open([HOME, CABIN]);
  button('Delete Home').focus();
  fireEvent.click(button('Delete Home'));
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Cancel' }));
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
  expect(writes()).toEqual([]);

  button('Delete Home').focus();
  fireEvent.click(button('Delete Home'));
  answers.mockResolvedValue({ addresses: [CABIN] });
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Delete' }));
  await waitFor(() => expect(screen.queryByText('Home')).toBeNull());
  expect(writes()).toEqual([['DELETE', '/api/my-account/addresses/7', undefined]]);
  await waitFor(() => expect(heading).toHaveFocus());
});

it('says that nobody checked the addresses, and never calls one verified', async () => {
  const card = (await open([HOME])).closest('.card');
  expect(card).toHaveTextContent('They do not give you access to bills, permits or other records. The city has not checked them.');
  expect(card).not.toHaveTextContent(/verified/i);
});

it('stops offering another address at the limit', async () => {
  await open(Array.from({ length: 10 }, (_, n) => ({ ...CABIN, id: n + 1, label: `Rental ${n}` })));
  expect(screen.queryByRole('button', { name: 'Add an address' })).toBeNull();
  expect(screen.getByText(/You can save up to 10 addresses/)).toBeInTheDocument();
});

it('saves the phone number, and does not ask for a preference that nothing uses', async () => {
  await open([]);
  expect(screen.queryByLabelText(/Best way to reach you/)).toBeNull();
  type('Phone (optional)', ' 651-555-0142 ');
  answers.mockResolvedValue({});
  fireEvent.click(button('Save Profile'));
  await waitFor(() => expect(writes()).toEqual([['PUT', '/api/my-account/profile', { phone: '651-555-0142' }]]));
});

it('passes axe-core with the list and with the form open', async () => {
  await open([HOME]);
  const check = async () => (await axe.run(document.body, { rules: { 'color-contrast': { enabled: false } } })).violations.map((v) => v.id);
  expect(await check()).toEqual([]);
  fireEvent.click(button('Add an address'));
  expect(await check()).toEqual([]);
});

itHasAnAddress({
  base: '/app/my-account', edit: 'address-7', show: () => open([HOME, CABIN]), form: /^Street/,
  press: () => fireEvent.click(button('Edit Home')),
});
