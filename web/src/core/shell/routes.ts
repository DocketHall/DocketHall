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

import { useEffect } from 'react';
import { useLocation, useNavigate } from 'react-router';
import type { ModuleMenu } from '../routeMeta.js';

/** The address inside the workspace: what follows `/app/`. */
export function useWorkspacePath() {
  const { pathname, search, hash } = useLocation();
  const navigate = useNavigate();
  const path = pathname.replace(/^\/app\/?/, '').replace(/\/+$/, '');
  // Links in older emails: /app#permits-review/7
  const old = path ? '' : hash.replace(/^#/, '');

  useEffect(() => {
    if (!old) return;
    const [to, more = ''] = old.split('?');
    // Keep the query string: Stripe returns with ?payment=success&session_id=…
    const query = new URLSearchParams(search);
    new URLSearchParams(more).forEach((value, name) => query.set(name, value));
    void navigate({ pathname: `/app/${to}`, search: query.toString() }, { replace: true });
  }, [old, search, navigate]);

  return old.split('?')[0] || path;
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
