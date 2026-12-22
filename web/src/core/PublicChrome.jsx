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

import React, { useEffect, useRef, useState } from 'react';
import { attachDialogA11y } from './a11y.js';
import BusyButton from './BusyButton.jsx';
import AccountMenu from './AccountMenu.jsx';
import CivicAppLauncher from './CivicAppLauncher.jsx';
import { safeHttpUrl } from './safeUrl.js';

const ALERT_THEMES = {
  danger: { bg: '#fef2f2', border: '#ef4444', color: '#991b1b' },
  warning: { bg: '#fffbeb', border: '#f59e0b', color: '#92400e' },
  info: { bg: '#eff6ff', border: '#3b82f6', color: '#1e40af' },
};

export function UrgentAlertBanner({ branding }) {
  if (!branding?.alert_enabled || !branding?.alert_message?.trim()) return null;
  const theme = ALERT_THEMES[branding.alert_level] || ALERT_THEMES.danger;
  const safeAlertUrl = safeHttpUrl(branding.alert_link_url);
  const hasLink = Boolean(safeAlertUrl);
  return (
    <div
      role="alert"
      style={{
        background: theme.bg,
        borderBottom: `2px solid ${theme.border}`,
        color: theme.color,
        padding: '.65rem 1.25rem',
        fontSize: '.92rem',
      }}
    >
      <div
        style={{
          maxWidth: 1180,
          margin: '0 auto',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '.75rem',
          flexWrap: 'wrap',
        }}
      >
        <div>
          {branding.alert_title?.trim() && (
            <strong>{branding.alert_title.trim()}: </strong>
          )}
          <span>{branding.alert_message.trim()}</span>
        </div>
        {hasLink && (
          <a
            href={safeAlertUrl}
            target="_blank"
            rel="noreferrer"
            style={{ color: theme.color, fontWeight: 700, textDecoration: 'underline', whiteSpace: 'nowrap' }}
          >
            {branding.alert_link_label?.trim() || 'More Details'} <span aria-hidden="true">&rarr;</span>
            <span className="sr-only"> (opens in new tab)</span>
          </a>
        )}
      </div>
    </div>
  );
}

export function PoweredByDocketHall() {
  return (
    <a
      href="https://www.dockethall.com"
      target="_blank"
      rel="noreferrer"
      style={{
        display: 'inline-flex',
        alignItems: 'center',
        gap: '.4rem',
        color: '#475569',
        fontSize: '.82rem',
        fontWeight: 500,
        textDecoration: 'none',
        padding: '.25rem .6rem',
        borderRadius: '999px',
        border: '1px solid #e2e8f0',
        background: '#f8fafc',
        whiteSpace: 'nowrap',
      }}
    >
      <DocketHallLogo size={16} />
      <span>
        Powered by <strong style={{ color: '#0f172a', fontWeight: 700 }}>DocketHall</strong>
      </span>
      <span aria-hidden="true" style={{ color: 'var(--cd-primary, #1d4ed8)', fontWeight: 700 }}>&rarr;</span>
      <span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

export function PublicFooter({ branding, onSelectTab, isTabAllowed, features = {} }) {
  const footerText = (branding?.footer_text || '').trim();
  const websiteUrl = safeHttpUrl(branding?.city_website_url);
  const hasSite = Boolean(websiteUrl);
  const websiteLabel = (branding?.city_website_label || '').trim() || 'Visit Main City Website';
  const showTab = (tab) => !isTabAllowed || isTabAllowed(tab);
  const navLink = (label, tab, href) => (
    <a
      href={href}
      onClick={onSelectTab ? (e) => { e.preventDefault(); onSelectTab(tab); } : undefined}
    >
      {label}
    </a>
  );
  return (
    <footer className="doormat-footer">
      <div className="doormat-grid" role="navigation" aria-label="Footer sitemap">
        <div className="doormat-col">
          <h2>Permits &amp; Services</h2>
          <ul>
            {showTab('permits') && <li>{navLink('Permits & Fees', 'permits', '/permits')}</li>}
            {showTab('calendar') && <li>{navLink('City Calendar', 'calendar', '/calendar')}</li>}
            {showTab('reserve') && <li>{navLink('Reservations & Rentals', 'reserve', '/reserve')}</li>}
            {showTab('forms') && <li>{navLink('Forms & Polls', 'forms', '/forms')}</li>}
            {showTab('blog') && <li>{navLink('News & Blog', 'blog', '/blog')}</li>}
          </ul>
        </div>
        <div className="doormat-col">
          <h2>Meetings &amp; Records</h2>
          <ul>
            {showTab('agendas') && <li>{navLink('Agendas & Minutes', 'agendas', '/agendas')}</li>}
            <li><a href="/code">City Code</a></li>
            {showTab('records') && <li>{navLink(features.records?.foia_requests === false ? 'Public Records' : 'Public Records & FOIA', 'records', '/records')}</li>}
            <li><a href="/api/pdf/public/archive?format=html">Document Archive</a></li>
            {showTab('notices') && <li>{navLink(features.communications?.bids === false ? 'Notices' : 'Notices & Bids', 'notices', '/notices')}</li>}
          </ul>
        </div>
        <div className="doormat-col">
          <h2>Pay &amp; Report</h2>
          <ul>
            {showTab('pay') && <li>{navLink('Pay Utility Bill', 'pay', '/pay')}</li>}
            {showTab('pay') && <li>{navLink(features.citations?.online_contest === false ? 'Pay Citation' : 'Pay / Contest Citation', 'pay', '/pay')}</li>}
            {showTab('complaints') && <li>{navLink('Report an Issue', 'complaints', '/complaints')}</li>}
            {showTab('permits') && <li><a href="/permits#permit-status">Track Permit Status</a></li>}
          </ul>
        </div>
        <div className="doormat-col">
          <h2>City Hall &amp; Support</h2>
          <ul>
            {showTab('directory') && <li>{navLink('Directory & Contacts', 'directory', '/directory')}</li>}
            {showTab('transparency') && <li>{navLink('Performance Dashboard', 'transparency', '/transparency')}</li>}
            <li><a href="/pages/accessibility-statement">Accessibility Statement</a></li>
            {hasSite && (
              <li>
                <a href={websiteUrl} target="_blank" rel="noreferrer">
                  {websiteLabel} <span aria-hidden="true">&rarr;</span>
                  <span className="sr-only"> (opens in new tab)</span>
                </a>
              </li>
            )}
          </ul>
        </div>
      </div>
      <div
        style={{
          maxWidth: 'var(--cd-container-max, 1200px)',
          margin: '0 auto',
          paddingTop: '1rem',
          borderTop: '1px solid #e2e8f0',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '.75rem',
          flexWrap: 'wrap',
        }}
      >
        <div style={{ whiteSpace: 'pre-wrap' }}>
          {footerText || (branding?.city_title ? `${branding.city_title} Public Portal` : 'DocketHall Public Portal')}
        </div>
        <PoweredByDocketHall />
      </div>
    </footer>
  );
}

export function DirectoryHeaderLink({ branding }) {
  const url = safeHttpUrl(branding?.directory_url);
  if (!url) return null;
  const label = (branding?.directory_label || '').trim() || 'Contact / Directory';
  return (
    <a className="btn sm header-contact" href={url} target="_blank" rel="noreferrer">
      {label}
      <span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

export function DocketHallLogo({ size = 24 }) {
  return (
    <img
      src="/dockethall-logo.svg"
      alt=""
      width={size}
      height={size}
      aria-hidden="true"
      style={{ display: 'inline-block', verticalAlign: 'middle', flexShrink: 0 }}
    />
  );
}

export function PublicHeader({
  branding,
  brandHref = '/',
  onBrandClick,
  subtitle = 'DocketHall',
  logoHeight = 44,
  activeId = '',
  me = null,
  showLauncher = true,
  onSelectApp,
  isTabAllowed,
  categoryNav,
  onSearchToggle,
  searchOpen = false,
  onSignIn,
  onRegister,
  onSignOut,
  children,
}) {
  return (
    <header className="global-header">
      <div className="brand" style={{ display: 'flex', alignItems: 'center', gap: '.55rem' }}>
        <a
          href={brandHref}
          style={{ display: 'inline-flex', alignItems: 'center', gap: '.55rem', textDecoration: 'none', color: 'inherit' }}
          title="Go to main page"
          onClick={onBrandClick}
        >
          {branding?.has_city_logo && (
            <img
              alt={branding?.city_title ? '' : 'City Portal Home'}
              src="/api/branding/logo"
              style={{ height: `${logoHeight}px`, width: 'auto', borderRadius: '4px', objectFit: 'contain' }}
              onError={(e) => { e.currentTarget.hidden = true; }}
            />
          )}
          {branding?.city_title ? (
            <span>{branding.city_title}</span>
          ) : (
            !branding?.has_city_logo && <span className="sr-only">City Portal Home</span>
          )}
        </a>
        {subtitle === 'DocketHall' ? (
          <a
            href="https://www.dockethall.com"
            target="_blank"
            rel="noreferrer"
            className="brand-product"
            title="DocketHall — www.dockethall.com"
            className="brand-product"
            style={{ textDecoration: 'none', color: 'inherit' }}
          >
            <DocketHallLogo size={24} />
            <span>{subtitle}</span>
            <span className="sr-only"> (opens in new tab)</span>
          </a>
        ) : (
          <span className="brand-product">
            <DocketHallLogo size={24} />
            <span>{subtitle}</span>
          </span>
        )}
      </div>
      {categoryNav}
      <div className="user-bar" style={{ gap: '.4rem' }}>
        <DirectoryHeaderLink branding={branding} />
        {onSearchToggle && (
          <button
            type="button"
            className="icon-pill-btn"
            aria-label={searchOpen ? 'Close search' : 'Search city services'}
            aria-expanded={searchOpen}
            title="Search city services"
            onClick={onSearchToggle}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <line x1="21" y1="21" x2="16.65" y2="16.65" />
            </svg>
          </button>
        )}
        {children}
        {showLauncher && (
          <CivicAppLauncher activeId={activeId} me={me} onSelectApp={onSelectApp} isAppAllowed={isTabAllowed} />
        )}
        {(onSignIn || onRegister || onSignOut) && (
          <AccountMenu me={me} onSignIn={onSignIn} onRegister={onRegister} onSignOut={onSignOut} />
        )}
      </div>
    </header>
  );
}

/**
 * Reusable expandable header search overlay calling /api/public/search from any page.
 */
/** Address of a search result on pages that cannot switch tabs in place. */
export function searchResultHref(item) {
  const direct = safeHttpUrl(item?.href);
  if (direct) return direct;
  const slug = item?.slug || (item?.tab === 'agendas' && item?.id ? String(item.id) : '');
  return item?.tab ? `/${encodeURIComponent(item.tab)}${slug ? `/${encodeURIComponent(slug)}` : ''}` : '/';
}

export function HeaderSearchOverlay({ open, onClose, onSelectResult }) {
  const inputRef = useRef(null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState(null);
  const [busy, setBusy] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [hint, setHint] = useState('');
  const panelRef = useRef(null);
  const onCloseRef = useRef(onClose);
  useEffect(() => { onCloseRef.current = onClose; });

  // Keeps Tab inside the panel, closes on Escape and returns focus to the search button.
  useEffect(() => {
    if (!open) return undefined;
    const detach = attachDialogA11y(panelRef.current, () => onCloseRef.current?.());
    inputRef.current?.focus();
    return detach;
  }, [open]);

  if (!open) return null;

  const runSearch = async (e) => {
    e.preventDefault();
    const term = q.trim();
    if (busy) return;
    if (term.length < 2) {
      setHint('Enter at least 2 characters to search.');
      inputRef.current?.focus();
      return;
    }
    setHint('');
    setBusy(true);
    try {
      const r = await fetch(`/api/public/search?q=${encodeURIComponent(term)}`);
      if (!r.ok) throw new Error(String(r.status));
      const d = await r.json();
      setSearchError('');
      setResults(Array.isArray(d.results) ? d.results : []);
    } catch (err) {
      setResults(null);
      setSearchError(err.message === '429'
        ? 'Too many searches. Please wait a minute and try again.'
        : 'Search is unavailable right now. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={panelRef} className="header-search-overlay" role="dialog" aria-modal="true" aria-label="Search city services">
      <div className="header-search-inner">
        <form role="search" onSubmit={runSearch} style={{ display: 'flex', gap: '.5rem', alignItems: 'center' }}>
          <label htmlFor="header-omnibox-input" className="sr-only">Search permits, agendas, code, bills, and records</label>
          <input
            ref={inputRef}
            id="header-omnibox-input"
            type="search"
            placeholder="Search permits, agendas, city code, bills, or records…"
            value={q}
            onChange={(e) => { setQ(e.target.value); if (hint) setHint(''); }}
            aria-invalid={Boolean(hint) || undefined}
            aria-describedby={hint ? 'header-omnibox-hint' : undefined}
            style={{ flex: 1, minWidth: 0 }}
          />
          <BusyButton type="submit" className="btn sm primary" busy={busy}>{busy ? 'Searching…' : 'Search'}</BusyButton>
          <button type="button" className="btn sm" aria-label="Close search" onClick={onClose}>Close</button>
        </form>
        {/* Mounted before any result so that screen readers pick up changes. */}
        <div className="sr-only" role="status">
          {Array.isArray(results)
            ? (results.length === 0 ? `No results found for “${q.trim()}”.` : `${Math.min(results.length, 8)} result${results.length === 1 ? '' : 's'} shown`)
            : ''}
        </div>
        {hint && <p id="header-omnibox-hint" role="alert" style={{ margin: '.65rem 0 0' }}>{hint}</p>}
        {searchError && <p role="alert" style={{ margin: '.65rem 0 0' }}>{searchError}</p>}
        {Array.isArray(results) && (
          <div style={{ marginTop: '.65rem', maxHeight: 280, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '.35rem' }}>
            {results.length === 0 ? (
              <p className="muted" style={{ margin: 0, fontSize: '.88rem' }}>No results found for “{q.trim()}”.</p>
            ) : results.slice(0, 8).map((item, idx) => (
              <button
                key={`${item.module_id}-${item.id || idx}`}
                type="button"
                className="account-menu-item"
                style={{ justifyContent: 'space-between', border: '1px solid #e2e8f0' }}
                onClick={() => {
                  onClose?.();
                  if (onSelectResult) onSelectResult(item);
                  else window.location.href = safeHttpUrl(searchResultHref(item));
                }}
              >
                <span><strong>{item.title}</strong></span>
                <span className="badge neutral">{item.module_label}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function DemoBanner({ demoMode }) {
  if (!demoMode) return null;
  return (
    <div
      role="status"
      style={{
        background: '#0f2942',
        color: '#f8fafc',
        borderBottom: '2px solid #f59e0b',
        padding: '.45rem 1.25rem',
        fontSize: '.85rem',
        textAlign: 'center',
      }}
    >
      <strong>Public Demo</strong> — resets every 2 hours. Do not enter real personal information.{' '}
      <span style={{ opacity: 0.9 }}>·</span>{' '}
      Want this for your city?{' '}
      <a
        href="https://www.dockethall.com/"
        target="_blank"
        rel="noreferrer"
        style={{ color: '#fcd34d', fontWeight: 600, textDecoration: 'underline' }}
      >
        Managed hosting &amp; pricing at www.dockethall.com <span aria-hidden="true">&rarr;</span>
        <span className="sr-only"> (opens in new tab)</span>
      </a>
    </div>
  );
}
