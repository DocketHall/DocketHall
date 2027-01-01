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

import React from 'react';
import Popover from './Popover.jsx';
import ServiceIcon from './ServiceIcon.jsx';
import { accountLinksFor, PUBLIC_TABS } from './siteParts.js';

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
].sort((a, b) => a.order - b.order); // every default has its place

interface CivicAppLauncherProps {
  activeId?: string;
  me?: { has_workspace?: boolean; permissions?: string[] } | null;
  publicApps?: App[];
  onSelectApp?: (app: App) => void;
  isAppAllowed?: (id: string) => boolean;
  ecosystemLinks?: { href: string; label: string }[];
}

/** The button of nine dots, which opens the city's services. */
export default function CivicAppLauncher({
  activeId = '',
  me = null,
  publicApps = DEFAULT_PUBLIC_APPS,
  onSelectApp,
  isAppAllowed,
  ecosystemLinks = [],
}: CivicAppLauncherProps) {
  const apps = (Array.isArray(publicApps) && publicApps.length > 0 ? publicApps : DEFAULT_PUBLIC_APPS)
    .filter((a) => !isAppAllowed || isAppAllowed(a.id));
  const workspaceLinks = me
    ? [
        { id: 'account', label: 'My Account', href: '/app/my-account' },
        ...accountLinksFor(me).map((link) => ({ id: link.icon, label: link.label, href: `/app/${link.section}` })),
        ...(me.has_workspace ? [{ id: 'workspace', label: 'Staff Workspace', href: '/app' }] : []),
      ]
    : [];

  return (
    <Popover
      name="City services and apps"
      around="civic-launcher-wrap"
      button={{ className: 'icon-pill-btn', 'aria-label': 'City services and apps', title: 'City services and apps' }}
      label={(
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
      )}
    >
      {(close) => (
        <>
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
                    close();
                    if (!onSelectApp || !item.id || item.external) return;
                    e.preventDefault();
                    onSelectApp(item);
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
                    onClick={close}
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
                    onClick={close}
                  >
                    <span>{lnk.label}</span>
                    <span className="sr-only"> (opens in new tab)</span>
                  </a>
                ))}
              </div>
            </>
          )}
        </>
      )}
    </Popover>
  );
}
