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

import type { ActiveNavMeta, Features, ModuleMenuData, Navigate, NavItem, OpenSubmenus, Setter } from '../componentTypes.js';
import { ADVANCED_SECTIONS } from './constants.js';

export interface ModuleMenuProps {
  mod: ModuleMenuData;
  hash: string;
  activeSection: string;
  navigate: Navigate;
  badges: Record<string, number>;
  features: Features;
  menuFilter: string;
  effectiveNavView: string;
  uiMode: string;
  activeNavMeta?: ActiveNavMeta | null;
  frontendMods: Record<string, { advancedSections?: string[] }>;
  openSubmenus: OpenSubmenus;
  setOpenSubmenus: Setter<OpenSubmenus>;
}

interface AdminAccess {
  isAdmin?: boolean;
  canManageSettings?: boolean;
  canCheckPdfs?: boolean;
  canVerifyAddresses?: boolean;
  canManageBilling?: boolean;
}

export interface AdminGroupData {
  id: string;
  label: string;
  items: NavItem[];
}

export interface AdminMenuProps extends AdminAccess {
  menuFilter: string;
  uiMode: string;
  activeSection: string;
  openSubmenus: OpenSubmenus;
  setOpenSubmenus: Setter<OpenSubmenus>;
  navigate: Navigate;
}

/** The entries of a module that pass the Simple/Full setting and the menu filter. */
export function shownItems(mod: ModuleMenuData, { menuFilter, effectiveNavView, uiMode, activeNavMeta, frontendMods }: ModuleMenuProps) {
  const q = menuFilter.trim().toLowerCase();
  const advanced = new Set(Object.values(frontendMods).flatMap(m => m.advancedSections || []));
  const modeItems = (effectiveNavView === 'staff' && uiMode === 'simple' && !q)
    ? mod.items.filter(it => !advanced.has(it.section) || it.section === activeNavMeta?.section)
    : mod.items;
  if (modeItems.length === 0) return null;
  const modMatches = !q || mod.name.toLowerCase().includes(q);
  const visibleItems = q
    ? (modMatches ? modeItems : modeItems.filter(it => it.label.toLowerCase().includes(q)))
    : modeItems;
  if (visibleItems.length === 0) return null;
  return { q, modeItems, visibleItems };
}

/** The entries whose switch is on. */
const present = (items: (NavItem | false | undefined)[]) => items.filter(Boolean) as NavItem[]; // Boolean drops the rest

export function adminGroups({ isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses, canManageBilling }: AdminAccess): AdminGroupData[] {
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
export function shownAdminItems(grp: AdminGroupData, { menuFilter, uiMode, activeSection }: Pick<AdminMenuProps, 'menuFilter' | 'uiMode' | 'activeSection'>) {
  const q = menuFilter.trim().toLowerCase();
  const modeItems = (uiMode === 'simple' && !q)
    ? grp.items.filter(it => !ADVANCED_SECTIONS.has(it.section) || it.section === activeSection)
    : grp.items;
  let visibleItems = modeItems;
  if (q && !(grp.label.toLowerCase().includes(q) || 'administration'.includes(q))) {
    visibleItems = modeItems.filter(it => it.label.toLowerCase().includes(q));
  }
  return visibleItems;
}
