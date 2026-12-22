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

import React, { useEffect, useMemo, useState } from 'react';
import BusyButton from './core/BusyButton.jsx';
import { setSectionTitle } from './core/pageTitle.js';
import { createRoot } from 'react-dom/client';
import '../app.css';
import { ConfirmDialogHost } from './core/ConfirmDialog.jsx';
import { signOutWithFieldWork } from './core/fieldWork.js';
import ErrorBoundary from './core/ErrorBoundary.jsx';
import Pagination, { usePagination } from './core/Pagination.jsx';
import ServiceIcon from './core/ServiceIcon.jsx';
import StatusBadge from './core/StatusBadge.jsx';
import { DemoBanner, HeaderSearchOverlay, PublicFooter, PublicHeader, UrgentAlertBanner } from './core/PublicChrome.jsx';
import ActionGavel from './core/ActionGavel.jsx';
import AuthModal from './public/AuthModal.jsx';
import { isExternalHttpUrl, safeHttpUrl } from './core/safeUrl.js';
import { fetchBrandingWithRetry, loadCachedBranding } from './core/theme.js';

function PublicPermitsPortal() {
  const [branding, setBranding] = useState(() => loadCachedBranding());
  const [catalogError, setCatalogError] = useState(false);
  const [catalog, setCatalog] = useState({ settings: {}, types: [], uses: [] });
  const [me, setMe] = useState(null);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [authState, setAuthState] = useState({ open: false, register: false, nextUrl: '/portal', reason: '' });
  const [searchOpen, setSearchOpen] = useState(false);

  useEffect(() => {
    const cancelBranding = fetchBrandingWithRetry((b) => {
      setBranding(b);
      setSectionTitle('Permits Portal', b.city_title || 'DocketHall');
    });
    fetch('/api/permits/public/catalog').then(r => {
      if (!r.ok) throw new Error('catalog');
      return r.json();
    }).then(c => {
      setCatalog(c);
      setCatalogError(false);
    }).catch(() => setCatalogError(true));
    fetch('/api/me', { credentials: 'same-origin' }).then(r => (r.ok ? r.json() : null)).then(u => {
      if (u) setMe(u);
    }).catch(() => {});
    return cancelBranding;
  }, []);

  const rows = useMemo(() => {
    const typeMap = new Map((catalog.types || []).map(t => [t.id, t]));
    const q = search.trim().toLowerCase();
    return (catalog.uses || [])
      .map(u => ({ ...u, typeName: typeMap.get(u.permit_type_id)?.name || '' }))
      .filter(r => {
        if (typeFilter && String(r.permit_type_id) !== typeFilter) return false;
        if (q && !r.typeName.toLowerCase().includes(q) && !r.name.toLowerCase().includes(q)) return false;
        return true;
      })
      .sort((a, b) => a.typeName.localeCompare(b.typeName) || a.name.localeCompare(b.name));
  }, [catalog, search, typeFilter]);

  const pg = usePagination(rows, 50);

  const s = catalog.settings || {};

  const applyHref = (typeId, useId) => {
    const target = `/app/permits-apply?type=${typeId}&use=${useId}`;
    return me ? target : `/?register=1&next=${encodeURIComponent(target)}`;
  };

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
    <div style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', background: '#f5f7fa' }}>
      <a className="skip-link" href="#portal-main" onClick={(e) => { const el = document.getElementById('portal-main'); if (el) { e.preventDefault(); el.focus(); el.scrollIntoView?.(); } }}>Skip to main content</a>
      <DemoBanner demoMode={Boolean(branding.demo_mode)} />
      <UrgentAlertBanner branding={branding} />
      <PublicHeader
        branding={branding}
        subtitle="Permits Portal"
        logoHeight={44}
        activeId="permits"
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
      {signOutError && <div className="msg error" role="alert" style={{ margin: '.75rem 1rem' }}>{signOutError}</div>}

      <main id="portal-main" tabIndex={-1} style={{ margin: '0 auto', width: '100%', maxWidth: 'var(--cd-container-max, 1200px)' }}>
        <div className="card">
          <div style={{ display: 'flex', alignItems: 'center', gap: '.75rem', marginBottom: '.75rem' }}>
            <ServiceIcon id="permits" size={22} badge />
            <h1 style={{ margin: 0 }}>Permits — General Instructions</h1>
          </div>
          {s.general_instructions && <p style={{ lineHeight: 1.5 }}>{s.general_instructions}</p>}

          {s.required_documents_note && (
            <>
              <h2>Required Documents with Permit</h2>
              <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', margin: '0 0 1rem', lineHeight: 1.5 }}>
                {s.required_documents_note}
              </pre>
            </>
          )}

          {(s.fee_schedule_url || s.payment_instructions || s.payment_url) && (
            <div className="row" style={{ gap: '1rem', alignItems: 'flex-start' }}>
              <div style={{ flex: 2, minWidth: '240px' }}>
                <h2>Permit Payment &amp; Fee Schedule</h2>
                {s.payment_instructions && (
                  <p className="muted" style={{ marginTop: 0 }}>{s.payment_instructions}</p>
                )}
                <div className="actions">
                  {isExternalHttpUrl(s.payment_url) && (
                    <a className="btn sm primary" href={safeHttpUrl(s.payment_url)} target="_blank" rel="noreferrer">Online Payment<span className="sr-only"> (opens in new tab)</span></a>
                  )}
                  {safeHttpUrl(s.fee_schedule_url) && (
                    <a className="btn sm" href={safeHttpUrl(s.fee_schedule_url)} target="_blank" rel="noreferrer">
                      {s.fee_schedule_label || 'Fee Schedule'}
                    <span className="sr-only"> (opens in new tab)</span></a>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>

        <div className="card">
          <h2>Search Permits and Apply Online</h2>
          <div className="row" style={{ marginBottom: '1rem', alignItems: 'flex-end' }}>
            <div className="field" style={{ flex: 2, minWidth: 'min(100%, 220px)' }}>
              <label htmlFor="portal-search">Search Permit Type or Use</label>
              <input
                id="portal-search"
                type="search"
                placeholder="Enter search terms here..."
                value={search}
                onChange={(e) => { setSearch(e.target.value); pg.setPage(1); }}
              />
            </div>
            <div className="field" style={{ flex: 1, minWidth: 'min(100%, 190px)' }}>
              <label htmlFor="portal-type-filter">Filter By: Permit Type</label>
              <select id="portal-type-filter" value={typeFilter} onChange={(e) => { setTypeFilter(e.target.value); pg.setPage(1); }}>
                <option value="">All Permit Types</option>
                {(catalog.types || []).map(t => (
                  <option key={t.id} value={t.id}>{t.name}</option>
                ))}
              </select>
            </div>
          </div>

          <p className="muted" role="status" aria-live="polite" style={{ margin: '0 0 .6rem', fontSize: '.84rem' }}>
            Showing {rows.length} matching permit type{rows.length === 1 ? '' : 's'}
          </p>

          <div role="region" tabIndex={0} aria-label="Search Permits and Apply Online" style={{ overflowX: 'auto' }}>
          <table aria-label="Search Permits and Apply Online">
            <thead>
              <tr><th scope="col">Permit Type</th><th scope="col">Permit Application / Use</th><th scope="col">Requirements</th><th scope="col">Apply Online</th></tr>
            </thead>
            <tbody>
              {!pg.pageItems.length ? (
                <tr><td colSpan={4} className="muted">{catalogError ? 'The permit list could not be loaded. Please refresh the page to try again.' : 'No matching permits found.'}</td></tr>
              ) : pg.pageItems.map(r => (
                <tr key={r.id}>
                  <td><strong>{r.typeName}</strong></td>
                  <td>{r.name}</td>
                  <td className="muted" style={{ fontSize: '.84rem' }}>
                    {[r.requires_coi && 'COI', r.requires_plans && 'Plans', r.requires_survey && 'Survey'].filter(Boolean).join(', ') || 'Application form'}
                  </td>
                  <td>
                    <a
                      className="btn sm primary"
                      href={applyHref(r.permit_type_id, r.id)}
                      aria-label={`Apply Online for ${r.typeName} — ${r.name}`}
                    >
                      Apply Online
                    </a>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>

          <Pagination
            page={pg.page}
            totalPages={pg.totalPages}
            totalItems={pg.totalItems}
            pageSize={pg.pageSize}
            onPageChange={pg.setPage}
            onPageSizeChange={pg.setPageSize}
            pageSizeOptions={[25, 50, 100, 200]}
          />
        </div>

        <PermitLookupCard />
      </main>
      <PublicFooter branding={branding} />
      <AuthModal
        open={authState.open}
        initialRegister={authState.register}
        nextUrl={authState.nextUrl}
        reason={authState.reason}
        demoMode={Boolean(branding.demo_mode)}
        onClose={() => setAuthState((st) => ({ ...st, open: false }))}
      />
    </div>
  );
}

function PermitLookupCard() {
  const [q, setQ] = useState('');
  const [rows, setRows] = useState(null);
  const [busy, setBusy] = useState(false);
  const [hint, setHint] = useState('');

  const searchPermits = async (e) => {
    e.preventDefault();
    if (busy) return;
    if (q.trim().length < 2) {
      setHint('Enter at least 2 characters to search.');
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const r = await fetch(`/api/permits/public/lookup?q=${encodeURIComponent(q.trim())}`);
      const d = await r.json().catch(() => null);
      if (!r.ok || !Array.isArray(d)) {
        setRows(null);
        setHint(r.status === 429 ? 'Too many searches. Please wait a minute and try again.' : 'Permit search is unavailable right now. Please try again.');
        return;
      }
      setRows(d);
    } catch {
      setRows(null);
      setHint('Unable to reach the server. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <h2 style={{ marginTop: 0 }}>Check Permit Status</h2>
      <p className="muted" style={{ marginTop: 0, fontSize: '.88rem' }}>
        Look up public permit status by Permit # (e.g. <code>PRM-2026-0001</code>) or street address.
      </p>
      <form onSubmit={searchPermits} className="row" style={{ alignItems: 'flex-end', marginBottom: '.75rem' }}>
        <div className="field" style={{ flex: 2, minWidth: 'min(100%, 220px)' }}>
          <label htmlFor="permit-lookup-q">Permit # or Property Address</label>
          <input
            id="permit-lookup-q"
            aria-describedby={hint ? 'permit-lookup-hint' : undefined}
            aria-invalid={hint.startsWith('Enter at least') || undefined}
            placeholder="e.g. PRM-2026- or 123 Lake Ave"
            value={q}
            onChange={(e) => { setQ(e.target.value); if (hint) setHint(''); }}
          />
        </div>
        <BusyButton type="submit" className="btn primary" busy={busy}>
          {busy ? 'Searching…' : 'Check Status'}
        </BusyButton>
      </form>
      <div role="status">
        {hint && <div id="permit-lookup-hint" className="error-msg" style={{ marginBottom: '.65rem' }}>{hint}</div>}
      </div>
      <div role="status" aria-live="polite">
      {Array.isArray(rows) && (
        rows.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>No matching permits found.</p>
        ) : (
          <div role="region" tabIndex={0} aria-label="Check Permit Status" style={{ overflowX: 'auto' }}>
          <table aria-label="Check Permit Status">
            <thead>
              <tr><th scope="col">Permit #</th><th scope="col">Type / Use</th><th scope="col">Property Address</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.permit_number}>
                  <td><strong>{p.permit_number}</strong></td>
                  <td>{p.permit_type_name} — {p.permit_use_name}</td>
                  <td>{p.property_address || '—'}</td>
                  <td><StatusBadge status={p.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          </div>
        )
      )}
      </div>
    </div>
  );
}

createRoot(document.getElementById('portal-root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <PublicPermitsPortal />
      <ConfirmDialogHost />
    </ErrorBoundary>
  </React.StrictMode>,
);
