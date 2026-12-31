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

import React, { Suspense } from 'react';
import type { Ref } from 'react';
import type { HeaderTool, Navigate, ShellBranding } from '../componentTypes.js';
import type { ShowToast } from '../toast.jsx';
import type { UserPayload } from '../types.js';
import { signOutWithFieldWork } from '../fieldWork.js';
import ErrorBoundary from '../ErrorBoundary.jsx';
import CivicAppLauncher from '../CivicAppLauncher.jsx';
import AccountMenu from '../AccountMenu.jsx';
import ActionGavel from '../ActionGavel.jsx';
import { guardNavigation } from '../unsavedChanges.js';

interface ShellHeaderProps {
  headerRef?: Ref<HTMLElement>;
  branding: ShellBranding;
  me?: UserPayload | null;
  mobileMenuToggleRef?: Ref<HTMLButtonElement>;
  mobileNavOpen: boolean;
  toggleMobileNav: () => void;
  headerTools: HeaderTool[];
  navigate: Navigate;
  path: string;
  openPasswordDialog: () => void;
  showToast: ShowToast;
}

export default function ShellHeader({
  headerRef, branding, me, mobileMenuToggleRef, mobileNavOpen, toggleMobileNav, headerTools, navigate, path,
  openPasswordDialog, showToast,
}: ShellHeaderProps) {
  return (
    <header className="global-header workspace-header" ref={headerRef}>
      <a
        href="/"
        className="brand icon-row"
        title="Go to main page"
      >
        {branding.hasLogo && (
          <img
            id="brand-logo"
            alt="City Logo"
            src={`/api/branding/logo?v=${branding.logoVersion}`}
            onError={(e) => { e.currentTarget.hidden = true; }}
          />
        )}
        {branding.cityTitle ? (
          <span id="brand-city-title">{branding.cityTitle}</span>
        ) : (
          !branding.hasLogo && <span>City Portal Home</span>
        )}
      </a>
      <div className="user-bar">
        {me && (
          <button
            ref={mobileMenuToggleRef}
            type="button"
            className="btn sm mobile-menu-toggle"
            aria-expanded={mobileNavOpen}
            aria-controls="menu"
            onClick={toggleMobileNav}
          >
            <span aria-hidden="true">{mobileNavOpen ? '✕' : '☰'}</span>
            <span>{mobileNavOpen ? 'Close' : 'Menu'}</span>
          </button>
        )}
        {headerTools.map((tool) => (
          <ErrorBoundary key={tool.id} fallback={null}><Suspense fallback={null}><tool.Tool onNavigate={navigate} currentRoute={path} /></Suspense></ErrorBoundary>
        ))}
        <ActionGavel me={me} onNavigate={navigate} />
        <CivicAppLauncher me={me} />
        {me && (
          <AccountMenu
            me={me}
            inWorkspace
            onNavigate={navigate}
            onChangePassword={openPasswordDialog}
            onSignOut={() => guardNavigation(async () => {
              const outcome = await signOutWithFieldWork(me);
              if (outcome === 'signed-out') location.replace('/');
              else if (outcome === 'failed') showToast('Sign-out failed. You are still signed in. Please try again.', 'error');
            })}
          />
        )}
      </div>
    </header>
  );
}
