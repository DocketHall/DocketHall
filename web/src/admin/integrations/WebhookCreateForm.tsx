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
import RequiredMark from '../../core/RequiredMark.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { WebhookEvent } from './types.js';

interface WebhookCreateFormProps {
  createWebhook: (e: React.FormEvent) => void;
  createError: unknown;
  name: string;
  setName: (value: string) => void;
  targetUrl: string;
  setTargetUrl: (value: string) => void;
  secret: string;
  setSecret: (value: string) => void;
  selectedEvents: string[];
  toggleEvent: (key: string) => void;
  eventsCatalog: WebhookEvent[];
  saving: boolean;
}

export default function WebhookCreateForm({
  createWebhook,
  createError,
  name,
  setName,
  targetUrl,
  setTargetUrl,
  secret,
  setSecret,
  selectedEvents,
  toggleEvent,
  eventsCatalog,
  saving,
}: WebhookCreateFormProps) {
  return (
    <form onSubmit={createWebhook} className="single-column column-narrow">
      <FormError error={createError} fields={{ name: 'webhook-name', target_url: 'webhook-url', secret: 'webhook-secret' }} />
      <div className="card-grid">
        <div>
          <label htmlFor="webhook-name" className="muted hint-label">Endpoint Name<RequiredMark /></label>
          <input id="webhook-name" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Accounting / Zapier Sync" />
        </div>
        <div>
          <label htmlFor="webhook-url" className="muted hint-label">Target URL<RequiredMark /></label>
          <input id="webhook-url" required type="url" value={targetUrl} onChange={(e) => setTargetUrl(e.target.value)} placeholder="https://hooks.example.com/dockethall" />
        </div>
      </div>
      <div>
        <label htmlFor="webhook-secret" className="muted hint-label">Signing Secret (optional, auto-generated if blank)</label>
        <input id="webhook-secret" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="whsec_…" />
      </div>
      <div>
        <div className="muted small-text gap-below-sm flush-top">Subscribed Events</div>
        <div className="cluster-tight">
          <label className="check-option strong">
            <input type="checkbox" checked={selectedEvents.includes('*')} onChange={() => toggleEvent('*')} />
            All Events (*)
          </label>
          {eventsCatalog.map((ev) => (
            <label key={ev.key} className="check-option">
              <input
                type="checkbox"
                checked={selectedEvents.includes('*') || selectedEvents.includes(ev.key)}
                disabled={selectedEvents.includes('*')}
                onChange={() => toggleEvent(ev.key)}
              />
              {ev.label} (<code>{ev.key}</code>)
            </label>
          ))}
        </div>
      </div>
      <div>
        <BusyButton type="submit" className="btn sm primary" busy={saving}>
          {saving ? 'Adding…' : 'Add Outbound Webhook'}
        </BusyButton>
      </div>
    </form>
  );
}
