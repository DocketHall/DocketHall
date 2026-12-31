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
import { beforeEach, expect, it, vi } from 'vitest';

const mockApi = vi.fn();
vi.mock('../api.js', async (original) => ({ ...(await original()), api: (await import('../../test/checkAnswer.js')).checked((...args) => mockApi(...args)) }));
vi.mock('../MyAccountPage.jsx', () => ({ default: () => <div>Account page</div> }));
vi.mock('../ActionItemsPage.jsx', () => ({ default: () => <div>Action items page</div> }));

import AccountMenu from '../AccountMenu.jsx';
import CivicAppLauncher from '../CivicAppLauncher.jsx';
import CoreShell from '../CoreShell.jsx';
import PasswordDialog from '../shell/PasswordDialog.jsx';

const LOG = [{ section_title: 'Staff', items: [{ section: 'action-items', label: 'Items' }] }];

beforeEach(() => window.history.replaceState(null, '', '/app'));

it.each([
  ['someone at the city', { has_workspace: true }, [], 'Action items page'],
  ['a resident', { has_workspace: false }, [], 'Account page'],
  ['another account with a page for staff', { has_workspace: false }, LOG, 'Action items page'],
])('opens the first page of %s', async (_, facts, nav_groups, page) => {
  mockApi.mockImplementation(async (url) => ({
    '/api/me': { id: 1, username: 'pat', role: 'any', permissions: [], ...facts },
    '/api/modules': { modules: [{ id: 'demo', name: 'Demo', nav_groups }], permissions_catalog: [] },
    '/api/branding': { city_title: 'Oakridge' },
  }[url] || []));
  render(<CoreShell />);
  expect(await screen.findByText(page)).toBeInTheDocument();
});

it('names the workspace of staff only to someone at the city', () => {
  const { rerender } = render(<AccountMenu me={{ username: 'pat', has_workspace: true }} />);
  fireEvent.click(screen.getByRole('button', { name: /pat/ }));
  expect(screen.getByText('Staff Workspace')).toBeInTheDocument();
  rerender(<AccountMenu me={{ username: 'pat', has_workspace: false }} />);
  expect(screen.getByText('My Workspace')).toBeInTheDocument();
});

it.each([[['permits.submit'], true], [['*'], true], [['permits.manage'], false], [[], false]])('with %j, My Permits is in both menus: %s', (permissions, there) => {
  render(<><AccountMenu me={{ username: 'pat', permissions }} /><CivicAppLauncher me={{ permissions }} /></>);
  for (const name of [/pat/, 'City services and apps']) {
    fireEvent.click(screen.getByRole('button', { name }));
    expect(screen.getByText('My Account')).toBeInTheDocument();
    expect(Boolean(screen.queryByText('My Permits'))).toBe(there);
    fireEvent.keyDown(document, { key: 'Escape' });
  }
});

it('offers the workspace beside the city services only to someone at the city', () => {
  const { rerender } = render(<CivicAppLauncher me={{ has_workspace: true }} />);
  fireEvent.click(screen.getByRole('button'));
  expect(screen.getByText('Staff Workspace')).toBeInTheDocument();
  rerender(<CivicAppLauncher me={{ has_workspace: false }} />);
  expect(screen.queryByText('Staff Workspace')).toBeNull();
});

it('asks for a password as long as the server wants', () => {
  render(<PasswordDialog me={{ min_password_length: 12 }} setPwOpen={() => {}} curPw="" setCurPw={() => {}} newPw="" setNewPw={() => {}} confirmPw="" setConfirmPw={() => {}} pwMsg={{}} setPwMsg={() => {}} />);
  expect(screen.getByLabelText(/^New password \(at least 12 characters\)/)).toHaveAttribute('minLength', '12');
});
