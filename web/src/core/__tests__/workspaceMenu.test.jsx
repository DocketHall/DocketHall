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


import React, { useRef } from 'react';
import { createEvent, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { ConfirmDialogHost } from '../ConfirmDialog.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import NavLink from '../shell/NavLink.jsx';
import SideNav from '../shell/SideNav.jsx';
import { useMobileNav } from '../shell/useMobileNav.js';
import { useGo } from '../shell/useGo.js';

afterEach(() => window.history.replaceState(null, '', '/'));

describe('a workspace menu entry', () => {
  function Workspace() {
    const navigate = useGo(() => {});
    const form = useAppForm({ values: { title: '' }, send: async () => {} });
    return (
      <>
        <NavLink section="records-repo" navigate={navigate}>Records</NavLink>
        <main><Form of={form}><label>Title <input {...form.register('title')} /></label></Form></main>
        <ConfirmDialogHost />
      </>
    );
  }

  it('asks about unsaved changes on an ordinary click', async () => {
    window.history.replaceState(null, '', '/app/agendas');
    render(<Workspace />);
    const field = screen.getByLabelText('Title');
    fireEvent.input(field, { target: { value: 'Half done' } });
    fireEvent.click(screen.getByRole('link', { name: 'Records' }));
    expect(await screen.findByRole('dialog', { name: 'Leave without saving?' })).toBeInTheDocument();
    expect(window.location.pathname).toBe('/app/agendas');
    fireEvent.click(screen.getByRole('button', { name: 'Discard changes' }));
    await vi.waitFor(() => expect(window.location.pathname).toBe('/app/records-repo'));
  });

  it.each(['metaKey', 'ctrlKey', 'shiftKey'])('leaves a click with %s to the browser', (key) => {
    const navigate = vi.fn();
    render(<NavLink section="records-repo" navigate={navigate}>Records</NavLink>);
    const link = screen.getByRole('link', { name: 'Records' });
    expect(link).toHaveAttribute('href', '/app/records-repo');
    const click = createEvent.click(link, { [key]: true });
    fireEvent(link, click);
    expect(click.defaultPrevented).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
  });
});

describe('the menu drawer on phones', () => {
  function Drawer() {
    const nav = useMobileNav(useRef(null));
    return (
      <>
        <button type="button" ref={nav.mobileMenuToggleRef} onClick={nav.toggleMobileNav}>Menu</button>
        <button type="button">Outside</button>
        <nav ref={nav.navRef}><a href="/app/a">First</a><a href="/app/b">Last</a></nav>
      </>
    );
  }

  it('keeps Tab between the drawer and the button that closes it', () => {
    render(<Drawer />);
    const menu = screen.getByRole('button', { name: 'Menu' });
    fireEvent.click(menu);
    const tab = (shiftKey = false) => fireEvent.keyDown(document.activeElement, { key: 'Tab', shiftKey });
    expect(screen.getByRole('link', { name: 'First' })).toHaveFocus();
    tab();
    expect(screen.getByRole('link', { name: 'Last' })).toHaveFocus();
    tab();
    expect(menu).toHaveFocus();
    tab(true);
    expect(screen.getByRole('link', { name: 'Last' })).toHaveFocus();
    fireEvent.keyDown(document.activeElement, { key: 'Escape' });
    expect(menu).toHaveFocus();
  });
});

describe('the menu filter', () => {
  const props = {
    mobileNavOpen: false, mobileNavTop: 0, activeSection: '', path: '', navigate: () => {}, badges: {}, features: {}, frontendMods: {},
    prefs: { uiMode: 'full', openSubmenus: {}, setOpenSubmenus: () => {} },
    menus: {
      hasStaffView: true, hasMemberView: false, effectiveNavView: 'staff', memberModuleMenus: [],
      moduleMenus: [{ id: 'records', name: 'Records', items: [{ section: 'records-repo', label: 'Repository' }] }],
    },
  };
  const filterBy = (text) => fireEvent.change(screen.getByRole('searchbox', { name: 'Filter navigation menu' }), { target: { value: text } });

  it('says so when nothing in the menu matches', () => {
    const { rerender } = render(<SideNav {...props} access={{ isAdmin: true }} />);
    filterBy('zzz');
    expect(screen.getByText('Nothing in the menu matches “zzz”.')).toBeInTheDocument();
    for (const found of ['repos', 'audit', '']) {
      filterBy(found);
      expect(screen.queryByText(/Nothing in the menu/)).not.toBeInTheDocument();
    }
    // Somebody without the administration menu does not find its entries.
    rerender(<SideNav {...props} access={{ canManageBlog: true }} />);
    filterBy('audit');
    expect(screen.getByText('Nothing in the menu matches “audit”.')).toBeInTheDocument();
  });
});
