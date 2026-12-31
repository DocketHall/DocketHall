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

import React, { useEffect, useRef } from 'react';
import type { MouseEvent as ReactMouseEvent } from 'react';
import { ROLE_LABELS } from './api.js';
import Popover from './Popover.jsx';
import ServiceIcon from './ServiceIcon.jsx';
import { accountLinksFor } from './siteParts.js';
import { opensElsewhere } from './shell/NavLink.jsx';

interface MenuUser {
  permissions?: string[];
  username?: string;
  role?: string;
  has_workspace?: boolean;
  email?: string | null;
  full_name?: string | null;
  first_name?: string | null;
  last_name?: string | null;
}

interface AccountMenuProps {
  me?: MenuUser | null;
  onSignIn?: () => void;
  onRegister?: () => void;
  onSignOut?: () => unknown;
  onChangePassword?: () => void;
  onNavigate?: (targetHash: string) => void;
  inWorkspace?: boolean;
}

function getInitials(user: MenuUser) {
  const name = String(user?.full_name || [user?.first_name, user?.last_name].filter(Boolean).join(' ') || user?.username || user?.email || 'U').trim();
  const parts = name.split(/[\s.@_-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

/**
 * Unified Account Avatar Popover replacing loose header auth links/buttons.
 */
export default function AccountMenu({
  me,
  onSignIn,
  onRegister,
  onSignOut,
  onChangePassword,
  onNavigate,
  inWorkspace = false,
}: AccountMenuProps) {
  const signInRef = useRef<HTMLButtonElement & HTMLAnchorElement>(null);
  const wasSignedIn = useRef(false);

  // Signing out in place removes this menu: focus moves to what replaces it.
  useEffect(() => {
    if (!me && wasSignedIn.current && document.activeElement === document.body) signInRef.current?.focus();
    wasSignedIn.current = Boolean(me);
  }, [me]);

  if (!me) {
    return (
      <div className="icon-label">
        {onSignIn ? (
          <button ref={signInRef} type="button" className="btn sm pill" onClick={onSignIn}>Sign In</button>
        ) : (
          <a ref={signInRef} className="btn sm pill" href="/">Sign In</a>
        )}
        {onRegister && (
          <button type="button" className="btn sm pill primary header-register" onClick={onRegister}>Create Account</button>
        )}
      </div>
    );
  }

  const displayName = me.full_name || [me.first_name, me.last_name].filter(Boolean).join(' ') || me.username || 'Account';
  const roleLabel = ROLE_LABELS[me.role!] || me.role || ''; // no role finds no label

  // Inside the workspace, change section in place instead of reloading the app.
  const go = (section: string, close: () => void) => (e: ReactMouseEvent) => {
    close();
    if (!onNavigate || opensElsewhere(e)) return;
    e.preventDefault();
    onNavigate(section);
  };

  return (
    <Popover
      name="Account menu"
      button={{ className: 'account-menu-btn' }}
      label={(
        <>
          <span className="account-avatar" aria-hidden="true">{getInitials(me)}</span>
          <span className="account-menu-name">{inWorkspace ? displayName : me.username}</span>{' '}
          <span className="sr-only">(Account menu)</span>
        </>
      )}
    >
      {(close) => (
        <>
          <div className="ruled gap-below-sm">
            <div className="item-title">{displayName}</div>
            {roleLabel && <div className="muted small-text">{roleLabel}</div>}
          </div>

          <div className="stack-sm">
            <a className="menu-item" href="/app/my-account" onClick={go('my-account', close)}>
              <ServiceIcon id="account" size={16} />
              <span>My Account</span>
            </a>
            {accountLinksFor(me).map((link) => (
              <a key={link.section} className="menu-item" href={`/app/${link.section}`} onClick={go(link.section, close)}>
                <ServiceIcon id={link.icon} size={16} />
                <span>{link.label}</span>
              </a>
            ))}
            {inWorkspace ? (
              <>
                <a className="menu-item" href="/app/help" onClick={go('help', close)}>
                  <ServiceIcon id="help" size={16} />
                  <span>Help &amp; Docs</span>
                </a>
                <a className="menu-item" href="/" onClick={close}>
                  <ServiceIcon id="pages" size={16} />
                  <span>View Public Website</span>
                </a>
              </>
            ) : (
              <>
                <a className="menu-item" href="/app" onClick={close}>
                  <ServiceIcon id="workspace" size={16} />
                  <span>{me.has_workspace ? 'Staff Workspace' : 'My Workspace'}</span>
                </a>
                <a className="menu-item" href="/help" onClick={close}>
                  <ServiceIcon id="help" size={16} />
                  <span>Help</span>
                </a>
              </>
            )}
            {onChangePassword && (
              <button
                type="button"
                className="menu-item"
                onClick={() => { close(); onChangePassword(); }}
              >
                Change Password
              </button>
            )}
            {onSignOut && (
              <button
                type="button"
                className="menu-item danger"
                onClick={() => { close(); onSignOut(); }}
              >
                Sign Out
              </button>
            )}
          </div>
        </>
      )}
    </Popover>
  );
}
