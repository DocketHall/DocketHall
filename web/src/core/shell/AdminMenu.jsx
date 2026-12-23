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
import { ADVANCED_SECTIONS } from './constants.js';

function adminGroups({ isAdmin, canManageSettings, canCheckPdfs }) {
  const adminGroups = [
    {
      id: 'admin-site-access',
      label: 'Site & Access',
      items: [
        canManageSettings && { section: 'preferences-general', label: 'General & Branding' },
        isAdmin && { section: 'users', label: 'Manage Users' },
        isAdmin && { section: 'modules', label: 'Manage Modules' },
        isAdmin && { section: 'integrations', label: 'Email & Integrations' },
      ].filter(Boolean),
    },
    {
      id: 'admin-compliance-system',
      label: 'Compliance & System',
      items: [
        canCheckPdfs && { section: 'pdf-accessibility', label: 'PDF Accessibility' },
        canManageSettings && { section: 'sla-rules', label: 'SLA & Escalations' },
        isAdmin && { section: 'audit', label: 'Audit Log' },
        canManageSettings && { section: 'preferences-backup', label: 'Backup & Restore' },
      ].filter(Boolean),
    },
  ];
  return adminGroups;
}

function AdminGroup({ grp, idx, menuFilter, uiMode, activeSection, openSubmenus, setOpenSubmenus, navigate }) {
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
        className="nav-parent"
        aria-expanded={grpOpen}
        aria-controls={grpOpen ? `submenu-${grp.id}` : undefined}
        onClick={() => setOpenSubmenus(prev => ({ ...prev, [grp.id]: !grpOpen }))}
        style={{ fontWeight: 700, fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.05em', color: 'var(--cd-slate-600)' }}
      >
        <span>{grp.label}</span>
        <span className="nav-arrow" aria-hidden="true">{grpOpen ? '▾' : '▸'}</span>
      </button>
      {grpOpen && (
        <div id={`submenu-${grp.id}`} className="nav-submenu">
          {visibleItems.map(it => (
            <button
              key={it.section}
              type="button"
              className={activeSection === it.section ? 'active' : ''}
              aria-current={activeSection === it.section ? 'page' : undefined}
              onClick={() => navigate(`#${it.section}`)}
              style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
            >
              <ServiceIcon id={it.icon || it.section} size={13} />
              <span style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}>{it.label}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** Site administration, below the modules in the staff menu. */
export default function AdminMenu(props) {
  return adminGroups(props).map((grp, idx) => <AdminGroup key={grp.id} {...props} grp={grp} idx={idx} />);
}
