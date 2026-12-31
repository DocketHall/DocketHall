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

import React, { useState } from 'react';
import type { CSSProperties, Ref } from 'react';
import type { ActiveNavMeta, Features, ModuleMenuData, Navigate, OpenSubmenus, Setter } from '../componentTypes.js';
import ServiceIcon from '../ServiceIcon.jsx';
import AdminMenu from './AdminMenu.jsx';
import MenuModeSwitch from './MenuModeSwitch.jsx';
import ModuleMenu from './ModuleMenu.jsx';
import { hasAdminMenu } from './menuAccess.js';
import type { MenuAccess } from './menuAccess.js';
import { adminGroups, shownAdminItems, shownItems } from './menuMatches.js';
import type { MenuView } from './menuMatches.js';
import NavLink from './NavLink.jsx';
import ViewTabs from './ViewTabs.jsx';
import type { useMenus } from './useMenus.js';
import type { useNavPreferences } from './useNavPreferences.js';
import { SEARCH_LENGTH } from '../searchWords.js';

interface SideNavProps {
  navRef?: Ref<HTMLElement>;
  mobileNavOpen: boolean;
  mobileNavTop: number;
  menus: ReturnType<typeof useMenus>;
  access: MenuAccess;
  prefs: ReturnType<typeof useNavPreferences>;
  frontendMods: MenuView['frontendMods'];
  badges: Record<string, number>;
  features: Features;
  path: string;
  activeSection: string;
  activeNavMeta?: ActiveNavMeta | null;
  navigate: Navigate;
}

function FilterBox({ value, onChange }: { value: string; onChange: (filter: string) => void }) {
  return (
    <input
      maxLength={SEARCH_LENGTH}
      type="search"
      className="nav-filter"
      aria-label="Filter navigation menu"
      placeholder="Filter menu..."
      value={value}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

/** The button that opens or closes every group. */
function AllGroups({ moduleMenus, withAdmin, openSubmenus, setOpenSubmenus }: {
  moduleMenus: ModuleMenuData[]; withAdmin: boolean; openSubmenus: OpenSubmenus; setOpenSubmenus: Setter<OpenSubmenus>;
}) {
  const ids = [
    ...moduleMenus.filter((mod) => mod.items.length > 1).map((mod) => mod.id),
    ...(withAdmin ? ['admin-site-access', 'admin-compliance-system'] : []),
  ];
  if (ids.length < 2) return null;
  const allOpen = ids.every((id) => openSubmenus[id]);
  return (
    <div className="between">
      <span className="kicker">
        Modules
      </span>
      <button
        type="button"
        onClick={() => setOpenSubmenus((prev) => ({ ...prev, ...Object.fromEntries(ids.map((id) => [id, !allOpen])) }))}
        className="link-btn fit-width text-xs"
      >
        {allOpen ? 'Collapse all' : 'Expand all'}
      </button>
    </div>
  );
}

export default function SideNav({
  navRef, mobileNavOpen, mobileNavTop, menus, access, prefs, frontendMods, badges, features, path, activeSection, activeNavMeta, navigate,
}: SideNavProps) {
  const [menuFilter, setMenuFilter] = useState('');
  const { moduleMenus, memberModuleMenus, hasStaffView, hasMemberView, effectiveNavView } = menus;
  const { uiMode, setUiMode, setNavView, openSubmenus, setOpenSubmenus } = prefs;
  const view = { menuFilter, effectiveNavView, uiMode, activeNavMeta, frontendMods };
  const isStaffMenu = effectiveNavView === 'staff';
  const showsAdmin = isStaffMenu && hasAdminMenu(access);
  const entries = moduleMenus.reduce((count, mod) => count + mod.items.length, 0);
  // Help is always there and is not one of the entries.
  const found = moduleMenus.some((mod) => shownItems(mod, view))
    || (showsAdmin && adminGroups(access).some((grp) => shownAdminItems(grp, { menuFilter, uiMode, activeSection }).length));
  return (
    <nav
      id="menu"
      ref={navRef}
      aria-label="Workspace navigation"
      className={mobileNavOpen ? 'mobile-open' : ''}
      style={{ '--nav-top': `${mobileNavTop}px` } as CSSProperties} // React's type has no custom properties
    >
      {hasStaffView && hasMemberView && (
        <ViewTabs
          effectiveNavView={effectiveNavView} setNavView={setNavView} activeSection={activeSection}
          memberModuleMenus={memberModuleMenus} path={path} navigate={navigate}
        />
      )}
      {isStaffMenu && <MenuModeSwitch uiMode={uiMode} setUiMode={setUiMode} />}
      {(!isStaffMenu || !hasStaffView) && (
        <div className="ruled gap-below-sm">
          <NavLink
            section="my-account"
            active={activeSection === 'my-account' && !path.startsWith('my-account/')}
            navigate={navigate}
          >
            <ServiceIcon id="account" size={15} />
            <span>My Account</span>
          </NavLink>
        </div>
      )}
      {(entries >= 6 || hasAdminMenu(access) || access.canManageBlog) && <FilterBox value={menuFilter} onChange={setMenuFilter} />}
      {!menuFilter.trim() && (
        <AllGroups moduleMenus={moduleMenus} withAdmin={showsAdmin} openSubmenus={openSubmenus} setOpenSubmenus={setOpenSubmenus} />
      )}
      {moduleMenus.map((mod) => (
        <ModuleMenu
          key={mod.id} mod={mod} view={view} path={path} activeSection={activeSection} navigate={navigate}
          badges={badges} features={features} openSubmenus={openSubmenus} setOpenSubmenus={setOpenSubmenus}
        />
      ))}

      {showsAdmin && (
        <AdminMenu
          access={access} menuFilter={menuFilter} uiMode={uiMode} activeSection={activeSection}
          openSubmenus={openSubmenus} setOpenSubmenus={setOpenSubmenus} navigate={navigate}
        />
      )}
      <p className="muted small-text flush" role="status">
        {menuFilter.trim() && !found && `Nothing in the menu matches “${menuFilter.trim()}”.`}
      </p>

      <NavLink section="help" active={activeSection === 'help'} navigate={navigate}>
        <ServiceIcon id="help" size={15} />
        <span>Help</span>
      </NavLink>
    </nav>
  );
}
