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

import { useEffect, useMemo } from 'react';
import { resolveNavMeta } from '../routeMeta.js';
import type { ModuleMenu, NavMeta } from '../routeMeta.js';
import type { NavView } from './useNavPreferences.js';
import { setSectionTitle } from '../pageTitle.js';
import { findNavItem } from './routes.js';

/** Where the current page sits in the menus, which menu shows it, and the browser title. */
export function useActivePage({ hash, menus, activeSection, routeMissing, setNavView, cityTitle }: {
  hash: string;
  menus: { moduleMenus: ModuleMenu[]; staffModuleMenus: ModuleMenu[]; memberModuleMenus: ModuleMenu[] };
  activeSection: string | null | undefined;
  routeMissing: boolean;
  setNavView: (view: NavView) => void;
  cityTitle: string;
}) {
  const { moduleMenus, staffModuleMenus, memberModuleMenus } = menus;

  const activeNavMeta = useMemo((): NavMeta | null => {
    if (routeMissing) return { groupLabel: 'Workspace', itemLabel: 'Page not found' };
    // Look in both views: a member page can be opened while the Staff menu is showing.
    const cleanHash = hash.split('?')[0];
    const found = findNavItem([...moduleMenus, ...staffModuleMenus, ...memberModuleMenus], cleanHash, activeSection);
    if (found) {
      return {
        groupLabel: found.mod.name,
        itemLabel: found.item.label,
        section: found.item.section,
        recordId: cleanHash.match(/\/(\d+)(?:\/|$)/)?.[1] || '',
      };
    }
    return resolveNavMeta({ routePath: cleanHash, activeSection, menus: [] });
  }, [hash, moduleMenus, staffModuleMenus, memberModuleMenus, activeSection, routeMissing]);

  // Opening a page that only the other menu lists switches to that menu, so it is highlighted.
  useEffect(() => {
    const route = hash.split('?')[0];
    if (!activeSection || findNavItem(moduleMenus, route, activeSection)) return;
    if (findNavItem(memberModuleMenus, route, activeSection)) setNavView('member');
    else if (findNavItem(staffModuleMenus, route, activeSection)) setNavView('staff');
  }, [hash, activeSection, moduleMenus, memberModuleMenus, staffModuleMenus, setNavView]);

  const sectionTitle = activeNavMeta ? `${activeNavMeta.itemLabel}${activeNavMeta.recordId ? ` #${activeNavMeta.recordId}` : ''}` : '';
  useEffect(() => {
    const baseTitle = cityTitle ? `${cityTitle} - DocketHall` : 'DocketHall';
    setSectionTitle(sectionTitle, baseTitle);
  }, [sectionTitle, cityTitle]);

  return { activeNavMeta, sectionTitle };
}
