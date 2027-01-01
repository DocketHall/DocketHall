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
import PasswordDialog from '../shell/PasswordDialog.jsx';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
const mockSignOut = vi.fn();
vi.mock('../fieldWork.js', () => ({ signOutWithFieldWork: (...args) => mockSignOut(...args) }));

const me = { id: 2, username: 'sam', min_password_length: 12 };

beforeEach(() => {
  mockApi.mockReset().mockResolvedValue({ ok: true });
  mockSignOut.mockReset();
});

const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const change = (confirm) => {
  type(/^Current password/, 'old');
  type(/^New password/, 'Another-Long-Secret-7');
  type(/^Confirm new password/, confirm);
  fireEvent.click(screen.getByRole('button', { name: 'Update Password' }));
};

it('sends nothing when the new password was typed in two ways', async () => {
  render(<PasswordDialog me={me} onClose={() => {}} />);
  change('Another-Long-Secret-8');
  expect(await screen.findByRole('alert')).toHaveTextContent('New passwords do not match.');
  expect(mockApi).not.toHaveBeenCalled();
});

it('says that the password is changed, and keeps none of them on the screen', async () => {
  render(<PasswordDialog me={me} onClose={() => {}} />);
  expect(screen.getByLabelText(/^New password \(at least 12 characters\)/)).toHaveAttribute('minlength', '12');
  change('Another-Long-Secret-7');
  expect(await screen.findByText('Password updated.')).toBeInTheDocument();
  for (const label of [/^Current password/, /^New password/, /^Confirm new password/]) expect(screen.getByLabelText(label)).toHaveValue('');
  expect(screen.queryByRole('button', { name: 'Sign Out' })).toBeNull();
});

it('takes "updated" back when the next try is refused', async () => {
  render(<PasswordDialog me={me} onClose={() => {}} />);
  change('Another-Long-Secret-7');
  await screen.findByText('Password updated.');
  mockApi.mockRejectedValue(new Error('The current password is wrong.'));
  change('Another-Long-Secret-7');
  expect(await screen.findByRole('alert')).toHaveTextContent('The current password is wrong.');
  expect(screen.queryByText('Password updated.')).toBeNull();
});

it.each([['signed-out', true, false], ['failed', false, true], ['cancelled', false, false]])(
  'lets somebody with a first password sign out instead: %s', async (outcome, leaves, complains) => {
    const leave = vi.fn();
    vi.stubGlobal('location', { origin: window.location.origin, hash: '', replace: leave });
    mockSignOut.mockResolvedValue(outcome);
    render(<PasswordDialog me={me} isFirst />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign Out' }));
    await waitFor(() => expect(mockSignOut).toHaveBeenCalledWith(me));
    if (complains) expect(await screen.findByRole('alert')).toHaveTextContent('You are still signed in.');
    else if (leaves) await waitFor(() => expect(leave.mock.calls).toEqual([['/']]));
    if (!leaves) expect(leave).not.toHaveBeenCalled();
    if (!complains) expect(screen.queryByRole('alert')).toBeNull();
    vi.unstubAllGlobals();
  });
