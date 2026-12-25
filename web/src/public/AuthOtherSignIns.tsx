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

/* The other ways to sign in: one click as a demo role, or with a Microsoft account. */

import React from 'react';
import { clearClientSessionCaches, formatApiError } from '../core/api.js';
import { publicRequest } from '../core/publicRequest.js';

const DEMO_ROLES = [
  ['clerk', 'Try as City Clerk'],
  ['inspector', 'Try as Inspector'],
  ['council', 'Try as Council Member'],
  ['resident', 'Try as Resident'],
  ['admin', 'Try as Admin'],
];

/** Where each demo role starts. */
function demoLanding(role: string, nextUrl: string | undefined, safeNext: string) {
  if (role === 'resident' && (!nextUrl || nextUrl === '/app')) return '/';
  if (role === 'inspector') return '/app#field-inspector';
  if (role === 'council') return '/app#council';
  return safeNext;
}

export function DemoSignIn({ busy, setBusy, setError, setInfo, nextUrl, safeNext }: {
  busy: boolean;
  setBusy: (busy: boolean) => void;
  setError: (error: string) => void;
  setInfo: (info: string) => void;
  nextUrl?: string;
  safeNext: string;
}) {
  async function signInAs(role: string) {
    if (busy) return;
    setError('');
    setInfo('');
    setBusy(true);
    try {
      const r = await publicRequest('/api/demo-login', {
        method: 'POST',
        credentials: 'same-origin',
        json: { role },
      });
      if (r.ok) {
        clearClientSessionCaches();
        const dest = demoLanding(role, nextUrl, safeNext);
        location.replace(dest);
        return;
      }
      const data = await r.json().catch(() => ({}));
      setError(formatApiError(data, 'Demo sign in failed.'));
    } catch {
      setError('Unable to reach the server.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="ruled gap-below">
      <div className="subheading">
        One-Click Demo Sign In
      </div>
      <div className="cluster">
        {DEMO_ROLES.map(([role, label]) => (
          <button
            key={role}
            type="button"
            className="btn sm"
            aria-disabled={busy || undefined}
            onClick={() => signInAs(role)}
          >
            {label}
          </button>
        ))}
      </div>
    </div>
  );
}

export function MicrosoftSignIn({ safeNext }: { safeNext: string }) {
  return (
    <div className="ruled gap-below">
      <a
        href={`/api/auth/o365/login?next=${encodeURIComponent(safeNext)}`}
        className="btn"
      >
        <svg width="21" height="21" viewBox="0 0 21 21" aria-hidden="true" className="gap-right">
          <rect x="1" y="1" width="9" height="9" fill="#f25022" />
          <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
          <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
          <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
        </svg>
        <span>Sign in with Microsoft</span>
      </a>
    </div>
  );
}
