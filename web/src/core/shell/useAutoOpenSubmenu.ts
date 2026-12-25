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
import type { Dispatch, SetStateAction } from 'react';
import type { ModuleMenu } from '../routeMeta.js';

/** Opens the menu group that holds the current page. */
export function useAutoOpenSubmenu(
  hash: string, moduleMenus: ModuleMenu[], setOpenSubmenus: Dispatch<SetStateAction<Record<string, boolean>>>,
) {
  useEffect(() => {
    const routePath = hash.split('?')[0];
    const baseSec = routePath.split('/')[0];
    const toOpen: string[] = [];
    for (const mod of moduleMenus) {
      if (mod.items.length > 1 && mod.items.some(it => it.section === routePath || it.section === baseSec)) {
        toOpen.push(mod.id);
      }
    }
    if (['preferences-general', 'users', 'resident-addresses', 'modules', 'integrations'].includes(baseSec)) {
      toOpen.push('admin-site-access');
    }
    if (['pdf-accessibility', 'sla-rules', 'automatic-late-fees', 'audit', 'preferences-backup'].includes(baseSec)) {
      toOpen.push('admin-compliance-system');
    }
    if (toOpen.length > 0) {
      setOpenSubmenus(prev => {
        if (toOpen.every(id => prev[id] === true)) return prev;
        const next = { ...prev };
        for (const id of toOpen) next[id] = true;
        return next;
      });
    }
  }, [hash, moduleMenus, setOpenSubmenus]);
}
