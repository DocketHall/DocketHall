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
import type { UserPayload } from '../../core/types.js';

const RecordsPublicTab = lazy(() => import('./RecordsPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    records: {
      color: 'var(--cd-amber-700)', bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-200)',
      glyph: (
        <>
          <rect x="2" y="4" width="20" height="5" rx="1" />
          <path d="M4 9v9a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9" />
          <path d="M10 13h4" />
        </>
      ),
    },
  },
  sectionIcons: { 'records-repo': 'records', 'records-repo/foia': 'audit' },
  actionLabels: { records: 'Records / FOIA' },
  tabs: [
    {
      id: 'records',
      order: 40,
      label: 'Public Records',
      description: 'Browse publicly published contracts, resolutions, ordinances, and city agreements.',
      actionLabel: 'Browse Records →',
      category: 'city_info',
      launcher: { order: 80, label: 'Records' },
      Page: RecordsPublicTab,
      props: ({ me, features, slug }: { me?: UserPayload | null; features?: Record<string, boolean>; slug?: string }) => ({ me, features, initialItemId: slug }),
    },
  ],
  footer: [
    { column: 'City Government', order: 30, label: (features: Record<string, Record<string, boolean> | undefined>) => (features.records?.foia_requests === false ? 'Public Records' : 'Public Records & FOIA'), tab: 'records' },
  ],
};
