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
import Tag from '../Tag.jsx';
import type { NavItem } from '../componentTypes.js';
import ServiceIcon from '../ServiceIcon.jsx';
import { isFeatureOn } from '../features.js';
import NavLink from './NavLink.jsx';
import { shownItems } from './menuMatches.js';
import type { ModuleMenuProps } from './menuMatches.js';
import { findNavItem } from './routes.js';

function SubmenuItem({ it, mod, hash, activeSection, navigate, badges, features }: ModuleMenuProps & { it: NavItem }) {
  const cleanHash = hash.split('?')[0];
  const isItemActive = !it.href && findNavItem([mod], cleanHash, activeSection)?.item === it;
  return (
    <NavLink section={it.section} href={it.href} active={isItemActive} navigate={navigate}>
      {<ServiceIcon id={it.icon || it.section} size={13} />}
      <span className="wrap-anywhere">{it.label}</span>
      {badges[it.badge!] > 0 && isFeatureOn(features, mod.id, it.badge!) && ( /* an item with no badge finds no count */
        <> <Tag tone="warn">{badges[it.badge!]}</Tag></>
      )}
    </NavLink>
  );
}

/** One module: a single link when it has one page, otherwise a group that opens. */
export default function ModuleMenu(props: ModuleMenuProps) {
  const { mod, hash, activeSection, navigate, effectiveNavView, openSubmenus, setOpenSubmenus } = props;
  const shown = shownItems(mod, props);
  if (!shown) return null;
  const { q, modeItems, visibleItems } = shown;
  const cleanHash = hash.split('?')[0];

  if (modeItems.length === 1) {
    const it = visibleItems[0];
    return (
      <NavLink
        section={it.section}
        href={it.href}
        active={!it.href && (activeSection === it.section || cleanHash === it.section)}
        navigate={navigate}
        title={it.label}
      >
        <ServiceIcon id={it.icon || mod.id} size={15} />
        <span className="wrap-anywhere">
          {effectiveNavView === 'member' ? it.label : mod.name}
        </span>
      </NavLink>
    );
  }

  const hasActiveChild = findNavItem([mod], cleanHash, activeSection) !== null;
  const isOpen = q ? true : (openSubmenus[mod.id] !== undefined ? !!openSubmenus[mod.id] : hasActiveChild);
  return (
    <div className="nav-group">
      <button
        type="button"
        className="nav-parent"
        aria-expanded={isOpen}
        aria-controls={isOpen ? `submenu-${mod.id}` : undefined}
        onClick={() => setOpenSubmenus(prev => ({ ...prev, [mod.id]: !isOpen }))}
        title={mod.name}
      >
        <span className="nav-parent-label">
          <ServiceIcon id={mod.id} size={15} />
          <span>{mod.name}</span>
        </span>
        <span className="nav-arrow" aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
      </button>
      {isOpen && (
        <div id={`submenu-${mod.id}`} className="nav-submenu">
          {visibleItems.map(it => <SubmenuItem key={it.section} it={it} {...props} mod={mod} />)}
        </div>
      )}
    </div>
  );
}
