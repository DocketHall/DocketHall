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

import { useMemo } from 'react';
import { MODULE_LABELS } from './constants.js';

function moduleTitle(modId) {
  if (MODULE_LABELS[modId]) return MODULE_LABELS[modId];
  return (modId || 'Other').replace(/[_-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
}

/** The permissions catalog, grouped by module and indexed by key. */
export function usePermissionCatalog(permissionsCatalog) {
  return useMemo(() => {
    const groups = new Map();
    const byKey = new Map();
    for (const p of permissionsCatalog) {
      byKey.set(p.key, p);
      const modId = p.module || 'other';
      if (!groups.has(modId)) groups.set(modId, []);
      groups.get(modId).push(p);
    }
    return {
      groupedPerms: Array.from(groups.entries()).map(([id, items]) => ({ id, title: moduleTitle(id), items })),
      permByKey: byKey,
    };
  }, [permissionsCatalog]);
}
