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

interface SitePage {
  me?: UserPayload | null;
  publicFeatures?: Record<string, Record<string, boolean>>;
}

const PayBillsPublicTab = lazy(() => import('../../public/PayBillsPublicTab.jsx'));

/** What the shared pages show of this module. See core/siteParts.js. */
export default {
  icons: {
    citations: {
      color: 'var(--cd-amber-700)', bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-200)',
      glyph: (
        <>
          <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
          <path d="M14 2v6h6M9 15l2 2 4-4" />
        </>
      ),
    },
  },
  sectionIcons: {
    'citations-manage': 'citations', 'citations-manage/create': 'forms', 'citations-manage/contests': 'council',
    'citations-manage/tools': 'sla', 'citations-manage/reconciliation': 'reports',
  },
  actionLabels: { citations: 'Citations' },
  tabs: [
    {
      id: 'citations',
      order: 210,
      label: 'Pay / Contest Citation',
      description: 'Look up a parking or municipal code citation to pay online or request a hearing.',
      actionLabel: 'Look Up Citation →',
      category: 'pay_report',
      paysBills: true,
      opensAlways: true,
      heading: 'Pay or Contest Citation',
      wording: (features?: Record<string, Record<string, boolean> | undefined>) => (features?.citations?.online_contest === false ? {
        label: 'Pay Citation',
        heading: 'Pay Citation',
        description: 'Look up a parking or municipal code citation to pay online.',
      } : null),
      Page: PayBillsPublicTab,
      props: ({ me, publicFeatures }: SitePage) => ({ billType: 'citation', me, publicFeatures }),
    },
  ],
  footer: [
    { column: 'Payments', order: 20, label: (features: Record<string, Record<string, boolean> | undefined>) => (features.citations?.online_contest === false ? 'Pay Citation' : 'Pay / Contest Citation'), tab: 'citations' },
  ],
};
