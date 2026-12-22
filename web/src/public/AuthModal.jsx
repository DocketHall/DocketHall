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

import React, { useEffect, useState, useRef } from 'react';
import ModalDialog from '../core/ModalDialog.jsx';
import { safeAppRedirectPath } from '../core/safeUrl.js';
import { ApiError, clearClientSessionCaches, formatApiError } from '../core/api.js';
import BusyButton from '../core/BusyButton.jsx';
import FormError from '../core/FormError.jsx';

const MARK = <span aria-hidden="true"> *</span>;

export default function AuthModal({ open, initialRegister, initialResetToken, nextUrl, reason, demoMode, onClose }) {
  const [mode, setMode] = useState(initialResetToken ? 'reset' : (initialRegister ? 'register' : 'login'));
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [identifier, setIdentifier] = useState('');
  const [resetToken, setResetToken] = useState(initialResetToken || '');
  const [info, setInfo] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [needsCode, setNeedsCode] = useState(false);
  const [totpCode, setTotpCode] = useState('');
  const [o365Enabled, setO365Enabled] = useState(false);
  const totpRef = useRef(null);

  useEffect(() => {
    if (needsCode) totpRef.current?.focus();
  }, [needsCode]);

  useEffect(() => {
    if (!open) return;
    fetch('/api/auth/sso-providers', { credentials: 'same-origin' })
      .then((r) => (r.ok ? r.json() : {}))
      .then((d) => setO365Enabled(Boolean(d?.o365_enabled)))
      .catch(() => setO365Enabled(false));
  }, [open]);

  useEffect(() => {
    if (initialResetToken) {
      setMode('reset');
      setResetToken(initialResetToken);
      if (typeof location !== 'undefined' && location.search.includes('reset=')) {
        const sp = new URLSearchParams(location.search);
        if (sp.has('reset')) {
          sp.delete('reset');
          const qs = sp.toString();
          history.replaceState(null, '', `${location.pathname}${qs ? `?${qs}` : ''}${location.hash || ''}`);
        }
      }
    } else {
      setMode(initialRegister ? 'register' : 'login');
    }
    setError('');
    setInfo('');
  }, [initialRegister, initialResetToken, open]);

  if (!open) return null;

  const rawNext = safeAppRedirectPath(nextUrl);
  const safeNext = rawNext.includes('#') ? rawNext : `${rawNext}${location.hash || ''}`;

  async function handleSubmit(e) {
    e.preventDefault();
    if (busy) return;
    setError('');
    setInfo('');
    setBusy(true);
    try {
      if (mode === 'forgot') {
        const r = await fetch('/api/password-reset/request', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
          body: JSON.stringify({ identifier: identifier.trim() }),
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          setError(new ApiError(formatApiError(data, 'Unable to request password reset.'), r.status, data?.detail));
        } else {
          setInfo(data.message || 'If an active account matches, a reset link has been sent.');
        }
        return;
      }

      if (mode === 'reset') {
        if (password !== confirmPassword) {
          setError(new ApiError('Passwords do not match.', 400, [{ loc: ['body', 'confirm_password'], msg: 'Passwords do not match.' }]));
          return;
        }
        const r = await fetch('/api/password-reset/confirm', {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
          body: JSON.stringify({ token: resetToken, new_password: password }),
        });
        const data = await r.json().catch(() => ({}));
        if (!r.ok) {
          setError(new ApiError(formatApiError(data, 'Invalid or expired reset link.'), r.status, data?.detail));
          return;
        }
        if (location.search.includes('reset=')) {
          history.replaceState(null, '', location.pathname + (location.hash || ''));
        }
        setUsername(data.username || '');
        setPassword('');
        setConfirmPassword('');
        setResetToken('');
        setMode('login');
        setInfo('Password updated. You can now sign in with your new password.');
        return;
      }

      const registerMode = mode === 'register';
      const endpoint = registerMode ? '/api/register' : '/api/login';
      const r = await fetch(endpoint, {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify(
          registerMode
            ? { email: email.trim(), password }
            : { username: username.trim(), password, ...(needsCode ? { totp_code: totpCode.trim() } : {}) }
        ),
      });
      if (r.ok) {
        clearClientSessionCaches();
        location.replace(safeNext);
        return;
      }
      const data = await r.json().catch(() => ({}));
      if (r.status === 429) {
        setError('Too many attempts. Please wait a minute.');
      } else if (!registerMode && (r.headers?.get?.('X-TOTP-Required') || /TOTP verification code required/i.test(String(data.detail || '')))) {
        setNeedsCode(true);
        setError(needsCode ? 'Enter the code from your authenticator app.' : '');
        setInfo('Enter the 6-digit code from your authenticator app to finish signing in.');
      } else {
        // A rejected sign-in concerns both credentials; other errors name their own field.
        const detail = !registerMode && r.status === 401 && !needsCode
          ? [{ loc: ['body', 'username'] }, { loc: ['body', 'password'] }]
          : data?.detail;
        setError(new ApiError(formatApiError(data, registerMode ? 'Registration failed.' : 'Invalid email or password.'), r.status, detail));
      }
    } catch {
      setError('Unable to reach the server.');
    } finally {
      setBusy(false);
    }
  }

  const heading =
    mode === 'register'
      ? 'Create Applicant Account'
      : mode === 'forgot'
        ? 'Reset Your Password'
        : mode === 'reset'
          ? 'Choose a New Password'
          : 'Sign In to DocketHall';

  return (
    <ModalDialog className="modal-backdrop" ariaLabelledBy="auth-modal-title" onClose={onClose}>
      <div className="modal-card sm">
      <div className="modal-header">
        <h2 id="auth-modal-title">{heading}</h2>
        <button type="button" className="btn sm" aria-label="Close dialog" onClick={onClose}><span aria-hidden="true">✕</span></button>
      </div>
      {reason && mode === 'login' && (
        <p className="muted" style={{ marginTop: 0, fontSize: '.9rem' }}>{reason}</p>
      )}
      {demoMode && mode === 'login' && (
        <div style={{ marginBottom: '.9rem', paddingBottom: '.85rem', borderBottom: '1px solid #e2e8f0' }}>
          <div style={{ fontSize: '.82rem', fontWeight: 700, color: '#334155', marginBottom: '.45rem' }}>
            One-Click Demo Sign In
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '.4rem' }}>
            {[
              ['clerk', 'Try as City Clerk'],
              ['inspector', 'Try as Inspector'],
              ['council', 'Try as Council Member'],
              ['resident', 'Try as Resident'],
              ['admin', 'Try as Admin'],
            ].map(([role, label]) => (
              <button
                key={role}
                type="button"
                className="btn sm"
                aria-disabled={busy || undefined}
                onClick={async () => {
                  if (busy) return;
                  setError('');
                  setInfo('');
                  setBusy(true);
                  try {
                    const r = await fetch('/api/demo-login', {
                      method: 'POST',
                      credentials: 'same-origin',
                      headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
                      body: JSON.stringify({ role }),
                    });
                    if (r.ok) {
                      clearClientSessionCaches();
                      const dest = role === 'resident' && (!nextUrl || nextUrl === '/app')
                        ? '/'
                        : (role === 'inspector' ? '/app#field-inspector' : (role === 'council' ? '/app#council' : safeNext));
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
                }}
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}
      {o365Enabled && mode === 'login' && (
        <div style={{ marginBottom: '.85rem', paddingBottom: '.75rem', borderBottom: '1px solid #e2e8f0' }}>
          <a
            href={`/api/auth/o365/login?next=${encodeURIComponent(safeNext)}`}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '12px',
              width: '100%',
              height: '41px',
              padding: '0 12px',
              background: '#ffffff',
              color: '#5e5e5e',
              border: '1px solid #8c8c8c',
              borderRadius: '4px',
              fontSize: '15px',
              fontWeight: 600,
              textDecoration: 'none',
              boxSizing: 'border-box',
            }}
          >
            <svg width="21" height="21" viewBox="0 0 21 21" aria-hidden="true">
              <rect x="1" y="1" width="9" height="9" fill="#f25022" />
              <rect x="11" y="1" width="9" height="9" fill="#7fba00" />
              <rect x="1" y="11" width="9" height="9" fill="#00a4ef" />
              <rect x="11" y="11" width="9" height="9" fill="#ffb900" />
            </svg>
            <span>Sign in with Microsoft</span>
          </a>
        </div>
      )}
      <form onSubmit={handleSubmit}>
        {mode === 'forgot' ? (
          <div className="field">
            <label htmlFor="auth-ident">Username or Email Address{MARK}</label>
            <input
              id="auth-ident"
              required
              autoComplete="username"
              placeholder="you@example.com"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
            />
          </div>
        ) : mode === 'reset' ? (
          <>
            <div className="field">
              <label htmlFor="auth-new-pw">New Password (at least 8 characters){MARK}</label>
              <input
                id="auth-new-pw"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="auth-confirm-pw">Confirm New Password{MARK}</label>
              <input
                id="auth-confirm-pw"
                type="password"
                required
                minLength={8}
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
              />
            </div>
          </>
        ) : (
          <>
            {mode === 'register' ? (
              <div className="field">
                <label htmlFor="auth-email">Email Address{MARK}</label>
                <input
                  id="auth-email"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            ) : (
              <div className="field">
                <label htmlFor="auth-username">Email or Username{MARK}</label>
                <input
                  id="auth-username"
                  required
                  autoComplete="username"
                  placeholder="you@example.com"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              </div>
            )}
            <div className="field">
              <label htmlFor="auth-password">
                {mode === 'register' ? 'Password (at least 8 characters)' : 'Password'}{MARK}
              </label>
              <input
                id="auth-password"
                type="password"
                required
                minLength={mode === 'register' ? 8 : 1}
                autoComplete={mode === 'register' ? 'new-password' : 'current-password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>
            {mode === 'login' && needsCode && (
              <div className="field">
                <label htmlFor="auth-totp">Authenticator Code{MARK}</label>
                <input
                  ref={totpRef}
                  id="auth-totp"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  required
                  maxLength={16}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                />
              </div>
            )}
          </>
        )}
        <FormError
          error={error}
          fields={{
            username: 'auth-username',
            identifier: 'auth-ident',
            email: 'auth-email',
            password: 'auth-password',
            new_password: 'auth-new-pw',
            confirm_password: 'auth-confirm-pw',
            totp_code: 'auth-totp',
          }}
        />
        {info && <div className="ok-msg" role="status">{info}</div>}
        <div className="dialog-actions" style={{ marginTop: '.75rem' }}>
          <button type="button" className="btn" onClick={onClose}>Cancel</button>
          <BusyButton type="submit" className="btn primary" busy={busy}>
            {busy
              ? 'Please wait…'
              : mode === 'register'
                ? 'Create Account'
                : mode === 'forgot'
                  ? 'Send Reset Link'
                  : mode === 'reset'
                    ? 'Save New Password'
                    : 'Sign In'}
          </BusyButton>
        </div>
      </form>
      <div style={{ marginTop: '.75rem', fontSize: '.82rem', color: '#475569' }}>
        Fields marked with * are required.
      </div>
      <div style={{ marginTop: '.6rem', textAlign: 'center', fontSize: '.88rem', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '.35rem' }}>
        {mode === 'login' && (
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setMode('forgot');
              setError('');
              setInfo('');
            }}
          >
            Forgot password?
          </button>
        )}
        {(mode === 'forgot' || mode === 'reset') ? (
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setMode('login');
              setError('');
              setInfo('');
            }}
          >
            Back to Sign In
          </button>
        ) : (
          <button
            type="button"
            className="link-btn"
            onClick={() => {
              setMode((v) => (v === 'register' ? 'login' : 'register'));
              setError('');
              setInfo('');
            }}
          >
            {mode === 'register' ? 'Already have an account? Sign in' : 'Need a citizen/contractor account? Register'}
          </button>
        )}
      </div>
      </div>
    </ModalDialog>
  );
}
