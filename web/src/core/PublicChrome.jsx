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
  danger: { bg: 'var(--c-red-50)', border: 'var(--c-red-500)', color: 'var(--c-red-800)' },
  warning: { bg: 'var(--c-amber-50)', border: 'var(--c-amber-500)', color: 'var(--c-amber-800)' },
  info: { bg: 'var(--c-blue-50)', border: 'var(--c-blue-500)', color: 'var(--c-blue-800)' },
};

export function UrgentAlertBanner({ branding }) {
  if (!branding?.alert_enabled || !branding?.alert_message?.trim()) return null;
  const theme = ALERT_THEMES[branding.alert_level] || ALERT_THEMES.danger;
  const safeAlertUrl = safeHttpUrl(branding.alert_link_url);
  const hasLink = Boolean(safeAlertUrl);
  return (
    <div
      role="alert"
      className="u-padding-0p65rem-1p25rem u-font-size-0p92rem" style={{ background: theme.bg, borderBottom: `2px solid ${theme.border}`, color: theme.color }}
    >
      <div
        className="u-max-width-1180px u-margin-0-auto u-display-flex u-align-items-center u-justify-content-space-between u-gap-0p75rem u-flex-wrap-wrap"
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
            className="u-font-weight-700 u-text-decoration-underline u-white-space-nowrap" style={{ color: theme.color }}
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
        color: 'var(--c-slate-600)',
        fontSize: '.82rem',
        fontWeight: 500,
        textDecoration: 'none',
        padding: '.25rem .6rem',
        borderRadius: '999px',
        border: '1px solid var(--c-slate-200)',
        background: 'var(--c-slate-50)',
        whiteSpace: 'nowrap',
      }}
    >
      <DocketHallLogo size={16} />
      <span>
        Powered by <strong className="u-color-slate-900 u-font-weight-700">DocketHall</strong>
      </span>
      <span aria-hidden="true" className="u-color-primary-2 u-font-weight-700">&rarr;</span>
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
        <div className="u-white-space-pre-wrap">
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
      className="u-display-inline-block u-vertical-align-middle u-flex-shrink-0"
    />
  );
}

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
      <div className="brand u-display-flex u-align-items-center u-gap-0p55rem">
        <a
          href={brandHref}
          className="u-display-inline-flex u-align-items-center u-gap-0p55rem u-text-decoration-none u-color-inherit"
          title="Go to main page"
          onClick={onBrandClick}
        >
          {branding?.has_city_logo && (
            <img
              alt={branding?.city_title ? '' : 'City Portal Home'}
              src="/api/branding/logo"
              className="u-width-auto u-border-radius-4px u-object-fit-contain" style={{ height: `${logoHeight}px` }}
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
      <div className="user-bar u-gap-0p4rem">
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
        <form role="search" onSubmit={runSearch} className="u-display-flex u-gap-0p5rem u-align-items-center">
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
            className="u-flex-1 u-min-width-0"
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
        {hint && <p id="header-omnibox-hint" role="alert" className="u-margin-0p65rem-0-0">{hint}</p>}
        {searchError && <p role="alert" className="u-margin-0p65rem-0-0">{searchError}</p>}
        {Array.isArray(results) && (
          <div className="u-margin-top-0p65rem u-max-height-280px u-overflow-y-auto u-display-flex u-flex-direction-column u-gap-0p35rem">
            {results.length === 0 ? (
              <p className="muted u-margin-0 u-font-size-0p88rem">No results found for “{q.trim()}”.</p>
            ) : results.slice(0, 8).map((item, idx) => (
              <button
                key={`${item.module_id}-${item.id || idx}`}
                type="button"
                className="account-menu-item u-justify-content-space-between u-border-1px-solid-slate-200"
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
      className="u-background-0f2942 u-color-slate-50 u-border-bottom-2px-solid-amber-500 u-padding-0p45rem-1p25rem u-font-size-0p85rem u-text-align-center"
    >
      <strong>Public Demo</strong> — resets every 2 hours. Do not enter real personal information.{' '}
      <span className="u-opacity-0p9">·</span>{' '}
      Want this for your city?{' '}
      <a
        href="https://www.dockethall.com/"
        target="_blank"
        rel="noreferrer"
        className="u-color-amber-300 u-font-weight-600 u-text-decoration-underline"
      >
        Managed hosting &amp; pricing at www.dockethall.com <span aria-hidden="true">&rarr;</span>
        <span className="sr-only"> (opens in new tab)</span>
      </a>
    </div>
  );
}
