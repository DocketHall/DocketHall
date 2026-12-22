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

import React, { Suspense, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { ROLE_LABELS, api, downloadBackupArchive, hasPermission, todayIso } from './api.js';
import { expireFieldWork, signOutWithFieldWork } from './fieldWork.js';
import { APP_NAVIGATED_EVENT } from './useUrlTab.js';
import { saveKnownContact } from './contactPrefill.js';
import { loadEnabledFrontendModules } from './registry.js';
import CivicAppLauncher from './CivicAppLauncher.jsx';
import LoadingSkeleton from './LoadingSkeleton.jsx';
import ModalDialog from './ModalDialog.jsx';
import ServiceIcon from './ServiceIcon.jsx';
import RequiredMark from './RequiredMark.jsx';
import { DemoBanner, DocketHallLogo, PoweredByDocketHall } from './PublicChrome.jsx';
import ActionGavel from './ActionGavel.jsx';
import AiAssistantBar from './AiAssistantBar.jsx';
import GettingStartedCard from './GettingStartedCard.jsx';
import { applyTheme } from './theme.js';
import { useToast } from './toast.jsx';
import { announce } from './announce.js';
import { setSectionTitle } from './pageTitle.js';
import { resolveNavMeta } from './routeMeta.js';
import { useMediaQuery } from './useMediaQuery.js';
import BusyButton from './BusyButton.jsx';

const UsersPage = React.lazy(() => import('./UsersPage.jsx'));
const ModulesPage = React.lazy(() => import('./ModulesPage.jsx'));
const IntegrationsPage = React.lazy(() => import('./IntegrationsPage.jsx'));
const AuditLogPage = React.lazy(() => import('./AuditLogPage.jsx'));
const GeneralPrefsPage = React.lazy(() => import('./GeneralPrefsPage.jsx'));
const BackupRestorePage = React.lazy(() => import('./BackupRestorePage.jsx'));
const HelpDocsPage = React.lazy(() => import('./HelpDocsPage.jsx'));
const MyAccountPage = React.lazy(() => import('./MyAccountPage.jsx'));
const BillingManagePage = React.lazy(() => import('./BillingManagePage.jsx'));
const SlaEscalationPage = React.lazy(() => import('./SlaEscalationPage.jsx'));
const PdfAccessibilityPage = React.lazy(() => import('./PdfAccessibilityPage.jsx'));
const ActionItemsPage = React.lazy(() => import('./ActionItemsPage.jsx'));
const BlogManagePage = React.lazy(() => import('../modules/blog/BlogManagePage.jsx'));

const ADVANCED_SECTIONS = new Set([
  'preferences-agenda',
  'field-inspector',
  'properties',
  'permits-reports',
  'preferences-permits',
  'complaints-manage/assets',
  'preferences-complaints',
  'preferences-calendar',
  'compliance-programs',
  'renewals',
  'utilities-manage/delinquency',
  'utilities-manage/rates',
  'citations-manage/tools',
  'citations-manage/reconciliation',
  'directory-manage/boards',
  'integrations',
  'pdf-accessibility',
  'sla-rules',
  'audit',
]);

// Matches validate_password_strength() in the API, which asks more of staff accounts.
const PRIVILEGED_ROLES = new Set(['admin', 'admin_staff', 'non_admin_staff', 'council_member']);

/** Shown in place of a button's text on phones; see `.header-icon` in app.css. */
function HeaderIcon({ path }) {
  return (
    <svg className="header-icon" width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

function getWorkspaceRoute() {
  const p = location.pathname || '';
  if (p.startsWith('/app/')) {
    return p.slice('/app/'.length).replace(/^\/+/, '') + (location.search || '');
  }
  return (location.hash || '').replace(/^#/, '');
}

export default function CoreShell() {
  const [me, setMe] = useState(null);
  const [modulesMeta, setModulesMeta] = useState([]);
  const [permissionsCatalog, setPermissionsCatalog] = useState([]);
  const [frontendMods, setFrontendMods] = useState({});
  const [startup, setStartup] = useState('loading');
  const [sessionExpired, setSessionExpired] = useState(false);
  const [branding, setBranding] = useState(() => ({ cityTitle: '', hasLogo: false, logoVer: Date.now(), demoMode: false }));
  const [backupStatus, setBackupStatus] = useState({ overdue: false, reminder_days: 0, days_since_backup: 0, last_backup_at: null });
  const [backlogDueCount, setBacklogDueCount] = useState(0);
  const [hash, setHash] = useState(() => getWorkspaceRoute());
  const [menuFilter, setMenuFilter] = useState('');
  const [navView, setNavView] = useState(() => {
    try {
      const saved = localStorage.getItem('dockethall.navView');
      if (saved === 'staff' || saved === 'member') return saved;
    } catch { /* ignore storage errors */ }
    return 'staff';
  });
  const [uiMode, setUiMode] = useState(() => {
    try {
      const saved = localStorage.getItem('dockethall.uiMode');
      if (saved === 'simple' || saved === 'full') return saved;
    } catch { /* ignore storage errors */ }
    return 'simple';
  });
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const mobileMenuToggleRef = useRef(null);
  const [openSubmenus, setOpenSubmenus] = useState(() => {
    try {
      const saved = localStorage.getItem('dockethall.openSubmenus');
      if (saved) {
        const parsed = JSON.parse(saved);
        if (parsed && typeof parsed === 'object') return parsed;
      }
    } catch { /* ignore storage errors */ }
    return {};
  });

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.openSubmenus', JSON.stringify(openSubmenus));
    } catch { /* ignore storage errors */ }
  }, [openSubmenus]);

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.navView', navView);
    } catch { /* ignore storage errors */ }
  }, [navView]);

  useEffect(() => {
    try {
      localStorage.setItem('dockethall.uiMode', uiMode);
    } catch { /* ignore storage errors */ }
  }, [uiMode]);

  const { staffModuleMenus, memberModuleMenus } = useMemo(() => {
    const buildMenus = (predicate) => modulesMeta
      .map(mod => ({
        id: mod.id,
        name: mod.name,
        items: (mod.nav_groups || []).filter(predicate).flatMap(grp => grp.items || []),
      }))
      .filter(mod => mod.items.length > 0);
    return {
      staffModuleMenus: buildMenus(grp => grp.section_title === 'Staff'),
      memberModuleMenus: buildMenus(grp => grp.section_title !== 'Staff'),
    };
  }, [modulesMeta]);

  const isAdmin = me?.role === 'admin';
  const canManageSettings = hasPermission(me, 'settings.manage') || hasPermission(me, 'agendas.manage');
  const canManageBlog = hasPermission(me, 'blog.manage');
  const hasStaffView = staffModuleMenus.length > 0 || isAdmin || canManageSettings || canManageBlog;
  const hasMemberView = memberModuleMenus.length > 0;
  const effectiveNavView = (hasStaffView && hasMemberView)
    ? navView
    : (hasStaffView ? 'staff' : 'member');
  const moduleMenus = effectiveNavView === 'staff' ? staffModuleMenus : memberModuleMenus;

  const collapsibleGroupIds = useMemo(() => {
    const ids = moduleMenus.filter(m => m.items.length > 1).map(m => m.id);
    if (effectiveNavView === 'staff' && (isAdmin || canManageSettings)) {
      ids.push('admin-site-access', 'admin-compliance-system');
    }
    return ids;
  }, [moduleMenus, effectiveNavView, isAdmin, canManageSettings]);

  const allGroupsOpen = collapsibleGroupIds.length > 0 && collapsibleGroupIds.every(id => !!openSubmenus[id]);

  // Change password modal
  const [pwOpen, setPwOpen] = useState(false);
  const [curPw, setCurPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [confirmPw, setConfirmPw] = useState('');
  const [pwMsg, setPwMsg] = useState({ text: '', isError: false });
  const [sessionExpiresAt, setSessionExpiresAt] = useState(null);
  const [sessionWarnMinutes, setSessionWarnMinutes] = useState(null);
  const [extendingSession, setExtendingSession] = useState(false);
  const mainRef = useRef(null);
  const hasNavigatedRef = useRef(false);
  const lastSectionRef = useRef('');
  const showToast = useToast();

  const applyBranding = useCallback(({ cityTitle, hasLogo, logoVer, demoMode }) => {
    const t = (cityTitle || '').trim();
    setBranding(prev => ({
      cityTitle: t,
      hasLogo: hasLogo ?? prev.hasLogo,
      logoVer: logoVer ?? prev.logoVer,
      demoMode: demoMode ?? prev.demoMode,
    }));
  }, []);

  const refreshBackupBanner = useCallback(async () => {
    try {
      const st = await api('/api/backup/status');
      setBackupStatus(st);
    } catch {
      setBackupStatus(prev => ({ ...prev, overdue: false }));
    }
  }, []);

  const updateBacklogCount = useCallback((items) => {
    const today = todayIso();
    const cnt = (Array.isArray(items) ? items : []).filter(
      it => it.todo_status !== 'done' && ((it.target_date && it.target_date <= today) || it.recurrence === 'every_agenda'),
    ).length;
    setBacklogDueCount(cnt);
  }, []);

  useEffect(() => {
    if (location.pathname === '/app' && location.hash) {
      const clean = location.hash.replace(/^#/, '');
      if (clean) {
        // Keep the query string: Stripe returns with ?payment=success&session_id=…
        const [path, hashQuery = ''] = clean.split('?');
        const query = new URLSearchParams(location.search);
        new URLSearchParams(hashQuery).forEach((v, k) => query.set(k, v));
        const qs = query.toString();
        history.replaceState(null, '', `/app/${path}${qs ? `?${qs}` : ''}`);
        setHash(getWorkspaceRoute());
      }
    }
    const onRouteChange = () => setHash(getWorkspaceRoute());
    window.addEventListener('popstate', onRouteChange);
    window.addEventListener('hashchange', onRouteChange);
    window.addEventListener(APP_NAVIGATED_EVENT, onRouteChange);
    return () => {
      window.removeEventListener('popstate', onRouteChange);
      window.removeEventListener('hashchange', onRouteChange);
      window.removeEventListener(APP_NAVIGATED_EVENT, onRouteChange);
    };
  }, []);

  const reloadModules = useCallback(async () => {
    const modResp = await api('/api/modules');
    const mods = Array.isArray(modResp.modules) ? modResp.modules : [];
    setModulesMeta(mods);
    setPermissionsCatalog(Array.isArray(modResp.permissions_catalog) ? modResp.permissions_catalog : []);
    const loaded = await loadEnabledFrontendModules(mods.map(m => m.id));
    setFrontendMods(loaded);
  }, []);

  useEffect(() => {
    const onMeUpdated = (e) => {
      if (!e?.detail) return;
      setMe(prev => (prev ? { ...prev, ...e.detail } : prev));
    };
    window.addEventListener('dockethall:me-updated', onMeUpdated);
    return () => window.removeEventListener('dockethall:me-updated', onMeUpdated);
  }, []);

  const startWorkspace = useCallback(() => {
    setStartup('loading');
    return (async () => {
      const [user, modResp, brand] = await Promise.all([
        api('/api/me'),
        api('/api/modules'),
        api('/api/branding').catch(() => ({ city_title: '', has_city_logo: false })),
      ]);
      setMe(user);
      expireFieldWork(user);
      const fullName = [user?.first_name, user?.last_name].filter(Boolean).join(' ');
      if (fullName || user?.email) saveKnownContact({ name: fullName, email: user?.email || '' });
      if (user?.session_expires_at) setSessionExpiresAt(user.session_expires_at);
      const mods = Array.isArray(modResp.modules) ? modResp.modules : [];
      setModulesMeta(mods);
      setPermissionsCatalog(Array.isArray(modResp.permissions_catalog) ? modResp.permissions_catalog : []);
      applyBranding({
        cityTitle: brand.city_title || '',
        hasLogo: !!brand.has_city_logo,
        logoVer: Date.now(),
        demoMode: !!brand.demo_mode,
      });
      applyTheme(brand);

      const loaded = await loadEnabledFrontendModules(mods.map(m => m.id));
      setFrontendMods(loaded);

      if (hasPermission(user, 'settings.manage') || hasPermission(user, 'agendas.manage')) {
        refreshBackupBanner();
      }
      if (hasPermission(user, 'agendas.manage')) {
        api('/api/agendas/backlog').then(updateBacklogCount).catch(() => {});
      }
      setStartup('ready');
    })().catch(() => setStartup('error'));
  }, [applyBranding, refreshBackupBanner, updateBacklogCount]);

  useEffect(() => { startWorkspace(); }, [startWorkspace]);

  useEffect(() => {
    const onExpired = () => setSessionExpired(true);
    window.addEventListener('dockethall:session-expired', onExpired);
    return () => window.removeEventListener('dockethall:session-expired', onExpired);
  }, []);

  // Confirm a Stripe payment once, whichever section the resident returns to.
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const sid = params.get('session_id');
    if (params.get('payment') !== 'success' || !sid) return;
    api('/api/payments/verify-session', { method: 'POST', body: JSON.stringify({ session_id: sid }) })
      .then((res) => {
        showToast(
          res?.paid ? 'Payment received. Thank you!' : 'Your payment is still processing. This page will show it as paid once it clears.',
          res?.paid ? 'ok' : 'info',
        );
        window.dispatchEvent(new CustomEvent('dockethall:payment-verified', { detail: res }));
        const rest = new URLSearchParams(location.search);
        rest.delete('payment');
        rest.delete('session_id');
        const qs = rest.toString();
        history.replaceState(null, '', `${location.pathname}${qs ? `?${qs}` : ''}`);
      })
      .catch(() => showToast('We could not confirm your payment yet. If you were charged, please do not pay again; contact the city.', 'error'));
  }, [showToast]);

  useEffect(() => {
    if (!sessionExpiresAt) {
      setSessionWarnMinutes(null);
      return undefined;
    }
    const checkExpiry = () => {
      const expMs = Date.parse(sessionExpiresAt);
      if (!Number.isFinite(expMs)) {
        setSessionWarnMinutes(null);
        return;
      }
      const remainingMs = expMs - Date.now();
      if (remainingMs > 0 && remainingMs <= 5 * 60 * 1000) {
        setSessionWarnMinutes(Math.max(1, Math.ceil(remainingMs / 60000)));
      } else {
        setSessionWarnMinutes(null);
      }
    };
    checkExpiry();
    const timer = window.setInterval(checkExpiry, 30000);
    return () => window.clearInterval(timer);
  }, [sessionExpiresAt]);

  const handleExtendSession = useCallback(async () => {
    setExtendingSession(true);
    try {
      const res = await api('/api/session/extend', { method: 'POST' });
      if (res?.session_expires_at) setSessionExpiresAt(res.session_expires_at);
      // The banner, and the button that was just pressed, are about to go.
      if (document.activeElement?.closest?.('.session-banners')) mainRef.current?.focus();
      setSessionWarnMinutes(null);
      showToast('Session extended.', 'ok');
    } catch (err) {
      showToast(err.message || 'Could not extend session.', 'error');
    } finally {
      setExtendingSession(false);
    }
  }, [showToast]);

  useEffect(() => {
    if (!mobileNavOpen) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setMobileNavOpen(false);
        mobileMenuToggleRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [mobileNavOpen]);

  const navigate = useCallback((targetHash) => {
    const clean = String(targetHash || '').replace(/^\/app\/?/, '').replace(/^#/, '');
    const nextUrl = clean ? `/app/${clean}` : '/app';
    const curUrl = `${location.pathname}${location.search}`;
    if (curUrl !== nextUrl) history.pushState(null, '', nextUrl);
    setHash(clean);
    setMobileNavOpen(false);
  }, []);

  // Auto-open submenu when active route belongs to it
  useEffect(() => {
    const routePath = hash.split('?')[0];
    const baseSec = routePath.split('/')[0];
    const toOpen = [];
    for (const mod of moduleMenus) {
      if (mod.items.length > 1 && mod.items.some(it => it.section === routePath || it.section === baseSec)) {
        toOpen.push(mod.id);
      }
    }
    if (['preferences-general', 'users', 'modules', 'integrations'].includes(baseSec)) {
      toOpen.push('admin-site-access');
    }
    if (['pdf-accessibility', 'sla-rules', 'audit', 'preferences-backup'].includes(baseSec)) {
      toOpen.push('admin-compliance-system');
    }
    if (toOpen.length > 0) {
      setOpenSubmenus(prev => {
        if (toOpen.every(id => prev[id] === true)) return prev;
        const next = { ...prev };
        for (const id of toOpen) next[id] = true;
        return next;
      });
    }
  }, [hash, moduleMenus]);

  // Resolve active route
  const resolved = useMemo(() => {
    if (!me) return null;
    const routePath = hash.split('?')[0];
    const [basePath, subSeg = ''] = routePath.split('/');
    if (basePath === 'users' && isAdmin) {
      return { component: UsersPage, props: { me, permissionsCatalog, initialTab: subSeg }, activeSection: 'users' };
    }
    if (basePath === 'modules' && isAdmin) {
      return { component: ModulesPage, props: { onModulesChanged: reloadModules }, activeSection: 'modules' };
    }
    if (basePath === 'integrations' && isAdmin) {
      return { component: IntegrationsPage, props: { user: me, initialTab: subSeg }, activeSection: 'integrations' };
    }
    if (basePath === 'audit' && isAdmin) {
      return { component: AuditLogPage, props: {}, activeSection: 'audit' };
    }
    if (basePath === 'preferences-general' && canManageSettings) {
      return {
        component: GeneralPrefsPage,
        props: { user: me, onBrandingChange: applyBranding, initialTab: subSeg },
        activeSection: 'preferences-general',
      };
    }
    if (basePath === 'blog-admin' && canManageBlog) {
      return {
        component: BlogManagePage,
        props: { initialTab: subSeg || 'settings' },
        activeSection: 'blog-manage',
      };
    }
    if (basePath === 'sla-rules' && canManageSettings) {
      return {
        component: SlaEscalationPage,
        props: { onNavigate: navigate, initialTab: subSeg },
        activeSection: 'sla-rules',
      };
    }
    if (basePath === 'preferences-backup' && canManageSettings) {
      return {
        component: BackupRestorePage,
        props: {
          user: me,
          initialTab: subSeg,
          reminderDays: backupStatus.reminder_days,
          onRefreshBackupBanner: refreshBackupBanner,
          onRestored: async () => {
            const b = await api('/api/branding').catch(() => null);
            if (b) applyBranding({ cityTitle: b.city_title || '', hasLogo: !!b.has_city_logo, logoVer: Date.now() });
            await refreshBackupBanner();
          },
        },
        activeSection: 'preferences-backup',
      };
    }
    if (basePath === 'pdf-accessibility' && canManageSettings) {
      return {
        component: PdfAccessibilityPage,
        props: {},
        activeSection: 'pdf-accessibility',
      };
    }
    if (basePath === 'action-items') {
      return {
        component: ActionItemsPage,
        props: { me, onNavigate: navigate },
        activeSection: 'action-items',
      };
    }
    if (routePath === 'help' || routePath === 'docs') {
      return {
        component: HelpDocsPage,
        props: { me },
        activeSection: 'help',
      };
    }
    if (basePath === 'my-account') {
      return {
        component: MyAccountPage,
        props: { me, onNavigate: navigate, initialTab: subSeg },
        activeSection: 'my-account',
      };
    }
    if (basePath === 'billing' && canManageSettings) {
      return {
        component: BillingManagePage,
        props: { initialTab: subSeg },
        activeSection: 'billing',
      };
    }
    for (const mod of Object.values(frontendMods)) {
      for (const r of (mod.routes || [])) {
        if (r.permission && !hasPermission(me, r.permission)) continue;
        const params = r.match(hash);
        if (params) {
          const activeSection = basePath === 'backlog'
            ? 'agendas'
            : (basePath === 'preferences'
                ? 'preferences-agenda'
                : (basePath === 'permits-catalog-admin' ? 'preferences-permits' : basePath));
          return {
            component: r.component,
            props: {
              ...params,
              me,
              modulesMeta,
              onNavigate: navigate,
              onBacklogCount: updateBacklogCount,
            },
            activeSection,
          };
        }
      }
    }
    return null;
  }, [me, modulesMeta, hash, isAdmin, canManageSettings, canManageBlog, permissionsCatalog, applyBranding, backupStatus.reminder_days, refreshBackupBanner, reloadModules, frontendMods, navigate, updateBacklogCount]);

  // Fallback redirect if hash doesn't match any accessible route
  useEffect(() => {
    if (!me || resolved || Object.keys(frontendMods).length === 0) return;
    let fallback = '';
    if (me.role === 'applicant' || me.role === 'read_only') {
      fallback = 'my-account';
    } else {
      fallback = 'action-items';
    }
    if (fallback && hash !== fallback) {
      history.replaceState(null, '', `/app/${fallback}`);
      setHash(fallback);
    }
  }, [me, resolved, frontendMods, isAdmin, modulesMeta, hash]);

  const ActiveComponent = resolved?.component;
  const activeSection = resolved?.activeSection || '';

  const activeNavMeta = useMemo(() => resolveNavMeta({
    routePath: hash.split('?')[0],
    activeSection,
    // Both menus: a staff route can be opened in the member view and the reverse.
    menus: effectiveNavView === 'staff'
      ? [...staffModuleMenus, ...memberModuleMenus]
      : [...memberModuleMenus, ...staffModuleMenus],
  }), [hash, activeSection, effectiveNavView, staffModuleMenus, memberModuleMenus]);

  useEffect(() => {
    const baseTitle = branding.cityTitle ? `${branding.cityTitle} - DocketHall` : 'DocketHall';
    setSectionTitle(activeNavMeta?.itemLabel || '', baseTitle);
  }, [activeNavMeta, branding.cityTitle]);

  // Only a change of section moves focus: a tab switch, a module toggle or a new city
  // title must not take keyboard users away from the control they are using. The member
  // contractor route shares a section with My Account but is its own menu entry.
  const sectionKey = hash.split('?')[0] === 'my-account/contractor' ? 'my-account/contractor' : activeSection;
  const sectionLabelRef = useRef('');
  useEffect(() => { sectionLabelRef.current = activeNavMeta?.itemLabel || ''; });
  useEffect(() => {
    if (!sectionKey) return;
    if (hasNavigatedRef.current && lastSectionRef.current !== sectionKey) {
      announce(`Navigated to ${sectionLabelRef.current}`);
      const activeEl = document.activeElement;
      const isInMainTablist = Boolean(
        activeEl && mainRef.current?.contains(activeEl) && activeEl.closest?.('[role="tablist"]'),
      );
      if (!isInMainTablist) mainRef.current?.focus?.();
    }
    hasNavigatedRef.current = true;
    lastSectionRef.current = sectionKey;
  }, [sectionKey]);

  // The session banners stay in view below the sticky header (WCAG 2.2.1).
  const headerRef = useRef(null);
  const [headerHeight, setHeaderHeight] = useState(0);
  const phone = useMediaQuery('(max-width: 820px)');
  useEffect(() => {
    const el = headerRef.current;
    if (!el) return;
    const sticky = window.getComputedStyle(el).position === 'sticky';
    setHeaderHeight(sticky ? el.offsetHeight : 0);
  }, [sessionWarnMinutes, sessionExpired, phone]);

  return (
    <>
      <a className="skip-link" href="#main-content" onClick={(e) => { const el = document.getElementById('main-content'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={branding.demoMode} />
      <header className="global-header" ref={headerRef}>
        <a
          href="/"
          className="brand"
          style={{ display: 'flex', alignItems: 'center', gap: '.55rem', textDecoration: 'none', color: 'inherit' }}
          title="Go to main page"
        >
          {branding.hasLogo && (
            <img
              id="brand-logo"
              alt="City Logo"
              src={`/api/branding/logo?t=${branding.logoVer}`}
              style={{ height: '44px', width: 'auto', borderRadius: '4px', objectFit: 'contain' }}
              onError={(e) => { e.currentTarget.hidden = true; }}
            />
          )}
          {branding.cityTitle && <span id="brand-city-title">{branding.cityTitle}</span>}
          <span className="brand-product" style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}>
            <DocketHallLogo size={24} />
            <span>DocketHall</span>
          </span>
        </a>
        <div className="user-bar">
          {me && (
            <button
              ref={mobileMenuToggleRef}
              type="button"
              className="btn sm mobile-menu-toggle"
              aria-expanded={mobileNavOpen}
              aria-controls="menu"
              onClick={() => setMobileNavOpen(v => !v)}
            >
              <span aria-hidden="true">{mobileNavOpen ? '✕' : '☰'}</span>
              <span className="hdr-label">{mobileNavOpen ? 'Close' : 'Menu'}</span>
            </button>
          )}
          <span id="whoami">
            {me ? `${[me.first_name, me.last_name].filter(Boolean).join(' ') || me.username} (${ROLE_LABELS[me.role] || me.role})` : ''}
          </span>
          <ActionGavel me={me} onNavigate={navigate} />
          <CivicAppLauncher me={me} />
          {me && (
            <button
              type="button"
              aria-current={activeSection === 'help' ? 'page' : undefined}
              className={`btn sm${activeSection === 'help' ? ' primary' : ''}`}
              onClick={() => navigate('help')}
              title="Open DocketHall User Guide & Documentation"
              style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
            >
              <svg
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <circle cx="12" cy="12" r="10" />
                <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
                <path d="M12 17h.01" />
              </svg>
              <span className="hdr-label">Help</span>
            </button>
          )}
          {me && (
            <button
              type="button"
              className="btn sm primary"
              aria-current={activeSection === 'my-account' ? 'page' : undefined}
              onClick={() => navigate('my-account')}
              title="Open My Account & Profile"
              style={{ display: 'inline-flex', alignItems: 'center', gap: '.35rem' }}
            >
              <ServiceIcon id="account" size={15} inheritColor />
              <span className="hdr-label">My Account</span>
            </button>
          )}
          <button
            type="button"
            className="btn sm"
            onClick={() => {
              setCurPw(''); setNewPw(''); setConfirmPw(''); setPwMsg({ text: '', isError: false });
              setPwOpen(true);
            }}
          >
            <HeaderIcon path="M15 7a4 4 0 1 1-3.9 4.9L3 20v1h4v-3h3v-3l1.1-1.1" />
            <span className="hdr-label">Change Password</span>
          </button>
          <button
            type="button"
            className="btn sm"
            onClick={async () => {
              const outcome = await signOutWithFieldWork(me);
              if (outcome === 'signed-out') location.replace('/');
              else if (outcome === 'failed') showToast('Sign-out failed. You are still signed in. Please try again.', 'error');
            }}
          >
            <HeaderIcon path="M9 21H5V3h4M16 17l5-5-5-5M21 12H9" />
            <span className="hdr-label">Sign out</span>
          </button>
        </div>
      </header>

      <div className="shell">
        {me && (
          <nav id="menu" aria-label="Workspace navigation" className={mobileNavOpen ? 'mobile-open' : ''}>
            {hasStaffView && hasMemberView && (
              <div
                role="tablist"
                aria-label="Workspace view"
                onKeyDown={(e) => {
                  if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
                    e.preventDefault();
                    const nextView = effectiveNavView === 'staff' ? 'member' : 'staff';
                    setNavView(nextView);
                    const buttons = e.currentTarget.querySelectorAll('[role="tab"]');
                    buttons[nextView === 'staff' ? 0 : 1]?.focus();
                  }
                }}
                style={{
                  display: 'grid',
                  gridTemplateColumns: '1fr 1fr',
                  gap: '.25rem',
                  padding: '.25rem',
                  background: '#f1f5f9',
                  borderRadius: '8px',
                  marginBottom: '.55rem',
                }}
              >
                <button
                  type="button"
                  role="tab"
                  aria-selected={effectiveNavView === 'staff'}
                  className="view-tab"
                  tabIndex={effectiveNavView === 'staff' ? 0 : -1}
                  onClick={() => {
                    setNavView('staff');
                    const isMemberOnly = activeSection === 'my-account' || memberModuleMenus.some((m) => m.items.some((it) => it.section === activeSection));
                    if (isMemberOnly) {
                      if (activeSection === 'my-permits') navigate('#permits-review');
                      else if (activeSection === 'my-complaints') navigate('#complaints-manage');
                      else navigate('#action-items');
                    }
                  }}
                  style={{
                    margin: 0,
                    padding: '.35rem .4rem',
                    fontSize: '.78rem',
                    fontWeight: effectiveNavView === 'staff' ? 700 : 500,
                    borderRadius: '6px',
                    border: 'none',
                    textAlign: 'center',
                    background: effectiveNavView === 'staff' ? '#fff' : 'transparent',
                    color: effectiveNavView === 'staff' ? '#0f172a' : '#475569',
                    cursor: 'pointer',
                  }}
                >
                  Staff / Admin
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={effectiveNavView === 'member'}
                  className="view-tab"
                  tabIndex={effectiveNavView === 'member' ? 0 : -1}
                  onClick={() => {
                    setNavView('member');
                    const clean = hash.split('?')[0];
                    const isMemberRoute = activeSection === 'my-account'
                      || memberModuleMenus.some((m) => m.items.some((it) => it.section === activeSection || it.section === clean));
                    if (!isMemberRoute) {
                      if (activeSection === 'permits-review') navigate('#my-permits');
                      else if (activeSection === 'complaints-manage') navigate('#my-complaints');
                      else navigate('#my-account');
                    }
                  }}
                  style={{
                    margin: 0,
                    padding: '.35rem .4rem',
                    fontSize: '.78rem',
                    fontWeight: effectiveNavView === 'member' ? 700 : 500,
                    borderRadius: '6px',
                    border: 'none',
                    textAlign: 'center',
                    background: effectiveNavView === 'member' ? '#fff' : 'transparent',
                    color: effectiveNavView === 'member' ? '#0f172a' : '#475569',
                    cursor: 'pointer',
                  }}
                >
                  Resident / Member
                </button>
              </div>
            )}
            {effectiveNavView === 'staff' && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '.4rem',
                  marginBottom: '.55rem',
                  padding: '.25rem .4rem',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: '8px',
                  fontSize: '.76rem',
                }}
              >
                <span style={{ color: '#475569', fontWeight: 600 }}>Menu</span>
                <div role="group" aria-label="Admin menu mode" style={{ display: 'inline-flex', gap: '.2rem' }}>
                  <button
                    type="button"
                    onClick={() => setUiMode('simple')}
                    aria-pressed={uiMode === 'simple'}
                    style={{
                      margin: 0,
                      width: 'auto',
                      padding: '.3rem .5rem',
                      minHeight: 24,
                      fontSize: '.74rem',
                      fontWeight: uiMode === 'simple' ? 700 : 500,
                      borderRadius: '5px',
                      border: 'none',
                      background: uiMode === 'simple' ? '#0f172a' : 'transparent',
                      color: uiMode === 'simple' ? '#fff' : '#475569',
                      cursor: 'pointer',
                    }}
                  >
                    Simple
                  </button>
                  <button
                    type="button"
                    onClick={() => setUiMode('full')}
                    aria-pressed={uiMode === 'full'}
                    style={{
                      margin: 0,
                      width: 'auto',
                      padding: '.3rem .5rem',
                      minHeight: 24,
                      fontSize: '.74rem',
                      fontWeight: uiMode === 'full' ? 700 : 500,
                      borderRadius: '5px',
                      border: 'none',
                      background: uiMode === 'full' ? '#0f172a' : 'transparent',
                      color: uiMode === 'full' ? '#fff' : '#475569',
                      cursor: 'pointer',
                    }}
                  >
                    Full
                  </button>
                </div>
              </div>
            )}
            {(effectiveNavView === 'member' || !hasStaffView) && (
              <div style={{ marginBottom: '.45rem', paddingBottom: '.45rem', borderBottom: '1px solid #e2e8f0' }}>
                <button
                  type="button"
                  className={activeSection === 'my-account' && hash.split('?')[0] !== 'my-account/contractor' ? 'active' : ''}
                  aria-current={activeSection === 'my-account' && hash.split('?')[0] !== 'my-account/contractor' ? 'page' : undefined}
                  onClick={() => navigate('#my-account')}
                  style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
                >
                  <ServiceIcon id="account" size={15} />
                  <span>My Account</span>
                </button>
              </div>
            )}
            {(moduleMenus.reduce((acc, m) => acc + m.items.length, 0) >= 6 || isAdmin || canManageSettings || canManageBlog) && (
              <input
                type="search"
                className="nav-filter"
                aria-label="Filter navigation menu"
                placeholder="Filter menu..."
                value={menuFilter}
                onChange={(e) => setMenuFilter(e.target.value)}
              />
            )}
            {collapsibleGroupIds.length >= 2 && !menuFilter.trim() && (
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', margin: '0 .4rem .25rem' }}>
                <span style={{ fontSize: '.68rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '.06em', color: '#475569' }}>
                  Modules
                </span>
                <button
                  type="button"
                  onClick={() => {
                    const nextVal = !allGroupsOpen;
                    setOpenSubmenus(prev => {
                      const next = { ...prev };
                      for (const id of collapsibleGroupIds) next[id] = nextVal;
                      return next;
                    });
                  }}
                  style={{
                    width: 'auto',
                    background: 'none',
                    border: 'none',
                    padding: '4px 6px',
                    minHeight: 24,
                    margin: 0,
                    fontSize: '.74rem',
                    fontWeight: 500,
                    color: '#475569',
                    cursor: 'pointer',
                  }}
                >
                  {allGroupsOpen ? 'Collapse all' : 'Expand all'}
                </button>
              </div>
            )}
            {moduleMenus.map(mod => {
              const q = menuFilter.trim().toLowerCase();
              const modeItems = (effectiveNavView === 'staff' && uiMode === 'simple' && !q)
                ? mod.items.filter(it => !ADVANCED_SECTIONS.has(it.section) || it.section === activeSection)
                : mod.items;
              if (modeItems.length === 0) return null;
              const modMatches = !q || mod.name.toLowerCase().includes(q);
              const visibleItems = q
                ? (modMatches ? modeItems : modeItems.filter(it => it.label.toLowerCase().includes(q)))
                : modeItems;
              if (visibleItems.length === 0) return null;

              if (modeItems.length === 1) {
                const it = visibleItems[0];
                const cleanHash = hash.split('?')[0];
                return (
                  <button
                    key={mod.id}
                    type="button"
                    className={activeSection === it.section || cleanHash === it.section ? 'active' : ''}
                    aria-current={activeSection === it.section || cleanHash === it.section ? 'page' : undefined}
                    onClick={() => navigate(`#${it.section}`)}
                    title={it.label}
                  >
                    <ServiceIcon id={it.icon || mod.id} size={15} />
                    <span style={{ overflowWrap: 'anywhere' }}>
                      {effectiveNavView === 'member' ? it.label : mod.name}
                    </span>
                  </button>
                );
              }

              const cleanHash = hash.split('?')[0];
              const hasActiveChild = mod.items.some(it => it.section === cleanHash || it.section === activeSection);
              const isOpen = q ? true : (openSubmenus[mod.id] !== undefined ? !!openSubmenus[mod.id] : hasActiveChild);
              return (
                <div key={mod.id} className="nav-group">
                  <button
                    type="button"
                    className="nav-parent"
                    aria-expanded={isOpen}
                    aria-controls={isOpen ? `submenu-${mod.id}` : undefined}
                    onClick={() => setOpenSubmenus(prev => ({ ...prev, [mod.id]: !isOpen }))}
                    title={mod.name}
                  >
                    <span className="nav-parent-label">
                      <ServiceIcon id={mod.id} size={15} />
                      <span>{mod.name}</span>
                    </span>
                    <span className="nav-arrow" aria-hidden="true">{isOpen ? '▾' : '▸'}</span>
                  </button>
                  {isOpen && (
                    <div id={`submenu-${mod.id}`} className="nav-submenu">
                      {visibleItems.map(it => {
                        const cleanHash = hash.split('?')[0];
                        const isItemActive = cleanHash === it.section || (activeSection === it.section && !mod.items.some((other) => other.section === cleanHash));
                        return (
                          <button
                            key={it.section}
                            type="button"
                            className={isItemActive ? 'active' : ''}
                            aria-current={isItemActive ? 'page' : undefined}
                            onClick={() => navigate(`#${it.section}`)}
                            style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
                          >
                            {<ServiceIcon id={it.icon || it.section} size={13} />}
                            <span style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}>{it.label}</span>
                            {it.badge === 'backlog' && backlogDueCount > 0 && (
                              <> <span className="badge draft">{backlogDueCount}</span></>
                            )}
                          </button>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })}

            {effectiveNavView === 'staff' && (isAdmin || canManageSettings) && (() => {
              const adminGroups = [
                {
                  id: 'admin-site-access',
                  label: 'Site & Access',
                  items: [
                    canManageSettings && { section: 'preferences-general', label: 'General & Branding' },
                    isAdmin && { section: 'users', label: 'Manage Users' },
                    isAdmin && { section: 'modules', label: 'Manage Modules' },
                    isAdmin && { section: 'integrations', label: 'Email & Integrations' },
                  ].filter(Boolean),
                },
                {
                  id: 'admin-compliance-system',
                  label: 'Compliance & System',
                  items: [
                    canManageSettings && { section: 'pdf-accessibility', label: 'PDF Accessibility' },
                    canManageSettings && { section: 'sla-rules', label: 'SLA & Escalations' },
                    isAdmin && { section: 'audit', label: 'Audit Log' },
                    canManageSettings && { section: 'preferences-backup', label: 'Backup & Restore' },
                  ].filter(Boolean),
                },
              ];
              const q = menuFilter.trim().toLowerCase();
              return adminGroups.map((grp, idx) => {
                const modeItems = (uiMode === 'simple' && !q)
                  ? grp.items.filter(it => !ADVANCED_SECTIONS.has(it.section) || it.section === activeSection)
                  : grp.items;
                const visibleItems = q
                  ? (grp.label.toLowerCase().includes(q) || 'administration'.includes(q)
                    ? modeItems
                    : modeItems.filter(it => it.label.toLowerCase().includes(q)))
                  : modeItems;
                if (visibleItems.length === 0) return null;
                const grpActive = grp.items.some(it => it.section === activeSection);
                const grpOpen = q ? true : (openSubmenus[grp.id] !== undefined ? !!openSubmenus[grp.id] : grpActive);
                return (
                  <div
                    key={grp.id}
                    id={idx === 0 ? 'menu-admin' : `menu-${grp.id}`}
                    style={idx === 0 ? { borderTop: '1px solid #e2e8f0', paddingTop: '.55rem', marginTop: '.4rem' } : { marginTop: '.2rem' }}
                  >
                    <button
                      type="button"
                      className="nav-parent"
                      aria-expanded={grpOpen}
                      aria-controls={grpOpen ? `submenu-${grp.id}` : undefined}
                      onClick={() => setOpenSubmenus(prev => ({ ...prev, [grp.id]: !grpOpen }))}
                      style={{ fontWeight: 700, fontSize: '.76rem', textTransform: 'uppercase', letterSpacing: '.05em', color: '#475569' }}
                    >
                      <span>{grp.label}</span>
                      <span className="nav-arrow" aria-hidden="true">{grpOpen ? '▾' : '▸'}</span>
                    </button>
                    {grpOpen && (
                      <div id={`submenu-${grp.id}`} className="nav-submenu">
                        {visibleItems.map(it => (
                          <button
                            key={it.section}
                            type="button"
                            className={activeSection === it.section ? 'active' : ''}
                            aria-current={activeSection === it.section ? 'page' : undefined}
                            onClick={() => navigate(`#${it.section}`)}
                            style={{ display: 'flex', alignItems: 'center', gap: '.4rem' }}
                          >
                            <ServiceIcon id={it.icon || it.section} size={13} />
                            <span style={{ whiteSpace: 'normal', overflowWrap: 'anywhere' }}>{it.label}</span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                );
              });
            })()}
          </nav>
        )}

        <main id="main-content" ref={mainRef} tabIndex={-1}>
          {(sessionWarnMinutes !== null || sessionExpired) && (
          <div className="session-banners" style={{ position: 'sticky', top: headerHeight, zIndex: 40 }}>
          {sessionWarnMinutes !== null && (
            <div
              className="banner show"
              role="alert"
              style={{ background: '#fffbeb', borderColor: '#f59e0b', color: '#78350f', marginBottom: '1rem' }}
            >
              <span>
                <strong>Session Expiring Soon:</strong> Your session will expire in about {sessionWarnMinutes} minute{sessionWarnMinutes === 1 ? '' : 's'}. Extend your session to avoid losing unsaved work.
              </span>
              <BusyButton
                type="button"
                className="btn sm primary"
                busy={extendingSession}
                onClick={handleExtendSession}
              >
                {extendingSession ? 'Extending…' : 'Stay Signed In'}
              </BusyButton>
            </div>
          )}

          {sessionExpired && (
            <div className="banner show" role="alert" style={{ background: '#fffbeb', borderColor: '#f59e0b', color: '#78350f', marginBottom: '1rem' }}>
              <span><strong>Your session has ended.</strong> Copy any unsaved text, then sign in again.</span>
              <a className="btn sm primary" href={`/?next=${encodeURIComponent(`${location.pathname}${location.search}`)}`}>Sign in</a>
            </div>
          )}
          </div>
          )}

          {me?.is_default_password && (
            <div
              className="banner show"
              role="alert"
              style={{ background: '#fef2f2', borderColor: '#f87171', color: '#991b1b', marginBottom: '1rem' }}
            >
              <span>
                <strong>Security Warning:</strong> You are signed in with the default administrator password (<code>admin</code>). Please change your password immediately.
              </span>
              <button
                type="button"
                className="btn sm danger"
                onClick={() => {
                  setCurPw(''); setNewPw(''); setConfirmPw(''); setPwMsg({ text: '', isError: false });
                  setPwOpen(true);
                }}
              >
                Change Password Now
              </button>
            </div>
          )}

          {backupStatus.overdue && me?.can_manage_infra && (
            <div className="banner show" role="alert" style={{ background: '#fef2f2', borderColor: '#fca5a5', color: '#991b1b', marginBottom: '1rem' }}>
              <span>
                {backupStatus.last_backup_at
                  ? `Backup reminder: Last backup was ${backupStatus.days_since_backup} day(s) ago (interval: every ${backupStatus.reminder_days} days).`
                  : `Backup reminder: No backup has been downloaded yet (interval: every ${backupStatus.reminder_days} days).`}
              </span>
              <button
                type="button"
                className="btn sm primary"
                onClick={() => downloadBackupArchive(refreshBackupBanner, showToast).catch(e => showToast(e.message, 'error'))}
              >
                Download Backup Now
              </button>
            </div>
          )}

          {me && me.role !== 'read_only' && me.role !== 'applicant' && modulesMeta.some(m => m.id === 'ai_assistant') && <AiAssistantBar onNavigate={navigate} currentRoute={hash} />}

          {ActiveComponent && activeSection !== 'agendas' && (
            <GettingStartedCard section={activeSection} onNavigate={navigate} userRole={me?.role} />
          )}

          {ActiveComponent ? (
            <Suspense fallback={<LoadingSkeleton variant="detail" label="Loading workspace section…" />}>
              <ActiveComponent {...resolved.props} />
            </Suspense>
          ) : startup === 'error' ? (
            <div className="card" role="alert">
              <h1>The workspace could not be loaded</h1>
              <p className="muted">Check your connection and try again.</p>
              <button type="button" className="btn primary" onClick={startWorkspace}>Try again</button>
            </div>
          ) : me && startup === 'ready' ? (
            <div className="card">
              <h1>Welcome</h1>
              <p className="muted">You are signed in as a read-only user. No management actions are available for your account.</p>
            </div>
          ) : (
            <LoadingSkeleton variant="detail" label="Loading workspace…" />
          )}
        </main>
      </div>

      <footer
        style={{
          marginTop: '2rem',
          borderTop: '1px solid #e2e8f0',
          background: '#fff',
          padding: '.85rem 1.25rem',
        }}
      >
        <div
          style={{
            maxWidth: 1180,
            margin: '0 auto',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
          }}
        >
          <PoweredByDocketHall />
        </div>
      </footer>

      {pwOpen && (
        <ModalDialog className="modal-backdrop" ariaLabelledBy="pw-dialog-title" onClose={() => setPwOpen(false)}>
          <div className="modal-card sm">
          <div className="modal-header">
            <h2 id="pw-dialog-title">Change Password</h2>
            <button type="button" className="btn sm" aria-label="Close dialog" onClick={() => setPwOpen(false)}><span aria-hidden="true">✕</span></button>
          </div>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setPwMsg({ text: '', isError: true });
              if (newPw !== confirmPw) {
                setPwMsg({ text: 'New passwords do not match.', isError: true });
                return;
              }
              try {
                await api('/api/change-password', {
                  method: 'POST',
                  body: JSON.stringify({ current_password: curPw, new_password: newPw }),
                });
                setCurPw(''); setNewPw(''); setConfirmPw('');
                setMe(prev => (prev ? { ...prev, is_default_password: newPw === 'admin' } : prev));
                setPwMsg({ text: 'Password updated.', isError: false });
              } catch (err) {
                setPwMsg({ text: err.message, isError: true });
              }
            }}
          >
            <div className="field">
              <label htmlFor="cur-pw">Current password<RequiredMark /></label>
              <input id="cur-pw" type="password" required autoComplete="current-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={curPw} onChange={(e) => setCurPw(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="new-pw">New password (at least {PRIVILEGED_ROLES.has(me?.role) ? 12 : 8} characters)<RequiredMark /></label>
              <input id="new-pw" type="password" required minLength={PRIVILEGED_ROLES.has(me?.role) ? 12 : 8} autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={newPw} onChange={(e) => setNewPw(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="confirm-pw">Confirm new password<RequiredMark /></label>
              <input id="confirm-pw" type="password" required autoComplete="new-password" aria-invalid={pwMsg.isError || undefined} aria-describedby={pwMsg.isError ? 'pw-dialog-msg' : undefined} value={confirmPw} onChange={(e) => setConfirmPw(e.target.value)} />
            </div>
            {pwMsg.text && <div id="pw-dialog-msg" className={pwMsg.isError ? 'error-msg' : 'ok-msg'} role={pwMsg.isError ? 'alert' : 'status'}>{pwMsg.text}</div>}
            <div className="modal-footer">
              <button type="button" className="btn" onClick={() => setPwOpen(false)}>Close</button>
              <button type="submit" className="btn primary">Update Password</button>
            </div>
          </form>
          </div>
        </ModalDialog>
      )}
    </>
  );
}
