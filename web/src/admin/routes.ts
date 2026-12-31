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
import type { AdminContext } from '../core/CoreShell.jsx';
import type { WorkspaceRoute } from '../core/shell/resolveRoute.js';
import type { BrandingOut } from '../core/apiTypes/index.js';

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

/** Pages for the system administrator alone. */
const systemPages = ({ me, permissionsCatalog, reloadModules }: AdminContext): WorkspaceRoute[] => [
  { path: 'users/:tab?', component: UsersPage, props: { me, permissionsCatalog } },
  { path: 'modules', component: ModulesPage, props: { onModulesChanged: reloadModules } },
  { path: 'integrations/:tab?', component: IntegrationsPage, props: { user: me } },
  { path: 'audit', component: AuditLogPage },
];

const settingsPages = ({ me, applyBranding, reminderDays, refreshBackupBanner }: AdminContext): WorkspaceRoute[] => [
  { path: 'preferences-general/:tab?', component: GeneralPrefsPage, props: { user: me, onBrandingChange: applyBranding } },
  { path: 'sla-rules/:tab?', component: SlaEscalationPage },
  {
    path: 'preferences-backup/:tab?',
    component: BackupRestorePage,
    props: {
      user: me,
      reminderDays,
      onRefreshBackupBanner: refreshBackupBanner,
      onRestored: async () => {
        const b = await api<BrandingOut>('/api/branding').catch(() => null);
        if (b) applyBranding({ cityTitle: b.city_title || '', hasLogo: !!b.has_city_logo, logoVer: Date.now() });
        await refreshBackupBanner();
      },
    },
  },
];

/** The site administration pages this person may open. */
export function adminRoutes(ctx: AdminContext): WorkspaceRoute[] {
  const { me, isAdmin, canManageSettings, canVerifyAddresses, canCheckPdfs } = ctx;
  return [
    ...(isAdmin ? systemPages(ctx) : []),
    ...(canManageSettings ? settingsPages(ctx) : []),
    ...(canVerifyAddresses || canManageSettings
      ? [{ path: 'resident-addresses/:tab?', component: ResidentAddressesPage, props: { canVerifyAddresses, canManageSettings } }] : []),
    { path: 'automatic-late-fees', permission: 'billing.manage', component: LateFeesPage },
    ...(canCheckPdfs ? [{
      path: 'pdf-accessibility/:tab?',
      component: PdfAccessibilityPage,
      props: { canManageSettings, canAnswerRequests: canManageSettings || hasPermission(me, 'agendas.manage') },
    }] : []),
  ];
}
