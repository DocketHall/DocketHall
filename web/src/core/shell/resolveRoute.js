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
import { hasPermission } from '../api.js';

const HelpDocsPage = React.lazy(() => import('../HelpDocsPage.jsx'));
const MyAccountPage = React.lazy(() => import('../MyAccountPage.jsx'));
const BillingManagePage = React.lazy(() => import('../BillingManagePage.jsx'));
const ActionItemsPage = React.lazy(() => import('../ActionItemsPage.jsx'));

/** What the shell draws, and the menu entry it belongs to. */
export const page = (component, props, activeSection) => ({ component, props, activeSection });

/** The bills that belong to no module's own page. */
function feesPage(basePath, subSeg, { me }) {
  if (basePath === 'license-fees' && (hasPermission(me, 'licensing.manage') || hasPermission(me, 'settings.manage'))) {
    return page(BillingManagePage, {
      fixedBillType: 'license',
      pageTitle: 'License & Other Fees',
      pageSubtitle: 'License renewal bills and miscellaneous city fees: record payments, issue bills, apply late fees, and reconcile revenue.',
      initialTab: subSeg,
      sectionKey: 'license-fees',
    }, 'license-fees');
  }
  return null;
}

/** Pages anyone signed in can open. */
function personalPage(basePath, subSeg, { me, navigate }) {
  if (basePath === 'action-items') return page(ActionItemsPage, { me, onNavigate: navigate }, 'action-items');
  if (basePath === 'help' || basePath === 'docs') return page(HelpDocsPage, { me }, 'help');
  if (basePath === 'my-account') return page(MyAccountPage, { me, onNavigate: navigate, initialTab: subSeg }, 'my-account');
  return null;
}

/** Pages the installed modules register. */
function modulePage(basePath, { me, modulesMeta, hash, frontendMods, navigate, setBadge }) {
  for (const mod of Object.values(frontendMods)) {
    for (const r of (mod.routes || [])) {
      if (r.permission && !hasPermission(me, r.permission)) continue;
      const params = r.match(hash);
      if (params) {
        return page(r.component, { ...params, me, modulesMeta, onNavigate: navigate, onBadge: setBadge }, mod.menuEntries?.[basePath] || basePath);
      }
    }
  }
  return null;
}

/** The page for an address, or null when there is none this person may open. `findAdminPage` looks in src/admin. */
export function resolveRoute(ctx) {
  if (!ctx.me) return null;
  const routePath = ctx.hash.split('?')[0];
  const [basePath, subSeg = ''] = routePath.split('/');
  return ctx.findAdminPage?.(basePath, subSeg, ctx)
    || feesPage(basePath, subSeg, ctx)
    || personalPage(basePath, subSeg, ctx)
    || modulePage(basePath, ctx);
}
