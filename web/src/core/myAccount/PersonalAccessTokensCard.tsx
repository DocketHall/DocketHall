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
import { api } from '../api.js';
import { refresh } from '../loaded.js';
import { useApi } from '../useApi.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import Form from '../Form.jsx';
import { useAppForm } from '../form.js';
import type { AppForm } from '../form.js';
import LoadError from '../LoadError.jsx';
import Tag from '../Tag.jsx';
import { useToast } from '../toast.jsx';
import { formatDate } from '../format.js';
import type { AccessTokenOut, AvailableScopeOut, MyTokensOut, NewAccessTokenOut } from '../apiTypes/index.js';

type TokenScope = AvailableScopeOut;

type TokenRecord = AccessTokenOut;

const EXPIRY_OPTIONS = [
  { value: 7, label: '7 days' },
  { value: 30, label: '30 days' },
  { value: 90, label: '90 days' },
  { value: 365, label: '1 year' },
];

const STATUS_TONE: Record<TokenRecord['status'], 'ok' | 'warn' | 'neutral'> = {
  active: 'ok',
  expired: 'warn',
  revoked: 'neutral',
};

interface TokenValues {
  name: string;
  access_mode: string;
  expires_in_days: string;
  scopes: string[];
}

function TokenCreateForm({ availableScopes, form }: { availableScopes: TokenScope[]; form: AppForm<TokenValues> }) {
  return (
    <Form of={form} className="form-stack gap-above-sm">
      <div className="field-row">
        <Field label="Token name" required hint="Describe what app or script will use this token.">
          <input {...form.register('name')} maxLength={80} placeholder="e.g. Local CLI or MCP client" />
        </Field>
        <Field label="Access mode" hint="Read-only tokens cannot make changes, even with manage scopes.">
          <select {...form.register('access_mode')}>
            <option value="read">Read-only (recommended)</option>
            <option value="read_write">Read and write</option>
          </select>
        </Field>
        <Field label="Expiration">
          <select {...form.register('expires_in_days')}>
            {EXPIRY_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>{opt.label}</option>
            ))}
          </select>
        </Field>
      </div>

      <fieldset>
        <legend>Permission scopes</legend>
        {availableScopes.length === 0 ? (
          <p className="muted small-text flush">Your account has no permissions available to grant to a token.</p>
        ) : (
          <div className="cluster">
            {availableScopes.map((scope) => (
              <label key={scope.key} className="cluster-center small-text">
                <input type="checkbox" value={scope.key} {...form.register('scopes')} />
                <span>{scope.label}</span>
              </label>
            ))}
          </div>
        )}
      </fieldset>

      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={form.busy}>
          {form.busy ? 'Creating…' : 'Create Token'}
        </BusyButton>
      </div>
    </Form>
  );
}

interface TokensTableProps {
  tokens: TokenRecord[];
  busyId: number | 'all' | null;
  onRevoke: (token: TokenRecord) => void;
}

function TokensTable({ tokens, busyId, onRevoke }: TokensTableProps) {
  return (
    <div className="table-wrap gap-above-sm" role="region" aria-label="Personal access tokens" tabIndex={0}>
      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>Prefix</th>
            <th>Access</th>
            <th>Scopes</th>
            <th>Expires</th>
            <th>Last used</th>
            <th>Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {tokens.map((token) => (
            <tr key={token.id}>
              <td>{token.name}</td>
              <td><code>{token.token_prefix}…</code></td>
              <td>{token.access_mode === 'read' ? 'Read-only' : 'Read & write'}</td>
              <td className="small-text">{token.scopes.join(', ')}</td>
              <td className="small-text">{token.expires_at ? formatDate(token.expires_at) : '—'}</td>
              <td className="small-text">{token.last_used_at ? formatDate(token.last_used_at) : 'Never'}</td>
              <td>
                <Tag tone={STATUS_TONE[token.status]}>
                  {token.status === 'active' ? 'Active' : token.status === 'expired' ? 'Expired' : 'Revoked'}
                </Tag>
              </td>
              <td>
                {token.status === 'active' && (
                  <BusyButton
                    type="button"
                    className="btn sm danger"
                    busy={busyId === token.id}
                    aria-label={`Revoke ${token.name}`}
                    onClick={() => onRevoke(token)}
                  >
                    Revoke
                  </BusyButton>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function PersonalAccessTokensCard() {
  const showToast = useToast();
  const { data, loading, error: loadError, reload } = useApi<MyTokensOut>('/api/my-account/tokens', { fallback: 'Could not load personal access tokens.' });
  const [showForm, setShowForm] = useState(false);
  const [newSecret, setNewSecret] = useState<{ name: string; secret: string } | null>(null);
  const [busyId, setBusyId] = useState<number | 'all' | null>(null);

  // It starts with the time that was chosen for the token before.
  const [expiry, setExpiry] = useState('90');
  const form = useAppForm<TokenValues, NewAccessTokenOut>({
    values: { name: '', access_mode: 'read', expires_in_days: expiry, scopes: [] },
    blankAfter: true,
    send: async ({ name, scopes, access_mode, expires_in_days }) => {
      if (!name.trim()) throw new Error('Enter a name for this token.');
      if (!scopes.length) throw new Error('Choose at least one permission scope.');
      return api<NewAccessTokenOut>('/api/my-account/tokens', {
        method: 'POST',
        body: { name: name.trim(), scopes, access_mode, expires_in_days: Number(expires_in_days) },
      });
    },
    done: async (res, sent) => {
      setExpiry(sent.expires_in_days);
      setNewSecret({ name: res.token.name, secret: res.secret });
      setShowForm(false);
      await refresh('/api/my-account/tokens');
      showToast('Personal access token created', 'ok');
    },
  });

  const handleRevoke = async (token: TokenRecord) => {
    setBusyId(token.id);
    try {
      await api(`/api/my-account/tokens/${token.id}`, { method: 'DELETE' });
      await refresh('/api/my-account/tokens');
      showToast(`Revoked ${token.name}`, 'ok');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not revoke token.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleRevokeAll = async () => {
    setBusyId('all');
    try {
      await api('/api/my-account/tokens/revoke-all', { method: 'POST' });
      await refresh('/api/my-account/tokens');
      showToast('All active tokens revoked', 'ok');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not revoke tokens.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  const handleCopy = async () => {
    if (!newSecret) return;
    try {
      await navigator.clipboard.writeText(newSecret.secret);
      showToast('Token copied to clipboard', 'ok');
    } catch {
      showToast('Select the token and copy it manually.', 'warning');
    }
  };

  const activeCount = (data?.tokens || []).filter((t) => t.status === 'active').length;

  return (
    <div className="card">
      <div className="cluster-between">
        <div>
          <h2 className="flush-top">Personal Access Tokens</h2>
          <p className="muted small-text flush">
            Use personal access tokens as a safe alternative to authenticating with your username and password.
            Tokens are scoped to the permissions you choose and expire automatically.
          </p>
        </div>
        <div className="cluster">
          <Tag tone="warn">Experimental</Tag>
          {activeCount > 0 && (
            <BusyButton type="button" className="btn sm danger" busy={busyId === 'all'} onClick={() => void handleRevokeAll()}>
              Revoke All
            </BusyButton>
          )}
          <button type="button" className="btn sm primary" onClick={() => { form.setError(null); setShowForm((prev) => !prev); }}>
            {showForm ? 'Cancel' : 'Create Token'}
          </button>
        </div>
      </div>

      {newSecret && (
        <div className="tone-warn box-pad-sm gap-above-sm" role="status" aria-live="polite">
          <div><strong>Copy your new token for {newSecret.name}</strong></div>
          <p className="small-text flush">
            For your security, you will not be able to see this token again after you leave or dismiss this banner.
          </p>
          <div className="cluster-center gap-above-sm">
            <code>{newSecret.secret}</code>
            <button type="button" className="btn sm" onClick={() => void handleCopy()}>Copy</button>
            <button type="button" className="btn sm" onClick={() => setNewSecret(null)}>Done</button>
          </div>
        </div>
      )}

      {showForm && <TokenCreateForm availableScopes={data?.available_scopes || []} form={form} />}

      {loadError && <LoadError message={loadError} onRetry={reload} />}

      {!loading && data && data.tokens.length === 0 && !showForm && (
        <p className="muted small-text gap-above-sm flush-bottom">You have no personal access tokens yet.</p>
      )}

      {data && data.tokens.length > 0 && (
        <TokensTable tokens={data.tokens} busyId={busyId} onRevoke={(token) => void handleRevoke(token)} />
      )}
    </div>
  );
}
