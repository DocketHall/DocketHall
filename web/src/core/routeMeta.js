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

// The name of the open section, for the document title and the route announcement.
const FALLBACK = {
  users: ['Administration', 'Manage Users'],
  'resident-addresses': ['Administration', 'Resident Addresses'],
  modules: ['Administration', 'Manage Modules'],
  'preferences-general': ['Administration', 'General & Branding'],
  integrations: ['Administration', 'Email & Integrations'],
  audit: ['Administration', 'Audit Log'],
  'sla-rules': ['Administration', 'SLA & Escalations'],
  'automatic-late-fees': ['Administration', 'Automatic Late Fees'],
  'pdf-accessibility': ['Administration', 'PDF Accessibility'],
  'preferences-backup': ['Administration', 'Backup & Restore'],
  'license-fees': ['Licensing & Compliance', 'License & Other Fees'],
  'action-items': ['Workspace', 'Action Items'],
  'my-account': ['Account', 'My Account'],
  help: ['Support', 'Help & Docs'],
};

/**
 * @param {{ routePath: string, activeSection: string, menus: Array<{ id: string, name: string, items: any[] }> }} route
 *   `menus` lists the current view's menus first, then the other view's.
 * @returns {{ groupLabel: string, itemLabel: string, iconId: string } | null}
 */
export function resolveNavMeta({ routePath, activeSection, menus }) {
  const fromMenu = (section) => {
    for (const mod of menus) {
      const item = mod.items.find((it) => it.section === section);
      if (item) return { groupLabel: mod.name, itemLabel: item.label, iconId: item.icon || item.section || mod.id };
    }
    return null;
  };
  const hit = fromMenu(routePath) || fromMenu(activeSection);
  if (hit) return hit;
  if (routePath === 'my-account/contractor') {
    return { groupLabel: 'Licensing & Contractors', itemLabel: 'Contractor Registration', iconId: 'contractors' };
  }
  // The menu names this page's tabs, not the page.
  if (activeSection === 'calendar-manage') {
    return { groupLabel: 'Reservations & Facilities', itemLabel: 'Reservations & Events', iconId: activeSection };
  }
  if (!activeSection) return null;
  const known = FALLBACK[activeSection];
  if (known) return { groupLabel: known[0], itemLabel: known[1], iconId: activeSection };
  // A route whose menu entry is hidden still needs a title of its own.
  const words = activeSection.replace(/[-_/]+/g, ' ');
  return { groupLabel: 'Workspace', itemLabel: words.charAt(0).toUpperCase() + words.slice(1), iconId: activeSection };
}
