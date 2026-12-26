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

import type { ModuleMenu } from '../routeMeta.js';

export function getWorkspaceRoute() {
  const p = location.pathname || '';
  if (p.startsWith('/app/')) {
    // `edit` names the row open in a form (useEditAddress), and `payment` and `session_id` are what a
    // return from card checkout adds. None changes the page, and the pages' route patterns expect no query.
    const query = new URLSearchParams(location.search);
    for (const name of ['edit', 'payment', 'session_id']) query.delete(name);
    const search = query.toString() === new URLSearchParams(location.search).toString() ? location.search : `?${query}`;
    return p.slice('/app/'.length).replace(/^\/+/, '') + (search === '?' ? '' : search || '');
  }
  return (location.hash || '').replace(/^#/, '');
}

/** The menu item a route belongs to: its own entry first, then the entry of the address above it, then its section's. */
export function findNavItem(menus: ModuleMenu[], route: string, section: string | null | undefined) {
  const parts = route.split('/');
  const above = parts.slice(1).map((_, i) => parts.slice(0, -1 - i).join('/'));
  for (const target of [route, ...above, section]) {
    for (const mod of menus) {
      const item = mod.items.find((it) => it.section === target);
      if (item) return { mod, item };
    }
  }
  return null;
}
