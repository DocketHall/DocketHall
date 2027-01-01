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
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import AccountMenu from '../AccountMenu.jsx';
import { pressEscape } from '../../test/rowMenu.js';

describe('AccountMenu', () => {
  it('AccountMenu opens popover, shows user info, closes on Escape, and restores focus', () => {
    const onSignOut = vi.fn();
    render(<AccountMenu me={{ username: 'clerk1', full_name: 'Jane Clerk', role: 'admin' }} onSignOut={onSignOut} />);
    const trigger = screen.getByRole('button', { name: 'clerk1 (Account menu)' });
    trigger.focus();
    fireEvent.click(trigger);

    expect(screen.getByRole('dialog', { name: 'Account menu' })).toBeInTheDocument();
    expect(screen.getByText('Jane Clerk')).toBeInTheDocument();

    pressEscape();
    expect(screen.queryByRole('dialog', { name: 'Account menu' })).not.toBeInTheDocument();
    expect(document.activeElement).toBe(trigger);
  });

  const open = (me, props) => {
    render(<AccountMenu me={me} {...props} />);
    fireEvent.click(screen.getByRole('button', { name: /Account menu/ }));
  };
  const links = () => screen.getAllByRole('link').map((link) => link.getAttribute('href'));

  it('offers a visitor to sign in, and to register only where that is possible', () => {
    const onSignIn = vi.fn();
    const onRegister = vi.fn();
    const { rerender } = render(<AccountMenu onSignIn={onSignIn} onRegister={onRegister} />);
    fireEvent.click(screen.getByRole('button', { name: 'Sign In' }));
    expect(onSignIn).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: 'Create Account' }));
    expect(onRegister).toHaveBeenCalledTimes(1);
    rerender(<AccountMenu />);
    expect(screen.getByRole('link', { name: 'Sign In' })).toHaveAttribute('href', '/');
    expect(screen.queryByRole('button')).toBeNull();
  });

  it('signs out, and changes the password, only when asked to', () => {
    const onSignOut = vi.fn();
    const onChangePassword = vi.fn();
    open({ username: 'pat', role: 'applicant' }, { onSignOut, onChangePassword });
    expect(onSignOut).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Change Password' }));
    expect(onChangePassword).toHaveBeenCalledTimes(1);
    expect(onSignOut).not.toHaveBeenCalled();
    expect(screen.queryByRole('dialog')).toBeNull();
    fireEvent.click(screen.getByRole('button', { name: /Account menu/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Sign Out' }));
    expect(onSignOut).toHaveBeenCalledTimes(1);
  });

  it.each([[true, 'Staff Workspace'], [false, 'My Workspace']])('names the workspace of staff and of residents: %s', (has_workspace, name) => {
    open({ username: 'pat', role: 'applicant', has_workspace });
    expect(screen.getByRole('link', { name })).toHaveAttribute('href', '/app');
    expect(links()).toContain('/help');
    expect(links()).not.toContain('/app/help');
  });

  it('opens the pages of the workspace in place, and leaves another tab to the browser', () => {
    const onNavigate = vi.fn();
    const me = { username: 'pat', first_name: 'Pat', last_name: 'Lee', role: 'applicant' };
    open(me, { inWorkspace: true, onNavigate });
    expect(screen.getByText('PL')).toBeInTheDocument();
    expect(links()).toContain('/app/help');
    expect(links()).toContain('/');
    expect(fireEvent.click(screen.getByRole('link', { name: 'My Account' }))).toBe(false);
    expect(onNavigate.mock.calls).toEqual([['my-account']]);
    fireEvent.click(screen.getByRole('button', { name: /Account menu/ }));
    const link = screen.getByRole('link', { name: 'My Account' });
    link.addEventListener('click', (event) => event.preventDefault()); // jsdom opens no pages
    fireEvent.click(link, { metaKey: true });
    expect(onNavigate).toHaveBeenCalledTimes(1);
  });
});
