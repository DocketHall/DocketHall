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
import type { PageRoute, WorkspaceRoute } from './resolveRoute.js';

const HelpDocsPage = React.lazy(() => import('../HelpDocsPage.jsx'));
const MyAccountPage = React.lazy(() => import('../MyAccountPage.jsx'));
const BillingManagePage = React.lazy(() => import('../BillingManagePage.jsx'));
const ActionItemsPage = React.lazy(() => import('../ActionItemsPage.jsx'));

const LICENSE_FEES: Omit<PageRoute, 'permission'> = {
  path: 'license-fees/:tab?',
  component: BillingManagePage,
  props: {
    fixedBillType: 'license',
    pageTitle: 'License & Other Fees',
    pageSubtitle: 'License renewal bills and miscellaneous city fees: record payments, issue bills, apply late fees, and reconcile revenue.',
    sectionKey: 'license-fees',
  },
};

/** The pages that belong to no module. */
export const CORE_ROUTES: WorkspaceRoute[] = [
  { path: 'action-items', component: ActionItemsPage },
  { path: 'help/:slug?', component: HelpDocsPage },
  { path: 'docs/*', movedTo: 'help/*' },
  { path: 'my-account/:tab?', component: MyAccountPage },
  // The bills that belong to no module's own page.
  { ...LICENSE_FEES, permission: ['licensing.manage', 'billing.manage'] },
];
