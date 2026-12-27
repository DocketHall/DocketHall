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

import React, { useEffect, useState } from 'react';
import { setSectionTitle } from '../../core/pageTitle.js';
import { createRoot } from 'react-dom/client';
import '../../../app.css';
import { ConfirmDialogHost } from '../../core/ConfirmDialog.jsx';
import { signOutWithFieldWork } from '../../core/fieldWork.js';
import ActionGavel from '../../core/ActionGavel.jsx';
import ErrorBoundary from '../../core/ErrorBoundary.jsx';
import { DemoBanner, HeaderSearchOverlay, PublicFooter, PublicHeader, UrgentAlertBanner } from '../../core/PublicChrome.jsx';
import { watchForUpdates } from '../../core/siteUpdated.js';
import { fetchBrandingWithRetry, loadCachedBranding } from '../../core/theme.js';
import CodeLibraryViewer from './CodeLibraryViewer.jsx';
import AuthModal from '../../public/AuthModal.jsx';
import { loadSignedInUser } from '../../core/signedIn.js';
import { useUnsavedWarning } from '../../core/unsavedChanges.js';
import type { BrandingPayload, UserPayload } from '../../core/types.js';

function PublicCityCode() {
  useUnsavedWarning();
  const [branding, setBranding] = useState(() => loadCachedBranding());
  const [me, setMe] = useState<UserPayload | null>(null);
  const [authState, setAuthState] = useState({ open: false, register: false, nextUrl: '/code', reason: '' });
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    loadSignedInUser()
      .then((u) => { if (u) setMe(u); })
      .catch(() => {});
    return fetchBrandingWithRetry((b: BrandingPayload) => {
      setBranding(b);
      setSectionTitle('City Code', b.city_title || 'DocketHall');
    });
  }, []);

  const [signOutError, setSignOutError] = useState('');
  const handleSignOut = async () => {
    const outcome = await signOutWithFieldWork(me);
    if (outcome === 'signed-out') {
      setMe(null);
      setSignOutError('');
    } else if (outcome === 'failed') {
      setSignOutError('Sign-out failed. You are still signed in. Please try again.');
    }
  };

  return (
    <div className="page-shell">
      <a className="skip-link" href="#code-main" onClick={(e) => { const el = document.getElementById('code-main'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={Boolean(branding.demo_mode)} />
      <UrgentAlertBanner branding={branding} />
      <PublicHeader
        branding={branding}
        subtitle="City Code"
        logoHeight={44}
        activeId="codification"
        me={me}
        searchOpen={searchOpen}
        onSearchToggle={() => setSearchOpen((v) => !v)}
        onSignIn={() => setAuthState({ open: true, register: false, nextUrl: `${location.pathname}${location.search}`, reason: '' })}
        onRegister={() => setAuthState({ open: true, register: true, nextUrl: `${location.pathname}${location.search}`, reason: '' })}
        onSignOut={handleSignOut}
      >
        {me && <ActionGavel me={me} />}
      </PublicHeader>
      <HeaderSearchOverlay open={searchOpen} onClose={() => setSearchOpen(false)} />
      {signOutError && <div className="error-msg boxed-pad" role="alert">{signOutError}</div>}

      <main id="code-main" tabIndex={-1} className="code-lib-page">
        <p className="flush-top"><a className="page-back-link" href="/"><span aria-hidden="true">←</span> All Public Services</a></p>
        <CodeLibraryViewer branding={branding} standalone me={me} />
      </main>
      <PublicFooter branding={branding} signedIn={Boolean(me)} />
      {authState.open && (
        <AuthModal
          initialRegister={authState.register}
          nextUrl={authState.nextUrl}
          reason={authState.reason}
          demoMode={Boolean(branding.demo_mode)}
          onClose={() => setAuthState((s) => ({ ...s, open: false }))}
        />
      )}
    </div>
  );
}

watchForUpdates();

// code.html, which loads this script, has the element.
createRoot(document.getElementById('code-root')!).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PublicCityCode />
      <ConfirmDialogHost />
    </ErrorBoundary>
  </React.StrictMode>,
);
