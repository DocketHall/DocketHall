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

export interface App {
  id: string;
  label: string;
  href: string;
  icon?: string;
  external?: boolean;
  order?: number;
}

const DEFAULT_PUBLIC_APPS: App[] = [
  { id: 'pay', order: 20, label: 'Pay Bills', href: '/pay' },
  ...PUBLIC_TABS.flatMap(({ id, launcher }) => (launcher ? [{ href: `/${id}`, ...launcher, id }] : [])),
].sort((a, b) => a.order! - b.order!); // every default has its place

interface CivicAppLauncherProps {
  activeId?: string;
  me?: { role?: string } | null;
  publicApps?: App[];
  onSelectApp?: (app: App) => void;
  isAppAllowed?: (id: string) => boolean;
  ecosystemLinks?: { href: string; label: string }[];
}

/**
 * 9-Dots "City Services & Apps" Launcher popover with Escape dismissal,
 * outside-click close, focus restoration, and active-route highlighting.
 */
export default function CivicAppLauncher({
  activeId = '',
  me = null,
  publicApps = DEFAULT_PUBLIC_APPS,
  onSelectApp,
  isAppAllowed,
  ecosystemLinks = [],
}: CivicAppLauncherProps) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return undefined;
    wrapRef.current?.querySelector<HTMLElement>('[role="dialog"] a, [role="dialog"] button')?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        setOpen(false);
        btnRef.current?.focus();
      }
    };
    const onPointerDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) { // a mouse event's target is a node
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
          className="popover"
        >
          <div className="kicker">City Services</div>
          <div className="card-grid">
            {apps.map((item) => {
              const isCurrent = activeId && item.id === activeId;
              const href = item.href || `/${item.id === 'home' ? '' : item.id}`;
              return (
                <a
                  key={item.id}
                  href={href}
                  className="menu-item"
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
              <div className="kicker divided">My Workspace</div>
              <div className="card-grid">
                {workspaceLinks.map((item) => (
                  <a
                    key={item.href}
                    href={item.href}
                    className="menu-item"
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
              <div className="kicker divided">City Links</div>
              <div className="stack-sm">
                {ecosystemLinks.map((lnk) => (
                  <a
                    key={lnk.href}
                    href={lnk.href}
                    target="_blank"
                    rel="noreferrer"
                    className="menu-item"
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
