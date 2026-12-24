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

export default function AccountHeader({ user, displayName, parts, loading, load, sendingVerify, handleRequestVerification }) {
  const matches = parts.flatMap((part) => part.matches || []);
  return (
    <div className="page-header">
      <div className="page-header-text">
        <h1>My Account</h1>
        <div className="muted u-fs-90 u-display-flex u-items-center u-wrap-wrap u-gap-40">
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
          <div className="u-mt-40 u-fs-85 u-text-amber-800 u-bg-amber-100 u-p-p35rem-p6rem u-radius-6px u-display-inline-block">
            Add your email address to automatically link your {[...matches, 'form submissions'].join(', ')}, and alert subscriptions.
          </div>
        )}
        {Boolean(user.email) && !user.email_verified && (
          <div className="u-mt-40 u-fs-85 u-text-amber-800 u-bg-amber-100 u-p-p35rem-p6rem u-radius-6px u-display-inline-block">
            Verify <strong>{user.email}</strong> to link {['bills', ...matches, 'form submissions'].join(', ')}, and Microsoft 365 SSO.
          </div>
        )}
      </div>
      <div className="u-display-flex u-gap-50 u-wrap-wrap u-items-center">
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
