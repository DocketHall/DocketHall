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

import React, { useCallback, useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { api } from '../api.js';
import BusyButton from '../BusyButton.jsx';
import Field from '../Field.jsx';
import FormError from '../FormError.jsx';
import LoadError from '../LoadError.jsx';
import Tag from '../Tag.jsx';
import { useToast } from '../toast.jsx';
import { formatDate } from '../format.js';

interface TokenScope {
  key: string;
  label: string;
}

interface TokenRecord {
  id: number;
  name: string;
  token_prefix: string;
  scopes: string[];
  access_mode: 'read' | 'read_write';
  status: 'active' | 'expired' | 'revoked';
  created_at: string | null;
  expires_at: string | null;
  last_used_at: string | null;
  last_used_ip: string;
  revoked_at: string | null;
}

interface TokensResponse {
  tokens: TokenRecord[];
  available_scopes: TokenScope[];
  max_tokens: number;
  default_expiry_days: number;
  max_expiry_days: number;
}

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

interface TokenCreateFormProps {
  availableScopes: TokenScope[];
  name: string;
  setName: (value: string) => void;
  accessMode: 'read' | 'read_write';
  setAccessMode: (value: 'read' | 'read_write') => void;
  expiresInDays: number;
  setExpiresInDays: (value: number) => void;
  selectedScopes: string[];
  onToggleScope: (key: string) => void;
  creating: boolean;
  createError: unknown;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
}

function TokenCreateForm({
  availableScopes,
  name,
  setName,
  accessMode,
  setAccessMode,
  expiresInDays,
  setExpiresInDays,
  selectedScopes,
  onToggleScope,
  creating,
  createError,
  onSubmit,
}: TokenCreateFormProps) {
  return (
    <form onSubmit={onSubmit} className="form-stack gap-above-sm">
      <div className="field-row">
        <Field label="Token name" required hint="Describe what app or script will use this token.">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={80}
            placeholder="e.g. Local CLI or MCP client"
            required
          />
        </Field>
        <Field label="Access mode" hint="Read-only tokens cannot make changes, even with manage scopes.">
          <select
            value={accessMode}
            onChange={(e) => setAccessMode(e.target.value as 'read' | 'read_write')}
          >
            <option value="read">Read-only (recommended)</option>
            <option value="read_write">Read and write</option>
          </select>
        </Field>
        <Field label="Expiration">
          <select
            value={expiresInDays}
            onChange={(e) => setExpiresInDays(Number(e.target.value))}
          >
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
                <input
                  type="checkbox"
                  checked={selectedScopes.includes(scope.key)}
                  onChange={() => onToggleScope(scope.key)}
                />
                <span>{scope.label}</span>
              </label>
            ))}
          </div>
        )}
      </fieldset>

      <FormError error={createError} />
      <div className="form-actions">
        <BusyButton type="submit" className="btn primary" busy={creating}>
          {creating ? 'Creating…' : 'Create Token'}
        </BusyButton>
      </div>
    </form>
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
  const [data, setData] = useState<TokensResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [name, setName] = useState('');
  const [accessMode, setAccessMode] = useState<'read' | 'read_write'>('read');
  const [expiresInDays, setExpiresInDays] = useState(90);
  const [selectedScopes, setSelectedScopes] = useState<string[]>([]);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);
  const [newSecret, setNewSecret] = useState<{ name: string; secret: string } | null>(null);
  const [busyId, setBusyId] = useState<number | 'all' | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await api<TokensResponse>('/api/my-account/tokens');
      setData(res);
      setExpiresInDays((prev) => prev || res.default_expiry_days || 90);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Could not load personal access tokens.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleScope = (key: string) => {
    setSelectedScopes((prev) => (prev.includes(key) ? prev.filter((s) => s !== key) : [...prev, key]));
  };

  const handleCreate = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setCreateError(null);
    if (!name.trim()) {
      setCreateError('Enter a name for this token.');
      return;
    }
    if (selectedScopes.length === 0) {
      setCreateError('Choose at least one permission scope.');
      return;
    }
    setCreating(true);
    try {
      const res = await api<{ token: TokenRecord; secret: string }>('/api/my-account/tokens', {
        method: 'POST',
        body: { name: name.trim(), scopes: selectedScopes, access_mode: accessMode, expires_in_days: expiresInDays },
      });
      setNewSecret({ name: res.token.name, secret: res.secret });
      setName('');
      setAccessMode('read');
      setSelectedScopes([]);
      setShowForm(false);
      await load();
      showToast('Personal access token created', 'ok');
    } catch (err) {
      setCreateError(err);
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (token: TokenRecord) => {
    setBusyId(token.id);
    try {
      await api(`/api/my-account/tokens/${token.id}`, { method: 'DELETE' });
      await load();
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
      await load();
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
          <button type="button" className="btn sm primary" onClick={() => { setCreateError(null); setShowForm((prev) => !prev); }}>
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

      {showForm && (
        <TokenCreateForm
          availableScopes={data?.available_scopes || []}
          name={name}
          setName={setName}
          accessMode={accessMode}
          setAccessMode={setAccessMode}
          expiresInDays={expiresInDays}
          setExpiresInDays={setExpiresInDays}
          selectedScopes={selectedScopes}
          onToggleScope={toggleScope}
          creating={creating}
          createError={createError}
          onSubmit={(e) => void handleCreate(e)}
        />
      )}

      {loadError && <LoadError message={loadError} onRetry={() => void load()} />}

      {!loading && data && data.tokens.length === 0 && !showForm && (
        <p className="muted small-text gap-above-sm flush-bottom">You have no personal access tokens yet.</p>
      )}

      {data && data.tokens.length > 0 && (
        <TokensTable tokens={data.tokens} busyId={busyId} onRevoke={(token) => void handleRevoke(token)} />
      )}
    </div>
  );
}
