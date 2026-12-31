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
import type { ElementType } from 'react';
import { hasPermission } from '../api.js';
import type { FrontendModule } from '../registry.js';
import type { ModuleStatusPayload, UserPayload } from '../types.js';
import type { PermissionOut } from '../apiTypes/index.js';

export interface Page {
  component: ElementType;
  props: object;
  activeSection: string;
}

/** What the shell knows when it picks a page. */
export interface RouteContext {
  me: UserPayload | null;
  hash: string;
  modulesMeta: ModuleStatusPayload[];
  frontendMods: Record<string, FrontendModule>;
  navigate: (hash: string) => void;
  setBadge: (name: string, count: number) => void;
  findAdminPage?: (basePath: string, subSeg: string, ctx: RouteContext & { me: UserPayload }) => Page | null | undefined;
  // For the pages in src/admin.
  isAdmin?: boolean;
  canManageSettings?: boolean;
  canCheckPdfs?: boolean;
  canVerifyAddresses?: boolean;
  permissionsCatalog?: PermissionOut[];
  applyBranding: (branding: { cityTitle?: string; hasLogo?: boolean; logoVer?: number; demoMode?: boolean }) => void;
  reminderDays?: number;
  refreshBackupBanner: () => unknown;
  reloadModules?: () => unknown;
}

const HelpDocsPage = React.lazy(() => import('../HelpDocsPage.jsx'));
const MyAccountPage = React.lazy(() => import('../MyAccountPage.jsx'));
const BillingManagePage = React.lazy(() => import('../BillingManagePage.jsx'));
const ActionItemsPage = React.lazy(() => import('../ActionItemsPage.jsx'));

/** What the shell draws, and the menu entry it belongs to. */
export const page = (component: ElementType, props: object, activeSection: string): Page => ({ component, props, activeSection });

/** The bills that belong to no module's own page. */
function feesPage(basePath: string, subSeg: string, { me }: RouteContext) {
  if (basePath === 'license-fees' && (hasPermission(me, 'licensing.manage') || hasPermission(me, 'billing.manage'))) {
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
function personalPage(basePath: string, subSeg: string, { me, navigate }: RouteContext) {
  if (basePath === 'action-items') return page(ActionItemsPage, { me, onNavigate: navigate }, 'action-items');
  if (basePath === 'help' || basePath === 'docs') return page(HelpDocsPage, { me }, 'help');
  if (basePath === 'my-account') return page(MyAccountPage, { me, onNavigate: navigate, initialTab: subSeg }, 'my-account');
  return null;
}

/** Pages the installed modules register. */
function modulePage(basePath: string, { me, modulesMeta, hash, frontendMods, navigate, setBadge }: RouteContext) {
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
export function resolveRoute(ctx: RouteContext) {
  if (!ctx.me) return null;
  const routePath = ctx.hash.split('?')[0];
  const [basePath, subSeg = ''] = routePath.split('/');
  return ctx.findAdminPage?.(basePath, subSeg, ctx as RouteContext & { me: UserPayload }) // there is a user by now
    || feesPage(basePath, subSeg, ctx)
    || personalPage(basePath, subSeg, ctx)
    || modulePage(basePath, ctx);
}
