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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import AuthModal from '../AuthModal.jsx';
import { DemoSignIn } from '../AuthOtherSignIns.jsx';

let answers;
const leave = vi.fn();

beforeEach(() => {
  leave.mockReset();
  answers = {};
  vi.stubGlobal('fetch', vi.fn(async (path) => {
    const { status = 200, body = {} } = answers[path] ?? {};
    return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
  }));
  vi.stubGlobal('location', { origin: window.location.origin, hash: '', replace: leave });
});
afterEach(() => vi.unstubAllGlobals());

const press = (name) => fireEvent.click(screen.getByRole('button', { name }));
const type = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
const sent = (path) => fetch.mock.calls.filter(([url]) => url === path).map(([, init]) => JSON.parse(init.body));
const open = (props) => render(<AuthModal nextUrl="/app/permits/3" onClose={() => {}} {...props} />);

it.each([['/app/permits/3', '/app/permits/3'], ['https://evil.example/app', '/app'], [undefined, '/app']])(
  'goes on to the page that was asked for, on this site only: %s', async (nextUrl, page) => {
    open({ nextUrl });
    type(/^Email or Username/, ' pat ');
    type(/^Password/, ' secret ');
    press('Sign In');
    await waitFor(() => expect(leave.mock.calls).toEqual([[page]]));
    expect(sent('/api/login')).toEqual([{ username: 'pat', password: ' secret ' }]);
  });

it('stays, and says why, when the password is wrong', async () => {
  answers['/api/login'] = { status: 401, body: { detail: 'Invalid username or password' } };
  open();
  type(/^Email or Username/, 'pat');
  type(/^Password/, 'wrong');
  press('Sign In');
  expect(await screen.findByRole('alert')).toHaveTextContent('Invalid username or password');
  expect(leave).not.toHaveBeenCalled();
});

it('signs a new resident in once the account is made', async () => {
  open({ initialRegister: true });
  expect(screen.getByLabelText(/^Password \(at least 8 characters\)/)).toHaveAttribute('minlength', '8');
  type(/^First Name/, 'Pat');
  type(/^Email Address/, 'pat@example.com');
  type(/^Password/, 'A-long-password-1');
  press('Create Account');
  await waitFor(() => expect(leave.mock.calls).toEqual([['/app/permits/3']]));
});

it('says that a reset link was sent, without saying whether there is such an account', async () => {
  answers['/api/password-reset/request'] = { body: { message: '' } };
  open();
  press('Forgot password?');
  type(/^Username or Email Address/, ' pat@example.com ');
  press('Send Reset Link');
  expect(await screen.findByText('If an active account matches, a reset link has been sent.')).toBeInTheDocument();
  expect(sent('/api/password-reset/request')).toEqual([{ identifier: 'pat@example.com' }]);
  press('Back to Sign In');
  expect(screen.queryByText(/a reset link has been sent/)).toBeNull();
  expect(leave).not.toHaveBeenCalled();
});

it('offers Microsoft only where the city has it, and only for signing in', async () => {
  answers['/api/auth/sso-providers'] = { body: { o365_enabled: true } };
  const { unmount } = open();
  expect(await screen.findByRole('link', { name: 'Sign in with Microsoft' })).toHaveAttribute('href', '/api/auth/o365/login?next=%2Fapp%2Fpermits%2F3');
  press('New here? Create an account');
  expect(screen.queryByRole('link', { name: 'Sign in with Microsoft' })).toBeNull();
  unmount();
  answers['/api/auth/sso-providers'] = { body: { o365_enabled: false } };
  open();
  await waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  expect(screen.queryByRole('link', { name: 'Sign in with Microsoft' })).toBeNull();
});

it('gives the reason, and the demo roles on a demo site, only while signing in', () => {
  open({ reason: 'Sign in to apply.', demoMode: true });
  expect(screen.getByText('Sign in to apply.')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Try as Admin' })).toBeInTheDocument();
  press('New here? Create an account');
  expect(screen.queryByText('Sign in to apply.')).toBeNull();
  expect(screen.queryByRole('button', { name: 'Try as Admin' })).toBeNull();
});

it('offers no demo role on a real site', () => {
  open();
  expect(screen.queryByRole('button', { name: /^Try as/ })).toBeNull();
});

it.each([
  ['City Clerk', 'clerk', '/app', '/app/x'], ['Inspector', 'inspector', '/app', '/app#field-inspector'], ['Council Member', 'council', '/app', '/app#council'],
  ['Resident', 'resident', '/app', '/'], ['Resident', 'resident', undefined, '/'], ['Resident', 'resident', '/app/my-permits', '/app/x'],
])('a demo %s starts where that role works', async (label, role, nextUrl, page) => {
  render(<DemoSignIn busy={false} setBusy={vi.fn()} setError={vi.fn()} setInfo={vi.fn()} nextUrl={nextUrl} safeNext="/app/x" />);
  press(`Try as ${label}`);
  await waitFor(() => expect(leave.mock.calls).toEqual([[page]]));
  expect(sent('/api/demo-login')).toEqual([{ role }]);
});

it('says why a demo sign-in failed, and does nothing while another is under way', async () => {
  answers['/api/demo-login'] = { status: 403, body: { detail: 'The demo is closed' } };
  const given = { setBusy: vi.fn(), setError: vi.fn(), setInfo: vi.fn(), safeNext: '/app' };
  const { rerender } = render(<DemoSignIn busy {...given} />);
  press('Try as Admin');
  expect(fetch).not.toHaveBeenCalled();
  rerender(<DemoSignIn busy={false} {...given} />);
  press('Try as Admin');
  await waitFor(() => expect(given.setError).toHaveBeenLastCalledWith('The demo is closed'));
  expect(given.setBusy.mock.calls).toEqual([[true], [false]]);
  expect(leave).not.toHaveBeenCalled();
});
