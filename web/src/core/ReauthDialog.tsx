/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useCallback, useEffect, useId, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { formatApiError, setReauthHandler } from './api.js';
import RequiredMark from './RequiredMark.jsx';
import ModalDialog from './ModalDialog.jsx';
import BusyButton from './BusyButton.jsx';

/**
 * Mounted once at app root. Sensitive endpoints refuse sessions whose password was not
 * confirmed recently; `api()` opens this dialog on that refusal and retries on success.
 */
const CONFIRM_IN_NEW_TAB = `/api/auth/o365/reauth?next=${encodeURIComponent('/api/auth/o365/confirmed')}`;

async function signedInAs(): Promise<string> {
  const r = await fetch('/api/me', { credentials: 'same-origin' });
  const user = r.ok ? await r.json() as { username?: string } : null;
  return user?.username || '';
}

/** Confirming in another tab leaves the page as it is, with everything typed on it. */
function MicrosoftConfirm({ onConfirmed }: { onConfirmed: () => void }) {
  const [account, setAccount] = useState<Promise<string> | null>(null);
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);

  async function goOn() {
    setBusy(true);
    setProblem('');
    try {
      const [before, now] = await Promise.all([account, signedInAs()]);
      if (now && now === before) onConfirmed();
      else setProblem(now ? `You are now signed in as ${now}, not ${before}. Sign in to your own account first.` : 'You are no longer signed in.');
    } catch {
      setProblem('Unable to reach the server.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="muted">
        Sign in with Microsoft?{' '}
        <a
          href={CONFIRM_IN_NEW_TAB}
          target="_blank"
          rel="noopener"
          onClick={() => {
            const asked = signedInAs();
            asked.catch(() => {}); // told when they continue
            setAccount(asked);
          }}
        >
          Confirm with Microsoft 365 (opens in new tab)
        </a>
      </p>
      <div role="status">
        {account && <p>When Microsoft 365 has confirmed you in the other tab, come back here and select Continue.</p>}
      </div>
      {problem && <div className="error-msg" role="alert">{problem}</div>}
      {account && <BusyButton className="btn" busy={busy} onClick={goOn}>Continue</BusyButton>}
    </div>
  );
}

export default function ReauthDialogHost() {
  const [open, setOpen] = useState(false);
  const [password, setPassword] = useState('');
  const [code, setCode] = useState('');
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [ssoEnabled, setSsoEnabled] = useState(false);
  const resolverRef = useRef<((ok: boolean) => void) | null>(null);
  const passwordId = useId();
  const codeId = useId();

  const finish = useCallback((ok: boolean) => {
    const resolve = resolverRef.current;
    resolverRef.current = null;
    setOpen(false);
    setPassword('');
    setCode('');
    setNeedsCode(false);
    setError('');
    resolve?.(ok);
  }, []);

  useEffect(() => {
    const unregister = setReauthHandler(() => new Promise<boolean>((resolve) => {
      resolverRef.current = resolve;
      setOpen(true);
      fetch('/api/auth/sso-providers', { credentials: 'same-origin' })
        .then((r) => (r.ok ? r.json() : {}))
        .then((d: { o365_enabled?: boolean }) => setSsoEnabled(Boolean(d?.o365_enabled)))
        .catch(() => {});
    }));
    return () => {
      unregister();
      resolverRef.current?.(false);
      resolverRef.current = null;
    };
  }, []);

  if (!open) return null;

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const r = await fetch('/api/reauth', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-Requested-With': 'fetch' },
        body: JSON.stringify({ password, totp_code: code.trim() }),
      });
      if (r.ok) {
        finish(true);
        return;
      }
      const data = await r.json().catch(() => ({}));
      const message = formatApiError(data, 'Could not confirm your password.');
      if (r.headers?.get?.('X-TOTP-Required') || /TOTP/i.test(message)) setNeedsCode(true);
      setError(/TOTP verification code required/i.test(message)
        ? 'Enter the 6-digit code from your authenticator app.'
        : message);
    } catch {
      setError('Unable to reach the server.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      className="modal-backdrop cor-reauth-backdrop"
      ariaLabelledBy="reauth-title"
      onClose={() => finish(false)}
    >
      <div className="modal-card sm">
        <h2 id="reauth-title" className="flush-top">Confirm your password</h2>
        <p className="muted">For security, please confirm your password to continue with this change.</p>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor={passwordId}>Password<RequiredMark /></label>
            <input
              id={passwordId}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </div>
          {needsCode && (
            <div className="field">
              <label htmlFor={codeId}>Authenticator code</label>
              <input
                id={codeId}
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={16}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                required
              />
            </div>
          )}
          {error && <div className="error-msg" role="alert">{error}</div>}
          <div className="actions actions-end gap-above-sm">
            <button type="button" className="btn" onClick={() => finish(false)}>Cancel</button>
            <BusyButton type="submit" className="btn primary" busy={busy}>{busy ? 'Confirming…' : 'Confirm'}</BusyButton>
          </div>
        </form>
        {ssoEnabled && (
          <MicrosoftConfirm onConfirmed={() => finish(true)} />
        )}
      </div>
    </ModalDialog>
  );
}
