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

import React from 'react';
import type { Navigate, NavItem, OpenSubmenus, Setter } from '../componentTypes.js';
import ServiceIcon from '../ServiceIcon.jsx';
import NavLink from './NavLink.jsx';
import { ADVANCED_SECTIONS } from './constants.js';

interface AdminAccess {
  isAdmin?: boolean;
  canManageSettings?: boolean;
  canCheckPdfs?: boolean;
  canVerifyAddresses?: boolean;
  canManageBilling?: boolean;
}

type AdminItem = NavItem;

interface AdminGroupData {
  id: string;
  label: string;
  items: AdminItem[];
}

interface AdminMenuProps extends AdminAccess {
  menuFilter: string;
  uiMode: string;
  activeSection: string;
  openSubmenus: OpenSubmenus;
  setOpenSubmenus: Setter<OpenSubmenus>;
  navigate: Navigate;
}

/** The entries whose switch is on. */
const present = (items: (AdminItem | false | undefined)[]) => items.filter(Boolean) as AdminItem[]; // Boolean drops the rest

function adminGroups({ isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses, canManageBilling }: AdminAccess): AdminGroupData[] {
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

function AdminGroup({ grp, idx, menuFilter, uiMode, activeSection, openSubmenus, setOpenSubmenus, navigate }: AdminMenuProps & { grp: AdminGroupData; idx: number }) {
  const q = menuFilter.trim().toLowerCase();
  const modeItems = (uiMode === 'simple' && !q)
    ? grp.items.filter(it => !ADVANCED_SECTIONS.has(it.section) || it.section === activeSection)
    : grp.items;
  let visibleItems = modeItems;
  if (q && !(grp.label.toLowerCase().includes(q) || 'administration'.includes(q))) {
    visibleItems = modeItems.filter(it => it.label.toLowerCase().includes(q));
  }
  if (visibleItems.length === 0) return null;
  const grpActive = grp.items.some(it => it.section === activeSection);
  const grpOpen = q ? true : (openSubmenus[grp.id] !== undefined ? !!openSubmenus[grp.id] : grpActive);
  return (
    <div
      id={idx === 0 ? 'menu-admin' : `menu-${grp.id}`}
      style={idx === 0 ? { borderTop: '1px solid var(--cd-slate-200)', paddingTop: '.55rem', marginTop: '.4rem' } : { marginTop: '.2rem' }}
    >
      <button
        type="button"
        className="nav-parent kicker"
        aria-expanded={grpOpen}
        aria-controls={grpOpen ? `submenu-${grp.id}` : undefined}
        onClick={() => setOpenSubmenus(prev => ({ ...prev, [grp.id]: !grpOpen }))}
      >
        <span>{grp.label}</span>
        <span className="nav-arrow" aria-hidden="true">{grpOpen ? '▾' : '▸'}</span>
      </button>
      {grpOpen && (
        <div id={`submenu-${grp.id}`} className="nav-submenu">
          {visibleItems.map(it => (
            <NavLink key={it.section} section={it.section} active={activeSection === it.section} navigate={navigate}>
              <ServiceIcon id={it.icon || it.section} size={13} />
              <span className="wrap-anywhere">{it.label}</span>
            </NavLink>
          ))}
        </div>
      )}
    </div>
  );
}

/** Site administration, below the modules in the staff menu. */
export default function AdminMenu(props: AdminMenuProps) {
  return adminGroups(props).map((grp, idx) => <AdminGroup key={grp.id} {...props} grp={grp} idx={idx} />);
}
