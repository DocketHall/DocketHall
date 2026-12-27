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
import type { ComponentProps, CSSProperties, Ref } from 'react';
import type { ModuleMenuData } from '../componentTypes.js';
import ServiceIcon from '../ServiceIcon.jsx';
import AdminMenu from './AdminMenu.jsx';
import MenuModeSwitch from './MenuModeSwitch.jsx';
import ModuleMenu from './ModuleMenu.jsx';
import { adminGroups, shownAdminItems, shownItems } from './menuMatches.js';
import NavLink from './NavLink.jsx';
import ViewTabs from './ViewTabs.jsx';
import { SEARCH_LENGTH } from '../searchWords.js';

/** The filter box and the button that opens or closes every group. */
type SideNavProps = ComponentProps<typeof ViewTabs> & ComponentProps<typeof MenuModeSwitch>
  & ComponentProps<typeof AdminMenu> & Omit<ComponentProps<typeof ModuleMenu>, 'mod'> & {
    navRef?: Ref<HTMLElement>;
    mobileNavOpen: boolean;
    mobileNavTop: number;
    hasStaffView: boolean;
    hasMemberView: boolean;
    moduleMenus: ModuleMenuData[];
    hasAdminMenu: boolean;
    canManageBlog?: boolean;
    setMenuFilter: (filter: string) => void;
    collapsibleGroupIds: string[];
    allGroupsOpen: boolean;
  };

function MenuTools(props: SideNavProps) {
  const {
    moduleMenus, hasAdminMenu, canManageBlog, menuFilter, setMenuFilter, collapsibleGroupIds,
    allGroupsOpen, setOpenSubmenus,
  } = props;
  return (
    <>
      {(moduleMenus.reduce((acc, m) => acc + m.items.length, 0) >= 6 || hasAdminMenu || canManageBlog) && (
        <input
          maxLength={SEARCH_LENGTH}
          type="search"
          className="nav-filter"
          aria-label="Filter navigation menu"
          placeholder="Filter menu..."
          value={menuFilter}
          onChange={(e) => setMenuFilter(e.target.value)}
        />
      )}
      {collapsibleGroupIds.length >= 2 && !menuFilter.trim() && (
        <div className="between">
          <span className="kicker">
            Modules
          </span>
          <button
            type="button"
            onClick={() => {
              const nextVal = !allGroupsOpen;
              setOpenSubmenus(prev => {
                const next = { ...prev };
                for (const id of collapsibleGroupIds) next[id] = nextVal;
                return next;
              });
            }}
            className="link-btn fit-width text-xs"
          >
            {allGroupsOpen ? 'Collapse all' : 'Expand all'}
          </button>
        </div>
      )}
    </>
  );
}

/** Whether the filter leaves none of the entries. Help is always there and is not one of them. */
function nothingFound(props: SideNavProps) {
  if (!props.menuFilter.trim() || props.moduleMenus.some((mod) => shownItems(mod, { ...props, mod }))) return false;
  const admin = props.effectiveNavView === 'staff' && props.hasAdminMenu ? adminGroups(props) : [];
  return !admin.some((grp) => shownAdminItems(grp, props).length);
}

export default function SideNav(props: SideNavProps) {
  const { navRef, mobileNavOpen, mobileNavTop, hasStaffView, hasMemberView, effectiveNavView, activeSection, hash, navigate, moduleMenus, hasAdminMenu } = props;
  return (
    <nav
      id="menu"
      ref={navRef}
      aria-label="Workspace navigation"
      className={mobileNavOpen ? 'mobile-open' : ''}
      style={{ '--nav-top': `${mobileNavTop}px` } as CSSProperties} // React's type has no custom properties
    >
      {hasStaffView && hasMemberView && <ViewTabs {...props} />}
      {effectiveNavView === 'staff' && <MenuModeSwitch {...props} />}
      {(effectiveNavView === 'member' || !hasStaffView) && (
        <div className="ruled gap-below-sm">
          <NavLink
            section="my-account"
            active={activeSection === 'my-account' && hash.split('?')[0] !== 'my-account/contractor'}
            navigate={navigate}
          >
            <ServiceIcon id="account" size={15} />
            <span>My Account</span>
          </NavLink>
        </div>
      )}
      <MenuTools {...props} />
      {moduleMenus.map(mod => <ModuleMenu key={mod.id} {...props} mod={mod} />)}

      {effectiveNavView === 'staff' && hasAdminMenu && <AdminMenu {...props} />}
      <p className="muted small-text flush" role="status">
        {nothingFound(props) && `Nothing in the menu matches “${props.menuFilter.trim()}”.`}
      </p>

      <NavLink section="help" active={activeSection === 'help'} navigate={navigate}>
        <ServiceIcon id="help" size={15} />
        <span>Help</span>
      </NavLink>
    </nav>
  );
}
