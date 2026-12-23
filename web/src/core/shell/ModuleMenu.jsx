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
import { isFeatureOn } from '../features.js';

function SubmenuItem({ it, mod, hash, activeSection, navigate, badges, features }) {
  const cleanHash = hash.split('?')[0];
  const isItemActive = cleanHash === it.section || (activeSection === it.section && !mod.items.some((other) => other.section === cleanHash));
  return (
    <button
      type="button"
      className={isItemActive ? 'active' : ''}
      aria-current={isItemActive ? 'page' : undefined}
      onClick={() => navigate(`#${it.section}`)}
      style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
    >
      {<ServiceIcon id={it.icon || it.section} size={13} />}
      <span style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}>{it.label}</span>
      {badges[it.badge] > 0 && isFeatureOn(features, mod.id, it.badge) && (
        <> <span className="badge draft">{badges[it.badge]}</span></>
      )}
    </button>
  );
}

/** The entries of a module that pass the Simple/Full setting and the menu filter. */
function shownItems(mod, { menuFilter, effectiveNavView, uiMode, activeNavMeta, frontendMods }) {
  const q = menuFilter.trim().toLowerCase();
  const advanced = new Set(Object.values(frontendMods).flatMap(m => m.advancedSections || []));
  const modeItems = (effectiveNavView === 'staff' && uiMode === 'simple' && !q)
    ? mod.items.filter(it => !advanced.has(it.section) || it.section === activeNavMeta?.section)
    : mod.items;
  if (modeItems.length === 0) return null;
  const modMatches = !q || mod.name.toLowerCase().includes(q);
  const visibleItems = q
    ? (modMatches ? modeItems : modeItems.filter(it => it.label.toLowerCase().includes(q)))
    : modeItems;
  if (visibleItems.length === 0) return null;
  return { q, modeItems, visibleItems };
}

/** One module: a single button when it has one page, otherwise a group that opens. */
export default function ModuleMenu(props) {
  const { mod, hash, activeSection, navigate, effectiveNavView, openSubmenus, setOpenSubmenus } = props;
  const shown = shownItems(mod, props);
  if (!shown) return null;
  const { q, modeItems, visibleItems } = shown;
  const cleanHash = hash.split('?')[0];

  if (modeItems.length === 1) {
    const it = visibleItems[0];
    return (
      <button
        type="button"
        className={activeSection === it.section || cleanHash === it.section ? 'active' : ''}
        aria-current={activeSection === it.section || cleanHash === it.section ? 'page' : undefined}
        onClick={() => navigate(`#${it.section}`)}
        title={it.label}
      >
        <ServiceIcon id={it.icon || mod.id} size={15} />
        <span style={{ overflowWrap: 'anywhere' }}>
          {effectiveNavView === 'member' ? it.label : mod.name}
        </span>
      </button>
    );
  }

  const hasActiveChild = mod.items.some(it => it.section === cleanHash || it.section === activeSection);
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
          {visibleItems.map(it => <SubmenuItem key={it.section} it={it} mod={mod} {...props} />)}
        </div>
      )}
    </div>
  );
}
