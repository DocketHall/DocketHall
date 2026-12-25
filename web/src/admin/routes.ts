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
import { api, hasPermission } from '../core/api.js';
import { page } from '../core/shell/resolveRoute.js';
import type { UserPayload } from '../core/types.js';
import type { BrandingChange } from './preferences/types.js';
import type { CatalogPermission } from './users/types.js';
import type { BrandingAnswer } from './preferences/types.js';

const UsersPage = React.lazy(() => import('./users/UsersPage.jsx'));
const ResidentAddressesPage = React.lazy(() => import('./residents/ResidentAddressesPage.jsx'));
const ModulesPage = React.lazy(() => import('./modules/ModulesPage.jsx'));
const IntegrationsPage = React.lazy(() => import('./integrations/IntegrationsPage.jsx'));
const AuditLogPage = React.lazy(() => import('./audit/AuditLogPage.jsx'));
const GeneralPrefsPage = React.lazy(() => import('./preferences/GeneralPrefsPage.jsx'));
const BackupRestorePage = React.lazy(() => import('./backup/BackupRestorePage.jsx'));
const SlaEscalationPage = React.lazy(() => import('./deadlines/SlaEscalationPage.jsx'));
const LateFeesPage = React.lazy(() => import('./lateFees/LateFeesPage.jsx'));
const PdfAccessibilityPage = React.lazy(() => import('./pdfAccessibility/PdfAccessibilityPage.jsx'));

/** What the shell hands `findAdminPage`: its route context (core/CoreShell.tsx). */
interface AdminRouteContext {
  me: UserPayload & { can_manage_infra?: boolean };
  isAdmin?: boolean;
  canManageSettings?: boolean;
  canCheckPdfs?: boolean;
  canVerifyAddresses?: boolean;
  permissionsCatalog?: CatalogPermission[];
  reloadModules?: () => unknown;
  applyBranding: (change: BrandingChange) => void;
  reminderDays?: number;
  refreshBackupBanner: () => unknown;
  navigate?: (hash: string) => void;
}

/** Pages for the system administrator alone. */
function adminPage(basePath: string, subSeg: string, { me, permissionsCatalog, reloadModules }: AdminRouteContext) {
  if (basePath === 'users') return page(UsersPage, { me, permissionsCatalog, initialTab: subSeg }, 'users');
  if (basePath === 'modules') return page(ModulesPage, { onModulesChanged: reloadModules }, 'modules');
  if (basePath === 'integrations') return page(IntegrationsPage, { user: me, initialTab: subSeg }, 'integrations');
  if (basePath === 'audit') return page(AuditLogPage, {}, 'audit');
  return null;
}

function backupPage(subSeg: string, { me, applyBranding, reminderDays, refreshBackupBanner }: AdminRouteContext) {
  return page(BackupRestorePage, {
    user: me,
    initialTab: subSeg,
    reminderDays,
    onRefreshBackupBanner: refreshBackupBanner,
    onRestored: async () => {
      const b = await api<BrandingAnswer>('/api/branding').catch(() => null);
      if (b) applyBranding({ cityTitle: b.city_title || '', hasLogo: !!b.has_city_logo, logoVer: Date.now() });
      await refreshBackupBanner();
    },
  }, 'preferences-backup');
}

/** Pages that need a permission. */
function settingsPage(basePath: string, subSeg: string, ctx: AdminRouteContext) {
  const { me, canManageSettings, canCheckPdfs, canVerifyAddresses, applyBranding, navigate } = ctx;
  if (basePath === 'preferences-general' && canManageSettings) {
    return page(GeneralPrefsPage, { user: me, onBrandingChange: applyBranding, initialTab: subSeg }, 'preferences-general');
  }
  if (basePath === 'sla-rules' && canManageSettings) return page(SlaEscalationPage, { onNavigate: navigate, initialTab: subSeg }, 'sla-rules');
  if (basePath === 'resident-addresses' && (canVerifyAddresses || canManageSettings)) {
    return page(ResidentAddressesPage, { canVerifyAddresses, canManageSettings, initialTab: subSeg }, 'resident-addresses');
  }
  if (basePath === 'automatic-late-fees' && hasPermission(me, 'billing.manage')) {
    return page(LateFeesPage, {}, 'automatic-late-fees');
  }
  if (basePath === 'preferences-backup' && canManageSettings) return backupPage(subSeg, ctx);
  if (basePath === 'pdf-accessibility' && canCheckPdfs) {
    const canAnswerRequests = canManageSettings || hasPermission(me, 'agendas.manage');
    return page(PdfAccessibilityPage, { canManageSettings, canAnswerRequests }, 'pdf-accessibility');
  }
  return null;
}

/** The site administration page at an address, or null when there is none this person may open. */
export function findAdminPage(basePath: string, subSeg: string, ctx: AdminRouteContext) {
  return (ctx.isAdmin && adminPage(basePath, subSeg, ctx)) || settingsPage(basePath, subSeg, ctx);
}
