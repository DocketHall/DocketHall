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
  render(<AuthModal nextUrl="/app" reason="" onClose={() => {}} />);
  fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'pat@example.com' } });

  click('Forgot password?');
  expect(screen.getByLabelText(/^Username or Email Address/)).toHaveValue('pat@example.com');

  click('Back to Sign In');
  expect(screen.getByLabelText(/^Email or Username/)).toHaveValue('pat@example.com');

  click('New here? Create an account');
  expect(screen.getByLabelText(/^Email Address/)).toHaveValue('pat@example.com');
});

const withResetLink = (check) => {
  globalThis.fetch.mockImplementation(async (path) => (path === '/api/password-reset/check'
    ? check()
    : { ok: true, status: 200, json: async () => ({}) }));
  render(<AuthModal initialResetToken="abc" nextUrl="/app" reason="" onClose={() => {}} />);
};
const answer = (problem, more = {}) => async () => ({ ok: true, status: 200, json: async () => ({ problem, ...more }) });

it('says that a used link was used before anyone types a password, and offers a new one', async () => {
  withResetLink(answer('This password reset link has already been used.'));
  expect(screen.queryByLabelText(/^New Password/)).toBeNull();
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('This password reset link has already been used. Ask for a new one below.'));
  await waitFor(() => expect(screen.getByLabelText(/^Username or Email Address/)).toHaveFocus());
  expect(screen.queryByLabelText(/^New Password/)).toBeNull();
  const [, sent] = globalThis.fetch.mock.calls.find(([path]) => path === '/api/password-reset/check');
  expect(JSON.parse(sent.body)).toEqual({ token: 'abc' });
});

it.each([
  ['works', answer('')],
  ['cannot be checked', async () => { throw new TypeError('offline'); }],
  ['is checked too often', async () => ({ ok: false, status: 429, json: async () => ({}) })],
])('asks for a new password when the link %s', async (_, check) => {
  withResetLink(check);
  expect(await screen.findByRole('button', { name: 'Save New Password' })).toBeInTheDocument();
  expect(screen.queryByRole('alert')).toBeNull();
});

it('does not put a username in the email box', () => {
  render(<AuthModal nextUrl="/app" reason="" onClose={() => {}} />);
  fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'pat' } });
  click('New here? Create an account');
  expect(screen.getByLabelText(/^Email Address/)).toHaveValue('');
});

it('asks for a name when creating an account, and sends it', async () => {
  globalThis.fetch.mockImplementation(async (path) => (path === '/api/register'
    ? { ok: false, status: 422, json: async () => ({ detail: [{ loc: ['body', 'first_name'], msg: 'Value error, Enter your name' }] }) }
    : { ok: true, status: 200, json: async () => ({}) }));
  render(<AuthModal initialRegister nextUrl="/app" reason="" onClose={() => {}} />);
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

it('says beside the email box that an address is not valid', async () => {
  globalThis.fetch.mockImplementation(async (path) => (path === '/api/register'
    ? { ok: false, status: 422, json: async () => ({ detail: [{ type: 'value_error', loc: ['body', 'email'], msg: 'Value error, Please enter a valid email address' }] }) }
    : { ok: true, status: 200, json: async () => ({}) }));
  render(<AuthModal initialRegister nextUrl="/app" reason="" onClose={() => {}} />);
  for (const [label, value] of [[/^First Name/, 'Pat'], [/^Email Address/, 'pat@city'], [/^Password/, 'A-long-password-1']]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } });
  }
  click('Create Account');
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('Email Address: Please enter a valid email address'));
  expect(screen.getByLabelText(/^Email Address/)).toHaveAttribute('aria-invalid', 'true');
});

it('says how long the password must be for the account that the link is for', async () => {
  withResetLink(answer('', { min_length: 12 }));
  expect(await screen.findByLabelText(/^New Password \(at least 12 characters\)/)).toHaveAttribute('minlength', '12');
  expect(screen.getByLabelText(/^Confirm New Password/)).toHaveAttribute('minlength', '12');
});

it('signs in with the new password once it is saved, under the name the link was for', async () => {
  const replies = { '/api/password-reset/check': { problem: '' }, '/api/password-reset/confirm': { username: 'pat' } };
  globalThis.fetch.mockImplementation(async (path) => ({ ok: true, status: 200, json: async () => replies[path] ?? {} }));
  render(<AuthModal initialResetToken="abc" nextUrl="/app" reason="" onClose={() => {}} />);
  const fill = (label, value) => fireEvent.change(screen.getByLabelText(label), { target: { value } });
  await screen.findByLabelText(/^New Password/);
  fill(/^New Password/, 'A-long-password-1');
  fill(/^Confirm New Password/, 'A-long-password-2');
  click('Save New Password');
  expect(await screen.findByText(/Passwords do not match/)).toBeInTheDocument();
  expect(screen.getByLabelText(/^New Password/)).toHaveValue('A-long-password-1');
  fill(/^Confirm New Password/, 'A-long-password-1');
  click('Save New Password');
  expect(await screen.findByText(/You can now sign in with your new password/)).toBeInTheDocument();
  await waitFor(() => expect(screen.getByLabelText(/^Email or Username/)).toHaveValue('pat'));
  expect(screen.getByLabelText(/^Password/)).toHaveValue('');
  const [, sent] = globalThis.fetch.mock.calls.find(([path]) => path === '/api/password-reset/confirm');
  expect(JSON.parse(sent.body)).toEqual({ token: 'abc', new_password: 'A-long-password-1' });
});

it('asks for the authenticator code when the account has one, and keeps what was typed', async () => {
  globalThis.fetch.mockImplementation(async (path) => (path === '/api/login'
    ? new Response(JSON.stringify({ detail: 'Code, please' }), { status: 401, headers: { 'X-TOTP-Required': 'true' } })
    : { ok: true, status: 200, json: async () => ({}) }));
  render(<AuthModal nextUrl="/app" reason="" onClose={() => {}} />);
  fireEvent.change(screen.getByLabelText(/^Email or Username/), { target: { value: 'pat' } });
  fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'secret' } });
  click('Sign In');
  await waitFor(() => expect(screen.getByLabelText(/^Authenticator Code/)).toHaveFocus());
  expect(screen.getByLabelText(/^Password/)).toHaveValue('secret');
  expect(screen.queryByRole('alert')).toBeNull();
});
