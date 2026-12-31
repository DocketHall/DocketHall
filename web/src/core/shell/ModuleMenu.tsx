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
import type { Features, ModuleMenuData, Navigate, NavItem, OpenSubmenus, Setter } from '../componentTypes.js';
import ServiceIcon from '../ServiceIcon.jsx';
import { isFeatureOn } from '../features.js';
import NavLink from './NavLink.jsx';
import { shownItems } from './menuMatches.js';
import type { MenuView } from './menuMatches.js';
import { findNavItem } from './routes.js';

interface ModuleMenuProps {
  mod: ModuleMenuData;
  /** Which of the entries are shown. */
  view: MenuView;
  path: string;
  activeSection: string;
  navigate: Navigate;
  badges: Record<string, number>;
  features: Features;
  openSubmenus: OpenSubmenus;
  setOpenSubmenus: Setter<OpenSubmenus>;
}

type SubmenuItemProps = Omit<ModuleMenuProps, 'view' | 'openSubmenus' | 'setOpenSubmenus'> & { it: NavItem };

function SubmenuItem({ it, mod, path, activeSection, navigate, badges, features }: SubmenuItemProps) {
    const isItemActive = !it.href && findNavItem([mod], path, activeSection)?.item === it;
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
export default function ModuleMenu({ mod, view, path, activeSection, navigate, badges, features, openSubmenus, setOpenSubmenus }: ModuleMenuProps) {
  const shown = shownItems(mod, view);
  if (!shown) return null;
  const { q, modeItems, visibleItems } = shown;
  
  if (modeItems.length === 1) {
    const it = visibleItems[0];
    return (
      <NavLink
        section={it.section}
        href={it.href}
        active={!it.href && (activeSection === it.section || path === it.section)}
        navigate={navigate}
        title={it.label}
      >
        <ServiceIcon id={it.icon || mod.id} size={15} />
        <span className="wrap-anywhere">
          {view.effectiveNavView === 'member' ? it.label : mod.name}
        </span>
      </NavLink>
    );
  }

  const hasActiveChild = findNavItem([mod], path, activeSection) !== null;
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
          {visibleItems.map(it => (
            <SubmenuItem key={it.section} it={it} mod={mod} path={path} activeSection={activeSection} navigate={navigate} badges={badges} features={features} />
          ))}
        </div>
      )}
    </div>
  );
}
