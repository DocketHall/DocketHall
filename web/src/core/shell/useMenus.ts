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
import type { ModuleStatusPayload, NavGroup } from '../types.js';
import { hasAdminMenu } from './menuAccess.js';
import type { MenuAccess } from './menuAccess.js';
import type { NavView } from './useNavPreferences.js';

/** The menus this person sees, and which of the two is showing. */
export function useMenus({ access, modulesMeta, navView }: { access: MenuAccess; modulesMeta: ModuleStatusPayload[]; navView: NavView }) {
  const { staffModuleMenus, memberModuleMenus } = useMemo(() => {
    // Residents see what a menu is for ("Report an Issue"); staff see the department's name.
    const buildMenus = (predicate: (group: NavGroup) => boolean, useGroupLabel = false) => modulesMeta
      .map(mod => {
        const groups = (mod.nav_groups || []).filter(predicate);
        return {
          id: mod.id,
          name: (useGroupLabel && groups[0]?.label) || mod.name,
          items: groups.flatMap(grp => grp.items || []),
        };
      })
      .filter(mod => mod.items.length > 0);
    return {
      staffModuleMenus: buildMenus(grp => grp.section_title === 'Staff'),
      memberModuleMenus: buildMenus(grp => grp.section_title !== 'Staff', true),
    };
  }, [modulesMeta]);

  const hasStaffView = staffModuleMenus.length > 0 || hasAdminMenu(access) || access.canManageBlog;
  const hasMemberView = memberModuleMenus.length > 0;
  const effectiveNavView: NavView = (hasStaffView && hasMemberView)
    ? navView
    : (hasStaffView ? 'staff' : 'member');
  const moduleMenus = effectiveNavView === 'staff' ? staffModuleMenus : memberModuleMenus;

  return { staffModuleMenus, memberModuleMenus, moduleMenus, hasStaffView, hasMemberView, effectiveNavView };
}
