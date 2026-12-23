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

import React, { useEffect, useId, useRef, useState } from 'react';
import ServiceIcon from './ServiceIcon.jsx';
import { ACCOUNT_LINKS, PUBLIC_TABS } from './siteParts.js';

/** @typedef {{ id: string, label: string, href: string, icon?: string, external?: boolean }} App */

/** @type {App[]} */
const DEFAULT_PUBLIC_APPS = [
  { id: 'pay', order: 20, label: 'Pay Bills', href: '/pay' },
  ...PUBLIC_TABS.flatMap(({ id, launcher }) => (launcher ? [{ href: `/${id}`, ...launcher, id }] : [])),
].sort((a, b) => a.order - b.order);

/**
 * 9-Dots "City Services & Apps" Launcher popover with Escape dismissal,
 * outside-click close, focus restoration, and active-route highlighting.
 *
 * @param {{
 *   activeId?: string,
 *   me?: any,
 *   publicApps?: App[],
 *   onSelectApp?: (app: { id: string, label: string, href: string, external?: boolean }) => void,
 *   isAppAllowed?: (id: string) => boolean,
 *   ecosystemLinks?: any[],
 * }} props
 */
export default function CivicAppLauncher({
  activeId = '',
  me = null,
  publicApps = DEFAULT_PUBLIC_APPS,
  onSelectApp,
  isAppAllowed,
  ecosystemLinks = [],
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef(null);
  const btnRef = useRef(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return undefined;
    wrapRef.current?.querySelector('[role="dialog"] a, [role="dialog"] button')?.focus();
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setOpen(false);
        btnRef.current?.focus();
      }
    };
    const onPointerDown = (e) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false);
      }
    };
    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('mousedown', onPointerDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('mousedown', onPointerDown);
    };
  }, [open]);

  const apps = (Array.isArray(publicApps) && publicApps.length > 0 ? publicApps : DEFAULT_PUBLIC_APPS)
    .filter((a) => !isAppAllowed || isAppAllowed(a.id));
  const isStaff = Boolean(me && me.role && me.role !== 'applicant' && me.role !== 'read_only');
  const workspaceLinks = me
    ? [
        { id: 'account', label: 'My Account', href: '/app/my-account' },
        ...ACCOUNT_LINKS.map((link) => ({ id: link.icon, label: link.label, href: `/app/${link.section}` })),
        ...(isStaff ? [{ id: 'workspace', label: 'Staff Workspace', href: '/app' }] : []),
      ]
    : [];

  return (
    <div
      ref={wrapRef}
      className="civic-launcher-wrap"
      onBlur={(e) => {
        // Close when focus moves elsewhere. A null target (a click on plain text) keeps it open.
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={btnRef}
        type="button"
        className="icon-pill-btn"
        aria-label="City services and apps"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        title="City services and apps"
        onClick={() => setOpen((v) => !v)}
      >
        <svg width="20" height="20" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <circle cx="5" cy="5" r="2" />
          <circle cx="12" cy="5" r="2" />
          <circle cx="19" cy="5" r="2" />
          <circle cx="5" cy="12" r="2" />
          <circle cx="12" cy="12" r="2" />
          <circle cx="19" cy="12" r="2" />
          <circle cx="5" cy="19" r="2" />
          <circle cx="12" cy="19" r="2" />
          <circle cx="19" cy="19" r="2" />
        </svg>
      </button>

      {open && (
        <div
          id={panelId}
          role="dialog"
          aria-label="City services and apps"
          className="civic-launcher-popover"
        >
          <div className="civic-launcher-section-label">City Services</div>
          <div className="civic-launcher-grid">
            {apps.map((item) => {
              const isCurrent = activeId && item.id === activeId;
              const href = item.href || `/${item.id === 'home' ? '' : item.id}`;
              return (
                <a
                  key={item.id}
                  href={href}
                  className="civic-launcher-tile"
                  aria-current={isCurrent ? 'page' : undefined}
                  onClick={(e) => {
                    if (onSelectApp && item.id && !item.external) {
                      e.preventDefault();
                      setOpen(false);
                      onSelectApp(item);
                    } else {
                      setOpen(false);
                    }
                  }}
                >
                  <ServiceIcon id={item.icon || item.id} size={22} badge />
                  <span>{item.label}</span>
                </a>
              );
            })}
          </div>

          {workspaceLinks.length > 0 && (
            <>
              <hr className="civic-launcher-divider" />
              <div className="civic-launcher-section-label">My Workspace</div>
              <div className="civic-launcher-grid">
                {workspaceLinks.map((item) => (
                  <a
                    key={item.href}
                    href={item.href}
                    className="civic-launcher-tile"
                    onClick={() => setOpen(false)}
                  >
                    <ServiceIcon id={item.id} size={20} badge />
                    <span>{item.label}</span>
                  </a>
                ))}
              </div>
            </>
          )}

          {ecosystemLinks.length > 0 && (
            <>
              <hr className="civic-launcher-divider" />
              <div className="civic-launcher-section-label">City Links</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: '.2rem' }}>
                {ecosystemLinks.map((lnk) => (
                  <a
                    key={lnk.href}
                    href={lnk.href}
                    target="_blank"
                    rel="noreferrer"
                    className="account-menu-item"
                    onClick={() => setOpen(false)}
                  >
                    <span>{lnk.label}</span>
                    <span className="sr-only"> (opens in new tab)</span>
                  </a>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
