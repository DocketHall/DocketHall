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
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import AuthModal from '../AuthModal.jsx';

beforeEach(() => {
  globalThis.fetch = vi.fn(() => Promise.resolve({ ok: true, status: 200, json: async () => ({}) }));
});
afterEach(() => vi.restoreAllMocks());

const click = (name) => fireEvent.click(screen.getByRole('button', { name }));

it('carries the email typed for sign-in to the forgot-password and create-account steps', () => {
  render(<AuthModal open nextUrl="/app" reason="" onClose={() => {}} />);
  fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'pat@example.com' } });

  click('Forgot password?');
  expect(screen.getByLabelText(/^Username or Email Address/)).toHaveValue('pat@example.com');

  click('Back to Sign In');
  expect(screen.getByLabelText(/^Email or Username/)).toHaveValue('pat@example.com');

  click('New here? Create an account');
  expect(screen.getByLabelText(/^Email Address/)).toHaveValue('pat@example.com');
});

it('does not put a username in the email box', () => {
  render(<AuthModal open nextUrl="/app" reason="" onClose={() => {}} />);
  fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'pat' } });
  click('New here? Create an account');
  expect(screen.getByLabelText(/^Email Address/)).toHaveValue('');
});

it('asks for a name when creating an account, and sends it', async () => {
  globalThis.fetch.mockImplementation(async (path) => (path === '/api/register'
    ? { ok: false, status: 422, json: async () => ({ detail: [{ loc: ['body', 'first_name'], msg: 'Value error, Enter your name' }] }) }
    : { ok: true, status: 200, json: async () => ({}) }));
  render(<AuthModal open initialRegister nextUrl="/app" reason="" onClose={() => {}} />);
  expect(screen.getByLabelText(/^First Name/)).toBeRequired();
  expect(screen.getByLabelText(/^Last Name/)).not.toBeRequired();
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  fill(/^First Name/, ' Pat ');
  fill(/^Last Name/, 'Lee');
  fill(/^Email Address/, 'pat@example.com');
  fill(/^Password/, 'A-long-password-1');
  click('Create Account');

  // The field's label is added in an effect that runs after the message appears.
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('First Name: Enter your name'));
  expect(screen.getByLabelText(/^First Name/)).toHaveAttribute('aria-invalid', 'true');
  const [, sent] = globalThis.fetch.mock.calls.find(([path]) => path === '/api/register');
  expect(JSON.parse(sent.body)).toEqual({ first_name: 'Pat', last_name: 'Lee', email: 'pat@example.com', password: 'A-long-password-1' });
});
