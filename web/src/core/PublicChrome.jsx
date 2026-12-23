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
import { publicRequest } from './publicRequest.js';

const ALERT_THEMES = {
  danger: { bg: 'var(--cd-red-50)', border: 'var(--cd-red-500)', color: 'var(--cd-red-800)' },
  warning: { bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-500)', color: 'var(--cd-amber-800)' },
  info: { bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-500)', color: 'var(--cd-blue-800)' },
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
        color: 'var(--cd-slate-600)',
        fontSize: '.82rem',
        fontWeight: 500,
        textDecoration: 'none',
        padding: '.25rem .6rem',
        borderRadius: '999px',
        border: '1px solid var(--cd-border-interactive)',
        background: 'var(--cd-slate-50)',
        whiteSpace: 'nowrap',
      }}
    >
      <DocketHallLogo size={16} />
      <span>
        Powered by <strong style={{ color: 'var(--cd-slate-900)', fontWeight: 700 }}>DocketHall</strong>
      </span>
      <span aria-hidden="true" style={{ color: 'var(--cd-primary)', fontWeight: 700 }}>&rarr;</span>
      <span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

/** One "Label | number" per line, as typed in General & Branding. */
function parseImportantNumbers(text) {
  return String(text || '')
    .split('\n')
    .map((line) => {
      const [label, ...rest] = line.split('|');
      const number = rest.join('|').trim();
      // Letters (as in an extension) would be dialled as part of the number, so those are not linked.
      const dial = /^[+\d\s().-]+$/.test(number) ? number.replace(/[^+\d]/g, '') : '';
      return { label: label.trim(), number, dial: dial.length >= 3 ? dial : '' };
    })
    .filter((item) => item.label || item.number);
}

/**
 * @param {{
 *   branding?: any,
 *   onSelectTab?: (tab: string) => void,
 *   isTabAllowed?: (tab: string) => boolean,
 *   features?: Record<string, Record<string, boolean>>,
 * }} props
 */
export function PublicFooter({ branding, onSelectTab, isTabAllowed, features = {} }) {
  const footerText = (branding?.footer_text || '').trim();
  const cityTitle = (branding?.city_title || '').trim();
  const websiteUrl = safeHttpUrl(branding?.city_website_url);
  const websiteLabel = (branding?.city_website_label || '').trim() || 'Visit Main City Website';
  const showTab = (tab) => !isTabAllowed || isTabAllowed(tab);
  const navLink = (label, tab, href = `/${tab}`) => showTab(tab) && {
    label,
    href,
    onClick: onSelectTab ? (e) => { e.preventDefault(); onSelectTab(tab); } : undefined,
  };
  /** @typedef {{ label: string, href: string, external?: boolean, onClick?: import('react').MouseEventHandler }} FooterLink */
  /** @type {Array<[string, (FooterLink | false | '')[]]>} */
  const columns = [
    ['City Hall', [
      navLink('Directory & Contacts', 'directory'),
      navLink('City Info & Quick Links', 'pages'),
      navLink('Performance Dashboard', 'transparency'),
      navLink('Help', 'help'),
      websiteUrl && { label: websiteLabel, href: websiteUrl, external: true },
    ]],
    ['City Government', [
      navLink('Agendas & Minutes', 'agendas'),
      { label: 'City Code', href: '/code' },
      navLink(features.records?.foia_requests === false ? 'Public Records' : 'Public Records & FOIA', 'records'),
      { label: 'Document Archive', href: '/api/pdf/public/archive?format=html' },
    ]],
    ['City Services', [
      navLink('Permits & Fees', 'permits'),
      showTab('permits') && { label: 'Track Permit Status', href: '/permits#permit-status' },
      navLink('Reservations & Rentals', 'reserve'),
      navLink('Forms & Polls', 'forms'),
      navLink('Report an Issue', 'complaints'),
    ]],
    ['Payments', [
      navLink('Pay Utility Bill', 'pay'),
      navLink(features.citations?.online_contest === false ? 'Pay Citation' : 'Pay / Contest Citation', 'pay'),
    ]],
    ['News & Community', [
      navLink('News & Blog', 'blog'),
      navLink(features.communications?.bids === false ? 'Notices' : 'Notices & Bids', 'notices'),
      navLink('Photo Gallery', 'gallery'),
      navLink('City Calendar', 'calendar'),
    ]],
  ];
  return (
    <footer className="doormat-footer">
      <div className="doormat-grid" role="navigation" aria-label="Footer sitemap">
        {columns.map(([heading, links]) => links.some(Boolean) && (
          <div key={heading} className="doormat-col">
            <h2>{heading}</h2>
            <ul>
              {/** @type {FooterLink[]} */ (links.filter(Boolean)).map((link) => (
                <li key={link.label}>
                  {link.external ? (
                    <a href={link.href} target="_blank" rel="noreferrer">
                      {link.label} <span aria-hidden="true">&rarr;</span>
                      <span className="sr-only"> (opens in new tab)</span>
                    </a>
                  ) : (
                    <a href={link.href} onClick={link.onClick}>{link.label}</a>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
        <div className="doormat-col">
          <h2>Important Numbers</h2>
          <ul className="doormat-numbers">
            <li>
              <a href="tel:911"><strong>911</strong></a>
              <span>Police / Fire / Emergency</span>
            </li>
            {parseImportantNumbers(branding?.footer_important_numbers).map((item) => (
              <li key={`${item.label}|${item.number}`}>
                <span>{item.label}</span>
                {item.dial ? <a href={`tel:${item.dial}`}>{item.number}</a> : <span>{item.number}</span>}
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="doormat-legal">
        <div style={{ whiteSpace: 'pre-wrap' }}>
          <div>&copy; {new Date().getFullYear()} {cityTitle || 'DocketHall Public Portal'}</div>
          {footerText && <div>{footerText}</div>}
        </div>
        <ul>
          <li><a href="/pages/accessibility-statement">Accessibility Statement</a></li>
          <li><a href="/app">Portal Sign In</a></li>
          <li><PoweredByDocketHall /></li>
        </ul>
      </div>
    </footer>
  );
}

function DirectoryHeaderLink({ branding }) {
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

/**
 * @param {object} props
 * @param {any} [props.branding]
 * @param {string} [props.brandHref]
 * @param {(event: any) => void} [props.onBrandClick]
 * @param {string} [props.subtitle]
 * @param {number} [props.logoHeight]
 * @param {string} [props.activeId]
 * @param {any} [props.me]
 * @param {boolean} [props.showLauncher]
 * @param {(item: any) => any} [props.onSelectApp]
 * @param {(tab: string) => boolean} [props.isTabAllowed]
 * @param {import('react').ReactNode} [props.categoryNav]
 * @param {() => void} [props.onSearchToggle]
 * @param {boolean} [props.searchOpen]
 * @param {() => void} [props.onSignIn]
 * @param {() => void} [props.onRegister]
 * @param {() => void} [props.onSignOut]
 * @param {import('react').ReactNode} [props.children]
 */
export function PublicHeader({
  branding,
  brandHref = '/',
  onBrandClick,
  subtitle = '',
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
        {subtitle && (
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

/** @param {{open: boolean, onClose: () => void, onSelectResult?: (item: any) => void}} props */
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
      const r = await publicRequest(`/api/public/search?q=${encodeURIComponent(term)}`);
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
                style={{ justifyContent: 'space-between', border: '1px solid var(--cd-border-interactive)' }}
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
        background: 'var(--cd-navy)',
        color: 'var(--cd-slate-50)',
        borderBottom: '2px solid var(--cd-amber-500)',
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
        style={{ color: 'var(--cd-amber-300)', fontWeight: 600, textDecoration: 'underline' }}
      >
        Managed hosting &amp; pricing at www.dockethall.com <span aria-hidden="true">&rarr;</span>
        <span className="sr-only"> (opens in new tab)</span>
      </a>
    </div>
  );
}
