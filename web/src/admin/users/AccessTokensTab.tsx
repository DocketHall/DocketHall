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

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import BusyButton from '../../core/BusyButton.jsx';
import LoadError from '../../core/LoadError.jsx';
import Tag from '../../core/Tag.jsx';
import { api } from '../../core/api.js';
import { formatDate } from '../../core/format.js';
import { SEARCH_LENGTH, hasEveryWord } from '../../core/searchWords.js';
import { useToast } from '../../core/toast.jsx';

interface AdminTokenRecord {
  id: number;
  user_id: number;
  username: string;
  user_email: string;
  user_role: string;
  user_active: boolean;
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

const STATUS_TONE: Record<AdminTokenRecord['status'], 'ok' | 'warn' | 'neutral'> = {
  active: 'ok',
  expired: 'warn',
  revoked: 'neutral',
};

export default function AccessTokensTab() {
  const showToast = useToast();
  const [tokens, setTokens] = useState<AdminTokenRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'expired' | 'revoked'>('active');
  const [busyId, setBusyId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await api<{ tokens: AdminTokenRecord[] }>('/api/admin/tokens');
      setTokens(res.tokens || []);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : 'Could not load access tokens.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    return tokens.filter((t) => {
      if (statusFilter !== 'all' && t.status !== statusFilter) return false;
      return hasEveryWord(search, t.username, t.user_email, t.name, t.token_prefix, t.scopes.join(' '));
    });
  }, [tokens, search, statusFilter]);

  const handleRevoke = async (token: AdminTokenRecord) => {
    setBusyId(token.id);
    try {
      await api(`/api/admin/tokens/${token.id}`, { method: 'DELETE' });
      await load();
      showToast(`Revoked ${token.username}'s token ${token.name}`, 'ok');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Could not revoke token.', 'error');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush-top">Personal Access Tokens ({filtered.length} of {tokens.length})</h2>
          <p className="muted small-text flush">
            Review and revoke personal access tokens across all accounts. Raw token secrets are never stored or shown here.
          </p>
        </div>
        <div className="cluster field-lg">
          <input
            maxLength={SEARCH_LENGTH}
            placeholder="Search user, token, prefix, or scope…"
            aria-label="Search access tokens"
            className="grow"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select
            aria-label="Filter by token status"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as 'all' | 'active' | 'expired' | 'revoked')}
          >
            <option value="active">Active</option>
            <option value="expired">Expired</option>
            <option value="revoked">Revoked</option>
            <option value="all">All Statuses</option>
          </select>
        </div>
      </div>

      <div role="region" aria-label="All personal access tokens" tabIndex={0} className="scroll-x">
        <table className="responsive-cards" aria-label="All personal access tokens">
          <thead>
            <tr>
              <th scope="col">User</th>
              <th scope="col">Token</th>
              <th scope="col">Prefix</th>
              <th scope="col">Access</th>
              <th scope="col">Scopes</th>
              <th scope="col">Expires</th>
              <th scope="col">Last used</th>
              <th scope="col">Status</th>
              <th scope="col">Action</th>
            </tr>
          </thead>
          <tbody>
            {loadError ? (
              <tr>
                <td colSpan={9}>
                  <LoadError what="Access tokens" message={loadError} onRetry={() => void load()} />
                </td>
              </tr>
            ) : filtered.length === 0 ? (
              <tr>
                <td colSpan={9} className="muted">
                  {loading ? <span role="status">Loading…</span> : 'No personal access tokens match your filter.'}
                </td>
              </tr>
            ) : (
              filtered.map((token) => (
                <tr key={token.id}>
                  <td>
                    <div>{token.username}</div>
                    {!token.user_active && <Tag tone="neutral">Inactive</Tag>}
                  </td>
                  <td>{token.name}</td>
                  <td><code>{token.token_prefix}…</code></td>
                  <td>{token.access_mode === 'read' ? 'Read-only' : 'Read & write'}</td>
                  <td className="small-text">{token.scopes.join(', ')}</td>
                  <td className="small-text">{token.expires_at ? formatDate(token.expires_at) : '—'}</td>
                  <td className="small-text">
                    {token.last_used_at ? formatDate(token.last_used_at) : 'Never'}
                    {token.last_used_ip ? ` (${token.last_used_ip})` : ''}
                  </td>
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
                        aria-label={`Revoke ${token.username}'s token ${token.name}`}
                        onClick={() => void handleRevoke(token)}
                      >
                        Revoke
                      </BusyButton>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
