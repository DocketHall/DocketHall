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

const PermitsPublicTab = lazy(() => import('./PermitsPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    permits: {
      color: 'var(--cd-emerald-600)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)',
      glyph: (
        <>
          <rect x="8" y="2" width="8" height="4" rx="1" />
          <path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2" />
          <path d="m9 14 2 2 4-4" />
        </>
      ),
    },
    inspector: {
      color: 'var(--cd-emerald-600)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)',
      glyph: (
        <>
          <path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z" />
          <circle cx="12" cy="10" r="3" />
        </>
      ),
    },
    properties: {
      color: 'var(--cd-teal-600)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z" />
          <polyline points="9 22 9 12 15 12 15 22" />
        </>
      ),
    },
    licensing: {
      color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="m9 12 2 2 4-4" />
        </>
      ),
    },
    contractors: {
      color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <rect x="2" y="7" width="20" height="14" rx="2" />
          <path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2" />
        </>
      ),
    },
    compliance: {
      color: 'var(--cd-emerald-700)', bg: 'var(--cd-emerald-50)', border: 'var(--cd-emerald-200)',
      glyph: (
        <>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z" />
          <path d="m9 12 2 2 4-4" />
        </>
      ),
    },
    renewals: {
      color: 'var(--cd-sky-700)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)',
      glyph: (
        <>
          <path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8" />
          <path d="M21 3v5h-5" />
        </>
      ),
    },
  },
  sectionIcons: {
    'preferences-permits': 'settings', 'permits-review': 'permits', 'permits-apply': 'permits', 'my-permits': 'permits',
    'field-inspector': 'inspector', 'permits-reports': 'reports', 'compliance-programs': 'compliance',
  },
  actionLabels: { permits: 'Permits' },
  accountLinks: [{ order: 10, icon: 'permits', label: 'My Permits', section: 'my-permits', permission: 'permits.submit' }],
  tabs: [
    {
      id: 'permits',
      order: 20,
      label: 'Permits & Fees',
      description: 'Search permit types, view fee schedules, and apply online (account required to submit).',
      actionLabel: 'Explore Permits →',
      category: 'services',
      launcher: { order: 10, label: 'Permits' },
      hero: { order: 10, label: 'Apply for a Permit', primary: true },
      opensItems: true,
      Page: PermitsPublicTab,
      props: ({ me, onRequireAuth, slug }: SitePage) => ({ me, onRequireAuth, slug }),
    },
  ],
  footer: [
    { column: 'City Services', order: 10, label: 'Permits & Fees', tab: 'permits' },
    { column: 'City Services', order: 20, label: 'Track Permit Status', tab: 'permits', href: '/permits#permit-status' },
  ],
} satisfies SitePart;
