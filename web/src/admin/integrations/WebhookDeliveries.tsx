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
import Tag from '../../core/Tag.jsx';
import DataTable from '../../core/DataTable.jsx';
import { formatDate } from '../../core/api.js';
import type { WebhookDelivery } from './types.js';

export default function WebhookDeliveries({ deliveries }: { deliveries: WebhookDelivery[] }) {
  return (
    <div className="card">
      <h2>Recent Deliveries ({deliveries.length})</h2>
      {!deliveries.length ? (
        <div className="empty-state">No webhook deliveries recorded yet.</div>
      ) : (
        <div role="region" aria-label="Recent Deliveries" tabIndex={0} className="scroll-x">
          <DataTable aria-label="Recent Deliveries" className="table">
            <thead>
              <tr>
                <th scope="col">Time</th>
                <th scope="col">Endpoint</th>
                <th scope="col">Event</th>
                <th scope="col">Result</th>
              </tr>
            </thead>
            <tbody>
              {deliveries.map((d) => (
                <tr key={d.id}>
                  <td className="nowrap small-text">{formatDate(d.delivered_at)}</td>
                  <td className="small-text">{d.webhook_name}</td>
                  <td className="code-text small-text">{d.event_type}</td>
                  <td className="small-text">
                    <Tag tone={d.success ? 'ok' : 'danger'}>
                      {d.success ? `OK (${d.status_code})` : (d.error_message || `HTTP ${d.status_code || '?'}`)}
                    </Tag>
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
