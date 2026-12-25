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
    utilities: {
      color: 'var(--cd-sky-600)', bg: 'var(--cd-sky-50)', border: 'var(--cd-sky-200)',
      glyph: (
        <>
          <path d="M12 2.69l5.66 5.66a8 8 0 1 1-11.31 0z" />
        </>
      ),
    },
  },
  sectionIcons: {
    'utilities-manage': 'utilities', 'utilities-manage/accounts': 'users', 'utilities-manage/batch': 'utilities',
    'utilities-manage/delinquency': 'sla', 'utilities-manage/rates': 'settings', 'utilities-manage/ledger': 'reports',
  },
  tabs: [
    {
      id: 'utilities',
      order: 200,
      label: 'Pay Utility Bill',
      description: 'Look up your water, sewer, or trash account balance and pay online via Stripe.',
      actionLabel: 'Look Up Utility Bill →',
      category: 'pay_report',
      paysBills: true,
      opensAlways: true,
      Page: PayBillsPublicTab,
      props: ({ me, publicFeatures }: SitePage) => ({ billType: 'utility', me, publicFeatures }),
    },
  ],
  footer: [
    { column: 'Payments', order: 10, label: 'Pay Utility Bill', tab: 'utilities' },
  ],
};
