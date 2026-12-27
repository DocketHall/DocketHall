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

import React, { Suspense, useCallback, useEffect, useMemo, useState } from 'react';
import type { Dispatch, SetStateAction } from 'react';
import { createRoot } from 'react-dom/client';
import '../app.css';
import { onHashChange, pushUrl } from './core/router.js';
import ErrorBoundary from './core/ErrorBoundary.jsx';
import { watchRequiredFields } from './core/emptyRequiredFields.js';
import { watchForUpdates } from './core/siteUpdated.js';
import { ConfirmDialogHost } from './core/ConfirmDialog.jsx';
import { signOutWithFieldWork } from './core/fieldWork.js';
import { safeAppRedirectPath, safeHttpUrl } from './core/safeUrl.js';
import { FLOATING_TOOLS } from './core/siteParts.js';
import { DemoBanner, HeaderSearchOverlay, PublicFooter, PublicHeader, UrgentAlertBanner } from './core/PublicChrome.jsx';
import ActionGavel from './core/ActionGavel.jsx';
import AuthModal from './public/AuthModal.jsx';
import EmailVerificationBanners from './public/home/EmailVerificationBanners.jsx';
import { takeEmailedCode } from './public/home/emailedCode.js';
import HeroBanner from './public/home/HeroBanner.jsx';
import HomeOverview from './public/home/HomeOverview.jsx';
import { CatalogEmpty, CatalogLoading, PageNotFound } from './public/home/HomeStates.jsx';
import HomeTextDialog from './public/home/HomeTextDialog.jsx';
import PublicTabContent from './public/home/PublicTabContent.jsx';
import { buildVisibleTabs, cardOf, isPublicTabAllowed, isTabOn, publicPath } from './public/home/tabs.js';
import useEmailVerification from './public/home/useEmailVerification.js';
import useHomeData from './public/home/useHomeData.js';
import useHomeTextEditor from './public/home/useHomeTextEditor.js';
import useRouteHeading from './public/home/useRouteHeading.js';
import type { HomeData } from './public/home/useHomeData.js';
import type { HomeContentProps } from './public/home/PublicTabContent.jsx';
import type { AuthModalState, OpenAuth, PublicBranding, PublicFeatures, PublicUser, SelectTab } from './public/types.js';
import { hasPermission } from './core/roles.js';
import { guardNavigation, useUnsavedWarning } from './core/unsavedChanges.js';

// Before anything reads the address.
const emailed = takeEmailedCode();

const PUBLIC_I18N: Record<string, Record<string, string>> = {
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

/**
 * Whether and how the sign-in dialog opens from the address the visitor came in on.
 */
function initialAuthModal(params: URLSearchParams): AuthModalState {
  const rawNext = params.get('next') || '/app';
  const nextQs = new URLSearchParams(rawNext.includes('?') ? rawNext.split('?')[1] : '');
  const ssoErr = (params.get('sso_error') || nextQs.get('sso_error') || '').trim();
  const [nextPath, ...nextRest] = rawNext.split('?');
  const keptQs = new URLSearchParams(nextRest.join('?'));
  keptQs.delete('sso_error');
  const cleanNext = safeAppRedirectPath(`${nextPath}${keptQs.size ? `?${keptQs}` : ''}`);
  const SSO_ERROR_MESSAGES: Record<string, string> = {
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
    open: params.has('next') || params.get('register') === '1' || Boolean(emailed.reset) || Boolean(ssoErr),
    register: params.get('register') === '1',
    resetToken: emailed.reset,
    nextUrl: cleanNext,
    reason,
  };
}

/** The modules' floating buttons, such as the assistant's, on every page but their own. */
function FloatingTools({ activeTab, enabledModules, publicFeatures }: {
  activeTab: string; enabledModules: string[] | null; publicFeatures: PublicFeatures;
}) {
  return FLOATING_TOOLS
    .filter((tool) => activeTab !== tool.tab && isTabOn(tool.tab, enabledModules, publicFeatures))
    .map((tool) => (
      <ErrorBoundary key={tool.tab} fallback={null}><Suspense fallback={null}><tool.Tool activeTab={activeTab} /></Suspense></ErrorBoundary>
    ));
}

function HomeContent(props: Omit<HomeContentProps, 'enabledModules'> & { enabledModules: string[] | null; reloadCatalog: () => void }) {
  const { enabledModules, visibleTabs, catalogState, reloadCatalog, notFound, selectTab, setSearchOpen, activeTab } = props;
  if (enabledModules === null) return <CatalogLoading />;
  if (visibleTabs.length === 0) return <CatalogEmpty catalogState={catalogState} onRetry={reloadCatalog} />;
  if (notFound) return <PageNotFound selectTab={selectTab} setSearchOpen={setSearchOpen} />;
  const shown = { ...props, enabledModules };
  if (activeTab === 'overview') return <HomeOverview {...shown} />;
  return <PublicTabContent {...shown} />;
}

function useSiteNavigation({ enabledModules, publicFeatures, hiddenCards, catalogState, setNotFound, setActiveTab, setActiveItemSlug }: HomeData) {
  // Until the module list arrives every link stays visible; selectTab re-checks.
  const tabAllowed = (tabId: string) => catalogState !== 'ready' || (isPublicTabAllowed(tabId, enabledModules, publicFeatures) && !hiddenCards.has(cardOf(tabId)));

  function selectTab(tabId: string, slug = '') {
    if (tabId !== 'overview' && !isPublicTabAllowed(tabId, enabledModules, publicFeatures)) return;
    const targetPath = publicPath(tabId, slug);
    guardNavigation(() => {
      setNotFound(false);
      setActiveTab(tabId);
      setActiveItemSlug(slug || '');
      if (location.pathname !== targetPath || location.hash) pushUrl(targetPath);
    }, { to: targetPath });
  }

  return { tabAllowed, selectTab };
}

function HomeHeader({ branding, activeTab, me, setMe, searchOpen, setSearchOpen, selectTab, tabAllowed, openAuth }: {
  branding: PublicBranding;
  activeTab: string;
  me: PublicUser | null | undefined;
  setMe: (me: PublicUser | null) => void;
  searchOpen: boolean;
  setSearchOpen: Dispatch<SetStateAction<boolean>>;
  selectTab: SelectTab;
  tabAllowed: (tabId: string) => boolean;
  openAuth: OpenAuth;
}) {
  const [signOutError, setSignOutError] = useState('');
  return (
    <>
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
      {signOutError && <div className="error-msg boxed-pad" role="alert">{signOutError}</div>}
      <HeaderSearchOverlay
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onSelectResult={(item) => {
          if (safeHttpUrl(item.href)) window.location.href = safeHttpUrl(item.href);
          else if (item.tab) selectTab(item.tab, item.slug || '');
        }}
      />
    </>
  );
}

function PublicHomePage() {
  useUnsavedWarning();
  const params = useMemo(() => new URLSearchParams(location.search), []);
  const lang = 'en';
  const t = useCallback((key: string) => (PUBLIC_I18N[lang]?.[key]) || key, [lang]);
  const verification = useEmailVerification(emailed.verify);
  const data = useHomeData(params);
  const {
    branding, setBranding, enabledModules, publicFeatures, modulePages, switches, me, catalogState,
    activeTab, activeItemSlug, notFound, hiddenCards,
  } = data;
  // null until the visitor picks a filter.
  const [pickedCategory, setServiceCategory] = useState<string | null>(null);
  const [reserveTitle, setReserveTitle] = useState('');
  const [searchOpen, setSearchOpen] = useState(false);
  const editor = useHomeTextEditor(branding, setBranding);
  const [authModal, setAuthModal] = useState(() => initialAuthModal(params));

  // An emailed link opened in a tab that already shows this page changes only the fragment.
  const { setVerifyToken } = verification;
  useEffect(() => onHashChange(() => {
    const { reset, verify } = takeEmailedCode();
    if (reset) setAuthModal({ open: true, register: false, resetToken: reset, nextUrl: '/app', reason: '' });
    if (verify) setVerifyToken(verify);
  }), [setVerifyToken]);

  const visibleTabs = useMemo(
    () => buildVisibleTabs(enabledModules, hiddenCards, switches, modulePages),
    [enabledModules, hiddenCards, switches, modulePages],
  );

  const serviceCategory = pickedCategory ?? 'city_info';

  const canEditHomeText = hasPermission(me, ['settings.manage', 'pages.manage', 'blog.manage']);

  function openAuth(nextUrl = '/app', register = false, reason = '') {
    setAuthModal({ open: true, register, nextUrl, reason });
  }

  const { activeTabHeading, routeAnnouncement, mainRef } = useRouteHeading({
    activeTab, activeItemSlug, reserveTitle, visibleTabs, notFound, publicFeatures, branding, catalogState,
  });
  const { tabAllowed, selectTab } = useSiteNavigation(data);
  const showHero = enabledModules !== null && visibleTabs.length > 0 && activeTab === 'overview' && !notFound && branding.has_hero_image;

  return (
    <div className="page-shell">
      <a className="skip-link" href="#main-content" onClick={(e) => { const el = document.getElementById('main-content'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={Boolean(branding.demo_mode)} />
      <UrgentAlertBanner branding={branding} />
      <HomeHeader
        branding={branding}
        activeTab={activeTab}
        me={me}
        setMe={data.setMe}
        searchOpen={searchOpen}
        setSearchOpen={setSearchOpen}
        selectTab={selectTab}
        tabAllowed={tabAllowed}
        openAuth={openAuth}
      />

      <div className="sr-only" role="status" aria-live="polite" aria-atomic="true">
        {routeAnnouncement}
      </div>
      <main id="main-content" ref={mainRef} tabIndex={-1} className="portal-main-flush">
        <EmailVerificationBanners verification={verification} me={me} setAuthModal={setAuthModal} />
        {showHero && (
          <HeroBanner branding={branding} canEditHomeText={canEditHomeText} onEditText={editor.openHomeEditor} selectTab={selectTab} />
        )}

        <div className="home-main">
        {me?.is_default_password && (
          <div
            className="banner show tone-error box-error gap-below"
            role="alert"
          >
            <span>
              <strong>Security Warning:</strong> This account still has its first password. Please choose your own.
            </span>
            <a className="btn sm danger" href="/app">Change Password in Workspace</a>
          </div>
        )}
        <HomeContent
          {...data}
          visibleTabs={visibleTabs}
          selectTab={selectTab}
          setSearchOpen={setSearchOpen}
          canEditHomeText={canEditHomeText}
          onEditText={editor.openHomeEditor}
          openAuth={openAuth}
          serviceCategory={serviceCategory}
          setServiceCategory={setServiceCategory}
          t={t}
          activeTabHeading={activeTabHeading}
          tabAllowed={tabAllowed}
          setReserveTitle={setReserveTitle}
        />
        </div>
      </main>

      {authModal.open && (
        <AuthModal
          initialRegister={authModal.register}
          initialResetToken={authModal.resetToken}
          nextUrl={authModal.nextUrl}
          reason={authModal.reason}
          demoMode={Boolean(branding.demo_mode)}
          onClose={() => setAuthModal((prev) => ({ ...prev, open: false, resetToken: '' }))}
        />
      )}
      {editor.homeEditOpen && <HomeTextDialog editor={editor} branding={branding} />}
      <FloatingTools activeTab={activeTab} enabledModules={enabledModules} publicFeatures={publicFeatures} />
      <PublicFooter branding={branding} onSelectTab={selectTab} isTabAllowed={tabAllowed} features={switches} signedIn={Boolean(me)} />
    </div>
  );
}

watchForUpdates();
watchRequiredFields();

createRoot(document.getElementById('home-root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PublicHomePage />
      <ConfirmDialogHost />
    </ErrorBoundary>
  </React.StrictMode>,
);
