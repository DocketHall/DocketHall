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

import { addsRentals } from '../moduleRentals.js';

const TAB_DEFS = [
  {
    id: 'agendas',
    label: 'Meeting Agendas & Minutes',
    description: 'Browse finalized meeting agendas, full packets, and approved minutes.',
    actionLabel: 'Browse Agendas →',
  },
  {
    id: 'permits',
    label: 'Permits & Fees',
    description: 'Search permit types, view fee schedules, and apply online (account required to submit).',
    actionLabel: 'Explore Permits →',
  },
  {
    id: 'codification',
    label: 'City Code',
    description: 'Search municipal code chapters, read ordinances, and download official section PDFs.',
    actionLabel: 'Search City Code →',
  },
  {
    id: 'records',
    label: 'Public Records',
    description: 'Browse publicly published contracts, resolutions, ordinances, and city agreements.',
    actionLabel: 'Browse Records →',
  },
  {
    id: 'complaints',
    label: 'Report an Issue',
    description: 'Request a city service, such as a pothole or streetlight repair, or file a code complaint. No account required.',
    actionLabel: 'Report an Issue →',
  },
  {
    id: 'calendar',
    label: 'City Calendar',
    description: 'View upcoming meetings and city events.',
    actionLabel: 'View Calendar →',
  },
  {
    id: 'reserve',
    label: 'Reservations & Rentals',
    description: 'See what the city rents and offers, and book it online.',
    actionLabel: 'Browse Reservations →',
  },
  {
    id: 'notices',
    label: 'News, Notices, Bids & Jobs',
    description: 'Read city news flashes, public hearing notices, open RFPs/bids, and job postings.',
    actionLabel: 'View Notices & Bids →',
  },
  {
    id: 'blog',
    label: 'Blog & Community Updates',
    description: 'Read city articles, community stories, RSS feeds, and share moderated comments.',
    actionLabel: 'Read Blog →',
  },
  {
    id: 'gallery',
    label: 'Photo Gallery',
    description: 'Browse municipal event albums, parks, facilities, and community photo slideshows.',
    actionLabel: 'View Photos →',
  },
  {
    id: 'directory',
    label: 'Directory, Resources & FAQs',
    description: 'Find City Council & staff contacts, local businesses, community resources, and FAQs.',
    actionLabel: 'View Directory & Resources →',
  },
  {
    id: 'forms',
    label: 'Forms & Opinion Polls',
    description: 'Submit city applications, data requests, house-watch forms, and vote in community polls.',
    actionLabel: 'Open Forms & Polls →',
  },
  {
    id: 'pages',
    label: 'City Info Pages & Quick Links',
    description: 'Browse guides on utilities, trash/recycling, snow rules, and helpful city links.',
    actionLabel: 'View City Info & Links →',
  },
];

// A page that is not in this list is supplied by a module and lives under /services/.
const OWN_ADDRESSES = new Set([
  ...TAB_DEFS.map((t) => t.id), 'overview', 'pay', 'utilities', 'citations', 'transparency', 'assistant', 'help',
]);

/** The address of a public page, or of one thing on it. */
export function publicPath(tabId, slug = '') {
  if (tabId === 'overview') return '/';
  const base = OWN_ADDRESSES.has(tabId) ? `/${tabId}` : `/services/${tabId}`;
  return slug ? `${base}/${encodeURIComponent(slug)}` : base;
}

export function isPublicTabAllowed(tabId, enabledList, publicFeatures = {}) {
  if (!tabId) return false;
  if (['pay', 'utilities', 'citations', 'transparency', 'assistant', 'help'].includes(tabId)) return true;
  const list = Array.isArray(enabledList) ? enabledList : [];
  if (tabId === 'blog') {
    return list.includes('blog') || (list.includes('communications') && publicFeatures?.communications?.blog !== false);
  }
  if (tabId === 'reserve') {
    const cityRents = list.includes('reservations')
      && ['reservations', 'programs'].some((k) => publicFeatures?.reservations?.[k] !== false);
    return cityRents || list.some(addsRentals);
  }
  if (list.includes(tabId)) return true;
  if (['notices', 'directory', 'forms', 'pages'].includes(tabId) && list.includes('communications')) {
    return true;
  }
  return false;
}

/** The name a tab goes by in the home page's hidden-cards setting. */
export const cardOf = (tabId) => (tabId === 'reserve' ? 'reservations' : tabId);

/** Home tile wording that names only what the city has switched on. */
function tileForSwitches(tile, features) {
  const comms = features?.communications || {};
  if (tile.id === 'notices' && (comms.bids === false || comms.jobs === false)) {
    const extra = [comms.bids !== false && 'Bids', comms.jobs !== false && 'Jobs'].filter(Boolean);
    const names = ['News', 'Notices', ...extra];
    return {
      ...tile,
      label: `${names.slice(0, -1).join(', ')} & ${names[names.length - 1]}`,
      description: `Read city news flashes${comms.bids !== false ? ', public hearing notices, and open RFPs/bids' : comms.jobs !== false ? ', public hearing notices, and job postings' : ' and public hearing notices'}.`,
      actionLabel: comms.bids !== false ? 'View Notices & Bids →' : 'View Notices →',
    };
  }
  if (tile.id === 'directory' && comms.resources === false) {
    return {
      ...tile,
      label: 'Directory & FAQs',
      description: 'Find City Council & staff contacts and FAQs.',
      actionLabel: 'View Directory →',
    };
  }
  return tile;
}

function safeDecodeURIComponent(raw) {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

export function parsePublicLocation(pathname, rawHash) {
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

const SERVICE_CATEGORY_MAP = {
  permits: 'services',
  calendar: 'services',
  reserve: 'services',
  forms: 'services',
  agendas: 'meetings',
  codification: 'meetings',
  notices: 'meetings',
  pay: 'pay_report',
  utilities: 'pay_report',
  citations: 'pay_report',
  complaints: 'pay_report',
  assistant: 'pay_report',
  directory: 'city_info',
  records: 'city_info',
  transparency: 'city_info',
  blog: 'city_info',
  gallery: 'city_info',
  pages: 'city_info',
};

/** The filter that shows a card. */
export const categoryOf = (tile) => tile.category || SERVICE_CATEGORY_MAP[tile.id];

export const SERVICE_CATEGORIES = [
  { id: 'city_info', label: 'City Info' },
  { id: 'services', label: 'Permits & Reservations' },
  { id: 'meetings', label: 'Meetings & Code' },
  { id: 'pay_report', label: 'Pay & Report' },
  { id: 'all', label: 'All Services' },
];

function moduleTiles(enabledModules, publicFeatures, hiddenCards, switches) {
  const hasComms = enabledModules.includes('communications');
  const blogEnabled = hasComms && publicFeatures?.communications?.blog !== false;
  const cmsIds = new Set(['notices', 'directory', 'forms', 'pages']);
  const out = TAB_DEFS.filter((t) => {
    if (hiddenCards.has(cardOf(t.id))) return false;
    if (t.id === 'reserve') return isPublicTabAllowed(t.id, enabledModules, switches);
    if (t.id === 'blog') return blogEnabled || enabledModules.includes('blog');
    if (cmsIds.has(t.id)) return hasComms || enabledModules.includes(t.id);
    return enabledModules.includes(t.id);
  }).map((t) => tileForSwitches(t, switches));
  return out;
}

function addOptionalTiles(out, enabledModules, publicFeatures, hiddenCards) {
  if (enabledModules.includes('utilities') && !hiddenCards.has('utilities')) {
    out.push({
      id: 'utilities',
      label: 'Pay Utility Bill',
      description: 'Look up your water, sewer, or trash account balance and pay online via Stripe.',
      actionLabel: 'Look Up Utility Bill →',
    });
  }
  if (enabledModules.includes('citations') && !hiddenCards.has('citations')) {
    out.push({
      id: 'citations',
      label: publicFeatures?.citations?.online_contest === false ? 'Pay Citation' : 'Pay / Contest Citation',
      description: publicFeatures?.citations?.online_contest === false
        ? 'Look up a parking or municipal code citation to pay online.'
        : 'Look up a parking or municipal code citation to pay online or request a hearing.',
      actionLabel: 'Look Up Citation →',
    });
  }
  if (enabledModules.includes('ai_assistant') && publicFeatures?.ai_assistant?.public_front_page && !hiddenCards.has('assistant')) {
    out.push({
      id: 'assistant',
      label: 'Ask City Hall',
      description: 'Ask questions about city rules, permits, upcoming meetings, notices, and services.',
      actionLabel: 'Ask City Hall →',
    });
  }
}

/** The service cards the city has switched on and not hidden. */
export function buildVisibleTabs(enabledModules, publicFeatures, hiddenCards, switches, modulePages = []) {
  if (!enabledModules) return [];
  const out = moduleTiles(enabledModules, publicFeatures, hiddenCards, switches);
  out.push(...modulePages
    .filter((page) => !hiddenCards.has(page.id))
    .map(({ id, label, description, action_label: action, category }) => ({ id, label, description, category, icon: 'modules', actionLabel: `${action} →` })));
  addOptionalTiles(out, enabledModules, publicFeatures, hiddenCards);
  return out;
}

/** The heading of a tab that has no card of its own. */
export function fallbackHeading(activeTab, publicFeatures) {
  const fallbackMap = {
    transparency: 'Performance Dashboard',
    assistant: 'Ask City Hall',
    help: 'Help',
    pay: 'Pay Bills',
    utilities: 'Pay Utility Bill',
    citations: publicFeatures?.citations?.online_contest === false ? 'Pay Citation' : 'Pay or Contest Citation',
  };
  return fallbackMap[activeTab] || '';
}
