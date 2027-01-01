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
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiCalls, sentBodies, serveApi } from '../../../test/api.js';
import UsersPage from '../UsersPage.jsx';
import { itHasAnAddress } from '../../../test/editAddress.js';
import { refresh } from '../../../core/loaded.js';
import { pressEscape } from '../../../test/rowMenu.js';

const LIST = '/api/users?limit=500&offset=0';
const mockApi = vi.fn();
const mockConfirm = vi.fn();
const mockToast = vi.fn();
vi.mock('../../../core/api.js', async (original) => ({ ...(await original()), api: (await import('../../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../../../core/ConfirmDialog.jsx', async (original) => ({ ...(await original()), confirmAction: (...args) => mockConfirm(...args) }));
vi.mock('../../../core/toast.jsx', () => ({ useToast: () => mockToast }));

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
    serve({ [LIST]: people, 'POST /api/users/2/reset-password': new Error('Not allowed') });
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

  it('does not say that nobody matches while the list is loading', async () => {
    let finish;
    serve({ [LIST]: () => new Promise((resolve) => { finish = resolve; }) });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    expect(screen.getByText('Loading…')).toBeInTheDocument();
    expect(screen.queryByText('No users match your search or filter.')).not.toBeInTheDocument();
    finish([]);
    expect(await screen.findByText('No users match your search or filter.')).toBeInTheDocument();
  });

  it('shows a failed load with a way to retry', async () => {
    serve({ [LIST]: new Error('Server unavailable') });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    expect(await screen.findByText(/Server unavailable/)).toBeInTheDocument();
    serve({ [LIST]: people });
    fireEvent.click(screen.getByRole('button', { name: 'Try Again' }));
    expect(await screen.findByRole('button', { name: 'Actions for clerk' })).toBeInTheDocument();
  });

  it('lets an administrator turn on two-factor sign-in', async () => {
    serve({ [LIST]: people, 'POST /api/auth/totp/setup': { secret: 'ABC234', qr_svg: '<svg/>' } });
    render(<UsersPage me={me} permissionsCatalog={[]} />);
    fireEvent.click(screen.getByRole('tab', { name: /Two-Factor/ }));
    const start = screen.getByRole('button', { name: /Set Up Two-Factor/ });
    await waitFor(() => expect(start).not.toHaveAttribute('aria-disabled'));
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
      if (path === LIST && !opts?.method) return users;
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

const catalog = [
  { key: 'permits.review', label: 'Review permits', module: 'permits', module_name: 'City Permitting' },
  { key: 'permits.manage', label: 'Manage permits', module: 'permits', module_name: 'City Permitting' },
  { key: 'records.manage', label: 'Manage records requests', module: 'records' },
  { key: 'tree_care.view', label: 'View tree care', module: 'tree_care', module_name: 'Tree Care' },
];
const admin = { id: 1, username: 'admin', role: 'admin' };
const person = (over) => ({
  id: 2, username: 'pat@oakridge.example', email: 'pat@oakridge.example', first_name: 'Pat', last_name: 'Reed', title: 'Clerk',
  role: 'non_admin_staff', is_active: true, email_verified: true, permissions: [], totp_enabled: false, last_login_at: null, ...over,
});
const adminRow = person({ id: 1, username: 'admin', email: 'admin@oakridge.example', first_name: '', last_name: '', title: '', role: 'admin' });
const pat = person({});
const sam = person({ id: 3, username: 'sam', email: 'sam@oakridge.example', first_name: 'Sam', last_name: 'Lowe', title: 'Engineer', role: 'council_member', is_active: false, email_verified: false });
const lee = person({ id: 4, username: 'lee@home.example', email: 'lee@home.example', first_name: 'Lee', last_name: 'Fox', title: '', role: 'applicant' });
const otherAdmin = person({ id: 5, username: 'boss', email: 'boss@oakridge.example', first_name: 'Kim', last_name: 'Day', title: '', role: 'admin' });

/** Render the page signed in as the administrator, and wait for the list. */
async function openUsers(users, routes = {}, { at = '/app/users', ...props } = {}) {
  const table = { [LIST]: users, ...routes };
  serve(table);
  render(<UsersPage me={admin} permissionsCatalog={catalog} {...props} />, { at });
  await waitFor(() => expect(screen.getByRole('tab', { name: `Users Directory (${users.length})` })).toBeInTheDocument());
  return table;
}
const row = (name) => screen.getByRole('button', { name: `Actions for ${name}`, hidden: true }).closest('tr');
const menuItems = (name) => {
  const button = screen.getByRole('button', { name: `Actions for ${name}` });
  fireEvent.click(button);
  const names = screen.getAllByRole('menuitem').map((item) => item.textContent);
  pressEscape();
  return names;
};
const choose = (name, item) => {
  fireEvent.click(screen.getByRole('button', { name: `Actions for ${name}` }));
  fireEvent.click(screen.getByRole('menuitem', { name: item }));
};
const writes = () => mockApi.mock.calls.filter(([, opts]) => opts?.method && opts.method !== 'GET');
/** Let a declined confirmation finish, so that a request it should have stopped would be seen. */
const settle = () => act(async () => { await new Promise((resolve) => { setTimeout(resolve, 10); }); });

describe('the users directory', () => {
  it('shows each person with their type, status, email check and sign-in', async () => {
    await openUsers([adminRow, { ...pat, totp_enabled: true, last_login_at: '2026-03-04T15:00:00+00:00' }, sam]);
    const patRow = within(row(pat.username));
    expect(patRow.getByText('Pat Reed')).toBeInTheDocument();
    expect(patRow.getByLabelText(`User type for ${pat.username}`)).toHaveValue('non_admin_staff');
    expect(patRow.getByText('Active')).toBeInTheDocument();
    expect(patRow.getByText('Verified')).toBeInTheDocument();
    expect(patRow.getByText('2FA')).toBeInTheDocument();
    expect(patRow.getByText(/^Last login .*2026/)).toBeInTheDocument();
    const samRow = within(row('sam'));
    expect(samRow.getByText('Disabled')).toBeInTheDocument();
    expect(samRow.getByText('Unverified')).toBeInTheDocument();
    expect(samRow.getByText('Never signed in')).toBeInTheDocument();
    expect(samRow.queryByText('2FA')).not.toBeInTheDocument();
    expect(samRow.getByText('sam')).toBeInTheDocument();
  });

  it('finds people by name, email or title and by user type', async () => {
    await openUsers([adminRow, pat, sam, lee]);
    const shown = () => screen.getAllByRole('button', { name: /^Actions for/ }).map((b) => b.getAttribute('aria-label').slice(12));
    const search = screen.getByLabelText('Search users');
    const type = screen.getByLabelText('Filter by user type');
    fireEvent.change(search, { target: { value: ' ENGINEER ' } });
    expect(shown()).toEqual(['sam']);
    expect(screen.getByRole('heading', { name: 'Users (1 of 4)' })).toBeInTheDocument();
    fireEvent.change(search, { target: { value: 'pat reed' } });
    expect(shown()).toEqual([pat.username]);
    fireEvent.change(search, { target: { value: 'home.example' } });
    expect(shown()).toEqual([lee.username]);
    fireEvent.change(search, { target: { value: 'nobody' } });
    expect(screen.getByText('No users match your search or filter.')).toBeInTheDocument();
    fireEvent.change(search, { target: { value: '' } });
    fireEvent.change(type, { target: { value: '_staff_council' } });
    expect(shown()).toEqual([pat.username, 'sam']);
    fireEvent.change(type, { target: { value: 'applicant' } });
    expect(shown()).toEqual([lee.username]);
  });

  it('saves a new title or email and shows what the server stored', async () => {
    const routes = await openUsers([adminRow, pat]);
    routes['PATCH /api/users/2'] = () => { routes[LIST] = [adminRow, { ...pat, title: 'City Clerk' }]; return {}; };
    fireEvent.click(screen.getByRole('button', { name: `Clerk. Click to edit department / title for ${pat.username}` }));
    const title = screen.getByLabelText(`Department / title for ${pat.username}`);
    fireEvent.change(title, { target: { value: 'Head Clerk ' } });
    fireEvent.keyDown(title, { key: 'Enter' });
    expect(await screen.findByText('City Clerk')).toBeInTheDocument();
    expect(sentBody('PATCH', '/api/users/2')).toEqual({ title: 'Head Clerk' });

    routes['PATCH /api/users/2'] = () => { routes[LIST] = [adminRow, { ...pat, email: 'reed@oakridge.example', email_verified: false }]; return {}; };
    fireEvent.click(screen.getByRole('button', { name: `${pat.email}. Click to edit email for ${pat.username}` }));
    const email = screen.getByLabelText(`Email for ${pat.username}`);
    fireEvent.change(email, { target: { value: 'reed@oakridge.example' } });
    fireEvent.keyDown(email, { key: 'Enter' });
    expect(await screen.findByText('reed@oakridge.example')).toBeInTheDocument();
    expect(sentBody('PATCH', '/api/users/2')).toEqual({ email: 'reed@oakridge.example' });
    // The typed address shows at once; the badge follows when the list has been read again.
    await waitFor(() => expect(within(row(pat.username)).getByText('Unverified')).toBeInTheDocument());
  });

  it('reports a refused email change, keeps what was typed, and goes back to the old address on Escape', async () => {
    await openUsers([adminRow, pat], { 'PATCH /api/users/2': new Error('Email address is already registered') });
    fireEvent.click(screen.getByRole('button', { name: `${pat.email}. Click to edit email for ${pat.username}` }));
    const email = screen.getByLabelText(`Email for ${pat.username}`);
    fireEvent.change(email, { target: { value: 'sam@oakridge.example' } });
    fireEvent.keyDown(email, { key: 'Enter' });
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Email address is already registered', 'error'));
    const again = await screen.findByLabelText(`Email for ${pat.username}`);
    expect(again).toHaveValue('sam@oakridge.example');
    fireEvent.keyDown(again, { key: 'Escape' });
    expect(screen.getByRole('button', { name: `${pat.email}. Click to edit email for ${pat.username}` })).toBeInTheDocument();
  });

  it('reloads the list after the assistant changes something', async () => {
    const routes = await openUsers([adminRow, pat]);
    routes[LIST] = [adminRow, pat, sam];
    act(() => { void refresh(); });
    expect(await screen.findByRole('button', { name: 'Actions for sam' })).toBeInTheDocument();
  });
});

describe('what can be done to an account', () => {
  it('offers nothing that would lock administrators out', async () => {
    await openUsers([adminRow, pat, otherAdmin]);
    // Everything is hidden for your own account, so there is no menu at all.
    expect(screen.queryByRole('button', { name: 'Actions for admin' })).not.toBeInTheDocument();
    expect(menuItems('boss')).toEqual(['Disable']);
    expect(menuItems(pat.username)).toEqual(['Reset Password', 'Disable', 'Delete']);
    expect(screen.queryByLabelText('User type for boss')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit Grants for boss' })).not.toBeInTheDocument();
    expect(within(row('boss')).getByText('All permissions (*)')).toBeInTheDocument();
  });

  it('never offers to make someone an administrator', async () => {
    await openUsers([adminRow, pat]);
    const types = (select) => within(select).getAllByRole('option').map((o) => o.value);
    const allowed = ['council_member', 'admin_staff', 'non_admin_staff', 'applicant', 'read_only'];
    expect(types(screen.getByLabelText(`User type for ${pat.username}`))).toEqual(allowed);
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    expect(types(screen.getByLabelText('User Type'))).toEqual(allowed);
  });

  it('changes a user type only after confirming, and says extra grants will be lost', async () => {
    const granted = { ...pat, permissions: ['permits.review', 'records.manage'] };
    const routes = await openUsers([adminRow, granted]);
    const select = () => screen.getByLabelText(`User type for ${pat.username}`);
    const change = () => fireEvent.click(screen.getByRole('button', { name: `Change: User type for ${pat.username}` }));
    mockConfirm.mockResolvedValueOnce(false);
    fireEvent.change(select(), { target: { value: 'read_only' } });
    await settle();
    expect(mockConfirm).not.toHaveBeenCalled();  // browsing the menu must do nothing
    change();
    await settle();
    expect(mockConfirm.mock.calls[0][0]).toMatchObject({
      title: `Change ${pat.username} from Non-Administrative Staff to Read-Only?`,
      message: expect.stringContaining('Their 2 extra module grants will be removed.'),
    });
    expect(writes()).toEqual([]);
    expect(select()).toHaveValue('non_admin_staff');

    routes['PATCH /api/users/2'] = () => { routes[LIST] = [adminRow, { ...pat, role: 'read_only' }]; return {}; };
    fireEvent.change(select(), { target: { value: 'read_only' } });
    change();
    await waitFor(() => expect(select()).toHaveValue('read_only'));
    expect(sentBody('PATCH', '/api/users/2')).toEqual({ role: 'read_only' });
    await waitFor(() => expect(within(row(pat.username)).getByText('Role preset only')).toBeInTheDocument());
  });

  it('keeps the old user type when the change is refused', async () => {
    await openUsers([adminRow, pat], { 'PATCH /api/users/2': new Error('Cannot change admin role') });
    fireEvent.change(screen.getByLabelText(`User type for ${pat.username}`), { target: { value: 'admin_staff' } });
    fireEvent.click(screen.getByRole('button', { name: `Change: User type for ${pat.username}` }));
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('Cannot change admin role', 'error'));
    expect(mockConfirm.mock.calls[0][0].message).not.toMatch(/grant/);
    expect(screen.getByLabelText(`User type for ${pat.username}`)).toHaveValue('non_admin_staff');
  });

  it('disables an account only after confirming', async () => {
    const routes = await openUsers([adminRow, pat]);
    mockConfirm.mockResolvedValueOnce(false);
    choose(pat.username, 'Disable');
    await settle();
    expect(mockConfirm.mock.calls[0][0].message).toMatch(/signed out immediately/);
    expect(writes()).toEqual([]);

    routes['PATCH /api/users/2'] = () => { routes[LIST] = [adminRow, { ...pat, is_active: false }]; return {}; };
    choose(pat.username, 'Disable');
    expect(await within(row(pat.username)).findByText('Disabled')).toBeInTheDocument();
    expect(sentBody('PATCH', '/api/users/2')).toEqual({ is_active: false });
  });

  it('enables an account without asking', async () => {
    const routes = await openUsers([adminRow, sam]);
    routes['PATCH /api/users/3'] = () => { routes[LIST] = [adminRow, { ...sam, is_active: true }]; return {}; };
    choose('sam', 'Enable');
    expect(await within(row('sam')).findByText('Active')).toBeInTheDocument();
    expect(sentBody('PATCH', '/api/users/3')).toEqual({ is_active: true });
    expect(mockConfirm).not.toHaveBeenCalled();
  });

  it('says why an account was not disabled', async () => {
    await openUsers([adminRow, otherAdmin], { 'PATCH /api/users/5': new Error('Cannot disable the last active administrator') });
    choose('boss', 'Disable');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith('"boss" was not changed: Cannot disable the last active administrator', 'error'));
    expect(within(row('boss')).getByText('Active')).toBeInTheDocument();
  });

  it('deletes an account only after confirming', async () => {
    const routes = await openUsers([adminRow, pat]);
    mockConfirm.mockResolvedValueOnce(false);
    choose(pat.username, 'Delete');
    await settle();
    expect(mockConfirm.mock.calls[0][0]).toMatchObject({ title: `Delete the account of "${pat.username}"?`, danger: true });
    expect(writes()).toEqual([]);

    routes['DELETE /api/users/2'] = () => { routes[LIST] = [adminRow]; return { deleted: true, id: 2 }; };
    choose(pat.username, 'Delete');
    await waitFor(() => expect(screen.queryByText('Pat Reed')).not.toBeInTheDocument());
    expect(calls('DELETE', '/api/users/2')).toHaveLength(1);
  });

  it('says why an account was not deleted', async () => {
    await openUsers([adminRow, pat], { 'DELETE /api/users/2': new Error('User not found') });
    choose(pat.username, 'Delete');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(`"${pat.username}" was not deleted: User not found`, 'error'));
    expect(screen.getByText('Pat Reed')).toBeInTheDocument();
  });

  it('sends a verification email only to an active account with an unchecked address', async () => {
    const waiting = { ...pat, email_verified: false };
    const noEmail = person({ id: 6, username: 'max', email: '', email_verified: false });
    const routes = await openUsers([adminRow, waiting, sam, lee, noEmail], {
      'POST /api/users/2/send-verification-email': { ok: true, already_verified: false, message: `Verification link sent to ${pat.email}.` },
    });
    for (const name of ['sam', lee.username, 'max']) expect(menuItems(name)).not.toContain('Send Verification Email');
    choose(pat.username, 'Send Verification Email');
    await waitFor(() => expect(mockToast).toHaveBeenCalledWith(`Verification link sent to ${pat.email}.`, 'ok'));
    expect(calls('GET', LIST)).toHaveLength(1);

    routes['POST /api/users/2/send-verification-email'] = new Error('Too many verification emails sent for this user.');
    choose(pat.username, 'Send Verification Email');
    await waitFor(() => expect(mockToast).toHaveBeenLastCalledWith('Too many verification emails sent for this user.', 'error'));

    routes['POST /api/users/2/send-verification-email'] = { ok: true, already_verified: true, message: 'Email address is already verified.' };
    routes[LIST] = [adminRow, pat];
    choose(pat.username, 'Send Verification Email');
    expect(await within(row(pat.username)).findByText('Verified')).toBeInTheDocument();
  });
});

describe('temporary passwords', () => {
  afterEach(() => vi.unstubAllGlobals());

  it('shows the new password once after a reset, copies it, and removes it when dismissed', async () => {
    const writeText = vi.fn().mockResolvedValue();
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    await openUsers([adminRow, pat], {
      'POST /api/users/2/reset-password': { id: 2, username: pat.username, generated_password: 'Tmp#4821abcd' },
    });
    choose(pat.username, 'Reset Password');
    const banner = (await screen.findByText('Tmp#4821abcd')).closest('[role="status"]');
    expect(mockConfirm.mock.calls[0][0].message).toMatch(/current password stops working/);
    expect(banner).not.toHaveTextContent(/invitation|No email/);
    expect(banner).toHaveTextContent(`Temporary password for ${pat.username}: Tmp#4821abcd (shown once)`);
    fireEvent.click(within(banner).getByRole('button', { name: 'Copy' }));
    expect(await within(banner).findByRole('button', { name: 'Copied' })).toBeInTheDocument();
    expect(writeText).toHaveBeenCalledWith('Tmp#4821abcd');
    fireEvent.click(within(banner).getByRole('button', { name: 'Dismiss' }));
    expect(screen.queryByText('Tmp#4821abcd')).not.toBeInTheDocument();
  });

  it('does not say Copied when the browser refuses', async () => {
    const writeText = vi.fn().mockRejectedValue(new Error('blocked'));
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    await openUsers([adminRow, pat], {
      'POST /api/users/2/reset-password': { id: 2, username: pat.username, generated_password: 'Tmp#4821abcd' },
    });
    choose(pat.username, 'Reset Password');
    fireEvent.click(await screen.findByRole('button', { name: 'Copy' }));
    await settle();
    expect(writeText).toHaveBeenCalledTimes(1);
    expect(mockToast).toHaveBeenCalledWith('The password could not be copied. Select it and copy it yourself.', 'error');
    expect(screen.getByRole('button', { name: 'Copy' })).toBeInTheDocument();
    expect(screen.getByText('Tmp#4821abcd')).toBeInTheDocument();
  });
});

describe('the Add User form', () => {
  const fill = () => {
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    for (const [label, value] of [[/^Email/, ' max@oakridge.example '], [/^First Name/, 'Max '], [/^Last Name/, 'Ng'], [/^Department/, 'Planning']]) {
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    }
    fireEvent.change(screen.getByLabelText('User Type'), { target: { value: 'admin_staff' } });
    for (const label of ['Review permits', 'Manage records requests', 'Manage permits']) fireEvent.click(screen.getByLabelText(label));
    fireEvent.click(screen.getByLabelText('Manage permits'));
    fireEvent.click(screen.getByRole('button', { name: 'Create User' }));
  };

  it('sends exactly the chosen type and permissions, then shows the temporary password', async () => {
    const routes = await openUsers([adminRow]);
    routes['POST /api/users'] = (opts) => {
      const { permissions, ...body } = JSON.parse(opts.body);
      const user = person({ ...body, id: 6, username: body.email, permissions, email_verified: false });
      routes[LIST] = [adminRow, user];
      return { ...user, generated_password: 'New#7733wxyz', invited: true };
    };
    fill();
    expect(await screen.findByText('New#7733wxyz')).toBeInTheDocument();
    expect(screen.getByText(/An invitation was emailed to max@oakridge.example/)).toBeInTheDocument();
    expect(sentBody('POST', '/api/users')).toEqual({
      email: 'max@oakridge.example', first_name: 'Max', last_name: 'Ng', title: 'Planning', role: 'admin_staff',
      permissions: ['permits.review', 'records.manage'],
    });
    expect(await screen.findByText('Max Ng')).toBeInTheDocument();
    expect(screen.getByRole('tab', { name: /Users Directory/ })).toHaveAttribute('aria-selected', 'true');
    // The next person must not inherit the last one's permissions.
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    expect(screen.getByLabelText(/^Email/)).toHaveValue('');
    expect(screen.getByLabelText('User Type')).toHaveValue('council_member');
    expect(screen.getByLabelText('Review permits')).not.toBeChecked();
  });

  it('does not blame the form when the new user was made but the list did not load', async () => {
    const routes = await openUsers([adminRow]);
    routes['POST /api/users'] = () => { routes[LIST] = new Error('List offline'); return { ...pat, generated_password: 'New#7733wxyz', invited: false }; };
    fill();
    expect(await screen.findByText('New#7733wxyz')).toBeInTheDocument();
    expect(screen.getByText(/No email was sent. Give them the username and this password yourself/)).toBeInTheDocument();
    expect(await screen.findByText(/Users could not be loaded: List offline/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('keeps what was typed when the server refuses, and marks the field it named', async () => {
    const refusal = Object.assign(new Error('Email address is already registered'), { detail: [{ loc: ['body', 'email'], msg: 'Email address is already registered' }] });
    await openUsers([adminRow], { 'POST /api/users': refusal });
    fill();
    expect(await screen.findByRole('alert')).toHaveTextContent('Email address is already registered');
    await waitFor(() => expect(screen.getByLabelText(/^Email/)).toHaveAttribute('aria-invalid', 'true'));
    expect(screen.getByLabelText(/^Department/)).toHaveValue('Planning');
    expect(screen.getByLabelText('User Type')).toHaveValue('admin_staff');
    expect(screen.getByLabelText('Review permits')).toBeChecked();
    expect(screen.queryByText(/Temporary password/)).not.toBeInTheDocument();
  });

  it('keeps a half-filled form while another tab is shown', async () => {
    await openUsers([adminRow], { 'POST /api/users': new Error('Not now') });
    fill();
    await screen.findByRole('alert');
    fireEvent.click(screen.getByRole('tab', { name: /Users Directory/ }));
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    expect(screen.getByLabelText(/^First Name/)).toHaveValue('Max ');
    expect(screen.getByLabelText('User Type')).toHaveValue('admin_staff');
    expect(screen.getByLabelText('Review permits')).toBeChecked();
  });

  it('groups permissions under the name of their part of the site', async () => {
    await openUsers([adminRow]);
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    expect(screen.getByText('City Permitting').parentElement).toHaveTextContent('Manage permits');
    expect(screen.getByText('Tree Care').parentElement).toHaveTextContent('View tree care');
  });
});

describe('extra module grants', () => {
  const granted = { ...pat, permissions: ['permits.review', 'records.manage', 'tree_care.view'] };
  const openGrants = async () => {
    fireEvent.click(screen.getByRole('button', { name: `Edit Grants for ${pat.username}` }));
    return within(await screen.findByRole('dialog', { name: `Module Grants — ${pat.username}` }));
  };

  it('shows what a person has been granted and saves the whole new list', async () => {
    const routes = await openUsers([adminRow, granted]);
    expect(within(row(pat.username)).getByText('Review permits')).toBeInTheDocument();
    expect(within(row(pat.username)).getByText('+1 more')).toHaveAttribute('title', 'View tree care');
    const dialog = await openGrants();
    expect(dialog.getByLabelText('Review permits')).toBeChecked();
    expect(dialog.getByLabelText('Manage permits')).not.toBeChecked();
    fireEvent.click(dialog.getByLabelText('Review permits'));
    fireEvent.click(dialog.getByLabelText('Manage permits'));
    routes['PATCH /api/users/2'] = () => { routes[LIST] = [adminRow, { ...pat, permissions: ['permits.manage'] }]; return {}; };
    fireEvent.click(dialog.getByRole('button', { name: 'Save Grants' }));
    expect(await within(row(pat.username)).findByText('Manage permits')).toBeInTheDocument();
    expect(sentBody('PATCH', '/api/users/2')).toEqual({ permissions: ['records.manage', 'tree_care.view', 'permits.manage'] });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('clears every extra grant, but only once saved', async () => {
    await openUsers([adminRow, granted]);
    let dialog = await openGrants();
    fireEvent.click(dialog.getByRole('button', { name: 'Clear Extra Grants (3)' }));
    expect(dialog.getByRole('button', { name: 'Clear Extra Grants (0)' })).toHaveAttribute('aria-disabled', 'true');
    mockConfirm.mockResolvedValueOnce(false);
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(mockConfirm).toHaveBeenCalledTimes(1));
    expect(dialog.getByRole('button', { name: 'Clear Extra Grants (0)' })).toBeInTheDocument();
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(writes()).toEqual([]);
    dialog = await openGrants();
    expect(dialog.getByLabelText('Review permits')).toBeChecked();
    fireEvent.click(dialog.getByRole('button', { name: 'Clear Extra Grants (3)' }));
    fireEvent.click(dialog.getByRole('button', { name: 'Save Grants' }));
    await waitFor(() => expect(sentBody('PATCH', '/api/users/2')).toEqual({ permissions: [] }));
  });

  it('closes without asking when nothing was changed', async () => {
    await openUsers([adminRow, granted]);
    const dialog = await openGrants();
    fireEvent.click(dialog.getByLabelText('Review permits'));
    fireEvent.click(dialog.getByLabelText('Review permits'));
    fireEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(mockConfirm).not.toHaveBeenCalled();
  });

  it('names each group and says why a permission is marked', async () => {
    await openUsers([adminRow, granted]);
    const dialog = await openGrants();
    const permits = within(dialog.getByRole('group', { name: 'City Permitting' }));
    const box = permits.getByRole('checkbox', { name: 'Review permits' });
    expect(box).toHaveAccessibleDescription(/^Extra/);
    fireEvent.click(box);
    expect(box).toHaveAccessibleDescription(/^Removed/);
    expect(permits.getByRole('checkbox', { name: 'Manage permits' })).not.toHaveAccessibleDescription();
  });

  it('keeps the choices open when saving is refused', async () => {
    await openUsers([adminRow, pat], { 'PATCH /api/users/2': new Error('Not a permission: permits.manage') });
    const dialog = await openGrants();
    fireEvent.click(dialog.getByLabelText('Manage permits'));
    fireEvent.click(dialog.getByRole('button', { name: 'Save Grants' }));
    expect(await dialog.findByRole('alert')).toHaveTextContent('Not a permission: permits.manage');
    expect(dialog.getByLabelText('Manage permits')).toBeChecked();
    expect(mockToast).not.toHaveBeenCalled();
  });
});

describe('two-factor sign-in', () => {
  const withCode = { ...adminRow, totp_enabled: true };
  const fill = (button) => {
    fireEvent.change(screen.getByLabelText(/^Password/), { target: { value: 'pw' } });
    fireEvent.change(screen.getByLabelText(/^6-digit code/), { target: { value: ' 123456 ' } });
    fireEvent.click(screen.getByRole('button', { name: button }));
  };

  it('turns off with the password and a code, and shows the new status', async () => {
    const routes = await openUsers([withCode], {}, { at: '/app/users/security' });
    expect(screen.getByText('On')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Set Up/ })).not.toBeInTheDocument();
    routes['POST /api/auth/totp/disable'] = () => { routes[LIST] = [adminRow]; return { totp_enabled: false }; };
    fill('Turn Off Two-Factor Sign-In');
    expect(await screen.findByText('Off')).toBeInTheDocument();
    expect(sentBody('POST', '/api/auth/totp/disable')).toEqual({ password: 'pw', code: '123456' });
    expect(screen.queryByLabelText(/^Password/)).not.toBeInTheDocument();
  });

  it('shows a wrong password without treating the session as over', async () => {
    await openUsers([withCode], { 'POST /api/auth/totp/disable': new Error('Invalid password') }, { at: '/app/users/security' });
    fill('Turn Off Two-Factor Sign-In');
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid password');
    expect(calls('POST', '/api/auth/totp/disable')[0][1].skipAuthRedirect).toBe(true);
    expect(screen.getByText('On')).toBeInTheDocument();
    expect(screen.getByLabelText(/^6-digit code/)).toHaveValue(' 123456 ');
  });

  it('is about the signed-in administrator, not other people', async () => {
    await openUsers([adminRow, { ...otherAdmin, totp_enabled: true }], {}, { at: '/app/users/security' });
    expect(screen.getByText('Off')).toBeInTheDocument();
  });

  it('is not offered to a temporary support account', async () => {
    await openUsers([adminRow, pat], {}, { me: { ...admin, is_platform_support: true }, at: '/app/users/security' });
    expect(screen.queryByRole('tab', { name: /Two-Factor/ })).not.toBeInTheDocument();
    expect(screen.queryByText(/for Your Account/)).not.toBeInTheDocument();
  });
});

describe('positions', () => {
  const access = {
    positions: [
      { key: 'department_head', label: 'Department Head', role: 'non_admin_staff', permissions: ['agendas.submit'] },
      { key: 'city_clerk', label: 'City Clerk or Deputy Clerk', role: 'admin_staff', permissions: [] },
    ],
    type_permissions: {
      council_member: ['agendas.submit', 'agendas.view'],
      non_admin_staff: ['agendas.view'],
      admin_staff: ['permits.manage'],
      applicant: [],
      read_only: [],
    },
  };
  const withPositions = [
    ...catalog,
    { module: 'agendas', key: 'agendas.view', label: 'View agendas' },
    { module: 'agendas', key: 'agendas.submit', label: 'Propose items' },
  ];
  const open = (people, routes = {}) => openUsers(people, { '/api/users/positions': access, ...routes }, { permissionsCatalog: withPositions });
  const can = () => screen.queryAllByRole('listitem').map((li) => li.textContent);
  const choose = async (key) => {
    await screen.findByRole('option', { name: 'Department Head' });
    fireEvent.change(screen.getByLabelText(/^Position/), { target: { value: key } });
  };

  it('fills in the type and permissions of the job, and says what the person can do', async () => {
    await open([adminRow], { 'POST /api/users': { ...pat, generated_password: 'New#7733wxyz' } });
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    fireEvent.change(screen.getByLabelText(/^Email/), { target: { value: 'max@oakridge.example' } });
    await choose('department_head');
    expect(can()).toEqual(['View agendas', 'Propose items']);
    fireEvent.click(screen.getByRole('button', { name: 'Create User' }));
    await screen.findByText('New#7733wxyz');
    expect(sentBody('POST', '/api/users')).toMatchObject({ role: 'non_admin_staff', permissions: ['agendas.submit'] });
  });

  it('will not create an account until a job or Custom is chosen', async () => {
    await open([adminRow]);
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    fireEvent.change(screen.getByLabelText(/^Email/), { target: { value: 'max@oakridge.example' } });
    await screen.findByRole('option', { name: 'Department Head' });
    fireEvent.click(screen.getByRole('button', { name: 'Create User' }));
    await settle();
    expect(writes()).toEqual([]);
  });

  it('calls it Custom once the administrator changes what the job filled in', async () => {
    await open([adminRow]);
    fireEvent.click(screen.getByRole('tab', { name: '+ Add User' }));
    await choose('department_head');
    fireEvent.click(screen.getByLabelText('Propose items'));
    expect(screen.getByLabelText(/^Position/)).toHaveValue('custom');
    await choose('city_clerk');
    fireEvent.change(screen.getByLabelText('User Type'), { target: { value: 'read_only' } });
    expect(screen.getByLabelText(/^Position/)).toHaveValue('custom');
  });

  it('gives an existing account a job, saying first that its type will change', async () => {
    await open([adminRow, pat], { 'PATCH /api/users/2': {} });
    fireEvent.click(screen.getByRole('button', { name: `Edit Grants for ${pat.username}` }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByLabelText('View agendas')).toBeChecked();
    expect(dialog.getByLabelText('View agendas')).toBeDisabled();
    expect(dialog.getByLabelText('Manage permits')).not.toBeChecked();
    fireEvent.change(await dialog.findByLabelText('Position'), { target: { value: 'city_clerk' } });
    expect(dialog.getByRole('status')).toHaveTextContent('from Non-Administrative Staff to Administrative Staff');
    expect(dialog.getByLabelText('Manage permits')).toBeChecked();
    expect(dialog.getByLabelText('Manage permits')).toBeDisabled();
    expect(dialog.getByLabelText('View agendas')).not.toBeChecked();
    fireEvent.click(dialog.getByRole('button', { name: 'Save Grants' }));
    await waitFor(() => expect(sentBody('PATCH', '/api/users/2')).toEqual({ role: 'admin_staff', permissions: [] }));
  });

  it('asks before a job replaces permissions chosen by hand', async () => {
    await open([adminRow, pat]);
    fireEvent.click(screen.getByRole('button', { name: `Edit Grants for ${pat.username}` }));
    const dialog = within(await screen.findByRole('dialog'));
    const position = await dialog.findByLabelText('Position');
    fireEvent.change(position, { target: { value: 'department_head' } });
    expect(mockConfirm).not.toHaveBeenCalled();
    fireEvent.click(dialog.getByLabelText('Manage permits'));
    mockConfirm.mockResolvedValueOnce(false);
    fireEvent.change(position, { target: { value: 'city_clerk' } });
    await waitFor(() => expect(mockConfirm).toHaveBeenCalledTimes(1));
    expect(mockConfirm.mock.calls[0][0].message).toContain('City Clerk or Deputy Clerk');
    expect(position).toHaveValue('custom');
    expect(dialog.getByLabelText('Manage permits')).toBeChecked();
    expect(dialog.getByLabelText('Manage permits')).not.toBeDisabled();
    fireEvent.change(position, { target: { value: 'city_clerk' } });
    await waitFor(() => expect(position).toHaveValue('city_clerk'));
  });

  it('leaves the user type alone when the job uses the same one', async () => {
    await open([adminRow, pat], { 'PATCH /api/users/2': {} });
    fireEvent.click(screen.getByRole('button', { name: `Edit Grants for ${pat.username}` }));
    const dialog = within(await screen.findByRole('dialog'));
    fireEvent.change(await dialog.findByLabelText('Position'), { target: { value: 'department_head' } });
    expect(dialog.getByLabelText('View agendas')).toBeChecked();
    expect(dialog.getByLabelText('View agendas')).toBeDisabled();
    expect(dialog.getByLabelText('Propose items')).toBeChecked();
    expect(dialog.getByLabelText('Propose items')).not.toBeDisabled();
    fireEvent.click(dialog.getByRole('button', { name: 'Save Grants' }));
    await waitFor(() => expect(sentBody('PATCH', '/api/users/2')).toEqual({ permissions: ['agendas.submit'] }));
  });
});

describe('the address of the permissions being edited', () => {
  itHasAnAddress({
    base: '/app/users', edit: 'grants-2', form: () => screen.queryByRole('heading', { name: /^Module Grants/ }),
    show: () => {
      serve({
        [LIST]: [{ id: 2, username: 'clerk', email: 'c@x.gov', role: 'non_admin_staff', is_active: true, permissions: [], totp_enabled: false }],
        '/api/users/positions': { positions: [{ key: 'clerk', label: 'Clerk', role: 'non_admin_staff', permissions: [] }] },
      });
      render(<UsersPage me={{ id: 1, username: 'admin', role: 'admin' }} permissionsCatalog={[]} />);
    },
    press: async () => fireEvent.click(await screen.findByRole('button', { name: 'Edit Grants for clerk' })),
  });
});
