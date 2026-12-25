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

import React, { useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import RequiredMark from '../../core/RequiredMark.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useViewFocus } from '../../core/useViewFocus.js';

/** What `/api/auth/totp/setup` sends. */
interface TotpSetup {
  secret: string;
  qr_svg?: string;
}

interface TwoFactorCardProps {
  enabled: boolean;
  loaded: boolean;
  onChanged: () => Promise<void>;
}

/** Turn two-factor sign-in on or off for the signed-in administrator. */
export default function TwoFactorCard({ enabled, loaded, onChanged }: TwoFactorCardProps) {
  const [setup, setSetup] = useState<TotpSetup | null>(null);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const showToast = useToast();
  const setupRef = useViewFocus(setup ? 'setup' : '');

  // A wrong password answers 401 here, which must not be mistaken for an expired session.
  const post = <T,>(path: string, body?: { password: string; code: string }) => api<T>(path, {
    method: 'POST',
    skipAuthRedirect: true,
    ...(body ? { body: JSON.stringify(body) } : {}),
  });

  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError('');
    try {
      await fn();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    run(async () => {
      await post(`/api/auth/totp/${enabled ? 'disable' : 'enable'}`, { password, code: code.trim() });
      setSetup(null);
      setPassword('');
      setCode('');
      showToast(enabled ? 'Two-factor sign-in is off.' : 'Two-factor sign-in is on. Other sessions were signed out.', 'success');
      await onChanged().catch(() => {});
    });
  };

  return (
    <div className="card column-narrow">
      <h2>Two-Factor Sign-In for Your Account</h2>
      <p className="muted">
        Adds a 6-digit code from an authenticator app to your password. Status:{' '}
        <span className={`badge ${enabled ? 'active' : 'draft'}`}>{!loaded ? <span role="status">Loading…</span> : enabled ? 'On' : 'Off'}</span>
      </p>
      {!enabled && !setup && (
        <BusyButton
          type="button"
          className="btn primary"
          busy={busy || !loaded}
          onClick={() => run(async () => setSetup(await post<TotpSetup>('/api/auth/totp/setup')))}
        >
          Set Up Two-Factor Sign-In
        </BusyButton>
      )}
      {!enabled && setup && (
        <div ref={setupRef}>
          <p>1. Scan this code with an authenticator app, or type the key into it.</p>
          {setup.qr_svg && (
            <img
              src={`data:image/svg+xml;utf8,${encodeURIComponent(setup.qr_svg)}`}
              alt="QR code for your authenticator app. The same key is shown as text below."
              width={180}
              height={180}
              className="panel box-pad-sm"
            />
          )}
          <p>Key: <code className="wrap-anywhere">{setup.secret}</code></p>
          <p className="muted">
            Keep a copy of this key somewhere safe. If you lose your phone, you need it to set up the app again.
          </p>
          <p>2. Enter your password and the code the app shows.</p>
        </div>
      )}
      {(enabled || setup) && (
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="totp-password">Password<RequiredMark /></label>
            <input id="totp-password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="totp-code">6-digit code<RequiredMark /></label>
            <input id="totp-code" type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={16} required value={code} onChange={(e) => setCode(e.target.value)} />
          </div>
          <BusyButton type="submit" className={`btn ${enabled ? 'danger' : 'primary'}`} busy={busy}>
            {enabled ? 'Turn Off Two-Factor Sign-In' : 'Turn On Two-Factor Sign-In'}
          </BusyButton>
        </form>
      )}
      {error && <div className="error-msg" role="alert">{error}</div>}
    </div>
  );
}
