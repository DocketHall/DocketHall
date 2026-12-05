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


import React, { useEffect, useState } from 'react';
import { api } from './api.js';

export function BulletinComposer({ topics, showToast }) {
  const [topic, setTopic] = useState('all');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [linkPath, setLinkPath] = useState('');
  const [sending, setSending] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

  const handleSend = async (e) => {
    e.preventDefault();
    if (!subject.trim() || !body.trim()) return;
    if (!window.confirm('Send this email bulletin to all active subscribers in the selected group?')) return;
    setSending(true);
    setMsg({ text: '', isError: false });
    try {
      const res = await api('/api/subscriptions/bulletin', {
        method: 'POST',
        body: JSON.stringify({
          topic,
          subject: subject.trim(),
          body: body.trim(),
          link_path: linkPath.trim(),
        }),
      });
      const ok = `Bulletin queued for ${res.recipient_count} subscriber(s).`;
      setMsg({ text: ok, isError: false });
      showToast(ok, 'ok');
      setSubject('');
      setBody('');
      setLinkPath('');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setSending(false);
    }
  };

  return (
    <details className="subtle-box mb-lg">
      <summary className="font-semibold text-sm" style={{ cursor: 'pointer', color: '#1e293b' }}>
        Send Email Bulletin / Newsletter to Subscribers
      </summary>
      <form onSubmit={handleSend} className="grid-gap-sm mt-md">
        <div className="row">
          <div className="field" style={{ flex: 1, minWidth: 180 }}>
            <label htmlFor="bul-topic">Audience</label>
            <select id="bul-topic" value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="all">All Active Subscribers</option>
              {topics.map((t) => (
                <option key={t.id} value={t.id}>{t.label}</option>
              ))}
            </select>
          </div>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="bul-subj">Subject *</label>
            <input id="bul-subj" required placeholder="e.g. November City Newsletter & Snow Plow Reminder" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="bul-body">Message *</label>
          <textarea id="bul-body" rows={4} required placeholder="Write your city update or announcement..." value={body} onChange={(e) => setBody(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="bul-link">Optional Link URL or Path (e.g. /#notices or https://...)</label>
          <input id="bul-link" placeholder="/#notices" value={linkPath} onChange={(e) => setLinkPath(e.target.value)} />
        </div>
        <div>
          <button type="submit" className="btn sm primary" disabled={sending}>
            {sending ? 'Sending…' : 'Send Email Bulletin'}
          </button>
        </div>
        {msg.text && <div className={msg.isError ? 'error-msg' : 'ok-msg'} role="status">{msg.text}</div>}
      </form>
    </details>
  );
}

export function StripePaymentsCard({ showToast }) {
  const [cfg, setCfg] = useState(null);
  const [secretKey, setSecretKey] = useState('');
  const [pubKey, setPubKey] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [currency, setCurrency] = useState('usd');
  const [enabled, setEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState({ text: '', isError: false });

  useEffect(() => {
    api('/api/payments/admin/stripe')
      .then((d) => {
        setCfg(d);
        setPubKey(d.publishable_key || '');
        setCurrency(d.currency || 'usd');
        setEnabled(d.has_secret_key ? Boolean(d.enabled) : true);
      })
      .catch(() => {});
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMsg({ text: '', isError: false });
    try {
      const payload = {
        publishable_key: pubKey.trim(),
        currency: currency.trim() || 'usd',
        enabled,
        validate_key: true,
      };
      if (secretKey.trim()) payload.secret_key = secretKey.trim();
      if (webhookSecret.trim()) payload.webhook_secret = webhookSecret.trim();
      const updated = await api('/api/payments/admin/stripe', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setSecretKey('');
      setWebhookSecret('');
      const okText = updated.last_status || 'Stripe settings saved';
      setMsg({ text: okText, isError: false });
      showToast(okText, 'ok');
    } catch (err) {
      setMsg({ text: err.message, isError: true });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card">
      <div className="between" style={{ marginBottom: '.6rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Online Payments (Stripe Checkout)</h2>
          <p className="muted" style={{ margin: '.2rem 0 0', fontSize: '.88rem' }}>
            Allow applicants and residents to pay permit fees and hall rental fees online via Stripe.
          </p>
        </div>
        {cfg && (
          <span className={`badge ${cfg.enabled && cfg.has_secret_key ? 'active' : 'disabled'}`}>
            {cfg.enabled && cfg.has_secret_key ? 'Enabled' : 'Not Configured'}
          </span>
        )}
      </div>

      {cfg?.last_status && (
        <div className="muted" style={{ fontSize: '.82rem', marginBottom: '.65rem' }}>
          Status: {cfg.last_status}{cfg.secret_key_masked ? ` · Key: ${cfg.secret_key_masked}` : ''}
        </div>
      )}

      <form onSubmit={handleSave} style={{ display: 'grid', gap: '.7rem' }}>
        <div className="row">
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="stripe-sk">
              {cfg?.has_secret_key ? 'Replace Stripe Secret Key (leave blank to keep current)' : 'Stripe Secret Key (sk_test_... or sk_live_...)'}
            </label>
            <input
              id="stripe-sk"
              type="password"
              autoComplete="off"
              placeholder={cfg?.has_secret_key ? 'Enter new secret key to replace…' : 'sk_test_... or sk_live_...'}
              value={secretKey}
              onChange={(e) => setSecretKey(e.target.value)}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 160 }}>
            <label htmlFor="stripe-cur">Currency</label>
            <select id="stripe-cur" value={currency} onChange={(e) => setCurrency(e.target.value)}>
              <option value="usd">USD ($)</option>
              <option value="cad">CAD ($)</option>
            </select>
          </div>
        </div>

        <div className="row">
          <div className="field" style={{ flex: 1, minWidth: 220 }}>
            <label htmlFor="stripe-wh">
              {cfg?.has_webhook_secret ? 'Replace Webhook Secret (whsec_..., optional)' : 'Webhook Signing Secret (whsec_..., optional)'}
            </label>
            <input
              id="stripe-wh"
              type="password"
              autoComplete="off"
              placeholder={cfg?.has_webhook_secret ? 'Saved (enter to replace)' : 'whsec_...'}
              value={webhookSecret}
              onChange={(e) => setWebhookSecret(e.target.value)}
            />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 220 }}>
            <label>Webhook Endpoint URL (for Stripe Dashboard)</label>
            <input readOnly value={`${window.location.origin}/api/payments/webhook`} />
          </div>
        </div>

        <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', fontSize: '.9rem', cursor: 'pointer' }}>
          <input
            type="checkbox"
            style={{ width: 'auto', flexShrink: 0 }}
            checked={enabled}
            onChange={(e) => setEnabled(e.target.checked)}
          />
          <span>Enable Stripe online payments for Permits and Facility Rentals</span>
        </label>

        <div>
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? 'Validating…' : 'Save & Validate Stripe'}
          </button>
        </div>
        {msg.text && (
          <div className={msg.isError ? 'error-msg' : 'ok-msg'} role="status">{msg.text}</div>
        )}
      </form>
    </div>
  );
}
