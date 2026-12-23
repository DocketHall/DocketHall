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

import React, { useCallback, useEffect, useRef, useState } from 'react';
import DataTable from './DataTable.jsx';
import { api, formatDate } from './api.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';

const KINDS = { email: 'Email', sms: 'Text message', webhook: 'Webhook' };

/** Email, text and webhook messages that could not be sent, with a way to try again. */
export default function UnsentMessagesCard() {
  const showToast = useToast();
  const heading = useRef(null);
  const [data, setData] = useState(/** @type {{ messages?: any[], waiting?: number, [key: string]: any }} */ ({}));
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [retrying, setRetrying] = useState(null);
  const messages = data.messages || [];

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData((await api('/api/integrations/outbox')) || {});
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'Failed to load unsent messages');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function retry(message) {
    setRetrying(message.id);
    try {
      await api(`/api/integrations/outbox/${message.id}/retry`, { method: 'POST' });
      showToast('The message will be sent again.', 'success');
      await load();
      // The row and its button are gone, so focus moves to the list's heading.
      heading.current?.focus();
    } catch (err) {
      showToast(err.message || 'Could not retry the message', 'error');
    } finally {
      setRetrying(null);
    }
  }

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.65rem' }}>
        <h2 ref={heading} tabIndex={-1} style={{ margin: 0 }}>Unsent Messages ({messages.length})</h2>
        {messages.length > 0 && (
          <BusyButton type="button" className="btn sm" aria-label="Refresh unsent messages" onClick={load} busy={loading}>Refresh</BusyButton>
        )}
      </div>
      <p className="muted">
        Failed email, text and webhook messages are retried automatically, then listed as failed. {data.waiting || 0} waiting to be sent.
      </p>
      {loadError ? (
        <div className="error-msg" role="alert">
          {loadError} <button type="button" className="btn sm" onClick={load}>Try again</button>
        </div>
      ) : !messages.length ? (
        <div className="empty-state">No messages have failed.</div>
      ) : (
        <div role="region" aria-label="Unsent Messages" tabIndex={0} style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Unsent Messages" className="table" style={{ width: '100%' }}>
            <thead>
              <tr>
                <th scope="col">Created</th>
                <th scope="col">Message</th>
                <th scope="col">To</th>
                <th scope="col">Problem</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {messages.map((m) => (
                <tr key={m.id}>
                  <td style={{ whiteSpace: 'nowrap', fontSize: '.8rem' }}>{formatDate(m.created_at)}</td>
                  <td style={{ fontSize: '.84rem' }}>{KINDS[m.kind] || m.kind}: {m.subject}</td>
                  <td style={{ fontSize: '.84rem', wordBreak: 'break-all' }}>{m.recipient}</td>
                  <td style={{ fontSize: '.82rem' }}>{m.last_error}</td>
                  <td>
                    <span className={`badge ${m.status === 'failed' ? 'disabled' : 'active'}`}>
                      {m.status === 'failed' ? 'Failed' : `Retrying (attempt ${m.attempts})`}
                    </span>
                  </td>
                  <td>
                    {m.can_retry ? (
                      <BusyButton
                        type="button"
                        className="btn sm"
                        aria-label={`Retry ${m.subject} to ${m.recipient}`}
                        busy={retrying === m.id}
                        onClick={() => retry(m)}
                      >
                        Retry
                      </BusyButton>
                    ) : '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
        </div>
      )}
    </div>
  );
}
