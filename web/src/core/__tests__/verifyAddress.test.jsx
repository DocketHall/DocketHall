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
import AddressesCard from '../myAccount/AddressesCard.jsx';
import { canAsk } from '../myAccount/addressChecks.js';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import { ApiError } from '../api.js';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));

const NEVER = { state: 'none', waiting: false, until: '', reason: '', is_resident: false };
const HOME = {
  id: 7, label: 'Home', line1: '12 Oak St', line2: '', city: 'Oakridge', state: 'MN', zip_code: '55000', connection: 'owner', is_mailing: false,
  verification: NEVER,
};
const CHECKS = { enabled: true, connections: ['owner', 'renter'], must_live_there: true };
const onChange = vi.fn();
const button = (name) => screen.getByRole('button', { name });

function show(address = HOME, checks = CHECKS) {
  render(<main><AddressesCard addresses={[address]} checks={checks} onChange={onChange} /><ConfirmDialogHost /></main>);
}

beforeEach(() => { mockApi.mockReset(); onChange.mockReset(); });

it('sends proof of an address to the city', async () => {
  show();
  fireEvent.click(button('Verify Home'));
  expect(screen.getByRole('heading', { name: 'Verify Home' })).toHaveFocus();
  fireEvent.change(screen.getByLabelText(/^What shows/), { target: { value: 'lease' } });
  const file = new File(['%PDF-'], 'lease.pdf', { type: 'application/pdf' });
  fireEvent.change(screen.getByLabelText(/^File/), { target: { files: [file] } });
  fireEvent.click(screen.getByLabelText(/^I live at this address/));
  const after = [{ ...HOME, verification: { ...NEVER, waiting: true } }];
  mockApi.mockResolvedValue({ addresses: after });
  // jsdom counts a file set this way as missing, so the button would not send the form.
  fireEvent.submit(button('Send to the City').closest('form'));
  await waitFor(() => expect(onChange).toHaveBeenCalledWith(after));
  const [path, { method, body }] = mockApi.mock.calls[0];
  expect([method, path]).toEqual(['POST', '/api/my-account/addresses/7/verification']);
  expect(Object.fromEntries(body)).toEqual({ proof_kind: 'lease', lives_there: 'true', in_person: 'false', file });
});

it('asks for no file when proof is shown at City Hall, and keeps the form when it is refused', async () => {
  show();
  fireEvent.click(button('Verify Home'));
  fireEvent.change(screen.getByLabelText(/^What shows/), { target: { value: 'photo_id' } });
  fireEvent.click(screen.getByLabelText(/^I will show it at City Hall/));
  expect(screen.queryByLabelText(/^File/)).not.toBeInTheDocument();
  fireEvent.click(screen.getByLabelText(/^I live at this address/));
  mockApi.mockRejectedValue(new ApiError('The city already has your request for this address', 409));
  fireEvent.click(button('Send to the City'));
  expect(await screen.findByText(/already has your request/)).toBeInTheDocument();
  expect(screen.getByLabelText(/^What shows/)).toHaveValue('photo_id');
  expect(onChange).not.toHaveBeenCalled();
});

it('says the limit for a file that is too big, without sending it', async () => {
  show();
  fireEvent.click(button('Verify Home'));
  fireEvent.change(screen.getByLabelText(/^What shows/), { target: { value: 'lease' } });
  const file = new File(['%PDF-'], 'lease.pdf', { type: 'application/pdf' });
  Object.defineProperty(file, 'size', { value: 8 * 1024 * 1024 + 1 });
  fireEvent.change(screen.getByLabelText(/^File/), { target: { files: [file] } });
  fireEvent.submit(button('Send to the City').closest('form'));
  expect(await screen.findByText(/The file must be 8 MB or smaller/)).toBeInTheDocument();
  expect(mockApi).not.toHaveBeenCalled();
});

it('withdraws a request after asking', async () => {
  show({ ...HOME, verification: { ...NEVER, waiting: true } });
  expect(screen.getByText(/The city is checking this address/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Verify Home' })).not.toBeInTheDocument();
  fireEvent.click(button('Withdraw the request for Home'));
  mockApi.mockResolvedValue({ addresses: [HOME] });
  fireEvent.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Withdraw request' }));
  await waitFor(() => expect(onChange).toHaveBeenCalledWith([HOME]));
});

it.each([
  [{ state: 'verified', until: '2030-03-05', is_resident: true }, /^Verified until .*2030\.$/],
  [{ state: 'verified', until: '2030-03-05' }, /does not count it for services/],
  [{ state: 'declined', reason: 'The bill is old' }, /could not verify this address: The bill is old/],
  [{ state: 'ended', reason: 'Moved' }, /no longer counts this address as verified: Moved/],
  [{ state: 'expired', until: '2025-03-05' }, /Verification ended on/],
])('says where an address stands: %o', (verification, said) => {
  show({ ...HOME, verification: { ...NEVER, ...verification } });
  expect(screen.getByText(said)).toBeInTheDocument();
});

it.each([
  { state: 'declined', reason: 'The bill is old' },
  { state: 'ended', reason: 'The bill is old' },
])('does not repeat an old reason while a new request waits: %o', (verification) => {
  show({ ...HOME, verification: { ...NEVER, ...verification, waiting: true } });
  expect(screen.getByText(/The city is checking this address/)).toBeInTheDocument();
  expect(screen.queryByText(/The bill is old/)).not.toBeInTheDocument();
});

it('offers verification only where the city does it, and renewal only near the end', () => {
  const now = new Date('2030-01-10T12:00:00');
  const verified = (until) => ({ ...HOME, verification: { ...NEVER, state: 'verified', until } });
  expect(canAsk(HOME, CHECKS, now)).toBe(true);
  expect(canAsk(HOME, { ...CHECKS, enabled: false }, now)).toBe(false);
  expect(canAsk(HOME, null, now)).toBe(false);
  expect(canAsk({ ...HOME, connection: 'business' }, CHECKS, now)).toBe(false);
  expect(canAsk(verified('2030-02-10'), CHECKS, now)).toBe(true);
  expect(canAsk(verified('2031-01-10'), CHECKS, now)).toBe(false);
});
