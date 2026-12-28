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

import { PUBLIC_TABS } from '../../core/siteParts.js';
import type { PublicTab } from '../../core/siteParts.js';
import type { ModulePageInfo, PublicFeatures, ServiceCard } from '../types.js';
import { hasModulePage } from './ModulePage.jsx';

// The pages that belong to no module, by address.
const SHARED_PAGES: Record<string, { heading: string; opensItems?: boolean }> = {
  pay: { heading: 'Pay Bills' },
  transparency: { heading: 'Performance Dashboard' },
  help: { heading: 'Help', opensItems: true },
};

export const findTab = (tabId: string) => PUBLIC_TABS.find((t) => t.id === tabId);

export const findTabByAlias = (tabId: string) => PUBLIC_TABS.find((t) => t.aliases?.includes(tabId));

/** The address of a public page, or of one thing on it. */
export function publicPath(tabId: string, slug = '') {
  if (tabId === 'overview') return '/';
  // Any other page is supplied by a module's PublicPage.tsx and lives under /services/.
  const base = findTab(tabId) || Object.hasOwn(SHARED_PAGES, tabId) ? `/${tabId}` : `/services/${tabId}`;
  return slug ? `${base}/${encodeURIComponent(slug)}` : base;
}

const isOn = (tab: PublicTab, enabledModules: string[], features: PublicFeatures) => (
  tab.on ? tab.on(enabledModules, features) : enabledModules.includes(tab.moduleId)
);

/** Whether the city has switched this page on. */
export function isTabOn(tabId: string, enabledModules: string[] | null, features: PublicFeatures) {
  const tab = findTab(tabId);
  return Boolean(tab && Array.isArray(enabledModules) && isOn(tab, enabledModules, features));
}

/** Whether there is a page at this name. A module can be on and have none: its pages may go by other names. */
export const isPageName = (tabId: string) => Boolean(findTab(tabId)) || Object.hasOwn(SHARED_PAGES, tabId) || hasModulePage(tabId);

/** Whether the address of a page, or of the thing `slug` on it, works. Whether there is such a thing is for the page to say. */
export function isPublicTabAllowed(tabId: string, enabledList: string[] | null, publicFeatures: PublicFeatures = {}, slug = '') {
  if (!tabId || (slug && !takesSlug(tabId))) return false;
  if (Object.hasOwn(SHARED_PAGES, tabId)) return true;
  const list = Array.isArray(enabledList) ? enabledList : [];
  const tab = findTab(tabId);
  return tab ? Boolean(tab.opensAlways) || isOn(tab, list, publicFeatures) : list.includes(tabId);
}

/** Whether a page can have more in its address than its name. A page that a module supplies reads the rest itself. */
const takesSlug = (tabId: string) => {
  const page = findTab(tabId) || SHARED_PAGES[tabId];
  return page ? Boolean(page.opensItems) : hasModulePage(tabId);
};

/** The name a tab goes by in the home page's hidden-cards setting. */
export const cardOf = (tabId: string) => findTab(tabId)?.card || tabId;

function safeDecodeURIComponent(raw: string) {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export function parsePublicLocation(pathname: string, rawHash: string) {
  const pathClean = (pathname || '/').replace(/^\/+|\/+$/g, '').replace(/^services\//, '');
  if (pathClean && pathClean !== 'index.html') {
    const slashIdx = pathClean.indexOf('/');
    if (slashIdx === -1) return { tab: pathClean, slug: '', fromHash: false };
    return {
      tab: pathClean.slice(0, slashIdx),
      slug: safeDecodeURIComponent(pathClean.slice(slashIdx + 1)),
      fromHash: false,
    };
  }
  const clean = (rawHash || '').replace(/^#/, '');
  if (!clean) return { tab: 'overview', slug: '', fromHash: false };
  const slashIdx = clean.indexOf('/');
  if (slashIdx === -1) return { tab: clean, slug: '', fromHash: true };
  return {
    tab: clean.slice(0, slashIdx),
    slug: safeDecodeURIComponent(clean.slice(slashIdx + 1)),
    fromHash: true,
  };
}

/** The filter that shows a card. */
export const categoryOf = (tile: { category: string }) => tile.category;

// City Info is first (and default); All Services is last.
export const SERVICE_CATEGORIES = [
  { id: 'city_info', label: 'City Info' },
  { id: 'services', label: 'Permits & Reservations' },
  { id: 'meetings', label: 'Meetings & Code' },
  { id: 'pay_report', label: 'Pay & Report' },
  { id: 'all', label: 'All Services' },
];

/** The service cards the city has switched on and not hidden. */
export function buildVisibleTabs(
  enabledModules: string[] | null,
  hiddenCards: Set<string>,
  switches: PublicFeatures,
  modulePages: ModulePageInfo[] = [],
): ServiceCard[] {
  if (!enabledModules) return [];
  const own = PUBLIC_TABS
    .filter((tab) => !hiddenCards.has(cardOf(tab.id)) && isOn(tab, enabledModules, switches))
    .map((tab) => ({ ...tab, ...tab.wording?.(switches) }));
  const supplied = modulePages
    .filter((page) => !hiddenCards.has(page.id))
    .map(({ id, label, description, action_label: action, category }) => (
      { id, label, description, category, icon: 'modules', actionLabel: `${action} →`, order: 150 }
    ));
  return [...own, ...supplied].sort((a, b) => a.order - b.order);
}

/** The heading of a page whose card is not shown. */
export function fallbackHeading(activeTab: string, publicFeatures: PublicFeatures) {
  const tab = findTab(activeTab);
  if (!tab) return SHARED_PAGES[activeTab]?.heading || '';
  const worded: PublicTab = { ...tab, ...tab.wording?.(publicFeatures) };
  return worded.heading || worded.label;
}
