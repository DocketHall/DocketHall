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
import { confirmAction } from './ConfirmDialog.jsx';
import DataTable from './DataTable.jsx';
import { api, formatDate } from './api.js';
import { useToast } from './toast.jsx';
import BusyButton from './BusyButton.jsx';
import FormError from './FormError.jsx';

export default function WebhooksTab() {
  const showToast = useToast();
  const [eventsCatalog, setEventsCatalog] = useState([]);
  const [webhooks, setWebhooks] = useState([]);
  const [deliveries, setDeliveries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');

  const [name, setName] = useState('');
  const [targetUrl, setTargetUrl] = useState('');
  const [secret, setSecret] = useState('');
  const [selectedEvents, setSelectedEvents] = useState(['*']);
  const [saving, setSaving] = useState(false);
  const [createdSecret, setCreatedSecret] = useState('');
  const [testingId, setTestingId] = useState(null);

  const loadWebhooks = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api('/api/integrations/webhooks');
      setEventsCatalog(res.events || []);
      setWebhooks(res.webhooks || []);
      setDeliveries(res.recent_deliveries || []);
      setLoadError('');
    } catch (err) {
      setLoadError(err.message || 'Failed to load webhooks');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWebhooks();
  }, [loadWebhooks]);

  function toggleEvent(key) {
    if (key === '*') {
      setSelectedEvents((prev) => (prev.includes('*') ? [] : ['*']));
      return;
    }
    setSelectedEvents((prev) => {
      const base = prev.filter((k) => k !== '*');
      return base.includes(key) ? base.filter((k) => k !== key) : [...base, key];
    });
  }

  const [createError, setCreateError] = useState(null);
  async function createWebhook(e) {
    e.preventDefault();
    setCreateError(null);
    setSaving(true);
    setCreatedSecret('');
    try {
      const res = await api('/api/integrations/webhooks', {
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

  async function toggleEnabled(hook) {
    try {
      await api(`/api/integrations/webhooks/${hook.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ enabled: !hook.enabled }),
      });
      await loadWebhooks();
    } catch (err) {
      showToast(err.message || 'Failed to update webhook', 'error');
    }
  }

  async function testHook(hook) {
    setTestingId(hook.id);
    try {
      const res = await api(`/api/integrations/webhooks/${hook.id}/test`, {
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
      showToast(err.message || 'Test delivery failed', 'error');
    } finally {
      setTestingId(null);
    }
  }

  async function deleteHook(hook) {
    if (!(await confirmAction(`Delete webhook "${hook.name}"?`))) return;
    try {
      await api(`/api/integrations/webhooks/${hook.id}`, { method: 'DELETE' });
      showToast('Webhook deleted', 'ok');
      await loadWebhooks();
    } catch (err) {
      showToast(err.message || 'Delete failed', 'error');
    }
  }

  return (
    <div style={{ display: 'grid', gap: '1rem' }}>
      <div className="card">
        <h2 style={{ marginTop: 0 }}>Outbound Webhooks &amp; Integration Hub</h2>
        <p className="muted" style={{ fontSize: '.88rem' }}>
          Send signed JSON event payloads (<code>X-DocketHall-Signature: sha256=…</code>) to Zapier, n8n, GIS, accounting, or custom endpoints whenever municipal events occur.
        </p>
        <p className="muted" style={{ fontSize: '.88rem' }}>
          Receivers should check <code>X-DocketHall-Signature-V2: t=…,v1=…</code>. It is the HMAC-SHA256 of <code>timestamp.body</code> with your signing secret. Refuse a request whose <code>t</code> is more than five minutes old. The older <code>X-DocketHall-Signature</code> header has no time in it, so it cannot show that a request is being repeated. It is still sent for receivers already set up to use it.
        </p>

        {createdSecret && (
          <div
            role="alert"
            style={{
              marginBottom: '.85rem',
              padding: '.65rem .85rem',
              borderRadius: '8px',
              border: '1px solid #16a34a',
              background: '#f0fdf4',
              color: '#166534',
              fontSize: '.88rem',
            }}
          >
            <strong>Signing Secret (copy now):</strong>{' '}
            <code style={{ userSelect: 'all' }}>{createdSecret}</code>
          </div>
        )}

        <form onSubmit={createWebhook} style={{ display: 'grid', gap: '.65rem', maxWidth: 680 }}>
          <FormError error={createError} fields={{ name: 'webhook-name', target_url: 'webhook-url', secret: 'webhook-secret' }} />
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '.6rem' }}>
            <div>
              <label htmlFor="webhook-name" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Endpoint Name *</label>
              <input id="webhook-name" required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Accounting / Zapier Sync" />
            </div>
            <div>
              <label htmlFor="webhook-url" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Target URL *</label>
              <input id="webhook-url" required type="url" value={targetUrl} onChange={(e) => setTargetUrl(e.target.value)} placeholder="https://hooks.example.com/dockethall" />
            </div>
          </div>
          <div>
            <label htmlFor="webhook-secret" className="muted" style={{ fontSize: '.8rem', display: 'block' }}>Signing Secret (optional, auto-generated if blank)</label>
            <input id="webhook-secret" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder="whsec_…" />
          </div>
          <div>
            <div className="muted" style={{ fontSize: '.8rem', marginBottom: '.35rem' }}>Subscribed Events</div>
            <div style={{ display: 'flex', gap: '.65rem', flexWrap: 'wrap' }}>
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', fontSize: '.84rem', fontWeight: 600 }}>
                <input type="checkbox" checked={selectedEvents.includes('*')} onChange={() => toggleEvent('*')} />
                All Events (*)
              </label>
              {eventsCatalog.map((ev) => (
                <label key={ev.key} style={{ display: 'inline-flex', alignItems: 'center', gap: '.3rem', fontSize: '.82rem' }}>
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
      </div>

      <div className="card">
        <div className="between" style={{ marginBottom: '.65rem' }}>
          <h2 style={{ margin: 0 }}>Configured Endpoints ({webhooks.length})</h2>
          <BusyButton type="button" className="btn sm" onClick={loadWebhooks} busy={loading}>Refresh</BusyButton>
        </div>
        {loadError ? (
          <div className="error-msg" role="alert">
            {loadError} <button type="button" className="btn sm" onClick={loadWebhooks}>Try again</button>
          </div>
        ) : !webhooks.length ? (
          <div className="empty-state">No outbound webhooks configured yet.</div>
        ) : (
          <div role="region" aria-label="Configured Endpoints" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Configured Endpoints" className="table" style={{ width: '100%' }}>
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
                      <div className="muted" style={{ fontFamily: 'monospace', fontSize: '.78rem', wordBreak: 'break-all' }}>
                        {h.target_url}
                      </div>
                    </td>
                    <td style={{ fontSize: '.8rem' }}>{(h.events || []).join(', ')}</td>
                    <td style={{ fontFamily: 'monospace', fontSize: '.78rem' }}>{h.secret_preview || '—'}</td>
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
                    <td style={{ whiteSpace: 'nowrap' }}>
                      <div style={{ display: 'flex', gap: '.35rem' }}>
                        <BusyButton
                          type="button"
                          className="btn sm"
                          aria-label={testingId === h.id ? `Testing webhook ${h.name || h.target_url}` : `Send Test for webhook ${h.name || h.target_url}`}
                          busy={testingId === h.id}
                          onClick={() => testHook(h)}
                        >
                          {testingId === h.id ? 'Testing…' : 'Send Test'}
                        </BusyButton>
                        <button type="button" className="btn sm danger" aria-label={`Delete webhook ${h.name || h.url}`} onClick={() => deleteHook(h)}>Delete</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>

      <div className="card">
        <h2 style={{ marginTop: 0 }}>Recent Deliveries ({deliveries.length})</h2>
        {!deliveries.length ? (
          <div className="empty-state">No webhook deliveries recorded yet.</div>
        ) : (
          <div role="region" aria-label="Recent Deliveries" tabIndex={0} style={{ overflowX: 'auto' }}>
            <DataTable aria-label="Recent Deliveries" className="table" style={{ width: '100%' }}>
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
                    <td style={{ whiteSpace: 'nowrap', fontSize: '.8rem' }}>{formatDate(d.delivered_at)}</td>
                    <td style={{ fontSize: '.84rem' }}>{d.webhook_name}</td>
                    <td style={{ fontFamily: 'monospace', fontSize: '.8rem' }}>{d.event_type}</td>
                    <td style={{ fontSize: '.82rem' }}>
                      <span className={`badge ${d.success ? 'active' : 'disabled'}`}>
                        {d.success ? `OK (${d.status_code})` : (d.error_message || `HTTP ${d.status_code || '?'}`)}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </DataTable>
          </div>
        )}
      </div>
    </div>
  );
}
