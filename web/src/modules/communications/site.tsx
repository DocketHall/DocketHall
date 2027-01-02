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

import React, { lazy } from 'react';
import type { SitePage, SitePart } from '../../core/siteParts.js';
import type { Features } from '../../core/features.js';

const BlogPublicTab = lazy(() => import('./blog/BlogPublicTab.jsx'));
const NoticesPublicTab = lazy(() => import('./notices/NoticesPublicTab.jsx'));
const DirectoryPublicTab = lazy(() => import('./directory/DirectoryPublicTab.jsx'));
const FeesPublicTab = lazy(() => import('./fees/FeesPublicTab.jsx'));
const FormsPublicTab = lazy(() => import('./PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.FormsPublicTab })));
const PagesPublicTab = lazy(() => import('./PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.PagesPublicTab })));

/** Names only what the city has switched on. */
function noticeWording(features: Features) {
  // With no switches set, both names are undefined, which counts as on.
  const { bids, jobs } = features?.communications || {};
  if (bids !== false && jobs !== false) return null;
  const names = ['News', 'Notices', bids !== false && 'Bids', jobs !== false && 'Jobs'].filter(Boolean);
  const listed = bids !== false ? ', public hearing notices, and open RFPs/bids'
    : jobs !== false ? ', public hearing notices, and job postings' : ' and public hearing notices';
  return {
    label: `${names.slice(0, -1).join(', ')} & ${names.at(-1)}`,
    description: `Read city news flashes${listed}.`,
    actionLabel: bids !== false ? 'View Notices & Bids →' : 'View Notices →',
  };
}

function directoryWording(features: Features) {
  if (features?.communications?.resources !== false) return null;
  return {
    label: 'Directory',
    description: 'Find City Council & staff contacts.',
    actionLabel: 'View Directory →',
  };
}

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    communications: {
      color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <circle cx="12" cy="12" r="10" />
          <path d="M2 12h20M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
        </>
      ),
    },
    notices: {
      color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <path d="m3 11 18-5v12L3 14v-3z" />
          <path d="M11.6 16.8a3 3 0 1 1-5.8-1.6" />
        </>
      ),
    },
    blog: {
      color: 'var(--cd-orange-700)', bg: 'var(--cd-orange-50)', border: 'var(--cd-orange-200)',
      glyph: (
        <>
          <path d="M4 22h16a2 2 0 0 0 2-2V4a2 2 0 0 0-2-2H8a2 2 0 0 0-2 2v16a2 2 0 0 1-2 2Zm0 0a2 2 0 0 1-2-2v-9c0-1.1.9-2 2-2h2" />
          <path d="M10 6h8M10 10h8M10 14h4" />
        </>
      ),
    },
    directory: {
      color: 'var(--cd-cyan-600)', bg: 'var(--cd-cyan-50)', border: 'var(--cd-cyan-200)',
      glyph: (
        <>
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
          <path d="M16 3.13a4 4 0 0 1 0 7.75" />
        </>
      ),
    },
    fees: {
      color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: <path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6" />,
    },
    forms: {
      color: 'var(--cd-pink-600)', bg: 'var(--cd-pink-50)', border: 'var(--cd-pink-200)',
      glyph: (
        <>
          <rect x="8" y="2" width="8" height="4" rx="1" />
          <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
          <path d="M9 12h6M9 16h4" />
        </>
      ),
    },
    pages: {
      color: 'var(--cd-indigo-500)', bg: 'var(--cd-indigo-50)', border: 'var(--cd-indigo-200)',
      glyph: (
        <>
          <rect x="3" y="3" width="18" height="18" rx="2" />
          <path d="M3 9h18M9 21V9" />
        </>
      ),
    },
    newsletters: {
      color: 'var(--cd-cyan-600)', bg: 'var(--cd-cyan-50)', border: 'var(--cd-cyan-200)',
      glyph: (
        <>
          <rect x="2" y="4" width="20" height="16" rx="2" />
          <path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7" />
        </>
      ),
    },
  },
  sectionIcons: {
    'blog-manage': 'blog', 'notices-manage': 'notices', 'directory-manage': 'directory', 'directory-manage/boards': 'council',
    'directory-manage/faqs': 'audit', 'pages-manage': 'pages', 'pages-manage/fees': 'fees', 'website-check': 'audit', 'forms-manage': 'forms',
    'newsletters-manage': 'newsletters',
  },
  actionLabels: { forms: 'Forms', blog: 'Blog', notices: 'Notices' },
  tabs: [
    {
      id: 'notices',
      opensItems: true,
      order: 80,
      label: 'News, Notices, Bids & Jobs',
      description: 'Read city news flashes, public hearing notices, open RFPs/bids, and job postings.',
      actionLabel: 'View Notices & Bids →',
      category: 'meetings',
      wording: noticeWording,
      Page: NoticesPublicTab,
      props: ({ me, slug, onSelect, features }: SitePage) => ({ me, features, initialItemId: slug, onItemChange: onSelect }),
    },
    {
      id: 'blog',
      opensItems: true,
      order: 90,
      label: 'Blog & Community Updates',
      description: 'Read city articles, community stories, RSS feeds, and share moderated comments.',
      actionLabel: 'Read Blog →',
      category: 'city_info',
      launcher: { order: 100, label: 'News' },
      on: (enabled: string[], features: Features) => enabled.includes('communications') && features?.communications?.blog !== false,
      Page: BlogPublicTab,
      props: ({ me, slug, onSelect }: SitePage) => ({ me, initialPostSlug: slug, onSlugChange: onSelect }),
    },
    {
      id: 'directory',
      opensItems: true,
      order: 110,
      label: 'Directory & Resources',
      description: 'Find City Council & staff contacts, local businesses, and community resources.',
      actionLabel: 'View Directory & Resources →',
      category: 'city_info',
      launcher: { order: 90, label: 'Directory' },
      wording: directoryWording,
      Page: DirectoryPublicTab,
      props: ({ slug, onSelect, features }: SitePage) => ({ features, initialItemId: slug, onItemChange: onSelect }),
    },
    {
      id: 'fees',
      order: 115,
      label: 'Fee Schedule',
      description: 'See what the city charges for permits, rentals, programs and other services.',
      actionLabel: 'View Fees →',
      category: 'city_info',
      Page: FeesPublicTab,
      props: () => ({}),
    },
    {
      id: 'forms',
      opensItems: true,
      order: 120,
      label: 'Forms & Opinion Polls',
      description: 'Submit city applications, data requests, house-watch forms, and vote in community polls.',
      actionLabel: 'Open Forms & Polls →',
      category: 'services',
      Page: FormsPublicTab,
      props: ({ me, slug, onSelect }: SitePage) => ({ me, initialItemId: slug, onItemChange: onSelect }),
    },
    {
      id: 'pages',
      opensItems: true,
      order: 130,
      label: 'City Info Pages & Quick Links',
      description: 'Browse guides on utilities, trash/recycling, snow rules, and helpful city links.',
      actionLabel: 'View City Info & Links →',
      category: 'city_info',
      Page: PagesPublicTab,
      props: ({ slug, onSelect }: SitePage) => ({ initialItemId: slug, onItemChange: onSelect }),
    },
  ],
  footer: [
    { column: 'City Hall', order: 10, label: 'Directory & Contacts', tab: 'directory' },
    { column: 'City Hall', order: 20, label: 'City Info & Quick Links', tab: 'pages' },
    { column: 'City Services', order: 40, label: 'Forms & Polls', tab: 'forms' },
    { column: 'City Services', order: 45, label: 'Fee Schedule', tab: 'fees' },
    { column: 'News & Community', order: 10, label: 'News & Blog', tab: 'blog' },
    { column: 'News & Community', order: 20, label: (features: Features) => (features.communications?.bids === false ? 'Notices' : 'Notices & Bids'), tab: 'notices' },
  ],
} satisfies SitePart;
