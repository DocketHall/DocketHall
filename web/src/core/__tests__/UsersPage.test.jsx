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
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../test/api.js';
import UsersPage from '../UsersPage.jsx';

const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (...args) => mockApi(...args) }));
vi.mock('../ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../toast.jsx', () => ({ useToast: () => mockToast }));

const serve = (routes) => serveApi(mockApi, routes);
const calls = (method, path) => apiCalls(mockApi, method, path);
const sentBody = (method, path) => sentBodies(mockApi, method, path).at(-1);

beforeEach(() => {
  mockApi.mockReset();
  mockConfirm.mockReset().mockResolvedValue(true);
  mockToast.mockReset();
  window.history.replaceState(null, '', '/app');
});

describe('UsersPage', () => {
  const me = { id: 1, username: 'admin', role: 'admin' };
  const people = [
    { id: 1, username: 'admin', email: 'a@x.gov', role: 'admin', is_active: true, permissions: [], totp_enabled: false },
    { id: 2, username: 'clerk', email: 'c@x.gov', role: 'non_admin_staff', is_active: true, permissions: [], totp_enabled: false },
  ];

  it('asks before resetting a password and reports a failure', async () => {
    serve({ '/api/users': people, 'POST /api/users/2/reset-password': new Error('Not allowed') });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    const reset = async () => {
      fireEvent.click(await screen.findByRole('button', { name: 'Actions for clerk' }));
      fireEvent.click(screen.getByRole('menuitem', { name: 'Reset Password' }));
    };
    mockConfirm.mockResolvedValueOnce(false);
    await reset();
    await waitFor(() => expect(mockConfirm).toHaveBeenCalledTimes(1));
    expect(calls('POST', '/api/users/2/reset-password')).toHaveLength(0);
    await reset();
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(expect.stringContaining('Not allowed'), 'error'));
  });

  it('shows a failed load with a way to retry', async () => {
    serve({ '/api/users': new Error('Server unavailable') });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    expect(await screen.findByText(/Server unavailable/)).toBeInTheDocument();
    serve({ '/api/users': people });
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(await screen.findByRole('button', { name: 'Actions for clerk' })).toBeInTheDocument();
  });

  it('lets an administrator turn on two-factor sign-in', async () => {
    serve({ '/api/users': people, 'POST /api/auth/totp/setup': { secret: 'ABC234', qr_svg: '<svg/>' } });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    fireEvent.click(screen.getByRole('tab', { name: /Two-Factor/ }));
    const start = screen.getByRole('button', { name: /Set Up Two-Factor/ });
    await waitFor(() => expect(start).toBeEnabled());
    fireEvent.click(start);
    expect(await screen.findByText('ABC234')).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'pw' } });
    fireEvent.change(screen.getByLabelText(/^6-digit code/), { target: { value: '123456' } });
    fireEvent.click(screen.getByRole('button', { name: /Turn On/ }));
    await waitFor(() => expect(calls('POST', '/api/auth/totp/enable')).toHaveLength(1));
    expect(sentBody('POST', '/api/auth/totp/enable')).toEqual({ password: 'pw', code: '123456' });
  });
});

describe('adding a user', () => {
  beforeEach(() => {
    mockApi.mockReset();
  });

  it('lists users and creates a new staff user', async () => {
    let users = [
      { id: 1, username: 'admin', email: 'admin@city.gov', role: 'admin', is_active: true, permissions: [] },
    ];

    mockApi.mockImplementation(async (path, opts) => {
      if (path === '/api/users' && !opts?.method) return users;
      if (path === '/api/users' && opts?.method === 'POST') {
        const body = JSON.parse(opts.body);
        const created = { id: 2, ...body, is_active: true, permissions: [] };
        users = [...users, created];
        return created;
      }
      return {};
    });

    render(<UsersPage me={{ id: 1, username: 'admin', role: 'admin' }} permissionsCatalog={[]} />);

    await waitFor(() => {
      expect(screen.getByText('admin')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('tab', { name: /\+ Add User/i }));
    fireEvent.change(screen.getByLabelText(/^Email/i), { target: { value: 'newclerk@city.gov' } });
    fireEvent.change(screen.getByLabelText(/^First Name/i), { target: { value: 'New' } });
    fireEvent.change(screen.getByLabelText(/^Last Name/i), { target: { value: 'Clerk' } });
    fireEvent.click(screen.getByRole('button', { name: /Create User/i }));

    await waitFor(() => {
      expect(mockApi).toHaveBeenCalledWith(
        '/api/users',
        expect.objectContaining({
          method: 'POST',
          body: expect.stringContaining('"email":"newclerk@city.gov"'),
        }),
      );
    });
  });
});
