/*
 * Copyright 2026 Ryan Hankins
 * Licensed under the GNU Affero General Public License v3.0+
 */

import React, { useState } from 'react';
import { publicFetch } from './publicFetch.js';
import { usePublicApi } from './usePublicApi.js';
import Field from './Field.jsx';
import Form from './Form.jsx';
import { useAppForm } from './form.js';
import type { ApiError } from './http.js';
import DialogShell from './DialogShell.jsx';
import BusyButton from './BusyButton.jsx';
import MicrosoftLogo from './MicrosoftLogo.jsx';
import type { MeOut, SsoProvidersOut } from './apiTypes/index.js';

const CONFIRM_IN_NEW_TAB = `/api/auth/o365/reauth?next=${encodeURIComponent('/api/auth/o365/confirmed')}`;

async function signedInAs(): Promise<string> {
  const user = await publicFetch<MeOut | null>('/api/me', { ifRefused: null });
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
    <div className="gap-above">
      <p className="muted flush-bottom">Sign in with Microsoft?</p>
      <div className="gap-above-sm">
        <a
          href={CONFIRM_IN_NEW_TAB}
          target="_blank"
          rel="noopener"
          className="btn"
          onClick={() => {
            const asked = signedInAs();
            asked.catch(() => {});
            setAccount(asked);
          }}
        >
          <MicrosoftLogo />
          <span>Confirm with Microsoft 365 (opens in new tab)</span>
        </a>
      </div>
      <div role="status">
        {account && <p>When Microsoft 365 has confirmed you in the other tab, come back here and select Continue.</p>}
      </div>
      {problem && <div className="error-msg" role="alert">{problem}</div>}
      {account && <BusyButton className="btn" busy={busy} onClick={goOn}>Continue</BusyButton>}
    </div>
  );
}

function PasswordForm({ onConfirmed, onCancel }: { onConfirmed: () => void; onCancel: () => void }) {
  const [needsCode, setNeedsCode] = useState(false);
  const form = useAppForm({
    values: { password: '', totp_code: '' },
    guarded: false,
    send: async ({ password, totp_code }) => {
      try {
        await publicFetch('/api/reauth', { body: { password, totp_code: totp_code.trim() }, fallback: 'Could not confirm your password.' });
      } catch (err) {
        if (!(err as ApiError).needsCode) throw err; // publicFetch throws nothing else
        setNeedsCode(true);
        throw new Error('Enter the 6-digit code from your authenticator app.');
      }
    },
    done: onConfirmed,
  });
  return (
    <Form of={form}>
      <Field label="Password" required>
        <input type="password" autoComplete="current-password" {...form.register('password')} />
      </Field>
      {needsCode && (
        <Field label="Authenticator code" required>
          <input type="text" inputMode="numeric" autoComplete="one-time-code" maxLength={16} {...form.register('totp_code')} />
        </Field>
      )}
      <div className="actions actions-end gap-above-sm">
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
        <BusyButton type="submit" className="btn primary" busy={form.busy}>{form.busy ? 'Confirming…' : 'Confirm'}</BusyButton>
      </div>
    </Form>
  );
}

/** Asks for the password again. `onDone` is told whether it was given. */
export default function ReauthDialog({ onDone }: { onDone: (ok: boolean) => void }) {
  const ssoEnabled = Boolean(usePublicApi<SsoProvidersOut>('/api/auth/sso-providers').data?.o365_enabled);
  return (
    <DialogShell
      className="modal-backdrop cor-reauth-backdrop"
      ariaLabelledBy="reauth-title"
      onClose={() => onDone(false)}
    >
      <div className="modal-card sm">
        <h2 id="reauth-title" className="flush-top">Confirm your password</h2>
        <p className="muted">For security, please confirm your password to continue with this change.</p>
        <PasswordForm onConfirmed={() => onDone(true)} onCancel={() => onDone(false)} />
        {ssoEnabled && (
          <MicrosoftConfirm onConfirmed={() => onDone(true)} />
        )}
      </div>
    </DialogShell>
  );
}
