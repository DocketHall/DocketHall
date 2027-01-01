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

/* Which entries of the workspace menu are shown, for the Simple/Full setting and what was typed in the filter. */

import type { ActiveNavMeta, ModuleMenuData, NavItem } from '../componentTypes.js';
import type { MenuAccess } from './menuAccess.js';
import { ADVANCED_SECTIONS } from './constants.js';
import { hasEveryWord } from '../searchWords.js';

/** What decides which entries of a module are shown. */
export interface MenuView {
  menuFilter: string;
  effectiveNavView: string;
  uiMode: string;
  activeNavMeta?: ActiveNavMeta | null;
  frontendMods: Record<string, { advancedSections?: string[] }>;
}

export interface AdminGroupData {
  id: string;
  label: string;
  items: NavItem[];
}

/** The entries of a module that pass the Simple/Full setting and the menu filter. */
export function shownItems(mod: ModuleMenuData, { menuFilter, effectiveNavView, uiMode, activeNavMeta, frontendMods }: MenuView) {
  const q = menuFilter.trim().toLowerCase();
  const advanced = new Set(Object.values(frontendMods).flatMap(m => m.advancedSections || []));
  const modeItems = (effectiveNavView === 'staff' && uiMode === 'simple' && !q)
    ? mod.items.filter(it => !advanced.has(it.section) || it.section === activeNavMeta?.section)
    : mod.items;
  if (modeItems.length === 0) return null;
  const visibleItems = modeItems.filter(it => hasEveryWord(q, mod.name, it.label));
  if (visibleItems.length === 0) return null;
  return { q, modeItems, visibleItems };
}

/** The entries whose switch is on. */
const present = (items: (NavItem | false | undefined)[]) => items.filter(Boolean) as NavItem[]; // Boolean drops the rest

export function adminGroups({ isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses, canManageBilling }: MenuAccess): AdminGroupData[] {
  const adminGroups = [
    {
      id: 'admin-site-access',
      label: 'Site & Access',
      items: present([
        canManageSettings && { section: 'preferences-general', label: 'General & Branding' },
        isAdmin && { section: 'users', label: 'Manage Users' },
        (canVerifyAddresses || canManageSettings) && { section: 'resident-addresses', label: 'Resident Addresses' },
        isAdmin && { section: 'modules', label: 'Manage Modules' },
        isAdmin && { section: 'integrations', label: 'Email & Integrations' },
      ]),
    },
    {
      id: 'admin-compliance-system',
      label: 'Compliance & System',
      items: present([
        canCheckPdfs && { section: 'pdf-accessibility', label: 'PDF Accessibility' },
        canManageSettings && { section: 'sla-rules', label: 'SLA & Escalations' },
        canManageBilling && { section: 'automatic-late-fees', label: 'Automatic Late Fees' },
        isAdmin && { section: 'audit', label: 'Audit Log' },
        canManageSettings && { section: 'preferences-backup', label: 'Backup & Restore' },
      ]),
    },
  ];
  return adminGroups;
}

/** The entries of one administration group that pass the Simple/Full setting and the menu filter. */
export function shownAdminItems(grp: AdminGroupData, { menuFilter, uiMode, activeSection }: { menuFilter: string; uiMode: string; activeSection: string }) {
  const modeItems = (uiMode === 'simple' && !menuFilter.trim())
    ? grp.items.filter(it => !ADVANCED_SECTIONS.has(it.section) || it.section === activeSection)
    : grp.items;
  return modeItems.filter(it => hasEveryWord(menuFilter, 'administration', grp.label, it.label));
}
