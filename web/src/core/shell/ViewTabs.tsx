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
import type { ModuleMenuData, Navigate, NavView } from '../componentTypes.js';

/** Switches between the staff menu and the resident menu. */
interface ViewTabsProps {
  effectiveNavView: string;
  setNavView: (view: NavView) => void;
  activeSection: string;
  memberModuleMenus: ModuleMenuData[];
  hash: string;
  navigate: Navigate;
}

export default function ViewTabs({ effectiveNavView, setNavView, activeSection, memberModuleMenus, hash, navigate }: ViewTabsProps) {
  const showStaff = () => {
    setNavView('staff');
    const isMemberOnly = activeSection === 'my-account' || memberModuleMenus.some((m) => m.items.some((it) => it.section === activeSection));
    if (isMemberOnly) {
      if (activeSection === 'my-permits') navigate('#permits-review');
      else if (activeSection === 'my-complaints') navigate('#complaints-manage');
      else navigate('#action-items');
    }
  };
  const showMember = () => {
    setNavView('member');
    const clean = hash.split('?')[0];
    const inMenu = (section: string) => memberModuleMenus.some((m) => m.items.some((it) => it.section === section));
    const isMemberRoute = activeSection === 'my-account' || inMenu(activeSection) || inMenu(clean);
    if (!isMemberRoute) {
      if (activeSection === 'permits-review' && inMenu('my-permits')) navigate('#my-permits');
      else if (activeSection === 'complaints-manage') navigate('#my-complaints');
      else navigate('#my-account');
    }
  };
  return (
    // The arrow keys change only the menu, and a click also opens the page of that view, so this is not a TabList.
    <div
      role="tablist"
      aria-label="Workspace view"
      onKeyDown={(e) => {
        if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
          e.preventDefault();
          // Home is the first tab and End the last; with two tabs, either arrow goes to the other one.
          const other = effectiveNavView === 'staff' ? 'member' : 'staff';
          const nextView = e.key === 'Home' ? 'staff' : e.key === 'End' ? 'member' : other;
          setNavView(nextView);
          const buttons = e.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]');
          buttons[nextView === 'staff' ? 0 : 1]?.focus();
        }
      }}
      className="tabs"
    >
      <button
        type="button"
        role="tab"
        aria-selected={effectiveNavView === 'staff'}
        className={effectiveNavView === 'staff' ? 'active' : undefined}
        tabIndex={effectiveNavView === 'staff' ? 0 : -1}
        onClick={showStaff}
      >
        Staff / Admin
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={effectiveNavView === 'member'}
        className={effectiveNavView === 'member' ? 'active' : undefined}
        tabIndex={effectiveNavView === 'member' ? 0 : -1}
        onClick={showMember}
      >
        Resident / Member
      </button>
    </div>
  );
}
