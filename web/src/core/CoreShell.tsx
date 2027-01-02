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

import React, { useRef, useState } from 'react';
import type { FrontendModule, ModuleMenuData, SessionUser } from './componentTypes.js';
import { DemoBanner } from './PublicChrome.jsx';
import { useToast } from './toast.jsx';
import { FeaturesContext, isFeatureOn } from './features.js';
import PageBody from './shell/PageBody.jsx';
import PageTopline from './shell/PageTopline.jsx';
import OnDemand from './OnDemand.jsx';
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
import { menuAccess } from './shell/menuAccess.js';
import type { MenuAccess } from './shell/menuAccess.js';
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
const PasswordDialog = React.lazy(() => import('./shell/PasswordDialog.jsx'));

type WorkspaceData = Omit<ReturnType<typeof useWorkspaceData>, 'me'> & {
  me: SessionUser | null;
};

/** What the administration pages need of the shell. */
export type AdminContext = Pick<WorkspaceData, 'me' | 'permissionsCatalog'>
  & Pick<MenuAccess, 'isAdmin' | 'canManageSettings' | 'canCheckPdfs' | 'canVerifyAddresses'>;

interface ResolvedPageInput {
  data: WorkspaceData;
  access: MenuAccess;
  staffModuleMenus: ModuleMenuData[];
  path: string;
  adminRoutes?: AdminRoutes;
}

function resolvePage({ data, access, staffModuleMenus, path, adminRoutes }: ResolvedPageInput) {
  const { me, permissionsCatalog, features, frontendMods, startup } = data;
  const { isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses } = access;
  const modules = Object.values(frontendMods) as FrontendModule[]; // the registry's entries
  const routes = [
    ...(adminRoutes?.({ me, permissionsCatalog, isAdmin, canManageSettings, canCheckPdfs, canVerifyAddresses }) || []),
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

/** What the modules add around the page: tools in the header for staff, and tools for residents. */
function moduleTools({ me, features, frontendMods }: WorkspaceData) {
  const modules = Object.values(frontendMods) as FrontendModule[]; // the registry's entries
  return {
    headerTools: me?.uses_staff_assistant ? modules.flatMap(m => (m.HeaderTool ? [{ id: m.id, Tool: m.HeaderTool }] : [])) : [],
    // One assistant is enough for a council member who has the one of the staff.
    residentTools: me?.browses_as_resident && !me.uses_staff_assistant
      ? modules.flatMap(m => (m.ResidentTool && isFeatureOn(features, m.id, m.ResidentTool.feature) ? [{ id: m.id, Tool: m.ResidentTool.Tool }] : []))
      : [],
  };
}

/**
 * The signed-in workspace.
 * `adminRoutes` is from admin/routes.ts; core/ does not import the administration pages.
 */
export default function CoreShell({ adminRoutes }: { adminRoutes?: AdminRoutes }) {
  const headerRef = useRef(null);
  const mainRef = useRef(null);
  const [changingPassword, setChangingPassword] = useState(false);
  const showToast = useToast();
  const path = useWorkspacePath();
  // The hook's state starts as null, which strict checking reads as a user that is never there.
  const data = useWorkspaceData() as WorkspaceData;
  const { me, modulesMeta, features, branding, startup } = data;

  const prefs = useNavPreferences();
  const access = menuAccess(me);
  const menus = useMenus({ access, modulesMeta, navView: prefs.navView });
  useAutoOpenSubmenu(path, menus.moduleMenus, prefs.setOpenSubmenus);
  const { mobileNavOpen, setMobileNavOpen, mobileNavTop, mobileMenuToggleRef, navRef, toggleMobileNav } = useMobileNav(headerRef);
  const navigate = useGo(setMobileNavOpen);

  const page = resolvePage({ data, access, staffModuleMenus: menus.staffModuleMenus, path, adminRoutes });
  const { resolved, homeSection, routeMissing, switchedOff, activeSection } = page;
  useRedirects({ me, ready: startup === 'ready', path, movedTo: page.movedTo, homeSection });
  const { activeNavMeta, sectionTitle } = useActivePage({
    path, menus, activeSection, routeMissing, setNavView: prefs.setNavView, cityTitle: branding.cityTitle,
  });
  useSectionFocus({ path, activeSection, sectionTitle, mainRef });

  const session = useSession({ sessionExpiresAt: data.sessionExpiresAt, setSessionExpiresAt: data.setSessionExpiresAt, mainRef, showToast });
  const { sessionWarnMinutes, sessionExpired } = session;
  const headerHeight = useBannerOffset({ headerRef, sessionWarnMinutes, sessionExpired });
  const { headerTools, residentTools } = moduleTools(data);

  if (me?.must_change_password) {
    return (
      <main id="main-content" ref={mainRef} tabIndex={-1}>
        <PasswordDialog me={me} isFirst />
      </main>
    );
  }

  return (
    <FeaturesContext.Provider value={features}>
      <a className="skip-link" href="#main-content" onClick={(e) => { const el = document.getElementById('main-content'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={branding.demoMode} />
      <ShellHeader
        headerRef={headerRef}
        branding={branding}
        me={me}
        mobileMenuToggleRef={mobileMenuToggleRef}
        mobileNavOpen={mobileNavOpen}
        toggleMobileNav={toggleMobileNav}
        headerTools={headerTools}
        navigate={navigate}
        path={path}
        openPasswordDialog={() => setChangingPassword(true)}
        showToast={showToast}
      />

      <div className="shell">
        {me && (
          <SideNav
            navRef={navRef}
            mobileNavOpen={mobileNavOpen}
            mobileNavTop={mobileNavTop}
            menus={menus}
            access={access}
            prefs={prefs}
            frontendMods={data.frontendMods}
            badges={data.badges}
            features={features}
            path={path}
            activeSection={activeSection}
            activeNavMeta={activeNavMeta}
            navigate={navigate}
          />
        )}

        <main id="main-content" ref={mainRef} tabIndex={-1}>
          {(sessionWarnMinutes !== null || sessionExpired) && <SessionBanners headerHeight={headerHeight} {...session} />}

          <AccountBanners me={me} overdueBackup={data.overdueBackup} openPasswordDialog={() => setChangingPassword(true)} showToast={showToast} />

          {resolved?.component && !switchedOff && (
            <PageTopline
              activeNavMeta={activeNavMeta}
              activeSection={activeSection}
              navigate={navigate}
              me={me}
              cityTitle={branding.cityTitle}
              path={path}
            />
          )}

          <PageBody
            switchedOff={switchedOff}
            path={path}
            resolved={resolved}
            routeMissing={routeMissing}
            startup={startup}
            startWorkspace={data.startWorkspace}
            me={me}
            isAdmin={access.isAdmin}
            navigate={navigate}
            homeSection={homeSection}
            modulesMeta={modulesMeta}
          />
        </main>
      </div>

      <ShellFooter />

      {residentTools.map((tool) => (
        <ErrorBoundary key={tool.id} optional><React.Suspense fallback={null}><tool.Tool activeTab={activeSection} /></React.Suspense></ErrorBoundary>
      ))}

      {changingPassword && <OnDemand><PasswordDialog me={me} onClose={() => setChangingPassword(false)} /></OnDemand>}
    </FeaturesContext.Provider>
  );
}
