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
import { hasPermission, isAdministrator } from '../api.js';
import type { ModuleStatusPayload, NavGroup, UserPayload } from '../types.js';
import type { NavView } from './useNavPreferences.js';

// The staff whose uploads are checked (each module's `StoredPdfKind` on the server)
const PDF_PERMISSIONS = ['agendas.manage', 'codification.manage', 'complaints.manage', 'notices.manage', 'permits.manage', 'records.manage'];

/** The menus this person sees, and which of the two is showing. */
export function useMenus({ me, modulesMeta, navView, openSubmenus }: {
  me: UserPayload | null; modulesMeta: ModuleStatusPayload[]; navView: NavView; openSubmenus: Record<string, boolean>;
}) {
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

  const isAdmin = isAdministrator(me);
  const canManageSettings = hasPermission(me, 'settings.manage');
  const canCheckPdfs = canManageSettings || PDF_PERMISSIONS.some((p) => hasPermission(me, p));
  const canVerifyAddresses = hasPermission(me, 'residents.verify');
  const canManageBilling = hasPermission(me, 'billing.manage');
  const canManageBlog = hasPermission(me, 'blog.manage');
  const hasAdminMenu = isAdmin || canCheckPdfs || canVerifyAddresses || canManageBilling;
  const hasStaffView = staffModuleMenus.length > 0 || hasAdminMenu || canManageBlog;
  const hasMemberView = memberModuleMenus.length > 0;
  const effectiveNavView: NavView = (hasStaffView && hasMemberView)
    ? navView
    : (hasStaffView ? 'staff' : 'member');
  const moduleMenus = effectiveNavView === 'staff' ? staffModuleMenus : memberModuleMenus;

  const collapsibleGroupIds = useMemo(() => {
    const ids = moduleMenus.filter(m => m.items.length > 1).map(m => m.id);
    if (effectiveNavView === 'staff' && hasAdminMenu) {
      ids.push('admin-site-access', 'admin-compliance-system');
    }
    return ids;
  }, [moduleMenus, effectiveNavView, hasAdminMenu]);

  const allGroupsOpen = collapsibleGroupIds.length > 0 && collapsibleGroupIds.every(id => !!openSubmenus[id]);

  return {
    staffModuleMenus, memberModuleMenus, isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses, canManageBilling, canManageBlog,
    hasAdminMenu,
    hasStaffView, hasMemberView, effectiveNavView, moduleMenus, collapsibleGroupIds, allGroupsOpen,
  };
}
