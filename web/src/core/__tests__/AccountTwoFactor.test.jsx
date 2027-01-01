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
import { serveApi } from '../../test/api.js';
import TwoFactorCard from '../myAccount/TwoFactorCard.jsx';

const mockApi = vi.fn();
const mockToast = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../toast.jsx', () => ({ useToast: () => mockToast }));

const SETUP = 'POST /api/auth/totp/setup';
const ENABLE = 'POST /api/auth/totp/enable';
const onChanged = vi.fn(async () => {});

beforeEach(() => {
  mockApi.mockReset();
  mockToast.mockReset();
  onChanged.mockClear();
});

const show = (routes, props) => {
  serveApi(mockApi, routes);
  render(<TwoFactorCard enabled={false} loaded onChanged={onChanged} {...props} />);
};
const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });

it('is turned on with the password and a code, after the key was shown', async () => {
  show({ [SETUP]: { secret: 'ABCD EFGH', qr_svg: '<svg/>' }, [ENABLE]: { totp_enabled: true } });
  expect(screen.getByText('Off')).toBeInTheDocument();
  expect(screen.queryByLabelText(/^Password/)).toBeNull();
  press('Set Up Two-Factor Sign-In');
  expect(await screen.findByText('ABCD EFGH')).toBeInTheDocument();
  expect(screen.getByRole('img', { name: /^QR code/ })).toHaveAttribute('src', 'data:image/svg+xml;utf8,%3Csvg%2F%3E');
  type(/^Password/, 'secret');
  type(/^6-digit code/, ' 123456 ');
  press('Turn On Two-Factor Sign-In');
  await waitFor(() => expect(mockToast.mock.calls).toEqual([['Two-factor sign-in is on. Other sessions were signed out.', 'ok']]));
  const [, { body, skipAuthRedirect }] = mockApi.mock.calls.at(-1);
  expect(JSON.parse(body)).toEqual({ password: 'secret', code: '123456' });
  expect(skipAuthRedirect).toBe(true); // a wrong password is no reason to leave the page
  expect(onChanged).toHaveBeenCalledTimes(1);
  await waitFor(() => expect(screen.queryByText('ABCD EFGH')).toBeNull());
});

it('shows the key alone when there is no picture of it', async () => {
  show({ [SETUP]: { secret: 'ABCD EFGH', qr_svg: '' } });
  press('Set Up Two-Factor Sign-In');
  expect(await screen.findByText('ABCD EFGH')).toBeInTheDocument();
  expect(screen.queryByRole('img')).toBeNull();
});

it('says why it could not be started, and can be tried again', async () => {
  let refuse = true;
  show({ [SETUP]: () => { if (refuse) throw new Error('Try later'); return { secret: 'ABCD EFGH', qr_svg: '' }; } });
  press('Set Up Two-Factor Sign-In');
  expect(await screen.findByRole('alert')).toHaveTextContent('Try later');
  refuse = false;
  await waitFor(() => expect(screen.getByRole('button', { name: 'Set Up Two-Factor Sign-In' })).not.toHaveAttribute('aria-disabled', 'true'));
  press('Set Up Two-Factor Sign-In');
  expect(await screen.findByText('ABCD EFGH')).toBeInTheDocument();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('stays off, with the key still there, when the code is wrong', async () => {
  show({ [SETUP]: { secret: 'ABCD EFGH', qr_svg: '' }, [ENABLE]: () => { throw new Error('Wrong code'); } });
  press('Set Up Two-Factor Sign-In');
  await screen.findByText('ABCD EFGH');
  type(/^Password/, 'secret');
  type(/^6-digit code/, '000000');
  press('Turn On Two-Factor Sign-In');
  expect(await screen.findByRole('alert')).toHaveTextContent('Wrong code');
  expect(screen.getByText('ABCD EFGH')).toBeInTheDocument();
  expect(onChanged).not.toHaveBeenCalled();
});

it('starts nothing before it is known whether it is on', () => {
  show({}, { loaded: false });
  press('Set Up Two-Factor Sign-In');
  expect(mockApi).not.toHaveBeenCalled();
  expect(screen.queryByText('Off')).toBeNull();
});

it('is turned off only with the password and a code', async () => {
  show({ 'POST /api/auth/totp/disable': { totp_enabled: false } }, { enabled: true });
  expect(screen.getByText('On')).toBeInTheDocument();
  expect(screen.getByLabelText(/^Password/)).toBeRequired();
  expect(screen.getByLabelText(/^6-digit code/)).toBeRequired();
  type(/^Password/, 'secret');
  type(/^6-digit code/, '123456');
  press('Turn Off Two-Factor Sign-In');
  await waitFor(() => expect(mockToast.mock.calls).toEqual([['Two-factor sign-in is off.', 'ok']]));
});
