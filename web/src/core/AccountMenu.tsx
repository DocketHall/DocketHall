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
import type { MouseEvent as ReactMouseEvent } from 'react';
import { ROLE_LABELS } from './api.js';
import ServiceIcon from './ServiceIcon.jsx';
import { ACCOUNT_LINKS } from './siteParts.js';
import { opensElsewhere } from './shell/NavLink.jsx';

interface MenuUser {
  username?: string;
  role?: string;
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
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const btnRef = useRef<HTMLButtonElement>(null);
  const signInRef = useRef<HTMLButtonElement & HTMLAnchorElement>(null);
  const wasSignedIn = useRef(false);
  const panelId = useId();

  useEffect(() => {
    if (!open) return undefined;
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

  // Signing out in place removes this menu: focus moves to what replaces it.
  useEffect(() => {
    if (!me && wasSignedIn.current && document.activeElement === document.body) signInRef.current?.focus();
    wasSignedIn.current = Boolean(me);
  }, [me]);

  // Focus goes back to the menu button first, so that a dialog the action opens can return to it.
  const run = (action: () => unknown) => () => {
    btnRef.current?.focus();
    setOpen(false);
    action();
  };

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
  const roleLabel = (ROLE_LABELS as Record<string, string>)[me.role!] || me.role || '' // no role finds no label;
  const isStaff = Boolean(me.role && me.role !== 'applicant' && me.role !== 'read_only');

  // Inside the workspace, change section in place instead of reloading the app.
  const go = (section: string) => (e: ReactMouseEvent) => {
    setOpen(false);
    if (!onNavigate || opensElsewhere(e)) return;
    e.preventDefault();
    onNavigate(section);
  };

  return (
    <div
      ref={wrapRef}
      className="anchor"
      onBlur={(e) => {
        // Close when focus moves elsewhere. A null target (a click on plain text) keeps it open.
        if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <button
        ref={btnRef}
        type="button"
        className="account-menu-btn"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        onClick={() => setOpen((v) => !v)}
      >
        <span className="account-avatar" aria-hidden="true">{getInitials(me)}</span>
        <span className="account-menu-name">{inWorkspace ? displayName : me.username}</span>{' '}
        <span className="sr-only">(Account menu)</span>
      </button>

      {open && (
        <div id={panelId} role="dialog" aria-label="Account menu" className="popover">
          <div className="ruled gap-below-sm">
            <div className="item-title">{displayName}</div>
            {roleLabel && <div className="muted small-text">{roleLabel}</div>}
          </div>

          <div className="stack-sm">
            <a className="menu-item" href="/app/my-account" onClick={go('my-account')}>
              <ServiceIcon id="account" size={16} />
              <span>My Account</span>
            </a>
            {ACCOUNT_LINKS.map((link) => (
              <a key={link.section} className="menu-item" href={`/app/${link.section}`} onClick={go(link.section)}>
                <ServiceIcon id={link.icon} size={16} />
                <span>{link.label}</span>
              </a>
            ))}
            {inWorkspace ? (
              <>
                <a className="menu-item" href="/app/help" onClick={go('help')}>
                  <ServiceIcon id="help" size={16} />
                  <span>Help &amp; Docs</span>
                </a>
                <a className="menu-item" href="/" onClick={() => setOpen(false)}>
                  <ServiceIcon id="pages" size={16} />
                  <span>View Public Website</span>
                </a>
              </>
            ) : (
              <>
                <a className="menu-item" href="/app" onClick={() => setOpen(false)}>
                  <ServiceIcon id="workspace" size={16} />
                  <span>{isStaff ? 'Staff Workspace' : 'My Workspace'}</span>
                </a>
                <a className="menu-item" href="/help" onClick={() => setOpen(false)}>
                  <ServiceIcon id="help" size={16} />
                  <span>Help</span>
                </a>
              </>
            )}
            {onChangePassword && (
              <button
                type="button"
                className="menu-item"
                onClick={run(onChangePassword)}
              >
                Change Password
              </button>
            )}
            {onSignOut && (
              <button
                type="button"
                className="menu-item danger"
                onClick={run(onSignOut)}
              >
                Sign Out
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
