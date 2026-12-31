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

import React, { useCallback, useState } from 'react';
import { confirmAction } from '../../core/ConfirmDialog.jsx';
import { api } from '../../core/api.js';
import { useToast } from '../../core/toast.jsx';
import { useLoad } from '../../core/useLoad.js';
import WebhookCreateForm from './WebhookCreateForm.jsx';
import WebhookList from './WebhookList.jsx';
import WebhookDeliveries from './WebhookDeliveries.jsx';
import type { Webhook, WebhookDelivery, WebhookEvent } from './types.js';
import type { RecentDeliveryOut, StaffWebhookOut, WebhookOverviewOut } from '../../core/apiTypes/index.js';

export default function WebhooksTab() {
  const showToast = useToast();
  const [eventsCatalog, setEventsCatalog] = useState<WebhookEvent[]>([]);
  const [webhooks, setWebhooks] = useState<Webhook[]>([]);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);

  const [name, setName] = useState('');
  const [targetUrl, setTargetUrl] = useState('');
  const [secret, setSecret] = useState('');
  const [selectedEvents, setSelectedEvents] = useState(['*']);
  const [saving, setSaving] = useState(false);
  const [createdSecret, setCreatedSecret] = useState('');
  const [testingId, setTestingId] = useState<number | null>(null);

  const fetchWebhooks = useCallback(async () => {
    const res = await api<WebhookOverviewOut>('/api/integrations/webhooks');
    setEventsCatalog(res.events || []);
    setWebhooks(res.webhooks || []);
    setDeliveries(res.recent_deliveries || []);
  }, []);
  const { loading, loadError, reload: loadWebhooks } = useLoad(fetchWebhooks, 'Failed to load webhooks');

  function toggleEvent(key: string) {
    if (key === '*') {
      setSelectedEvents((prev) => (prev.includes('*') ? [] : ['*']));
      return;
    }
    setSelectedEvents((prev) => {
      const base = prev.filter((k) => k !== '*');
      return base.includes(key) ? base.filter((k) => k !== key) : [...base, key];
    });
  }

  const [createError, setCreateError] = useState<unknown>(null);
  async function createWebhook(e: React.FormEvent) {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    setCreatedSecret('');
    try {
      const res = await api<StaffWebhookOut>('/api/integrations/webhooks', {
        method: 'POST',
        body: JSON.stringify({
          name: name.trim(),
          target_url: targetUrl.trim(),
          secret: secret.trim(),
          events: selectedEvents.length ? selectedEvents : ['*'],
          enabled: true,
        }),
      });
      if (res.signing_secret) setCreatedSecret(res.signing_secret);
      showToast(`Webhook "${res.name}" created`, 'ok');
      setName('');
      setTargetUrl('');
      setSecret('');
      setSelectedEvents(['*']);
      await loadWebhooks();
    } catch (err) {
      setCreateError(err);
    } finally {
      setSaving(false);
    }
  }

  async function toggleEnabled(hook: Webhook) {
    try {
      await api(`/api/integrations/webhooks/${hook.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: !hook.enabled }),
      });
      await loadWebhooks();
    } catch (err) {
      showToast((err as Error).message || 'Failed to update webhook', 'error');
    }
  }

  async function testHook(hook: Webhook) {
    setTestingId(hook.id);
    try {
      const res = await api<RecentDeliveryOut>(`/api/integrations/webhooks/${hook.id}/test`, {
        method: 'POST',
        body: JSON.stringify({}),
      });
      showToast(
        res.success
          ? `Test delivery succeeded (HTTP ${res.status_code})`
          : `Test delivery failed (${res.error_message || `HTTP ${res.status_code}`})`,
        res.success ? 'ok' : 'error'
      );
      await loadWebhooks();
    } catch (err) {
      showToast((err as Error).message || 'Test delivery failed', 'error');
    } finally {
      setTestingId(null);
    }
  }

  async function deleteHook(hook: Webhook) {
    if (!(await confirmAction({ title: `Delete webhook "${hook.name}"?`, message: 'This cannot be undone.', confirmLabel: 'Delete', danger: true }))) return;
    try {
      await api(`/api/integrations/webhooks/${hook.id}`, { method: 'DELETE' });
      showToast('Webhook deleted', 'ok');
      await loadWebhooks();
    } catch (err) {
      showToast((err as Error).message || 'Delete failed', 'error');
    }
  }

  return (
    <div className="stack-lg">
      <div className="card">
        <h2>Outbound Webhooks &amp; Integration Hub</h2>
        <p className="muted">
          Send signed JSON event payloads (<code>X-DocketHall-Signature: sha256=…</code>) to Zapier, n8n, GIS, accounting, or custom endpoints whenever municipal events occur.
        </p>
        <p className="muted">
          Receivers should check <code>X-DocketHall-Signature-V2: t=…,v1=…</code>. It is the HMAC-SHA256 of <code>timestamp.body</code> with your signing secret. Refuse a request whose <code>t</code> is more than five minutes old. The older <code>X-DocketHall-Signature</code> header has no time in it, so it cannot show that a request is being repeated. It is still sent for receivers already set up to use it.
        </p>

        {createdSecret && (
          <div
            role="alert"
            className="box-success box-pad small-text text-success gap-below"
          >
            <strong>Signing Secret (copy now):</strong>{' '}
            <code className="adm-select-all">{createdSecret}</code>
          </div>
        )}

        <WebhookCreateForm
          createWebhook={createWebhook}
          createError={createError}
          name={name}
          setName={setName}
          targetUrl={targetUrl}
          setTargetUrl={setTargetUrl}
          secret={secret}
          setSecret={setSecret}
          selectedEvents={selectedEvents}
          toggleEvent={toggleEvent}
          eventsCatalog={eventsCatalog}
          saving={saving}
        />
      </div>

      <WebhookList
        webhooks={webhooks}
        loadWebhooks={loadWebhooks}
        loading={loading}
        loadError={loadError}
        toggleEnabled={toggleEnabled}
        testingId={testingId}
        testHook={testHook}
        deleteHook={deleteHook}
      />

      <WebhookDeliveries deliveries={deliveries} />
    </div>
  );
}
