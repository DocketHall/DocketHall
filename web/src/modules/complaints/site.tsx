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
import type { Resident } from './types.js';
import type { ComplaintsPublicTabProps } from './ComplaintsPublicTab.jsx';

interface SitePage {
  me?: Resident | null;
  slug?: string;
  onSelect?: ComplaintsPublicTabProps['onItemChange'];
  onRequireAuth?: ComplaintsPublicTabProps['onRequireAuth'];
  features?: Record<string, boolean>;
}

const ComplaintsPublicTab = lazy(() => import('./ComplaintsPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    complaints: {
      color: 'var(--cd-red-600)', bg: 'var(--cd-red-50)', border: 'var(--cd-red-200)',
      glyph: (
        <>
          <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
          <path d="M12 8v4M12 16h.01" />
        </>
      ),
    },
    work_orders_plus: {
      color: 'var(--cd-sky-700)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)',
      glyph: (
        <>
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <path d="M12 8v8M8 12h8" />
        </>
      ),
    },
    assets: {
      color: 'var(--cd-teal-700)', bg: 'var(--cd-teal-50)', border: 'var(--cd-teal-200)',
      glyph: (
        <>
          <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
        </>
      ),
    },
  },
  sectionIcons: {
    'preferences-complaints': 'settings', 'complaints-manage': 'complaints', 'complaints-file': 'complaints', 'my-complaints': 'complaints',
    'complaints-log': 'complaints', 'complaints-manage/work_orders': 'work_orders_plus', 'complaints-manage/assets': 'assets',
  },
  actionLabels: { complaints: '311 & Code Enforcement' },
  tabs: [
    {
      id: 'complaints',
      opensItems: true,
      order: 50,
      label: 'Report an Issue',
      description: 'Request a city service, such as a pothole or streetlight repair, or file a code complaint. No account required.',
      actionLabel: 'Report an Issue →',
      category: 'pay_report',
      launcher: { order: 50, label: 'Report an Issue' },
      hero: { order: 30, label: 'Report an Issue' },
      Page: ComplaintsPublicTab,
      props: ({ me, slug, onSelect, onRequireAuth, features }: SitePage) => (
        { me, onRequireAuth, features, initialItemId: slug, onItemChange: onSelect }
      ),
    },
  ],
  footer: [
    { column: 'City Services', order: 50, label: 'Report an Issue', tab: 'complaints' },
  ],
};
