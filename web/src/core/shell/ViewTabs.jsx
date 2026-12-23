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

/** Switches between the staff menu and the resident menu. */
export default function ViewTabs({ effectiveNavView, setNavView, activeSection, memberModuleMenus, hash, navigate }) {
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
    const isMemberRoute = activeSection === 'my-account'
      || memberModuleMenus.some((m) => m.items.some((it) => it.section === activeSection || it.section === clean));
    if (!isMemberRoute) {
      if (activeSection === 'permits-review') navigate('#my-permits');
      else if (activeSection === 'complaints-manage') navigate('#my-complaints');
      else navigate('#my-account');
    }
  };
  return (
    <div
      role="tablist"
      aria-label="Workspace view"
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          e.preventDefault();
          const nextView = effectiveNavView === 'staff' ? 'member' : 'staff';
          setNavView(nextView);
          const buttons = e.currentTarget.querySelectorAll('[role="tab"]');
          /** @type {HTMLElement | undefined} */ (buttons[nextView === 'staff' ? 0 : 1])?.focus();
        }
      }}
      style={{
        display: 'grid',
        gridTemplateColumns: '1fr 1fr',
        gap: '.25rem',
        padding: '.25rem',
        background: 'var(--cd-slate-100)',
        borderRadius: '8px',
        marginBottom: '.55rem',
      }}
    >
      <button
        type="button"
        role="tab"
        aria-selected={effectiveNavView === 'staff'}
        className="view-tab"
        tabIndex={effectiveNavView === 'staff' ? 0 : -1}
        onClick={showStaff}
        style={{
          margin: 0,
          padding: '.35rem .4rem',
          fontSize: '.78rem',
          fontWeight: effectiveNavView === 'staff' ? 700 : 500,
          borderRadius: '6px',
          border: 'none',
          textAlign: 'center',
          background: effectiveNavView === 'staff' ? 'var(--cd-white)' : 'transparent',
          color: effectiveNavView === 'staff' ? 'var(--cd-slate-900)' : 'var(--cd-slate-600)',
          cursor: 'pointer',
        }}
      >
        Staff / Admin
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={effectiveNavView === 'member'}
        className="view-tab"
        tabIndex={effectiveNavView === 'member' ? 0 : -1}
        onClick={showMember}
        style={{
          margin: 0,
          padding: '.35rem .4rem',
          fontSize: '.78rem',
          fontWeight: effectiveNavView === 'member' ? 700 : 500,
          borderRadius: '6px',
          border: 'none',
          textAlign: 'center',
          background: effectiveNavView === 'member' ? 'var(--cd-white)' : 'transparent',
          color: effectiveNavView === 'member' ? 'var(--cd-slate-900)' : 'var(--cd-slate-600)',
          cursor: 'pointer',
        }}
      >
        Resident / Member
      </button>
    </div>
  );
}
