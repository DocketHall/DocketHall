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

import { describe, expect, it } from 'vitest';
import { hasAdminMenu, menuAccess } from '../shell/menuAccess.js';
import { adminGroups, shownAdminItems } from '../shell/menuMatches.js';
import { movedAddress, resolveRoute } from '../shell/resolveRoute.js';

const staff = (...permissions) => ({ id: 2, username: 'sam', role: 'non_admin_staff', permissions });
const admin = { id: 1, username: 'pat', role: 'admin', permissions: ['*'] };
const entries = (me, view = {}) => adminGroups(menuAccess(me))
  .flatMap((group) => shownAdminItems(group, { menuFilter: '', uiMode: 'full', activeSection: '', ...view }))
  .map((item) => item.section);

const SETTINGS = ['preferences-general', 'resident-addresses', 'pdf-accessibility', 'sla-rules', 'preferences-backup'];
const EVERYTHING = [
  'preferences-general', 'users', 'resident-addresses', 'modules', 'integrations',
  'pdf-accessibility', 'sla-rules', 'automatic-late-fees', 'audit', 'preferences-backup',
];

describe('the administration menu', () => {
  it.each([
    ['nothing', [], []],
    ['another task', ['blog.manage'], []],
    ...['agendas', 'codification', 'complaints', 'notices', 'permits', 'records'].map((name) => [`${name}.manage`, [`${name}.manage`], ['pdf-accessibility']]),
    ['residents.verify', ['residents.verify'], ['resident-addresses']],
    ['billing.manage', ['billing.manage'], ['automatic-late-fees']],
    ['settings.manage', ['settings.manage'], SETTINGS],
  ])('has for somebody with %s only the pages of that task', (_, permissions, expected) => {
    expect(entries(staff(...permissions))).toEqual(expected);
    expect(hasAdminMenu(menuAccess(staff(...permissions)))).toBe(expected.length > 0);
  });

  it('has everything for an administrator, and nothing for a visitor', () => {
    expect(entries(admin)).toEqual(EVERYTHING);
    expect(hasAdminMenu(menuAccess(admin))).toBe(true);
    expect(entries(null)).toEqual([]);
    expect(hasAdminMenu(menuAccess(null))).toBe(false);
  });

  it('shows less in the simple view, but what is open or looked for is always there', () => {
    const simple = entries(admin, { uiMode: 'simple' });
    expect(simple).toContain('users');
    expect(simple).not.toContain('audit');
    expect(entries(admin, { uiMode: 'simple', activeSection: 'audit' })).toContain('audit');
    expect(entries(admin, { uiMode: 'simple', menuFilter: 'audit' })).toEqual(['audit']);
  });
});

describe('the page at an address', () => {
  const Bills = () => null;
  const Permit = () => null;
  const routes = [
    { path: 'bills/:tab?', component: Bills, permission: ['billing.manage', 'licensing.manage'] },
    { path: ['permit/:permitId', 'permits/:id'], component: Permit, section: 'permits', props: ({ id }) => ({ id }) },
    { path: 'old/*', movedTo: 'help/*' },
  ];

  it('opens for somebody with one of the permissions, and for nobody else', () => {
    expect(resolveRoute('bills/paid', routes, staff('licensing.manage'))).toEqual({ component: Bills, props: {}, activeSection: 'bills' });
    expect(resolveRoute('bills', routes, staff('permits.manage'))).toBeNull();
    expect(resolveRoute('permits/7', routes, null)).toBeNull();
  });

  it('takes only a number for the number of a record', () => {
    expect(resolveRoute('permits/7', routes, staff())).toEqual({ component: Permit, props: { id: '7' }, activeSection: 'permits' });
    expect(resolveRoute('permit/7', routes, staff())).not.toBeNull();
    expect(resolveRoute('permits/7x', routes, staff())).toBeNull();
    expect(resolveRoute('permit/x7', routes, staff())).toBeNull();
    expect(resolveRoute('permits', routes, staff())).toBeNull();
  });

  it('is found by its old address too', () => {
    expect(movedAddress('old/getting-started', routes)).toBe('help/getting-started');
    expect(movedAddress('bills', routes)).toBe('');
  });
});
