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
import BusyButton from '../BusyButton.jsx';
import { ROLE_LABELS } from '../api.js';

export default function AccountHeader({ user, displayName, rentalsOn, foiaOn, loading, load, sendingVerify, handleRequestVerification }) {
  return (
    <div className="page-header">
      <div className="page-header-text">
        <h1>My Account</h1>
        <div className="muted" style={{ fontSize: '.9rem', display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: '.4rem' }}>
          <span>
            Signed in as <strong>{displayName || user.username}</strong>
            {displayName && displayName !== user.username ? ` (${user.username})` : ''} ({ROLE_LABELS[user.role] || user.role})
          </span>
          {user.email ? (
            <>
              <span>&middot;</span>
              <span>{user.email}</span>
              <span
                className="badge"
                style={user.email_verified
                  ? { background: 'var(--cd-green-100)', color: 'var(--cd-green-800)' }
                  : { background: 'var(--cd-amber-100)', color: 'var(--cd-amber-800)' }}
              >
                {user.email_verified ? 'Verified' : 'Unverified'}
              </span>
            </>
          ) : (
            <>
              <span>&middot;</span>
              <em>No email on file</em>
            </>
          )}
        </div>
        {!user.email && (
          <div style={{ marginTop: '.4rem', fontSize: '.85rem', color: 'var(--cd-amber-800)', background: 'var(--cd-amber-100)', padding: '.35rem .6rem', borderRadius: '6px', display: 'inline-block' }}>
            Add your email address to automatically link your {[rentalsOn && 'facility reservations', foiaOn && 'FOIA requests', 'form submissions'].filter(Boolean).join(', ')}, and alert subscriptions.
          </div>
        )}
        {Boolean(user.email) && !user.email_verified && (
          <div style={{ marginTop: '.4rem', fontSize: '.85rem', color: 'var(--cd-amber-800)', background: 'var(--cd-amber-100)', padding: '.35rem .6rem', borderRadius: '6px', display: 'inline-block' }}>
            Verify <strong>{user.email}</strong> to link {['utility bills', rentalsOn && 'facility reservations', foiaOn && 'FOIA requests', 'form submissions'].filter(Boolean).join(', ')}, and Microsoft 365 SSO.
          </div>
        )}
      </div>
      <div style={{ display: 'flex', gap: '.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
        {Boolean(user.email) && !user.email_verified && (
          <BusyButton
            type="button"
            className="btn sm primary"
            onClick={handleRequestVerification}
            busy={sendingVerify}
          >
            {sendingVerify ? 'Sending…' : 'Verify Email'}
          </BusyButton>
        )}
        <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>
          Refresh
        </BusyButton>
      </div>
    </div>
  );
}
