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
import type { CatalogPermission } from './types.js';

/** The permissions catalog, grouped by module and indexed by key. */
export function usePermissionCatalog(permissionsCatalog: CatalogPermission[]) {
  return useMemo(() => {
    const groups = new Map<string, CatalogPermission[]>();
    const byKey = new Map<string, CatalogPermission>();
    for (const p of permissionsCatalog) {
      byKey.set(p.key, p);
      const modId = p.module || 'other';
      if (!groups.has(modId)) groups.set(modId, []);
      (groups.get(modId) as CatalogPermission[] /* set above */).push(p);
    }
    return {
      groupedPerms: Array.from(groups.entries()).map(([id, items]) => ({ id, title: items[0].module_name || id, items })),
      permByKey: byKey,
    };
  }, [permissionsCatalog]);
}
