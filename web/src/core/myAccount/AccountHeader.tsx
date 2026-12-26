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
import type { AccountPart, AccountUser } from '../componentTypes.js';
import BusyButton from '../BusyButton.jsx';
import { ROLE_LABELS } from '../api.js';

interface AccountHeaderProps {
  user: AccountUser;
  displayName?: string;
  parts: AccountPart[];
  loading: boolean;
  load: () => void;
  sendingVerify: boolean;
  handleRequestVerification: () => void;
}

export default function AccountHeader({ user, displayName, parts, loading, load, sendingVerify, handleRequestVerification }: AccountHeaderProps) {
  const matches = parts.flatMap((part) => part.matches || []);
  return (
    <div className="page-header">
      <div className="page-header-text">
        <h1>My Account</h1>
        <div className="muted cluster-center">
          <span>
            Signed in as <strong>{displayName || user.username}</strong>
            {displayName && displayName !== user.username && user.username !== user.email ? ` (${user.username})` : ''} ({(ROLE_LABELS as Record<string, string>)[user.role ?? ''] || user.role})
          </span>
          {user.email ? (
            <>
              <span>&middot;</span>
              {(displayName || user.username) !== user.email && <span>{user.email}</span>}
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
          <div className="tone-warn box-pad-sm gap-above-sm small-text">
            Add your email address to automatically link your {[...matches, 'form submissions'].join(', ')}, and alert subscriptions.
          </div>
        )}
        {Boolean(user.email) && !user.email_verified && (
          <div className="tone-warn box-pad-sm gap-above-sm small-text">
            {user.verification_sent
              ? <>We emailed a link to <strong>{user.email}</strong>. Open it within 24 hours and choose Confirm to link {['bills', ...matches, 'form submissions'].join(', ')}, and Microsoft 365 SSO.</>
              : <>Verify <strong>{user.email}</strong> to link {['bills', ...matches, 'form submissions'].join(', ')}, and Microsoft 365 SSO.</>}
          </div>
        )}
      </div>
      <div className="cluster-center">
        {Boolean(user.email) && !user.email_verified && (
          <BusyButton
            type="button"
            className="btn sm primary"
            onClick={handleRequestVerification}
            busy={sendingVerify}
          >
            {sendingVerify ? 'Sending…' : (user.verification_sent ? 'Send Another Link' : 'Verify Email')}
          </BusyButton>
        )}
        <BusyButton type="button" className="btn sm" onClick={load} busy={loading}>
          Refresh
        </BusyButton>
      </div>
    </div>
  );
}
