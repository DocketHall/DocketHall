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
import AdminMenu from './AdminMenu.jsx';
import MenuModeSwitch from './MenuModeSwitch.jsx';
import ModuleMenu from './ModuleMenu.jsx';
import ViewTabs from './ViewTabs.jsx';

/** The filter box and the button that opens or closes every group. */
function MenuTools(props) {
  const {
    moduleMenus, isAdmin, canCheckPdfs, canManageBlog, menuFilter, setMenuFilter, collapsibleGroupIds,
    allGroupsOpen, setOpenSubmenus,
  } = props;
  return (
    <>
      {(moduleMenus.reduce((acc, m) => acc + m.items.length, 0) >= 6 || isAdmin || canCheckPdfs || canManageBlog) && (
        <input
          type="search"
          className="nav-filter"
          aria-label="Filter navigation menu"
          placeholder="Filter menu..."
          value={menuFilter}
          onChange={(e) => setMenuFilter(e.target.value)}
        />
      )}
      {collapsibleGroupIds.length >= 2 && !menuFilter.trim() && (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '0 .4rem .25rem' }}>
          <span style={{ fontSize: '.68rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.06em', color: 'var(--cd-slate-600)' }}>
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
            style={{
              width: 'auto',
              background: 'none',
              border: 'none',
              padding: '4px 6px',
              minHeight: 24,
              margin: 0,
              fontSize: '.74rem',
              fontWeight: 500,
              color: 'var(--cd-slate-600)',
              cursor: 'pointer',
            }}
          >
            {allGroupsOpen ? 'Collapse all' : 'Expand all'}
          </button>
        </div>
      )}
    </>
  );
}

export default function SideNav(props) {
  const { navRef, mobileNavOpen, mobileNavTop, hasStaffView, hasMemberView, effectiveNavView, activeSection, hash, navigate, moduleMenus, isAdmin, canCheckPdfs } = props;
  return (
    <nav
      id="menu"
      ref={navRef}
      aria-label="Workspace navigation"
      className={mobileNavOpen ? 'mobile-open' : ''}
      style={/** @type {import('react').CSSProperties} */ ({ '--nav-top': `${mobileNavTop}px` })}
    >
      {hasStaffView && hasMemberView && <ViewTabs {...props} />}
      {effectiveNavView === 'staff' && <MenuModeSwitch {...props} />}
      {(effectiveNavView === 'member' || !hasStaffView) && (
        <div style={{ marginBottom: '.45rem', paddingBottom: '.45rem', borderBottom: '1px solid var(--cd-slate-200)' }}>
          <button
            type="button"
            className={activeSection === 'my-account' && hash.split('?')[0] !== 'my-account/contractor' ? 'active' : ''}
            aria-current={activeSection === 'my-account' && hash.split('?')[0] !== 'my-account/contractor' ? 'page' : undefined}
            onClick={() => navigate('#my-account')}
            style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
          >
            <ServiceIcon id="account" size={15} />
            <span>My Account</span>
          </button>
        </div>
      )}
      <MenuTools {...props} />
      {moduleMenus.map(mod => <ModuleMenu key={mod.id} {...props} mod={mod} />)}

      {effectiveNavView === 'staff' && (isAdmin || canCheckPdfs) && <AdminMenu {...props} />}

      <button
        type="button"
        className={activeSection === 'help' ? 'active' : ''}
        aria-current={activeSection === 'help' ? 'page' : undefined}
        onClick={() => navigate('#help')}
      >
        <ServiceIcon id="help" size={15} />
        <span>Help</span>
      </button>
    </nav>
  );
}
