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
import ServiceIcon from '../ServiceIcon.jsx';
import NavLink from './NavLink.jsx';
import type { Navigate, OpenSubmenus, Setter } from '../componentTypes.js';
import { adminGroups, shownAdminItems } from './menuMatches.js';
import type { AdminGroupData } from './menuMatches.js';
import type { MenuAccess } from './menuAccess.js';

interface AdminMenuProps {
  access: MenuAccess;
  menuFilter: string;
  uiMode: string;
  activeSection: string;
  openSubmenus: OpenSubmenus;
  setOpenSubmenus: Setter<OpenSubmenus>;
  navigate: Navigate;
}

function AdminGroup({ grp, idx, menuFilter, uiMode, activeSection, openSubmenus, setOpenSubmenus, navigate }: Omit<AdminMenuProps, 'access'> & { grp: AdminGroupData; idx: number }) {
  const q = menuFilter.trim();
  const visibleItems = shownAdminItems(grp, { menuFilter, uiMode, activeSection });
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
export default function AdminMenu({ access, ...props }: AdminMenuProps) {
  return adminGroups(access).map((grp, idx) => <AdminGroup key={grp.id} {...props} grp={grp} idx={idx} />);
}
