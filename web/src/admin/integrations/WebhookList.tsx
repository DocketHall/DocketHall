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

import React from 'react';
import DataTable from '../../core/DataTable.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import RowActions from '../../core/RowActions.jsx';
import LoadError from '../../core/LoadError.jsx';
import type { Webhook } from './types.js';

interface WebhookListProps {
  webhooks: Webhook[];
  loadWebhooks: () => void;
  loading: boolean;
  loadError: string;
  toggleEnabled: (hook: Webhook) => void;
  testingId: number | null;
  testHook: (hook: Webhook) => void;
  deleteHook: (hook: Webhook) => void;
}

export default function WebhookList({
  webhooks,
  loadWebhooks,
  loading,
  loadError,
  toggleEnabled,
  testingId,
  testHook,
  deleteHook,
}: WebhookListProps) {
  return (
    <div className="card">
      <div className="between gap-below">
        <h2 className="flush">Configured Endpoints ({webhooks.length})</h2>
        <BusyButton type="button" className="btn sm" onClick={loadWebhooks} busy={loading}>Refresh</BusyButton>
      </div>
      {loadError ? (
        <LoadError message={loadError} onRetry={loadWebhooks} />
      ) : !webhooks.length ? (
        <div className="empty-state">No outbound webhooks configured yet.</div>
      ) : (
        <div role="region" aria-label="Configured Endpoints" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Configured Endpoints" className="table">
            <thead>
              <tr>
                <th scope="col">Name &amp; URL</th>
                <th scope="col">Events</th>
                <th scope="col">Secret</th>
                <th scope="col">Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {webhooks.map((h) => (
                <tr key={h.id}>
                  <td>
                    <strong>{h.name}</strong>
                    <div className="muted small-text code-text wrap-anywhere">
                      {h.target_url}
                    </div>
                  </td>
                  <td className="small-text">{(h.events || []).join(', ')}</td>
                  <td className="code-text small-text">{h.secret_preview || '—'}</td>
                  <td>
                    <button
                      type="button"
                      className={`btn sm${h.enabled ? ' primary' : ''}`}
                      aria-pressed={Boolean(h.enabled)}
                      aria-label={h.enabled ? `Enabled webhook ${h.name || h.target_url}, click to disable` : `Disabled webhook ${h.name || h.target_url}, click to enable`}
                      onClick={() => toggleEnabled(h)}
                    >
                      {h.enabled ? 'Enabled' : 'Disabled'}
                    </button>
                  </td>
                  <td className="nowrap">
                    <RowActions label={`More actions for webhook ${h.name || h.target_url}`}>
                      <BusyButton
                        type="button"
                        className="btn sm"
                        aria-label={testingId === h.id ? `Testing webhook ${h.name || h.target_url}` : `Send Test for webhook ${h.name || h.target_url}`}
                        busy={testingId === h.id}
                        onClick={() => testHook(h)}
                      >
                        {testingId === h.id ? 'Testing…' : 'Send Test'}
                      </BusyButton>
                      <button type="button" className="btn sm danger" aria-label={`Delete webhook ${h.name || h.target_url}`} onClick={() => deleteHook(h)}>Delete</button>
                    </RowActions>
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
