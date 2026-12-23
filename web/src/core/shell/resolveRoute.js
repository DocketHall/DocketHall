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
import { api, hasPermission } from '../api.js';

const UsersPage = React.lazy(() => import('../UsersPage.jsx'));
const ModulesPage = React.lazy(() => import('../ModulesPage.jsx'));
const IntegrationsPage = React.lazy(() => import('../IntegrationsPage.jsx'));
const AuditLogPage = React.lazy(() => import('../AuditLogPage.jsx'));
const GeneralPrefsPage = React.lazy(() => import('../GeneralPrefsPage.jsx'));
const BackupRestorePage = React.lazy(() => import('../BackupRestorePage.jsx'));
const HelpDocsPage = React.lazy(() => import('../HelpDocsPage.jsx'));
const MyAccountPage = React.lazy(() => import('../MyAccountPage.jsx'));
const BillingManagePage = React.lazy(() => import('../BillingManagePage.jsx'));
const SlaEscalationPage = React.lazy(() => import('../SlaEscalationPage.jsx'));
const PdfAccessibilityPage = React.lazy(() => import('../PdfAccessibilityPage.jsx'));
const ActionItemsPage = React.lazy(() => import('../ActionItemsPage.jsx'));
const BlogManagePage = React.lazy(() => import('../../modules/blog/BlogManagePage.jsx'));

const page = (component, props, activeSection) => ({ component, props, activeSection });

/** Pages for the system administrator alone. */
function adminPage(basePath, subSeg, { me, permissionsCatalog, reloadModules }) {
  if (basePath === 'users') return page(UsersPage, { me, permissionsCatalog, initialTab: subSeg }, 'users');
  if (basePath === 'modules') return page(ModulesPage, { onModulesChanged: reloadModules }, 'modules');
  if (basePath === 'integrations') return page(IntegrationsPage, { user: me, initialTab: subSeg }, 'integrations');
  if (basePath === 'audit') return page(AuditLogPage, {}, 'audit');
  return null;
}

function backupPage(subSeg, { me, applyBranding, reminderDays, refreshBackupBanner }) {
  return page(BackupRestorePage, {
    user: me,
    initialTab: subSeg,
    reminderDays,
    onRefreshBackupBanner: refreshBackupBanner,
    onRestored: async () => {
      const b = await api('/api/branding').catch(() => null);
      if (b) applyBranding({ cityTitle: b.city_title || '', hasLogo: !!b.has_city_logo, logoVer: Date.now() });
      await refreshBackupBanner();
    },
  }, 'preferences-backup');
}

/** Pages that need a permission. */
function settingsPage(basePath, subSeg, ctx) {
  const { me, canManageSettings, canManageBlog, canCheckPdfs, applyBranding, navigate } = ctx;
  if (basePath === 'preferences-general' && canManageSettings) {
    return page(GeneralPrefsPage, { user: me, onBrandingChange: applyBranding, initialTab: subSeg }, 'preferences-general');
  }
  if (basePath === 'blog-admin' && canManageBlog) return page(BlogManagePage, { initialTab: subSeg || 'settings' }, 'blog-manage');
  if (basePath === 'sla-rules' && canManageSettings) return page(SlaEscalationPage, { onNavigate: navigate, initialTab: subSeg }, 'sla-rules');
  if (basePath === 'preferences-backup' && canManageSettings) return backupPage(subSeg, ctx);
  if (basePath === 'pdf-accessibility' && canCheckPdfs) return page(PdfAccessibilityPage, {}, 'pdf-accessibility');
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

const MODULE_SECTIONS = { backlog: 'agendas', preferences: 'preferences-agenda', 'permits-catalog-admin': 'preferences-permits' };

/** Pages the installed modules register. */
function modulePage(basePath, { me, modulesMeta, hash, frontendMods, navigate, updateBacklogCount }) {
  for (const mod of Object.values(frontendMods)) {
    for (const r of (mod.routes || [])) {
      if (r.permission && !hasPermission(me, r.permission)) continue;
      const params = r.match(hash);
      if (params) {
        const activeSection = Object.hasOwn(MODULE_SECTIONS, basePath) ? MODULE_SECTIONS[basePath] : basePath;
        return page(r.component, { ...params, me, modulesMeta, onNavigate: navigate, onBacklogCount: updateBacklogCount }, activeSection);
      }
    }
  }
  return null;
}

/** The page for an address, or null when there is none this person may open. */
export function resolveRoute(ctx) {
  if (!ctx.me) return null;
  const routePath = ctx.hash.split('?')[0];
  const [basePath, subSeg = ''] = routePath.split('/');
  return (ctx.isAdmin && adminPage(basePath, subSeg, ctx))
    || settingsPage(basePath, subSeg, ctx)
    || personalPage(basePath, subSeg, ctx)
    || modulePage(basePath, ctx);
}
