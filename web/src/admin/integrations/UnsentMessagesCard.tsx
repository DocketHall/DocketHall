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

import React, { useCallback, useRef, useState } from 'react';
import Tag from '../../core/Tag.jsx';
import DataTable from '../../core/DataTable.jsx';
import { api, formatDate } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import { useLoad } from '../../core/useLoad.js';
import LoadError from '../../core/LoadError.jsx';
import type { Outbox, OutboxMessage } from './types.js';
import type { OutboxOut } from '../../core/apiTypes/index.js';

const KINDS = { email: 'Email', sms: 'Text message', webhook: 'Webhook' };

/** Email, text and webhook messages that could not be sent, with a way to try again. */
export default function UnsentMessagesCard() {
  const showToast = useToast();
  const heading = useRef<HTMLHeadingElement>(null);
  const [data, setData] = useState<Partial<Outbox>>({});
  const [retrying, setRetrying] = useState<number | null>(null);
  const messages = data.messages || [];

  const fetchMessages = useCallback(async () => {
    setData((await api<OutboxOut>('/api/integrations/outbox')) || {});
  }, []);
  const { loading, loadError, reload: load } = useLoad(fetchMessages, 'Failed to load unsent messages');

  async function retry(message: OutboxMessage) {
    setRetrying(message.id);
    try {
      await api(`/api/integrations/outbox/${message.id}/retry`, { method: 'POST' });
      showToast('The message will be sent again.', 'ok');
      await load();
      // The row and its button are gone, so focus moves to the list's heading.
      heading.current?.focus();
    } catch (err) {
      showToast((err as Error).message || 'Could not retry the message', 'error');
    } finally {
      setRetrying(null);
    }
  }

  return (
    <div className="card">
      <div className="between gap-below">
        <h2 ref={heading} tabIndex={-1} className="flush">Unsent Messages ({messages.length})</h2>
        {messages.length > 0 && (
          <BusyButton type="button" className="btn sm" aria-label="Refresh unsent messages" onClick={load} busy={loading}>Refresh</BusyButton>
        )}
      </div>
      <p className="muted">
        Failed email, text and webhook messages are retried automatically, then listed as failed. {data.waiting || 0} waiting to be sent.
      </p>
      {loadError ? (
        <LoadError message={loadError} onRetry={load} />
      ) : !messages.length ? (
        <div className="empty-state">No messages have failed.</div>
      ) : (
        <div role="region" aria-label="Unsent Messages" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Unsent Messages" className="table">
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
                  <td className="nowrap small-text">{formatDate(m.created_at)}</td>
                  <td className="small-text">{KINDS[m.kind] || m.kind}: {m.subject}</td>
                  <td className="small-text wrap-anywhere">{m.recipient}</td>
                  <td className="small-text">{m.last_error}</td>
                  <td>
                    <Tag tone={m.status === 'failed' ? 'danger' : 'ok'}>
                      {m.status === 'failed' ? 'Failed' : `Retrying (attempt ${m.attempts})`}
                    </Tag>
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
