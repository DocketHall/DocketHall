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
import ResidentAddressesPage from '../ResidentAddressesPage.jsx';

const mockApi = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));

const REQUEST = {
  id: 4, name: 'Pat Lee', email: 'pat@example.com', phone: '', address: '12 Oak St, Oakridge, MN 55000', connection: 'renter', lives_there: true,
  proof_kind: 'lease', has_file: true, file_name: 'lease.pdf', requested_on: '2030-01-10', hints: ['Property record at this address.'],
  decided_by: '', decided_on: '', expires_on: '',
};
const PERSON = { ...REQUEST, decided_by: 'clerk', decided_on: '2030-01-11', expires_on: '2031-01-11' };
const RULES = { enabled: false, connections: ['owner', 'renter'], must_live_there: true, owner_years: 3, renter_years: 1 };
let requests;
const button = (name) => screen.getByRole('button', { name });
const writes = () => mockApi.mock.calls.filter(([, o]) => o?.method).map(([path, o]) => [o.method, path, JSON.parse(o.body)]);
const show = (tab, props = {}) => render(<main><ResidentAddressesPage canVerifyAddresses canManageSettings {...props} /></main>, { at: `/app/resident-addresses/${tab || ''}` });

beforeEach(() => {
  window.history.replaceState(null, '', '/app/resident-addresses');
  requests = [REQUEST];
  mockApi.mockReset();
  mockApi.mockImplementation(async (path, options) => {
    if (options?.method === 'PUT') return JSON.parse(options.body);
    if (options?.method) { requests = []; return path.endsWith('/approve') ? { expires_on: '2031-01-11' } : {}; }
    if (path.startsWith('/api/residency/requests')) return { requests };
    if (path.startsWith('/api/residency/verified')) return { people: [PERSON] };
    return RULES;
  });
});

it('shows the days that the server worked out for the city', async () => {
  show('requests');
  expect(await screen.findByText(/^Asked 10 Jan 2030/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('tab', { name: 'Verified' }));
  expect(await screen.findByText(/seen by clerk on 11 Jan 2030/)).toBeInTheDocument();
});

it('approves an address with the proof that staff saw', async () => {
  show('requests');
  expect(await screen.findByText('Property record at this address.')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: /Download the proof/ })).toHaveAttribute('href', '/api/residency/requests/4/proof');
  fireEvent.change(screen.getByLabelText(/^Proof you saw/), { target: { value: 'photo_id' } });
  fireEvent.click(button('Approve Pat Lee'));
  expect(await screen.findByText('Nobody is waiting for an answer.')).toBeInTheDocument();
  expect(writes()).toEqual([['POST', '/api/residency/requests/4/approve', { proof_kind: 'photo_id' }]]);
  await waitFor(() => expect(screen.getByRole('heading', { name: 'Addresses to check' })).toHaveFocus());
});

it('declines an address with a reason', async () => {
  show('requests');
  fireEvent.click(await screen.findByRole('button', { name: 'Decline Pat Lee' }));
  fireEvent.change(screen.getByLabelText(/^Reason/), { target: { value: 'The lease has ended' } });
  fireEvent.click(button('Decline'));
  await waitFor(() => expect(writes()).toEqual([['POST', '/api/residency/requests/4/decline', { reason: 'The lease has ended' }]]));
});

it('ends an approval with a reason', async () => {
  show('verified');
  fireEvent.click(await screen.findByRole('button', { name: 'End the verification of Pat Lee' }));
  fireEvent.change(screen.getByLabelText(/^Reason/), { target: { value: 'Moved away' } });
  fireEvent.click(button('End verification'));
  await waitFor(() => expect(writes()).toEqual([['POST', '/api/residency/verified/4/end', { reason: 'Moved away' }]]));
});

it('saves who counts as a resident', async () => {
  show('rules');
  fireEvent.click(await screen.findByLabelText('Residents can ask to have an address verified'));
  fireEvent.click(screen.getByLabelText('People who rent it'));
  fireEvent.change(screen.getByLabelText(/for owners/), { target: { value: '5' } });
  fireEvent.click(button('Save Rules'));
  await waitFor(() => expect(writes()).toEqual([['PUT', '/api/residency/settings', { ...RULES, enabled: true, connections: ['owner'], owner_years: 5 }]]));
});

it.each([
  ['requests', 'Decline Pat Lee', 'Decline'],
  ['verified', 'End the verification of Pat Lee', 'End verification'],
])('keeps the reason when it was refused (%s)', async (tab, open, send) => {
  show(tab);
  fireEvent.click(await screen.findByRole('button', { name: open }));
  fireEvent.change(screen.getByLabelText(/^Reason/), { target: { value: 'The lease has ended' } });
  mockApi.mockRejectedValueOnce(new Error('Somebody has already decided'));
  fireEvent.click(button(send));
  expect(await screen.findByRole('alert')).toHaveTextContent('Somebody has already decided');
  expect(screen.getByLabelText(/^Reason/)).toHaveValue('The lease has ended');
});

it('keeps the rules as chosen when they are refused, or name nobody', async () => {
  show('rules');
  fireEvent.click(await screen.findByLabelText('People who rent it'));
  mockApi.mockRejectedValueOnce(new Error('Not now'));
  fireEvent.click(button('Save Rules'));
  expect(await screen.findByRole('alert')).toHaveTextContent('Not now');
  expect(screen.getByLabelText('People who rent it')).not.toBeChecked();
  fireEvent.click(screen.getByLabelText('People who own it'));
  fireEvent.click(button('Save Rules'));
  expect(await screen.findByText(/Choose at least one group/)).toBeInTheDocument();
  expect(writes()).toHaveLength(1);
});

it('shows each person the tabs they may use', async () => {
  const { unmount } = show('', { canManageSettings: false });
  await screen.findByText('Pat Lee');
  expect(within(screen.getByRole('tablist')).getAllByRole('tab').map((t) => t.textContent)).toEqual(['To Check', 'Verified']);
  unmount();
  window.history.replaceState(null, '', '/app/resident-addresses');
  show('', { canVerifyAddresses: false });
  expect(await screen.findByRole('heading', { name: 'Rules' })).toBeInTheDocument();
  expect(screen.getAllByRole('tab')).toHaveLength(1);
});
