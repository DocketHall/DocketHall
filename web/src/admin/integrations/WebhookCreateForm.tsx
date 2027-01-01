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
import { useWatch } from 'react-hook-form';
import { api } from '../../core/api.js';
import RequiredMark from '../../core/RequiredMark.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { refresh } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import type { WebhookEvent } from './types.js';
import type { StaffWebhookOut } from '../../core/apiTypes/index.js';

const BLANK = { name: '', target_url: '', secret: '', events: ['*'] };

/** Everything, or only the events that are ticked. */
function toggled(events: string[], key: string) {
  if (key === '*') return events.includes('*') ? [] : ['*'];
  const base = events.filter((k) => k !== '*');
  return base.includes(key) ? base.filter((k) => k !== key) : [...base, key];
}

export default function WebhookCreateForm({ eventsCatalog }: { eventsCatalog: WebhookEvent[] }) {
  const showToast = useToast();
  const [createdSecret, setCreatedSecret] = useState('');
  const form = useAppForm({
    values: BLANK,
    blankAfter: true,
    send: ({ name, target_url, secret, events }) => {
      setCreatedSecret('');
      return api<StaffWebhookOut>('/api/integrations/webhooks', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(), target_url: target_url.trim(), secret: secret.trim(), events: events.length ? events : ['*'], enabled: true,
        }),
      });
    },
    done: async (res) => {
      if (res.signing_secret) setCreatedSecret(res.signing_secret);
      showToast(`Webhook "${res.name}" created`, 'ok');
      await refresh('/api/integrations/webhooks');
    },
  });
  const events = useWatch({ control: form.control, name: 'events' });
  const all = events.includes('*');
  const toggle = (key: string) => form.set('events', toggled(events, key));

  return (
    <>
      {createdSecret && (
        <div
          role="alert"
          className="box-success box-pad small-text text-success gap-below"
        >
          <strong>Signing Secret (copy now):</strong>{' '}
          <code className="adm-select-all">{createdSecret}</code>
        </div>
      )}

      <Form of={form} className="single-column column-narrow">
        <div className="card-grid">
          <div>
            <label htmlFor="webhook-name" className="muted hint-label">Endpoint Name<RequiredMark /></label>
            <input id="webhook-name" required placeholder="e.g. Accounting / Zapier Sync" {...form.register('name')} />
          </div>
          <div>
            <label htmlFor="webhook-url" className="muted hint-label">Target URL<RequiredMark /></label>
            <input id="webhook-url" required type="url" placeholder="https://hooks.example.com/dockethall" {...form.register('target_url')} />
          </div>
        </div>
        <div>
          <label htmlFor="webhook-secret" className="muted hint-label">Signing Secret (optional, auto-generated if blank)</label>
          <input id="webhook-secret" placeholder="whsec_…" {...form.register('secret')} />
        </div>
        <div>
          <div className="muted small-text gap-below-sm flush-top">Subscribed Events</div>
          <div className="cluster-tight">
            <label className="check-option strong">
              <input type="checkbox" checked={all} onChange={() => toggle('*')} />
              All Events (*)
            </label>
            {eventsCatalog.map((ev) => (
              <label key={ev.key} className="check-option">
                <input type="checkbox" checked={all || events.includes(ev.key)} disabled={all} onChange={() => toggle(ev.key)} />
                {ev.label} (<code>{ev.key}</code>)
              </label>
            ))}
          </div>
        </div>
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={form.busy}>
            {form.busy ? 'Adding…' : 'Add Outbound Webhook'}
          </BusyButton>
        </div>
      </Form>
    </>
  );
}
