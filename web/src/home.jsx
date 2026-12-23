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

import React, { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import BusyButton from './core/BusyButton.jsx';
import { setSectionTitle } from './core/pageTitle.js';
import { createRoot } from 'react-dom/client';
import ModalHeader from './core/ModalHeader.jsx';
import LoadingSkeleton from './core/LoadingSkeleton.jsx';
import '../app.css';
import ErrorBoundary from './core/ErrorBoundary.jsx';
import { formatApiError } from './core/api.js';
import { ConfirmDialogHost } from './core/ConfirmDialog.jsx';
import { expireFieldWork, signOutWithFieldWork } from './core/fieldWork.js';
import { saveKnownContact } from './core/contactPrefill.js';
import { safeAppRedirectPath, safeHttpUrl } from './core/safeUrl.js';
import ServiceIcon from './core/ServiceIcon.jsx';
import { RESERVATIONS_OFF } from './core/features.js';
import { DemoBanner, HeaderSearchOverlay, PublicFooter, PublicHeader, UrgentAlertBanner } from './core/PublicChrome.jsx';
import ActionGavel from './core/ActionGavel.jsx';
import { fetchBrandingWithRetry, loadCachedBranding } from './core/theme.js';
import RichTextContent from './core/RichTextContent.jsx';
import AuthModal from './public/AuthModal.jsx';
import ModalDialog from './core/ModalDialog.jsx';
import { GlobalSearchBar, LatestBlogPreviewCard, NotifyMeCard, TransparencySnapshotBar } from './public/PublicHomeWidgets.jsx';

const RichTextEditor = lazy(() => import('./core/RichTextEditor.jsx'));
const PublicAiAssistant = lazy(() => import('./core/PublicAiAssistant.jsx'));
const BlogPublicTab = lazy(() => import('./modules/blog/BlogPublicTab.jsx'));
const GalleryPublicTab = lazy(() => import('./modules/gallery/GalleryPublicTab.jsx'));
const HelpPublicTab = lazy(() => import('./public/HelpPublicTab.jsx'));
const AgendasPublicTab = lazy(() => import('./public/AgendasPublicTab.jsx'));
const ComplaintsPublicTab = lazy(() => import('./public/ComplaintsPublicTab.jsx'));
const CalendarPublicTab = lazy(() => import('./public/CalendarPublicTab.jsx'));
const ReservePublicTab = lazy(() => import('./public/ReservePublicTab.jsx'));
const PayBillsPublicTab = lazy(() => import('./public/PayBillsPublicTab.jsx'));
const FormsPublicTab = lazy(() => import('./public/PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.FormsPublicTab })));
const PagesPublicTab = lazy(() => import('./public/PagesAndFormsPublicTabs.jsx').then((m) => ({ default: m.PagesPublicTab })));
const DirectoryPublicTab = lazy(() => import('./public/DirectoryAndNoticesPublicTabs.jsx').then((m) => ({ default: m.DirectoryPublicTab })));
const NoticesPublicTab = lazy(() => import('./public/DirectoryAndNoticesPublicTabs.jsx').then((m) => ({ default: m.NoticesPublicTab })));
const CodePublicTab = lazy(() => import('./public/CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.CodePublicTab })));
const PermitsPublicTab = lazy(() => import('./public/CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.PermitsPublicTab })));
const RecordsPublicTab = lazy(() => import('./public/CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.RecordsPublicTab })));
const TransparencyPublicTab = lazy(() => import('./public/CivicRecordsPublicTabs.jsx').then((m) => ({ default: m.TransparencyPublicTab })));

const TAB_DEFS = [
  {
    id: 'agendas',
    label: 'Meeting Agendas & Minutes',
    description: 'Browse finalized meeting agendas, full packets, and approved minutes.',
    actionLabel: 'Browse Agendas →',
  },
  {
    id: 'permits',
    label: 'Permits & Fees',
    description: 'Search permit types, view fee schedules, and apply online (account required to submit).',
    actionLabel: 'Explore Permits →',
  },
  {
    id: 'codification',
    label: 'City Code',
    description: 'Search municipal code chapters, read ordinances, and download official section PDFs.',
    actionLabel: 'Search City Code →',
  },
  {
    id: 'records',
    label: 'Public Records',
    description: 'Browse publicly published contracts, resolutions, ordinances, and city agreements.',
    actionLabel: 'Browse Records →',
  },
  {
    id: 'complaints',
    label: 'Report an Issue',
    description: 'Request a city service, such as a pothole or streetlight repair, or file a code complaint. No account required.',
    actionLabel: 'Report an Issue →',
  },
  {
    id: 'calendar',
    label: 'City Calendar',
    description: 'View upcoming meetings and city events.',
    actionLabel: 'View Calendar →',
  },
  {
    id: 'reserve',
    label: 'Reservations & Rentals',
    description: 'See what the city rents and offers, and book it online.',
    actionLabel: 'Browse Reservations →',
  },
  {
    id: 'notices',
    label: 'News, Notices, Bids & Jobs',
    description: 'Read city news flashes, public hearing notices, open RFPs/bids, and job postings.',
    actionLabel: 'View Notices & Bids →',
  },
  {
    id: 'blog',
    label: 'Blog & Community Updates',
    description: 'Read city articles, community stories, RSS feeds, and share moderated comments.',
    actionLabel: 'Read Blog →',
  },
  {
    id: 'gallery',
    label: 'Photo Gallery',
    description: 'Browse municipal event albums, parks, facilities, and community photo slideshows.',
    actionLabel: 'View Photos →',
  },
  {
    id: 'directory',
    label: 'Directory, Resources & FAQs',
    description: 'Find City Council & staff contacts, local businesses, community resources, and FAQs.',
    actionLabel: 'View Directory & Resources →',
  },
  {
    id: 'forms',
    label: 'Forms & Opinion Polls',
    description: 'Submit city applications, data requests, house-watch forms, and vote in community polls.',
    actionLabel: 'Open Forms & Polls →',
  },
  {
    id: 'pages',
    label: 'City Info Pages & Quick Links',
    description: 'Browse guides on utilities, trash/recycling, snow rules, and helpful city links.',
    actionLabel: 'View City Info & Links →',
  },
];


const PUBLIC_I18N = {
  es: {
    'Sign In': 'Iniciar sesión',
    'Create Account': 'Crear cuenta',
    'Go to Workspace': 'Ir al espacio de trabajo',
    'Sign out': 'Cerrar sesión',
    '← All Public Services': '← Todos los servicios públicos',
    'Public Email Alerts': 'Alertas públicas por correo electrónico',
    'Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.': 'Suscríbase para recibir alertas automáticas por correo cuando se publiquen nuevas agendas, códigos, avisos o registros públicos.',
    'Alert topics': 'Temas de las alertas',
    'Enter your email address…': 'Ingrese su correo electrónico…',
    'Subscribing…': 'Suscribiendo…',
    'Subscribe': 'Suscribirse',
  },
  fr: {
    'Sign In': 'Se connecter',
    'Create Account': 'Créer un compte',
    'Go to Workspace': 'Aller à l’espace de travail',
    'Sign out': 'Se déconnecter',
    '← All Public Services': '← Tous les services publics',
    'Public Email Alerts': 'Alertes publiques par courriel',
    'Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.': 'Abonnez-vous pour recevoir des alertes automatiques par courriel lors de la publication d’ordres du jour, de codes, d’avis ou de dossiers publics.',
    'Alert topics': 'Sujets des alertes',
    'Enter your email address…': 'Entrez votre adresse courriel…',
    'Subscribing…': 'Abonnement…',
    'Subscribe': 'S’abonner',
  },
  so: {
    'Sign In': 'Soo Gal',
    'Create Account': 'Samee Koonto',
    'Go to Workspace': 'Tag Goobta Shaqada',
    'Sign out': 'Ka Bax',
    '← All Public Services': '← Dhammaan Adeegyada Dadweynaha',
    'Public Email Alerts': 'Ogeysiisyada Iimaylka Dadweynaha',
    'Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.': 'Isdiiwaangeli si aad u hesho ogeysiisyo iimayl ah markii la daabaco ajandayaasha cusub, xeerarka, ogeysiisyada, ama diiwaanada.',
    'Alert topics': 'Mowduucyada ogeysiisyada',
    'Enter your email address…': 'Geli cinwaanka iimaylkaaga…',
    'Subscribing…': 'Waa la diiwaangelinayaa…',
    'Subscribe': 'Isdiiwaangeli',
  },
  hmn: {
    'Sign In': 'Nkag Mus',
    'Create Account': 'Tsim Ib Tug As-khauj',
    'Go to Workspace': 'Mus Rau Chaw Ua Haujlwm',
    'Sign out': 'Tawm Mus',
    '← All Public Services': '← Tag Nrho Cov Kev Pab Pejxeem',
    'Public Email Alerts': 'Ceeb Toom Email Rau Pejxeem',
    'Subscribe to receive automatic email alerts whenever new city agendas, code updates, notices, or public records are published.': 'Sau npe kom tau txais email ceeb toom thaum muaj cov txheej txheem tshiab, txoj cai, lossis ntaub ntawv pejxeem.',
    'Alert topics': 'Cov ncauj lus ceeb toom',
    'Enter your email address…': 'Sau koj tus email…',
    'Subscribing…': 'Tab tom sau npe…',
    'Subscribe': 'Sau Npe',
  },
};

function isPublicTabAllowed(tabId, enabledList, publicFeatures = {}) {
  if (!tabId) return false;
  if (['pay', 'utilities', 'citations', 'transparency', 'assistant', 'help'].includes(tabId)) return true;
  const list = Array.isArray(enabledList) ? enabledList : [];
  if (tabId === 'blog') {
    return list.includes('blog') || (list.includes('communications') && publicFeatures?.communications?.blog !== false);
  }
  if (tabId === 'reserve') {
    return list.includes('reservations')
      && ['reservations', 'programs', 'spot_reservations'].some((k) => publicFeatures?.reservations?.[k] !== false);
  }
  if (list.includes(tabId)) return true;
  if (['notices', 'directory', 'forms', 'pages'].includes(tabId) && list.includes('communications')) {
    return true;
  }
  return false;
}

/** The name a tab goes by in the home page's hidden-cards setting. */
const cardOf = (tabId) => (tabId === 'reserve' ? 'reservations' : tabId);

/** Home tile wording that names only what the city has switched on. */
function tileForSwitches(tile, features) {
  const comms = features?.communications || {};
  if (tile.id === 'notices' && (comms.bids === false || comms.jobs === false)) {
    const extra = [comms.bids !== false && 'Bids', comms.jobs !== false && 'Jobs'].filter(Boolean);
    const names = ['News', 'Notices', ...extra];
    return {
      ...tile,
      label: `${names.slice(0, -1).join(', ')} & ${names[names.length - 1]}`,
      description: `Read city news flashes${comms.bids !== false ? ', public hearing notices, and open RFPs/bids' : comms.jobs !== false ? ', public hearing notices, and job postings' : ' and public hearing notices'}.`,
      actionLabel: comms.bids !== false ? 'View Notices & Bids →' : 'View Notices →',
    };
  }
  if (tile.id === 'directory' && comms.resources === false) {
    return {
      ...tile,
      label: 'Directory & FAQs',
      description: 'Find City Council & staff contacts and FAQs.',
      actionLabel: 'View Directory →',
    };
  }
  return tile;
}

function safeDecodeURIComponent(raw) {
  try {
    return decodeURIComponent(raw);
  } catch {
    return raw;
  }
}

function parsePublicLocation(pathname, rawHash) {
  const pathClean = (pathname || '/').replace(/^\/+|\/+$/g, '');
  if (pathClean && pathClean !== 'index.html') {
    const slashIdx = pathClean.indexOf('/');
    if (slashIdx === -1) return { tab: pathClean, slug: '', fromHash: false };
    return {
      tab: pathClean.slice(0, slashIdx),
      slug: safeDecodeURIComponent(pathClean.slice(slashIdx + 1)),
      fromHash: false,
    };
  }
  const clean = (rawHash || '').replace(/^#/, '');
  if (!clean) return { tab: 'overview', slug: '', fromHash: false };
  const slashIdx = clean.indexOf('/');
  if (slashIdx === -1) return { tab: clean, slug: '', fromHash: true };
  return {
    tab: clean.slice(0, slashIdx),
    slug: safeDecodeURIComponent(clean.slice(slashIdx + 1)),
    fromHash: true,
  };
}

const SERVICE_CATEGORY_MAP = {
  permits: 'services',
  calendar: 'services',
  reserve: 'services',
  forms: 'services',
  agendas: 'meetings',
  codification: 'meetings',
  notices: 'meetings',
  pay: 'pay_report',
  utilities: 'pay_report',
  citations: 'pay_report',
  complaints: 'pay_report',
  assistant: 'pay_report',
  directory: 'city_info',
  records: 'city_info',
  transparency: 'city_info',
  blog: 'city_info',
  gallery: 'city_info',
  pages: 'city_info',
};

const SERVICE_CATEGORIES = [
  { id: 'city_info', label: 'City Info' },
  { id: 'services', label: 'Permits & Reservations' },
  { id: 'meetings', label: 'Meetings & Code' },
  { id: 'pay_report', label: 'Pay & Report' },
  { id: 'all', label: 'All Services' },
];

function PublicHomePage() {
  const params = useMemo(() => new URLSearchParams(location.search), []);
  const lang = 'en';
  const t = useCallback((key) => (PUBLIC_I18N[lang]?.[key]) || key, [lang]);
  const [branding, setBranding] = useState(() => loadCachedBranding());
  const [enabledModules, setEnabledModules] = useState(null);
  const [publicFeatures, setPublicFeatures] = useState({});
  // null until the visitor picks a filter.
  const [pickedCategory, setServiceCategory] = useState(null);
  // undefined until /api/me answers, then the signed-in user or null.
  // A module that is turned off reports no switches, so say its switches are off.
  const switches = useMemo(() => (
    Array.isArray(enabledModules) && !enabledModules.includes('reservations')
      ? { ...publicFeatures, reservations: RESERVATIONS_OFF }
      : publicFeatures
  ), [enabledModules, publicFeatures]);
  const [me, setMe] = useState(undefined);
  const [catalogState, setCatalogState] = useState('loading');
  const [signOutError, setSignOutError] = useState('');
  const [activeTab, setActiveTab] = useState('overview');
  const [activeItemSlug, setActiveItemSlug] = useState('');
  const [reserveTitle, setReserveTitle] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [routeAnnouncement, setRouteAnnouncement] = useState('');
  const mainRef = useRef(null);
  const lastTabRef = useRef(null);
  const [homeEditOpen, setHomeEditOpen] = useState(false);
  const [homeHeadingDraft, setHomeHeadingDraft] = useState('');
  const [homeIntroDraft, setHomeIntroDraft] = useState('');
  const [homeBlogEnabledDraft, setHomeBlogEnabledDraft] = useState(true);
  const [homeBlogCountDraft, setHomeBlogCountDraft] = useState(3);
  const [homeBlogStyleDraft, setHomeBlogStyleDraft] = useState('cards');
  const [homeBlogPositionDraft, setHomeBlogPositionDraft] = useState('below_services');
  const [homeBlogHeadingDraft, setHomeBlogHeadingDraft] = useState('');
  const [homeEditBusy, setHomeEditBusy] = useState(false);
  const [homeEditErr, setHomeEditErr] = useState('');

  const [verifyBanner, setVerifyBanner] = useState(null);
  const [verifyToken, setVerifyToken] = useState('');
  const [verifyBusy, setVerifyBusy] = useState(false);
  const [authModal, setAuthModal] = useState(() => {
    const rawNext = params.get('next') || '/app';
    const nextQs = new URLSearchParams(rawNext.includes('?') ? rawNext.split('?')[1] : '');
    const ssoErr = (params.get('sso_error') || nextQs.get('sso_error') || '').trim();
    const [nextPath, ...nextRest] = rawNext.split('?');
    const keptQs = new URLSearchParams(nextRest.join('?'));
    keptQs.delete('sso_error');
    const cleanNext = safeAppRedirectPath(`${nextPath}${keptQs.size ? `?${keptQs}` : ''}`);
    const SSO_ERROR_MESSAGES = {
      no_account: 'No DocketHall account matches your Microsoft 365 email. Ask an admin to add your email in Users or enable Auto-Provisioning in Integrations.',
      email_conflict: 'Your Microsoft 365 email conflicts with an existing DocketHall account.',
      totp_required: 'Two-factor authentication is required for your account. Please sign in with your username and password.',
      access_denied: 'Microsoft 365 sign-in was cancelled or denied.',
      invalid_state: 'Microsoft 365 sign-in session expired. Please try again.',
      domain_not_allowed: 'Your Microsoft 365 domain is not permitted for this workspace.',
      account_disabled: 'Your DocketHall account is disabled.',
      token_exchange_failed: 'Microsoft 365 sign-in could not be completed. Please try again.',
    };
    let reason = params.has('next') ? 'Please sign in to continue to your requested workspace page.' : '';
    if (ssoErr) {
      reason = SSO_ERROR_MESSAGES[ssoErr] || 'Microsoft 365 sign-in failed. Please try again.';
    }
    return {
      open: params.has('next') || params.get('register') === '1' || params.has('reset') || Boolean(ssoErr),
      register: params.get('register') === '1',
      resetToken: params.get('reset') || '',
      nextUrl: cleanNext,
      reason,
    };
  });

  async function confirmEmail() {
    setVerifyBusy(true);
    try {
      const r = await fetch('/api/email-verification/confirm', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({ token: verifyToken }),
      });
      const payload = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(formatApiError(payload, 'Email verification link is invalid or expired.'));
      setVerifyBanner({
        ok: true,
        text: `Email address ${payload?.email ? `(${payload.email}) ` : ''}verified successfully.`,
      });
    } catch (err) {
      setVerifyBanner({ ok: false, text: err?.message || 'Email verification link is invalid or expired.' });
    } finally {
      setVerifyToken('');
      setVerifyBusy(false);
    }
  }

  useEffect(() => {
    const cancelBranding = fetchBrandingWithRetry((b) => {
      setBranding(b);
    });

    fetch('/api/me', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : null))
      .then((user) => {
        setMe(user);
        expireFieldWork(user);
        if (user?.email) saveKnownContact({ email: user.email });
        if (user && params.has('next')) {
          const candidate = safeAppRedirectPath(params.get('next'), '');
          if (candidate) {
            location.replace(candidate.includes('#') ? candidate : `${candidate}${location.hash || ''}`);
          }
        }
      })
      .catch(() => setMe(null));

    const verifyTok = (params.get('verify_email') || '').trim();
    if (verifyTok) {
      const nextParams = new URLSearchParams(location.search);
      nextParams.delete('verify_email');
      const qs = nextParams.toString();
      history.replaceState(null, '', `${location.pathname}${qs ? `?${qs}` : ''}${location.hash || ''}`);
      setVerifyToken(verifyTok);
    }

    fetch('/api/modules/public')
      .then((r) => {
        if (!r.ok) throw new Error('modules');
        return r.json();
      })
      .then((d) => {
        const list = Array.isArray(d.enabled) ? d.enabled : [];
        const feats = d && typeof d.features === 'object' && d.features ? d.features : {};
        setEnabledModules(list);
        setPublicFeatures(feats);
        setCatalogState('ready');
        let parsed = parsePublicLocation(location.pathname, location.hash);
        // Program confirmation emails sent before programs had their own pages point at the calendar.
        const search = new URLSearchParams(location.search);
        if (parsed.tab === 'calendar' && search.has('confirm_registration') && Number(search.get('program')) > 0) {
          parsed = { tab: 'reserve', slug: `program-${Number(search.get('program'))}`, fromHash: true };
        }
        if (isPublicTabAllowed(parsed.tab, list, feats)) {
          setActiveTab(parsed.tab);
          setActiveItemSlug(parsed.slug || '');
          if (parsed.fromHash) {
            const cleanUrl = parsed.tab === 'overview'
              ? '/'
              : (parsed.slug ? `/${parsed.tab}/${encodeURIComponent(parsed.slug)}` : `/${parsed.tab}`);
            // Keep the query string: Stripe returns with ?payment=success&session_id=…
            history.replaceState(null, '', `${cleanUrl}${location.search || ''}`);
          }
        } else {
          setActiveTab('overview');
          setActiveItemSlug('');
          // An old #hash link falls back to the home page; an unknown address says so.
          setNotFound(!parsed.fromHash && parsed.tab !== 'overview');
        }
      })
      .catch(() => { setEnabledModules([]); setPublicFeatures({}); setCatalogState('error'); });
    return cancelBranding;
  }, [params]);

  useEffect(() => {
    const onRoute = () => {
      setNotFound(false);
      const parsed = parsePublicLocation(location.pathname, location.hash);
      if (!parsed.tab || parsed.tab === 'overview') {
        setActiveTab('overview');
        setActiveItemSlug('');
      } else if (isPublicTabAllowed(parsed.tab, enabledModules, publicFeatures)) {
        setActiveTab(parsed.tab);
        setActiveItemSlug(parsed.slug || '');
      }
    };
    window.addEventListener('popstate', onRoute);
    window.addEventListener('hashchange', onRoute);
    return () => {
      window.removeEventListener('popstate', onRoute);
      window.removeEventListener('hashchange', onRoute);
    };
  }, [enabledModules, publicFeatures]);

  const hiddenCards = useMemo(
    () => new Set((Array.isArray(branding.home_hidden_cards) ? branding.home_hidden_cards : []).map((c) => String(c).toLowerCase())),
    [branding.home_hidden_cards],
  );

  useEffect(() => {
    if (activeTab !== 'overview' && hiddenCards.has(cardOf(activeTab))) {
      setActiveTab('overview');
      setActiveItemSlug('');
    }
  }, [activeTab, hiddenCards]);

  const visibleTabs = useMemo(() => {
    if (!enabledModules) return [];
    const hasComms = enabledModules.includes('communications');
    const blogEnabled = hasComms && publicFeatures?.communications?.blog !== false;
    const cmsIds = new Set(['notices', 'directory', 'forms', 'pages']);
    const out = TAB_DEFS.filter((t) => {
      if (hiddenCards.has(cardOf(t.id))) return false;
      if (t.id === 'reserve') return isPublicTabAllowed(t.id, enabledModules, switches);
      if (t.id === 'blog') return blogEnabled || enabledModules.includes('blog');
      if (cmsIds.has(t.id)) return hasComms || enabledModules.includes(t.id);
      return enabledModules.includes(t.id);
    }).map((t) => tileForSwitches(t, switches));
    if (enabledModules.includes('utilities') && !hiddenCards.has('utilities')) {
      out.push({
        id: 'utilities',
        label: 'Pay Utility Bill',
        description: 'Look up your water, sewer, or trash account balance and pay online via Stripe.',
        actionLabel: 'Look Up Utility Bill →',
      });
    }
    if (enabledModules.includes('citations') && !hiddenCards.has('citations')) {
      out.push({
        id: 'citations',
        label: publicFeatures?.citations?.online_contest === false ? 'Pay Citation' : 'Pay / Contest Citation',
        description: publicFeatures?.citations?.online_contest === false
          ? 'Look up a parking or municipal code citation to pay online.'
          : 'Look up a parking or municipal code citation to pay online or request a hearing.',
        actionLabel: 'Look Up Citation →',
      });
    }
    if (enabledModules.includes('ai_assistant') && publicFeatures?.ai_assistant?.public_front_page && !hiddenCards.has('assistant')) {
      out.push({
        id: 'assistant',
        label: 'Ask City Hall',
        description: 'Ask questions about city rules, permits, upcoming meetings, notices, and services.',
        actionLabel: 'Ask City Hall →',
      });
    }
    return out;
  }, [enabledModules, publicFeatures, hiddenCards, switches]);

  // A city with no City Info services would otherwise open on an empty grid.
  const serviceCategory = pickedCategory
    ?? (visibleTabs.some((vt) => SERVICE_CATEGORY_MAP[vt.id] === 'city_info') ? 'city_info' : 'all');

  const canEditHomeText = Boolean(
    me && Array.isArray(me.permissions) && ['*', 'settings.manage', 'pages.manage', 'blog.manage'].some((p) => me.permissions.includes(p))
  );

  function openAuth(nextUrl = '/app', register = false, reason = '') {
    setAuthModal({ open: true, register, nextUrl, reason });
  }

  const activeTabHeading = useMemo(() => {
    if (notFound) return 'Page not found';
    if (activeTab === 'overview') return '';
    if (activeTab === 'reserve' && activeItemSlug && reserveTitle) return reserveTitle;
    const activeTabMeta = visibleTabs.find((vt) => vt.id === activeTab);
    if (activeTabMeta?.label) return activeTabMeta.label;
    const fallbackMap = {
      transparency: 'Performance Dashboard',
      assistant: 'Ask City Hall',
      help: 'Help',
      pay: 'Pay Bills',
      utilities: 'Pay Utility Bill',
      citations: publicFeatures?.citations?.online_contest === false ? 'Pay Citation' : 'Pay or Contest Citation',
    };
    return fallbackMap[activeTab] || '';
  }, [activeTab, activeItemSlug, reserveTitle, visibleTabs, notFound, publicFeatures]);

  useEffect(() => {
    const cityTitle = (branding?.city_title || '').trim();
    const baseTitle = cityTitle ? `${cityTitle} - DocketHall` : 'DocketHall — Public Portal';
    setSectionTitle(activeTabHeading, baseTitle);
    // Move focus only for navigation, not when branding or headings finish loading.
    if (catalogState === 'loading') return;
    // Each thing that can be reserved is a page of its own.
    const page = activeTab === 'reserve' && activeItemSlug ? `reserve/${activeItemSlug}` : activeTab;
    if (lastTabRef.current !== null && lastTabRef.current !== page) {
      setRouteAnnouncement(activeTabHeading ? `Navigated to ${activeTabHeading}` : 'Navigated to Public Portal Home');
      mainRef.current?.focus?.();
    }
    lastTabRef.current = page;
  }, [activeTab, activeItemSlug, activeTabHeading, branding?.city_title, catalogState]);

  // Until the module list arrives every link stays visible; selectTab re-checks.
  const tabAllowed = (tabId) => catalogState !== 'ready' || (isPublicTabAllowed(tabId, enabledModules, publicFeatures) && !hiddenCards.has(cardOf(tabId)));

  function selectTab(tabId, slug = '') {
    if (tabId !== 'overview' && !isPublicTabAllowed(tabId, enabledModules, publicFeatures)) return;
    setNotFound(false);
    setActiveTab(tabId);
    setActiveItemSlug(slug || '');
    const targetPath = tabId === 'overview'
      ? '/'
      : (slug ? `/${tabId}/${encodeURIComponent(slug)}` : `/${tabId}`);
    if (location.pathname !== targetPath || location.hash) {
      history.pushState(null, '', targetPath);
    }
  }

  async function saveHomeText(e) {
    e.preventDefault();
    setHomeEditBusy(true);
    setHomeEditErr('');
    try {
      const res = await fetch('/api/branding/home-text', {
        method: 'PUT',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({
          home_heading: homeHeadingDraft.trim(),
          home_intro_body: homeIntroDraft.trim(),
          home_blog_enabled: homeBlogEnabledDraft,
          home_blog_count: Math.max(1, Math.min(20, Number(homeBlogCountDraft) || 3)),
          home_blog_style: homeBlogStyleDraft,
          home_blog_position: homeBlogPositionDraft,
          home_blog_heading: homeBlogHeadingDraft.trim(),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(formatApiError(data, `Failed (${res.status})`));
      setBranding(data);
      setHomeEditOpen(false);
    } catch (err) {
      setHomeEditErr(err.message);
    } finally {
      setHomeEditBusy(false);
    }
  }

  return (
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <a className="skip-link" href="#main-content" onClick={(e) => { const el = document.getElementById('main-content'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={Boolean(branding.demo_mode)} />
      <UrgentAlertBanner branding={branding} />
      <PublicHeader
        branding={branding}
        brandHref="/"
        onBrandClick={(e) => {
          e.preventDefault();
          selectTab('overview');
        }}
        logoHeight={44}
        activeId={activeTab === 'overview' ? '' : activeTab}
        me={me}
        searchOpen={searchOpen}
        onSearchToggle={() => setSearchOpen((v) => !v)}
        onSelectApp={(item) => selectTab(item.id)}
        isTabAllowed={tabAllowed}
        onSignIn={() => openAuth('/app', false, '')}
        onRegister={() => openAuth('/app', true, 'Create an applicant account to submit and track permit applications or complaints.')}
        onSignOut={async () => {
          const outcome = await signOutWithFieldWork(me);
          if (outcome === 'signed-out') {
            setMe(null);
            setSignOutError('');
          } else if (outcome === 'failed') {
            setSignOutError('Sign-out failed. You are still signed in. Please try again.');
          }
        }}
      >
        {me && <ActionGavel me={me} />}
      </PublicHeader>
      {signOutError && <div className="error-msg" role="alert" style={{ margin: '.75rem 1rem' }}>{signOutError}</div>}
      <HeaderSearchOverlay
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onSelectResult={(item) => {
          if (safeHttpUrl(item.href)) window.location.href = safeHttpUrl(item.href);
          else if (item.tab) selectTab(item.tab, item.slug || (item.tab === 'agendas' && item.id ? String(item.id) : ''));
        }}
      />

      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {routeAnnouncement}
      </div>
      <main id="main-content" ref={mainRef} tabIndex={-1} className="portal-main-flush">
        {verifyToken && me !== undefined && (
          <section
            aria-label="Confirm your email address"
            style={{
              maxWidth: 1180,
              margin: '1rem auto 0',
              padding: '.75rem 1rem',
              borderRadius: 8,
              display: 'flex',
              flexWrap: 'wrap',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '.75rem',
              background: '#eff6ff',
              color: '#1e3a8a',
              border: '1px solid #93c5fd',
            }}
          >
            <span>
              {me
                ? <>Confirm {me.email ? <strong>{me.email}</strong> : 'your email address'} for the account <strong>{me.username}</strong>? Only confirm if this is your account.</>
                : 'To confirm your email address, sign in to the account you created. If you did not create one, you can ignore the email.'}
            </span>
            <span style={{ display: 'flex', gap: '.5rem' }}>
              {me ? (
                <button type="button" className="btn sm primary" disabled={verifyBusy} onClick={confirmEmail}>
                  {verifyBusy ? 'Confirming…' : 'Confirm email address'}
                </button>
              ) : (
                <button
                  type="button"
                  className="btn sm primary"
                  onClick={() => setAuthModal({
                    open: true,
                    register: false,
                    resetToken: '',
                    nextUrl: `/?verify_email=${encodeURIComponent(verifyToken)}`,
                    reason: 'Sign in to confirm your email address.',
                  })}
                >
                  Sign in
                </button>
              )}
              <button type="button" className="btn sm" onClick={() => setVerifyToken('')}>Not now</button>
            </span>
          </section>
        )}
        {verifyBanner && (
          <div
            role={verifyBanner.ok ? 'status' : 'alert'}
            style={{
              maxWidth: 'var(--cd-container-max, 1200px)',
              margin: '1rem auto 0',
              padding: '.75rem 1rem',
              borderRadius: 8,
              display: 'flex',
              justifyContent: 'space-between',
              alignItems: 'center',
              gap: '.75rem',
              background: verifyBanner.ok ? '#dcfce7' : '#fee2e2',
              color: verifyBanner.ok ? '#166534' : '#991b1b',
              border: `1px solid ${verifyBanner.ok ? '#86efac' : '#fca5a5'}`,
            }}
          >
            <span>{verifyBanner.text}</span>
            <button type="button" className="btn sm" onClick={() => setVerifyBanner(null)}>
              Dismiss
            </button>
          </div>
        )}
        {enabledModules !== null && visibleTabs.length > 0 && activeTab === 'overview' && !notFound && branding.has_hero_image && (
          <section
            className="hero-banner"
            aria-label="City welcome banner"
            style={{
              backgroundImage: `linear-gradient(rgba(15, 23, 42, 0.62), rgba(15, 23, 42, 0.78)), url('/api/branding/hero')`,
            }}
          >
            <div className="hero-content">
              <h1>
                {branding.home_heading || (branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub')}
              </h1>
              <div className="hero-subtitle">
                {branding.home_intro_body ? (
                  <RichTextContent text={branding.home_intro_body} />
                ) : (
                  <p>Your hub for city services, public records, and community updates</p>
                )}
              </div>
              <GlobalSearchBar heroMode onSelectTab={selectTab} />
              {canEditHomeText && (
                <div style={{ marginTop: '.75rem' }}>
                  <button
                    type="button"
                    className="btn sm"
                    style={{ background: 'rgba(255,255,255,0.9)', color: '#0f172a' }}
                    onClick={() => {
                      setHomeEditErr('');
                      setHomeHeadingDraft(branding.home_heading || '');
                      setHomeIntroDraft(branding.home_intro_body || '');
                      setHomeBlogEnabledDraft(branding.home_blog_enabled !== false);
                      setHomeBlogCountDraft(Number(branding.home_blog_count) || 3);
                      setHomeBlogStyleDraft(branding.home_blog_style === 'full' ? 'full' : 'cards');
                      setHomeBlogPositionDraft(branding.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
                      setHomeBlogHeadingDraft(branding.home_blog_heading || '');
                      setHomeEditOpen(true);
                    }}
                  >
                    Edit Page Text
                  </button>
                </div>
              )}
            </div>
          </section>
        )}

        <div style={{ maxWidth: 'var(--cd-container-max, 1200px)', margin: '0 auto', padding: '1.25rem 1.25rem 5rem' }}>
        {me?.is_default_password && (
          <div
            className="banner show"
            role="alert"
            style={{ background: '#fef2f2', borderColor: '#f87171', color: '#991b1b', marginBottom: '1rem' }}
          >
            <span>
              <strong>Security Warning:</strong> You are signed in with the default administrator password (<code>admin</code>). Please change your password immediately.
            </span>
            <a className="btn sm danger" href="/app">Change Password in Workspace</a>
          </div>
        )}
        {enabledModules === null ? (
          <div role="status" style={{ display: 'grid', gap: '1rem' }}>
            <span className="sr-only">Loading public services…</span>
            <div className="skeleton" style={{ height: 180 }} />
            <div className="card-grid-auto">
              <div className="skeleton" style={{ height: 140 }} />
              <div className="skeleton" style={{ height: 140 }} />
              <div className="skeleton" style={{ height: 140 }} />
            </div>
          </div>
        ) : visibleTabs.length === 0 ? (
          <div className="card">
            <p className="muted" role={catalogState === 'error' ? 'alert' : undefined} style={{ margin: 0 }}>
              {catalogState === 'error'
                ? 'City services could not be loaded. Please refresh the page to try again.'
                : 'No public modules are currently enabled. Please sign in to access administration.'}
            </p>
          </div>
        ) : notFound ? (
          <div className="card">
            <h1 style={{ marginTop: 0 }}>Page not found</h1>
            <p>The page you asked for does not exist, or this service is not offered here. Check the address, or start from the list of city services.</p>
            <div className="actions">
              <button type="button" className="btn primary" onClick={() => selectTab('overview')}>All Public Services</button>
              <button type="button" className="btn" onClick={() => setSearchOpen(true)}>Search</button>
            </div>
          </div>
        ) : activeTab === 'overview' ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1.25rem' }}>
            {!branding.has_hero_image && (
              <div className="store-hero">
                <div className="between" style={{ gap: '.5rem', marginBottom: '.5rem' }}>
                  <h1 style={{ margin: 0 }}>
                    {branding.home_heading || (branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub')}
                  </h1>
                  {canEditHomeText && (
                    <button
                      type="button"
                      className="btn sm"
                      onClick={() => {
                        setHomeEditErr('');
                        setHomeHeadingDraft(branding.home_heading || '');
                        setHomeIntroDraft(branding.home_intro_body || '');
                        setHomeBlogEnabledDraft(branding.home_blog_enabled !== false);
                        setHomeBlogCountDraft(Number(branding.home_blog_count) || 3);
                        setHomeBlogStyleDraft(branding.home_blog_style === 'full' ? 'full' : 'cards');
                        setHomeBlogPositionDraft(branding.home_blog_position === 'above_services' ? 'above_services' : 'below_services');
                        setHomeBlogHeadingDraft(branding.home_blog_heading || '');
                        setHomeEditOpen(true);
                      }}
                    >
                      Edit Page Text
                    </button>
                  )}
                </div>
                {branding.home_intro_body ? (
                  <div style={{ maxWidth: '65ch', marginBottom: '1.1rem' }}>
                    <RichTextContent text={branding.home_intro_body} />
                  </div>
                ) : (
                  <p className="muted" style={{ margin: '0 0 1.1rem', maxWidth: '65ch', fontSize: '1.02rem' }}>
                    Find city services, meeting agendas, City Code, permits, and online payments in one place — no account required for public information.
                  </p>
                )}
                <div style={{ maxWidth: 640, marginBottom: '1rem' }}>
                  <GlobalSearchBar onSelectTab={selectTab} />
                </div>
                <div className="actions" role="group" aria-label="Popular resident actions">
                  {[
                    { id: 'permits', label: 'Apply for a Permit', primary: true },
                    { id: 'pay', label: 'Pay a Bill' },
                    { id: 'complaints', label: 'Report an Issue' },
                    { id: 'agendas', label: 'View Agendas' },
                    { id: 'codification', label: 'City Code' },
                  ]
                    .filter((item) => visibleTabs.some((t) => t.id === item.id || (item.id === 'pay' && ['utilities', 'citations'].includes(t.id))))
                    .map((item) => (
                      <button
                        key={item.id}
                        type="button"
                        className={`btn pill${item.primary ? ' primary' : ''}`}
                        onClick={() => selectTab(item.id)}
                      >
                        {item.label}
                      </button>
                    ))}
                </div>
              </div>
            )}

            {branding.demo_mode && (
              <div
                role="region"
                aria-label="Interactive Demo Guide"
                style={{
                  background: 'linear-gradient(135deg, #eff6ff 0%, #f8fafc 100%)',
                  border: '2px solid #2563eb',
                  borderRadius: '12px',
                  padding: '1rem 1.25rem',
                  marginBottom: '1.1rem',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: '1rem',
                  flexWrap: 'wrap',
                  boxShadow: '0 4px 14px rgba(37, 99, 235, 0.10)',
                }}
              >
                <div style={{ flex: '1 1 320px' }}>
                  <div style={{ fontWeight: 800, fontSize: '1.02rem', color: '#0f2942', marginBottom: '.25rem' }}>
                    Explore the Full Staff &amp; Resident Experience
                  </div>
                  <div style={{ fontSize: '.92rem', color: '#334155', lineHeight: 1.5 }}>
                    Want to see behind the scenes? Click <strong>Sign In</strong> in the top-right corner to try DocketHall with one click as a <strong>City Clerk</strong>, <strong>Field Inspector</strong>, <strong>Resident</strong>, or <strong>Administrator</strong>—no credentials required.
                  </div>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', flexShrink: 0 }}>
                  {me ? (
                    <a className="btn primary" href="/app">Go to Workspace <span aria-hidden="true">&rarr;</span></a>
                  ) : (
                    <button
                      type="button"
                      className="btn primary"
                      onClick={() => openAuth('/app', false, 'Choose any role below to explore DocketHall instantly—no credentials required.')}
                    >
                      Try One-Click Sign In <span aria-hidden="true">&rarr;</span>
                    </button>
                  )}
                </div>
              </div>
            )}

            {branding.home_blog_position === 'above_services' && (
              <LatestBlogPreviewCard
                enabled={
                  enabledModules.includes('communications') &&
                  publicFeatures?.communications?.blog !== false &&
                  branding.home_blog_enabled !== false
                }
                limit={branding.home_blog_count || 3}
                styleMode={branding.home_blog_style === 'full' ? 'full' : 'cards'}
                heading={branding.home_blog_heading || ''}
                onOpenPost={(slug) => selectTab('blog', slug)}
                onViewAll={() => selectTab('blog')}
              />
            )}

            <div className="between section-band" style={{ gap: '.5rem', flexWrap: 'wrap' }}>
              <h2 style={{ margin: 0, fontSize: '1.15rem' }}>City Services</h2>
              <div className="category-chip-bar" role="group" aria-label="Filter city services by category" style={{ marginBottom: 0 }}>
                {SERVICE_CATEGORIES.map((cat) => (
                  <button
                    key={cat.id}
                    type="button"
                    className={`category-chip${serviceCategory === cat.id ? ' active' : ''}`}
                    aria-pressed={serviceCategory === cat.id}
                    onClick={() => setServiceCategory(cat.id)}
                  >
                    <span>{cat.id === 'services' && !visibleTabs.some((v) => v.id === 'reserve') ? 'Permits & Services' : cat.label}</span>
                  </button>
                ))}
              </div>
            </div>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 290px), 1fr))',
                gap: '1rem',
              }}
            >
              {(serviceCategory !== 'all'
                ? visibleTabs.filter((t) => SERVICE_CATEGORY_MAP[t.id] === serviceCategory)
                : visibleTabs
              ).map((t) => (
                <div
                  key={t.id}
                  className="card service-tile"
                  style={{
                    cursor: 'pointer',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    gap: '.75rem',
                    marginBottom: 0,
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem', marginBottom: '.45rem' }}>
                      <ServiceIcon id={t.id} size={20} badge />
                      <h3 style={{ margin: 0, fontSize: '1.1rem' }}>
                        <button
                          type="button"
                          className="link-btn stretched-card-trigger"
                          onClick={() => selectTab(t.id)}
                          style={{ color: 'inherit', fontWeight: 'inherit', fontSize: 'inherit', textDecoration: 'none' }}
                        >
                          {t.label}
                        </button>
                      </h3>
                    </div>
                    <p className="muted" style={{ margin: 0, fontSize: '.92rem', lineHeight: 1.45 }}>
                      {t.description}
                    </p>
                  </div>
                  <div style={{ fontSize: '.9rem', fontWeight: 600, color: 'var(--cd-primary)' }} aria-hidden="true">
                    {t.actionLabel}
                  </div>
                </div>
              ))}
            </div>

            {branding.home_blog_position !== 'above_services' && (
              <LatestBlogPreviewCard
                enabled={
                  enabledModules.includes('communications') &&
                  publicFeatures?.communications?.blog !== false &&
                  branding.home_blog_enabled !== false
                }
                limit={branding.home_blog_count || 3}
                styleMode={branding.home_blog_style === 'full' ? 'full' : 'cards'}
                heading={branding.home_blog_heading || ''}
                onOpenPost={(slug) => selectTab('blog', slug)}
                onViewAll={() => selectTab('blog')}
              />
            )}

            {!hiddenCards.has('transparency') && <TransparencySnapshotBar onSelectTab={selectTab} />}

            <NotifyMeCard t={t} />
          </div>
        ) : (
          <Suspense fallback={
            <div className="card" role="status">
              <span className="sr-only">Loading…</span>
              <div className="skeleton" style={{ height: 28, width: '40%', marginBottom: '.75rem' }} />
              <div className="skeleton" style={{ height: 120 }} />
            </div>
          }>
          <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div>
              <a
                href="/"
                onClick={(e) => {
                  e.preventDefault();
                  selectTab('overview');
                }}
                className="page-back-link"
              >
                <span aria-hidden="true">← </span>{t('← All Public Services').replace(/^←\s*/, '')}
              </a>
            </div>
            {activeTabHeading && !(activeTab === 'reserve' && activeItemSlug) && (
              <div style={{ display: 'flex', alignItems: 'center', gap: '.65rem' }}>
                <ServiceIcon id={activeTab} size={22} badge />
                <h1 style={{ margin: 0, fontSize: '1.75rem' }}>{activeTabHeading}</h1>
              </div>
            )}
            {activeTab === 'help' && <HelpPublicTab />}
            {activeTab === 'agendas' && (
              <AgendasPublicTab
                me={me}
                onRequireAuth={openAuth}
                initialItemId={activeItemSlug}
                onItemChange={(id) => selectTab('agendas', id)}
              />
            )}
            {activeTab === 'permits' && <PermitsPublicTab me={me} onRequireAuth={openAuth} />}
            {activeTab === 'codification' && <CodePublicTab branding={branding} initialSection={activeItemSlug} />}
            {activeTab === 'records' && <RecordsPublicTab me={me} features={publicFeatures.records || {}} />}
            {activeTab === 'complaints' && (
              <ComplaintsPublicTab
                me={me}
                onRequireAuth={openAuth}
                features={publicFeatures.complaints || {}}
                initialItemId={activeItemSlug}
                onItemChange={(id) => selectTab('complaints', id)}
              />
            )}
            {activeTab === 'calendar' && (
              <CalendarPublicTab
                me={me}
                features={{ ...switches.calendar, ...switches.reservations }}
                mode="calendar"
                onBrowseRentals={tabAllowed('reserve') ? () => selectTab('reserve') : null}
              />
            )}
            {activeTab === 'reserve' && (
              <ReservePublicTab
                me={me}
                features={switches.reservations}
                slug={activeItemSlug}
                onSelect={(slug) => selectTab('reserve', slug)}
                onTitle={setReserveTitle}
              />
            )}
            {activeTab === 'notices' && (
              <NoticesPublicTab
                me={me}
                features={publicFeatures.communications || {}}
                initialItemId={activeItemSlug}
                onItemChange={(id) => selectTab('notices', id)}
              />
            )}
            {activeTab === 'blog' && (
              <BlogPublicTab
                me={me}
                initialPostSlug={activeItemSlug}
                onSlugChange={(slug) => selectTab('blog', slug)}
              />
            )}
            {activeTab === 'gallery' && (
              <GalleryPublicTab
                me={me}
                initialAlbumSlug={activeItemSlug}
                onSlugChange={(slug) => selectTab('gallery', slug)}
              />
            )}
            {activeTab === 'directory' && <DirectoryPublicTab features={publicFeatures.communications || {}} />}
            {activeTab === 'forms' && (
              <FormsPublicTab
                me={me}
                initialItemId={activeItemSlug}
                onItemChange={(id) => selectTab('forms', id)}
              />
            )}
            {activeTab === 'pages' && (
              <PagesPublicTab
                initialItemId={activeItemSlug}
                onItemChange={(id) => selectTab('pages', id)}
              />
            )}
            {activeTab === 'pay' && <PayBillsPublicTab features={publicFeatures.citations} />}
            {activeTab === 'utilities' && <PayBillsPublicTab billType="utility" features={publicFeatures.citations} />}
            {activeTab === 'citations' && <PayBillsPublicTab billType="citation" features={publicFeatures.citations} />}
            {activeTab === 'transparency' && !hiddenCards.has('transparency') && <TransparencyPublicTab />}
            {activeTab === 'assistant' && !hiddenCards.has('assistant') && <PublicAiAssistant activeTab="assistant" embedded />}
          </div>
          </Suspense>
        )}
        </div>
      </main>

      <AuthModal
        open={authModal.open}
        initialRegister={authModal.register}
        initialResetToken={authModal.resetToken}
        nextUrl={authModal.nextUrl}
        reason={authModal.reason}
        demoMode={Boolean(branding.demo_mode)}
        onClose={() => setAuthModal((prev) => ({ ...prev, open: false, resetToken: '' }))}
      />
      {homeEditOpen && (
        <ModalDialog
          ariaLabelledBy="home-edit-modal-title"
          onClose={() => setHomeEditOpen(false)}
          className="modal-backdrop"
        >
          <div className="modal-card md">
            <ModalHeader id="home-edit-modal-title" onClose={() => setHomeEditOpen(false)}>Edit Public Portal Custom Page Text</ModalHeader>
            <form onSubmit={saveHomeText}>
              <div className="field" style={{ marginBottom: '.75rem' }}>
                <label htmlFor="home-edit-heading">Portal Welcome Heading (blank uses default)</label>
                <input
                  id="home-edit-heading"
                  placeholder={branding.city_title?.trim() ? `Welcome to ${branding.city_title.trim()}` : 'City Services & Community Hub'}
                  value={homeHeadingDraft}
                  onChange={(e) => setHomeHeadingDraft(e.target.value)}
                />
              </div>
              <div style={{ marginBottom: '.75rem' }}>
                <Suspense fallback={<LoadingSkeleton variant="table" label="Loading editor…" />}>
                  <RichTextEditor
                    id="home-edit-intro"
                    label="Custom Page Text (supports headings, bold, text colors, lists, callouts, and links)"
                    rows={7}
                    placeholder="Add custom announcements, City Hall welcome text, office hours, or helpful links..."
                    value={homeIntroDraft}
                    onChange={setHomeIntroDraft}
                  />
                </Suspense>
              </div>
              <div style={{ padding: '.75rem .9rem', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: 8, marginBottom: '.75rem' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', marginBottom: homeBlogEnabledDraft ? '.65rem' : 0, cursor: 'pointer', fontWeight: 600 }}>
                  <input
                    type="checkbox"
                    style={{ width: 'auto' }}
                    checked={homeBlogEnabledDraft}
                    onChange={(e) => setHomeBlogEnabledDraft(e.target.checked)}
                  />
                  <span>Show recent blog entries on main page</span>
                </label>
                {homeBlogEnabledDraft && (
                  <div className="row">
                    <div className="field" style={{ width: 130 }}>
                      <label htmlFor="home-edit-blog-count">Entries (1–20)</label>
                      <input
                        id="home-edit-blog-count"
                        type="number"
                        min={1}
                        max={20}
                        value={homeBlogCountDraft}
                        onChange={(e) => setHomeBlogCountDraft(e.target.value)}
                      />
                    </div>
                    <div className="field" style={{ flex: 1, minWidth: 160 }}>
                      <label htmlFor="home-edit-blog-style">Display Style</label>
                      <select
                        id="home-edit-blog-style"
                        value={homeBlogStyleDraft}
                        onChange={(e) => setHomeBlogStyleDraft(e.target.value)}
                      >
                        <option value="cards">Summary Cards</option>
                        <option value="full">Full Blog Entries</option>
                      </select>
                    </div>
                    <div className="field" style={{ flex: 1, minWidth: 160 }}>
                      <label htmlFor="home-edit-blog-pos">Placement</label>
                      <select
                        id="home-edit-blog-pos"
                        value={homeBlogPositionDraft}
                        onChange={(e) => setHomeBlogPositionDraft(e.target.value)}
                      >
                        <option value="below_services">Below Services</option>
                        <option value="above_services">Above Services</option>
                      </select>
                    </div>
                    <div className="field" style={{ flex: 1, minWidth: 180 }}>
                      <label htmlFor="home-edit-blog-heading">Section Heading</label>
                      <input
                        id="home-edit-blog-heading"
                        placeholder="Latest from the Blog"
                        value={homeBlogHeadingDraft}
                        onChange={(e) => setHomeBlogHeadingDraft(e.target.value)}
                      />
                    </div>
                  </div>
                )}
              </div>
              {homeEditErr && <div className="error-msg" role="alert" style={{ marginBottom: '.65rem' }}>{homeEditErr}</div>}
              <div className="actions">
                <BusyButton type="submit" className="btn primary" busy={homeEditBusy}>
                  {homeEditBusy ? 'Saving…' : 'Save'}
                </BusyButton>
                <button type="button" className="btn" onClick={() => setHomeEditOpen(false)}>Cancel</button>
              </div>
            </form>
          </div>
        </ModalDialog>
      )}
      {activeTab !== 'assistant' && Array.isArray(enabledModules) && enabledModules.includes('ai_assistant') && publicFeatures?.ai_assistant?.public_front_page && (
        <Suspense fallback={null}>
          <PublicAiAssistant activeTab={activeTab} />
        </Suspense>
      )}
      <PublicFooter branding={branding} onSelectTab={selectTab} isTabAllowed={tabAllowed} features={switches} />
    </div>
  );
}

createRoot(document.getElementById('home-root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PublicHomePage />
      <ConfirmDialogHost />
    </ErrorBoundary>
  </React.StrictMode>,
);
