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
import { signOutWithFieldWork } from '../fieldWork.js';
import CivicAppLauncher from '../CivicAppLauncher.jsx';
import { DocketHallLogo } from '../PublicChrome.jsx';
import AccountMenu from '../AccountMenu.jsx';
import ActionGavel from '../ActionGavel.jsx';
import { guardNavigation } from '../unsavedChanges.js';

export default function ShellHeader({
  headerRef, branding, me, mobileMenuToggleRef, mobileNavOpen, toggleMobileNav, headerTools, navigate, hash,
  openPasswordDialog, showToast,
}) {
  return (
    <header className="global-header workspace-header" ref={headerRef}>
      <a
        href="/"
        className="brand"
        style={{ display: 'flex', alignItems: 'center', gap: '.55rem', textDecoration: 'none', color: 'inherit' }}
        title="Go to main page"
      >
        {branding.hasLogo && (
          <img
            id="brand-logo"
            alt="City Logo"
            src={`/api/branding/logo?t=${branding.logoVer}`}
            style={{ height: '44px', width: 'auto', borderRadius: '4px', objectFit: 'contain' }}
            onError={(e) => { e.currentTarget.hidden = true; }}
          />
        )}
        {branding.cityTitle && <span id="brand-city-title">{branding.cityTitle}</span>}
        <span className="brand-product">
          <DocketHallLogo size={24} />
          <span>DocketHall</span>
        </span>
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
        {headerTools.map((tool) => <Suspense key={tool.id} fallback={null}><tool.Tool onNavigate={navigate} currentRoute={hash} /></Suspense>)}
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
