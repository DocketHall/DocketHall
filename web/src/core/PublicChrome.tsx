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
import type { ApiError } from './http.js';
import { publicFetch } from './publicFetch.js';
import Tag from './Tag.jsx';
import type { ComponentProps, FormEvent, MouseEvent, MouseEventHandler, ReactNode } from 'react';
import type { App } from './CivicAppLauncher.jsx';
import type { ChromeBranding, SearchResult } from './componentTypes.js';
import { attachDialogA11y } from './a11y.js';
import BusyButton from './BusyButton.jsx';
import AccountMenu from './AccountMenu.jsx';
import CivicAppLauncher from './CivicAppLauncher.jsx';
import { safeHttpUrl } from './safeUrl.js';
import { FOOTER_LINKS } from './siteParts.js';
import { todayIso } from './cityTime.js';
import { counted } from './words.js';
import { SEARCH_LENGTH } from './searchWords.js';
import type { SearchOut } from './apiTypes/index.js';

const ALERT_THEMES: Record<string, { bg: string; border: string; color: string }> = {
  danger: { bg: 'var(--cd-red-50)', border: 'var(--cd-red-500)', color: 'var(--cd-red-800)' },
  warning: { bg: 'var(--cd-amber-50)', border: 'var(--cd-amber-500)', color: 'var(--cd-amber-800)' },
  info: { bg: 'var(--cd-blue-50)', border: 'var(--cd-blue-500)', color: 'var(--cd-blue-800)' },
};

export function UrgentAlertBanner({ branding }: { branding?: ChromeBranding | null }) {
  if (!branding?.alert_enabled || !branding?.alert_message?.trim()) return null;
  const theme = ALERT_THEMES[branding.alert_level ?? ''] || ALERT_THEMES.danger;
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
        className="cluster-between"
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
      className="icon-label text-link powered-by-pill"
    >
      <DocketHallLogo size={20} />
      <span>
        Powered by <strong>DocketHall</strong>
      </span>
      <span aria-hidden="true" className="text-accent strong">&rarr;</span>
      <span className="sr-only"> (opens in new tab)</span>
    </a>
  );
}

/** One "Label | number" per line, as typed in General & Branding. */
function parseImportantNumbers(text: unknown) {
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

const FOOTER_HEADINGS = ['City Hall', 'City Government', 'City Services', 'Payments', 'News & Community'];

interface PublicFooterProps {
  branding?: ChromeBranding | null;
  onSelectTab?: (tab: string) => void;
  isTabAllowed?: (tab: string) => boolean;
  features?: Record<string, Record<string, boolean>>;
  signedIn?: boolean;
}

interface FooterLink {
  order: number;
  label: string;
  href?: string;
  external?: boolean;
  onClick?: MouseEventHandler;
}

export function PublicFooter({ branding, onSelectTab, isTabAllowed, features = {}, signedIn = false }: PublicFooterProps) {
  const footerText = (branding?.footer_text || '').trim();
  const cityTitle = (branding?.city_title || '').trim();
  const websiteUrl = safeHttpUrl(branding?.city_website_url);
  const websiteLabel = (branding?.city_website_label || '').trim() || 'Visit Main City Website';
  const showTab = (tab: string) => !isTabAllowed || isTabAllowed(tab);
  const navLink = (order: number, label: string, tab: string, href = ''): FooterLink[] => (showTab(tab) ? [{
    order,
    label,
    href: href || `/${tab}`,
    // An address of its own is not one of the home page's tabs.
    onClick: onSelectTab && !href ? (e: MouseEvent) => { e.preventDefault(); onSelectTab(tab); } : undefined,
  }] : []);
  const shared: Record<string, FooterLink[]> = {
    'City Hall': [
      ...navLink(30, 'Performance Dashboard', 'transparency'),
      ...navLink(40, 'Help', 'help'),
      ...(websiteUrl ? [{ order: 50, label: websiteLabel, href: websiteUrl, external: true }] : []),
    ],
    'City Government': [{ order: 40, label: 'Document Archive', href: '/api/pdf/public/archive?format=html' }],
  };
  const columns = FOOTER_HEADINGS.map((heading): [string, FooterLink[]] => [heading, [
    ...(shared[heading] || []),
    ...FOOTER_LINKS.filter((link) => link.column === heading).flatMap(({ order, label, tab, href, always }) => {
      const text = typeof label === 'function' ? label(features) : label;
      return always ? [{ order, label: text, href }] : navLink(order, text, tab, href);
    }),
  ].sort((a, b) => a.order - b.order)]);
  return (
    <footer className="doormat-footer">
      <div className="doormat-grid" role="navigation" aria-label="Footer sitemap">
        {columns.map(([heading, links]) => links.length > 0 && (
          <div key={heading} className="doormat-col">
            <h2>{heading}</h2>
            <ul>
              {links.map((link) => (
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
        <div className="keep-lines">
          <div>&copy; {todayIso().slice(0, 4)} {cityTitle || 'DocketHall Public Portal'}</div>
          {footerText && <div>{footerText}</div>}
        </div>
        <ul>
          <li><a href="/pages/accessibility-statement">Accessibility Statement</a></li>
          <li><a href="/app">{signedIn ? 'My Portal' : 'Portal Sign In'}</a></li>
          <li><PoweredByDocketHall /></li>
        </ul>
      </div>
    </footer>
  );
}

function DirectoryHeaderLink({ branding }: { branding?: ChromeBranding | null }) {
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

export function DocketHallLogo({ size = 24 }: { size?: number }) {
  return (
    <img
      src="/dockethall-logo.svg"
      alt=""
      width={size}
      height={size}
      aria-hidden="true"
    />
  );
}

/** The city's logo and name, linking home, with the product name beside it on inner pages. */
type HeaderBrandProps = Pick<PublicHeaderProps, 'branding' | 'brandHref' | 'onBrandClick' | 'subtitle' | 'logoHeight'>;

function HeaderBrand({ branding, brandHref, onBrandClick, subtitle, logoHeight }: HeaderBrandProps) {
  return (
    <div className="brand icon-row">
      <a
        href={brandHref}
        className="icon-row"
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
          !branding?.has_city_logo && <span>City Portal Home</span>
        )}
      </a>
      {subtitle && (
        <span className="brand-product">
          <DocketHallLogo size={24} />
          <span>{subtitle}</span>
        </span>
      )}
    </div>
  );
}

interface PublicHeaderProps {
  branding?: ChromeBranding | null;
  brandHref?: string;
  onBrandClick?: MouseEventHandler;
  subtitle?: string;
  logoHeight?: number;
  activeId?: string;
  me?: ComponentProps<typeof AccountMenu>['me'];
  showLauncher?: boolean;
  onSelectApp?: (app: App) => void;
  isTabAllowed?: (tab: string) => boolean;
  categoryNav?: ReactNode;
  onSearchToggle?: () => void;
  searchOpen?: boolean;
  onSignIn?: () => void;
  onRegister?: () => void;
  onSignOut?: () => void;
  children?: ReactNode;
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
}: PublicHeaderProps) {
  return (
    <header className="global-header">
      <HeaderBrand
        branding={branding}
        brandHref={brandHref}
        onBrandClick={onBrandClick}
        subtitle={subtitle}
        logoHeight={logoHeight}
      />
      {categoryNav}
      <div className="user-bar gap-sm">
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
export function searchResultHref(item?: SearchResult | null) {
  const direct = safeHttpUrl(item?.href);
  if (direct) return direct;
  const slug = item?.slug || '';
  return item?.tab ? `/${encodeURIComponent(item.tab)}${slug ? `/${encodeURIComponent(slug)}` : ''}` : '/';
}

interface HeaderSearchOverlayProps {
  open: boolean;
  onClose: () => void;
  onSelectResult?: (item: SearchResult) => void;
}

export function HeaderSearchOverlay({ open, onClose, onSelectResult }: HeaderSearchOverlayProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState<SearchResult[] | null>(null);
  const [searched, setSearched] = useState('');
  const [busy, setBusy] = useState(false);
  const [searchError, setSearchError] = useState('');
  const [hint, setHint] = useState('');
  const panelRef = useRef<HTMLDivElement>(null);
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

  const runSearch = async (e: FormEvent) => {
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
      const d = await publicFetch<SearchOut>(`/api/public/search?q=${encodeURIComponent(term)}`);
      setSearchError('');
      setSearched(term);
      setResults(Array.isArray(d.results) ? d.results : []);
    } catch (err) {
      setResults(null);
      setSearchError((err as ApiError).status === 429 // publicFetch throws nothing else
        ? 'Too many searches. Please wait a minute and try again.'
        : 'Search is unavailable right now. Please try again.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div ref={panelRef} className="header-search-overlay" role="dialog" aria-modal="true" aria-label="Search city services">
      <div className="header-search-inner">
        {/* eslint-disable-next-line no-restricted-syntax -- a search opens another page */}
        <form role="search" onSubmit={runSearch} className="icon-row">
          <label htmlFor="header-omnibox-input" className="sr-only">Search permits, agendas, code, bills, and records</label>
          <input
            ref={inputRef}
            id="header-omnibox-input"
            maxLength={SEARCH_LENGTH}
            type="search"
            placeholder="Search permits, agendas, city code, bills, or records…"
            value={q}
            onChange={(e) => { setQ(e.target.value); if (hint) setHint(''); }}
            aria-invalid={Boolean(hint) || undefined}
            aria-describedby={hint ? 'header-omnibox-hint' : undefined}
            className="grow"
          />
          <BusyButton type="submit" className="btn sm primary" busy={busy}>{busy ? 'Searching…' : 'Search'}</BusyButton>
          <button type="button" className="btn sm" aria-label="Close search" onClick={onClose}>Close</button>
        </form>
        {/* Mounted before any result so that screen readers pick up changes. */}
        <div className="sr-only" role="status">
          {Array.isArray(results)
            ? (results.length === 0 ? `No results found for “${searched}”.` : `${counted(Math.min(results.length, 8), 'result')} shown`)
            : ''}
        </div>
        {hint && <p id="header-omnibox-hint" role="alert" className="gap-above flush-bottom">{hint}</p>}
        {searchError && <p role="alert" className="gap-above flush-bottom">{searchError}</p>}
        {Array.isArray(results) && (
          <div className="stack-sm scroll-y gap-above">
            {results.length === 0 ? (
              <p className="muted flush">No results found for “{searched}”.</p>
            ) : results.slice(0, 8).map((item, idx) => (
              <button
                key={`${item.module_id}-${item.id || idx}`}
                type="button"
                className="item panel"
                onClick={() => {
                  onClose?.();
                  if (onSelectResult) onSelectResult(item);
                  else window.location.href = safeHttpUrl(searchResultHref(item))!; // searchResultHref gives a safe address
                }}
              >
                <span><strong>{item.title}</strong></span>
                <Tag>{item.module_label}</Tag>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export function DemoBanner({ demoMode }: { demoMode?: boolean }) {
  if (!demoMode) return null;
  return (
    <div
      role="status"
      className="box-warn box-pad-sm"
    >
      <strong>Public Demo</strong> — resets every 2 hours. Do not enter real personal information.{' '}
      <span>·</span>{' '}
      Want this for your city?{' '}
      <a
        href="https://www.dockethall.com/"
        target="_blank"
        rel="noreferrer"
        className="text-link strong"
      >
        Managed hosting &amp; pricing at www.dockethall.com <span aria-hidden="true">&rarr;</span>
        <span className="sr-only"> (opens in new tab)</span>
      </a>
    </div>
  );
}
