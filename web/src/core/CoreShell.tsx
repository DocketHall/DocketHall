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

import React, { useMemo, useRef, useState } from 'react';
import type { FrontendModule, ModuleMenuData, SessionUser, Setter } from './componentTypes.js';
import { DemoBanner } from './PublicChrome.jsx';
import { useToast } from './toast.jsx';
import { FeaturesContext, featuresFromModules, isFeatureOn } from './features.js';
import PageBody from './shell/PageBody.jsx';
import PageTopline from './shell/PageTopline.jsx';
import PasswordDialog, { usePasswordDialog } from './shell/PasswordDialog.jsx';
import { CORE_ROUTES } from './shell/coreRoutes.js';
import { movedAddress, resolveRoute } from './shell/resolveRoute.js';
import type { WorkspaceRoute } from './shell/resolveRoute.js';
import { useWorkspacePath } from './shell/routes.js';
import { AccountBanners, SessionBanners } from './shell/ShellBanners.jsx';
import ErrorBoundary from './ErrorBoundary.jsx';
import ShellFooter from './shell/ShellFooter.jsx';
import ShellHeader from './shell/ShellHeader.jsx';
import SideNav from './shell/SideNav.jsx';
import { useActivePage } from './shell/useActivePage.js';
import { useAutoOpenSubmenu } from './shell/useAutoOpenSubmenu.js';
import { useBannerOffset } from './shell/useBannerOffset.js';
import { useRedirects } from './shell/useRedirects.js';
import { useMenus } from './shell/useMenus.js';
import { useMobileNav } from './shell/useMobileNav.js';
import { useGo } from './shell/useGo.js';
import { useNavPreferences } from './shell/useNavPreferences.js';
import { useSectionFocus } from './shell/useSectionFocus.js';
import { useSession } from './shell/useSession.js';
import { useWorkspaceData } from './shell/useWorkspaceData.js';

/** The table in admin/routes.ts. */
export type AdminRoutes = (ctx: AdminContext) => WorkspaceRoute[];

/** The first page this person works from. */
function homeSectionFor(me: { has_workspace?: boolean } | null | undefined, staffModuleMenus: ModuleMenuData[]) {
  if (!me) return '';
  if (!me.has_workspace) return staffModuleMenus[0]?.items[0]?.section || 'my-account';
  return 'action-items';
}

/** The page for the current address, and whether it exists and is switched on. */
type WorkspaceData = Omit<ReturnType<typeof useWorkspaceData>, 'me' | 'setMe'> & {
  me: SessionUser | null;
  setMe: Setter<SessionUser | null>;
};

/** What the administration pages need of the shell. */
export type AdminContext = Pick<WorkspaceData, 'me' | 'permissionsCatalog' | 'applyBranding' | 'refreshBackupBanner' | 'reloadModules'>
  & Pick<ReturnType<typeof useMenus>, 'isAdmin' | 'canManageSettings' | 'canCheckPdfs' | 'canVerifyAddresses'>
  & { reminderDays?: number };

interface ResolvedPageInput {
  data: WorkspaceData;
  menus: ReturnType<typeof useMenus>;
  path: string;
  features: ReturnType<typeof featuresFromModules>;
  adminRoutes?: AdminRoutes;
}

function useResolvedPage({ data, menus, path, features, adminRoutes }: ResolvedPageInput) {
  const { me, permissionsCatalog, applyBranding, backupStatus, refreshBackupBanner, reloadModules, frontendMods, startup } = data;
  const { isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses, staffModuleMenus } = menus;
  const reminderDays = backupStatus.reminder_days;
  const modules = Object.values(frontendMods) as FrontendModule[]; // the registry's entries
  const routes = [
    ...(adminRoutes?.({ me, permissionsCatalog, applyBranding, reminderDays, refreshBackupBanner, reloadModules, isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses }) || []),
    ...CORE_ROUTES,
    ...modules.flatMap((mod) => mod.routes || []),
  ];
  const resolved = resolveRoute(path, routes, me);
  const movedTo = resolved ? '' : movedAddress(path, routes);

  const homeSection = homeSectionFor(me, staffModuleMenus);
  const routeMissing = Boolean(me && !resolved && !movedTo && startup === 'ready' && path);
  const switchedOff = Boolean(resolved) && modules.some(
    (mod) => mod.featurePages?.some(([pages, key]) => pages.test(path) && !isFeatureOn(features, mod.id, key)),
  );
  return { resolved, movedTo, homeSection, routeMissing, switchedOff, activeSection: resolved?.activeSection || '' };
}

/**
 * The shell's state and effects.
 */
function useShell(adminRoutes?: AdminRoutes) {
  const [menuFilter, setMenuFilter] = useState('');
  const headerRef = useRef(null);
  const mainRef = useRef(null);
  const prefs = useNavPreferences();
  const password = usePasswordDialog();
  const showToast = useToast();
  const path = useWorkspacePath();
  // The hook's state starts as null, which strict checking reads as a user that is never there.
  const data = useWorkspaceData() as WorkspaceData;
  const { me, modulesMeta } = data;
  const menus = useMenus({ me, modulesMeta, navView: prefs.navView, openSubmenus: prefs.openSubmenus });
  const features = useMemo(() => featuresFromModules(modulesMeta), [modulesMeta]);
  const session = useSession({ sessionExpiresAt: data.sessionExpiresAt, setSessionExpiresAt: data.setSessionExpiresAt, mainRef, showToast });
  const mobile = useMobileNav(headerRef);
  const navigate = useGo(mobile.setMobileNavOpen);
  useAutoOpenSubmenu(path, menus.moduleMenus, prefs.setOpenSubmenus);
  const page = useResolvedPage({ data, menus, path, features, adminRoutes });
  const { homeSection, routeMissing, activeSection } = page;
  useRedirects({ me, ready: data.startup === 'ready', path, movedTo: page.movedTo, homeSection });
  const { activeNavMeta, sectionTitle } = useActivePage({
    path, menus, activeSection, routeMissing, setNavView: prefs.setNavView, cityTitle: data.branding.cityTitle,
  });
  useSectionFocus({ path, activeSection, sectionTitle, mainRef });
  const headerHeight = useBannerOffset({ headerRef, sessionWarnMinutes: session.sessionWarnMinutes, sessionExpired: session.sessionExpired });

  const modules = Object.values(data.frontendMods) as FrontendModule[]; // the registry's entries
  const headerTools = me?.does_staff_work ? modules.flatMap(m => (m.HeaderTool ? [{ id: m.id, Tool: m.HeaderTool }] : [])) : [];
  const residentTools = me?.browses_as_resident
    ? modules.flatMap(m => (m.ResidentTool && isFeatureOn(features, m.id, m.ResidentTool.feature) ? [{ id: m.id, Tool: m.ResidentTool.Tool }] : []))
    : [];

  return {
    ...data, ...prefs, ...menus, ...session, ...mobile, ...page, password, features, showToast, path, navigate,
    menuFilter, setMenuFilter, headerRef, mainRef, activeNavMeta, headerHeight, headerTools, residentTools,
  };
}

/**
 * The signed-in workspace.
 * `adminRoutes` is from admin/routes.ts; core/ does not import the administration pages.
 */
export default function CoreShell({ adminRoutes }: { adminRoutes?: AdminRoutes }) {
  const shell = useShell(adminRoutes);
  const { me, branding, mainRef, sessionWarnMinutes, sessionExpired, activeSection, resolved, switchedOff, password } = shell;
  const { openPasswordDialog, pwOpen } = password;

  if (me?.must_change_password) {
    return (
      <main id="main-content" ref={mainRef} tabIndex={-1}>
        <PasswordDialog {...password} me={me} setMe={shell.setMe} onFirstChange={shell.startWorkspace} />
      </main>
    );
  }

  return (
    <FeaturesContext.Provider value={shell.features}>
      <a className="skip-link" href="#main-content" onClick={(e) => { const el = document.getElementById('main-content'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={branding.demoMode} />
      <ShellHeader {...shell} openPasswordDialog={openPasswordDialog} />

      <div className="shell">
        {me && <SideNav {...shell} />}

        <main id="main-content" ref={mainRef} tabIndex={-1}>
          {(sessionWarnMinutes !== null || sessionExpired) && <SessionBanners {...shell} />}

          <AccountBanners {...shell} openPasswordDialog={openPasswordDialog} />

          {resolved?.component && !switchedOff && (
            <PageTopline
              activeNavMeta={shell.activeNavMeta}
              activeSection={activeSection}
              navigate={shell.navigate}
              me={me}
              cityTitle={branding.cityTitle}
              path={shell.path}
            />
          )}

          <PageBody {...shell} />
        </main>
      </div>

      <ShellFooter />

      {shell.residentTools.map((tool) => (
        <ErrorBoundary key={tool.id} fallback={null}><React.Suspense fallback={null}><tool.Tool activeTab={activeSection} /></React.Suspense></ErrorBoundary>
      ))}

      {pwOpen && <PasswordDialog {...password} me={me} setMe={shell.setMe} />}
    </FeaturesContext.Provider>
  );
}
