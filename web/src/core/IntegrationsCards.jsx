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
import { api } from './api.js';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';

export function BulletinComposer({ topics, showToast }) {
  const [topic, setTopic] = useState('all');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [linkPath, setLinkPath] = useState('');
  const [sending, setSending] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState(null);

  const handleSend = async (e) => {
    e.preventDefault();
    if (!subject.trim() || !body.trim()) return;
    if (!(await confirmAction('Send this email bulletin to all active subscribers in the selected group?'))) return;
    setSending(true);
    setMsg('');
    setError(null);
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
      setMsg(ok);
      showToast(ok, 'ok');
      setSubject('');
      setBody('');
      setLinkPath('');
    } catch (err) {
      setError(err);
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
        <FormError error={error} fields={{ topic: 'bul-topic', subject: 'bul-subj', body: 'bul-body', link_path: 'bul-link' }} />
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
            <label htmlFor="bul-subj">Subject<RequiredMark /></label>
            <input id="bul-subj" required placeholder="e.g. November City Newsletter & Snow Plow Reminder" value={subject} onChange={(e) => setSubject(e.target.value)} />
          </div>
        </div>
        <div className="field">
          <label htmlFor="bul-body">Message<RequiredMark /></label>
          <textarea id="bul-body" rows={4} required placeholder="Write your city update or announcement..." value={body} onChange={(e) => setBody(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="bul-link">Optional Link URL or Path (e.g. /#notices or https://...)</label>
          <input id="bul-link" placeholder="/#notices" value={linkPath} onChange={(e) => setLinkPath(e.target.value)} />
        </div>
        <div>
          <BusyButton type="submit" className="btn sm primary" busy={sending}>
            {sending ? 'Sending…' : 'Send Email Bulletin'}
          </BusyButton>
        </div>
        {msg && <div className="ok-msg" role="status">{msg}</div>}
      </form>
    </details>
  );
}

function LoadError({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
      The saved settings could not be loaded, so they cannot be changed yet. {message}{' '}
      <button type="button" className="btn sm" onClick={onRetry}>Try again</button>
    </div>
  );
}

export function StripePaymentsCard({ showToast }) {
  const [cfg, setCfg] = useState(null);
  const [secretKey, setSecretKey] = useState('');
  const [pubKey, setPubKey] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [currency, setCurrency] = useState('usd');
  const [extUrl, setExtUrl] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [error, setError] = useState(null);

  const [loadError, setLoadError] = useState('');

  const load = useCallback(() => {
    setLoadError('');
    api('/api/payments/admin/stripe')
      .then((d) => {
        setCfg(d);
        setPubKey(d.publishable_key || '');
        setCurrency(d.currency || 'usd');
        setExtUrl(d.external_payment_url || '');
        setEnabled(Boolean(d.has_secret_key && d.enabled));
      })
      .catch((err) => setLoadError(err.message || 'Request failed.'));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    setBusy(true);
    setMsg('');
    setError(null);
    try {
      const payload = {
        publishable_key: pubKey.trim(),
        currency: currency.trim() || 'usd',
        external_payment_url: extUrl.trim(),
        enabled,
        validate_key: Boolean(secretKey.trim()),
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
      setMsg(okText);
      showToast(okText, 'ok');
    } catch (err) {
      setError(err);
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

      <LoadError message={loadError} onRetry={load} />

      {cfg?.last_status && (
        <div className="muted" style={{ fontSize: '.82rem', marginBottom: '.65rem' }}>
          Status: {cfg.last_status}{cfg.secret_key_masked ? ` · Key: ${cfg.secret_key_masked}` : ''}
        </div>
      )}

      <form onSubmit={handleSave} style={{ display: 'grid', gap: '.7rem' }}>
        <FormError error={error} fields={{ secret_key: 'stripe-sk', currency: 'stripe-cur', webhook_secret: 'stripe-wh', external_payment_url: 'stripe-ext-url' }} />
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
              {cfg?.has_webhook_secret ? 'Replace Webhook Signing Secret (leave blank to keep current)' : 'Webhook Signing Secret (whsec_..., required for online payments)'}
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
            <label htmlFor="stripe-webhook-url">Webhook Endpoint URL (for Stripe Dashboard)</label>
            <input id="stripe-webhook-url" readOnly value={`${window.location.origin}/api/payments/webhook`} />
          </div>
        </div>

        <div className="field">
          <label htmlFor="stripe-ext-url">External Payment Portal URL (CPTeller / Hosted Checkout, optional)</label>
          <input
            id="stripe-ext-url"
            type="url"
            placeholder="https://secure.cpteller.com/terminal/portal/?op=..."
            value={extUrl}
            onChange={(e) => setExtUrl(e.target.value)}
          />
          <span className="muted" style={{ fontSize: '.78rem' }}>
            Used for permits, utility bills, citations, and reservations when Stripe Checkout is not enabled. CPTeller URLs are automatically pre-filled.
          </span>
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
          <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
            {busy ? 'Validating…' : 'Save & Validate Stripe'}
          </BusyButton>
        </div>
        {msg && <div className="ok-msg" role="status">{msg}</div>}
      </form>
    </div>
  );
}

const MAIL_API_URLS = {
  lob: 'https://api.lob.com/v1/letters',
  postgrid: 'https://api.postgrid.com/print-mail/v1/letters',
  custom_webhook: '',
};

// The server compares the same parts of the address before it reuses a saved key.
function mailDestination(vendor, url) {
  try {
    const u = new URL(url.trim() || MAIL_API_URLS[vendor]);
    return `${vendor} ${u.origin}`;
  } catch {
    return `${vendor} ${url.trim()}`;
  }
}

export function PrintMailCard({ showToast }) {
  const [cfg, setCfg] = useState(null);
  const [loadError, setLoadError] = useState('');
  const [webhookSecret, setWebhookSecret] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [vendor, setVendor] = useState('lob');
  const [apiUrl, setApiUrl] = useState('https://api.lob.com/v1/letters');
  const [apiKey, setApiKey] = useState('');
  const [fromName, setFromName] = useState('');
  const [fromLine1, setFromLine1] = useState('');
  const [fromCity, setFromCity] = useState('');
  const [fromState, setFromState] = useState('');
  const [fromZip, setFromZip] = useState('');
  const [placement, setPlacement] = useState('insert_blank_page');
  const [color, setColor] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);

  const showConfig = useCallback((d) => {
    setCfg(d);
    setEnabled(Boolean(d.enabled));
    setVendor(d.vendor || 'lob');
    setApiUrl(d.api_url || MAIL_API_URLS.lob);
    setFromName(d.from_name || '');
    setFromLine1(d.from_address_line1 || '');
    setFromCity(d.from_city || '');
    setFromState(d.from_state || '');
    setFromZip(d.from_zip || '');
    setPlacement(d.address_placement || 'insert_blank_page');
    setColor(Boolean(d.color));
    setApiKey('');
    setWebhookSecret('');
  }, []);

  const load = useCallback(() => {
    setLoadError('');
    api('/api/integrations/print-mail')
      .then(showConfig)
      .catch((err) => setLoadError(err.message || 'Request failed.'));
  }, [showConfig]);

  useEffect(() => { load(); }, [load]);

  const needsNewKey = Boolean(cfg?.has_api_key)
    && mailDestination(vendor, apiUrl) !== mailDestination(cfg.vendor || 'lob', cfg.api_url || '');

  const changeVendor = (next) => {
    setVendor(next);
    setApiUrl(cfg?.vendor === next && cfg.api_url ? cfg.api_url : MAIL_API_URLS[next]);
  };

  const removeConfig = async () => {
    if (!(await confirmAction({
      title: 'Remove Print & Mail?',
      message: 'This deletes the saved API key and return address, and utility statements stop being mailed automatically.',
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    setBusy(true);
    setError(null);
    try {
      showConfig(await api('/api/integrations/print-mail', { method: 'DELETE' }));
      showToast('Print & Mail configuration removed', 'ok');
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="card" style={{ marginTop: '1rem' }}>
      <div className="between" style={{ marginBottom: '.65rem', flexWrap: 'wrap', gap: '.5rem' }}>
        <div>
          <h2 style={{ margin: 0 }}>Automated Print &amp; Mail (Utility Bills)</h2>
          <p className="muted" style={{ margin: '4px 0 0', fontSize: '.88rem' }}>
            Automatically send generated water &amp; utility statement PDFs to a print-and-mail vendor (Lob, PostGrid, or custom webhook).
          </p>
        </div>
        <span className={`badge ${cfg?.enabled ? 'ok' : 'draft'}`}>
          {cfg?.enabled ? `Enabled (${cfg.vendor})` : 'Not Enabled'}
        </span>
      </div>

      <LoadError message={loadError} onRetry={load} />

      <form
        style={{ display: 'grid', gap: '.75rem' }}
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            const updated = await api('/api/integrations/print-mail', {
              method: 'PUT',
              body: JSON.stringify({
                enabled,
                vendor,
                api_url: apiUrl.trim(),
                api_key: apiKey.trim() || undefined,
                webhook_secret: webhookSecret.trim() || undefined,
                from_name: fromName.trim(),
                from_address_line1: fromLine1.trim(),
                from_city: fromCity.trim(),
                from_state: fromState.trim(),
                from_zip: fromZip.trim(),
                address_placement: placement,
                color,
              }),
            });
            showConfig(updated);
            showToast('Print & Mail settings saved', 'ok');
          } catch (err) {
            setError(err);
          } finally {
            setBusy(false);
          }
        }}
      >
        <FormError error={error} fields={{ vendor: 'mail-vendor', api_url: 'mail-api-url', api_key: 'mail-api-key', webhook_secret: 'mail-webhook-secret', from_name: 'mail-from-name', from_address_line1: 'mail-from-line1', from_city: 'mail-from-city', from_state: 'mail-from-state', from_zip: 'mail-from-zip', address_placement: 'mail-address-placement' }} />
        <div className="row">
          <div className="field" style={{ flex: 1, minWidth: 160 }}>
            <label htmlFor="mail-vendor">Mail Vendor</label>
            <select id="mail-vendor" value={vendor} onChange={(e) => changeVendor(e.target.value)}>
              <option value="lob">Lob Letters API</option>
              <option value="postgrid">PostGrid Letters API</option>
              <option value="custom_webhook">Custom Print-Mail Webhook</option>
            </select>
          </div>
          <div className="field" style={{ flex: 2, minWidth: 220 }}>
            <label htmlFor="mail-api-url">API Endpoint URL</label>
            <input id="mail-api-url" type="url" value={apiUrl} onChange={(e) => setApiUrl(e.target.value)} />
          </div>
        </div>

        <div className="row">
          <div className="field" style={{ flex: 1, minWidth: 220 }}>
            <label htmlFor="mail-api-key">API Key {cfg?.has_api_key ? `(saved: ${cfg.api_key_masked})` : ''}</label>
            <input
              id="mail-api-key"
              type="password"
              autoComplete="new-password"
              required={needsNewKey}
              aria-describedby={needsNewKey ? 'mail-api-key-note' : undefined}
              placeholder={cfg?.has_api_key && !needsNewKey ? 'Leave blank to keep existing key' : 'live_... or test_...'}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
            {needsNewKey && (
              <p id="mail-api-key-note" role="status" style={{ margin: '.25rem 0 0', fontSize: '.85rem' }}>
                You changed the vendor or the API address. Enter the API key again so the saved one is not sent to a different company.
              </p>
            )}
          </div>
          <div className="field" style={{ flex: 1, minWidth: 180 }}>
            <label htmlFor="mail-address-placement">Address Placement</label>
            <select id="mail-address-placement" value={placement} onChange={(e) => setPlacement(e.target.value)}>
              <option value="insert_blank_page">Insert Blank Address Page (recommended)</option>
              <option value="top_first_page">Top of First Page</option>
            </select>
          </div>
          <div className="field" style={{ flex: 1, minWidth: 220 }}>
            <label htmlFor="mail-webhook-url">Delivery Webhook URL</label>
            <input id="mail-webhook-url" readOnly value={`${window.location.origin}/api/utilities/mail-webhook`} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 220 }}>
            <label htmlFor="mail-webhook-secret">
              Delivery Webhook Secret {cfg?.has_webhook_secret ? '(saved)' : '(needed for delivery updates)'}
            </label>
            <input
              id="mail-webhook-secret"
              type="password"
              autoComplete="new-password"
              placeholder={cfg?.has_webhook_secret ? 'Leave blank to keep existing secret' : 'From your mail vendor dashboard'}
              value={webhookSecret}
              onChange={(e) => setWebhookSecret(e.target.value)}
            />
          </div>
        </div>

        <div className="row">
          <div className="field" style={{ flex: 2, minWidth: 180 }}>
            <label htmlFor="mail-from-name">Return Name (City / Utility)</label>
            <input id="mail-from-name" placeholder="City Hall Utility Billing" value={fromName} onChange={(e) => setFromName(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 2, minWidth: 200 }}>
            <label htmlFor="mail-from-line1">Return Street Address<RequiredMark /></label>
            <input aria-required="true" id="mail-from-line1" placeholder="100 Main St" value={fromLine1} onChange={(e) => setFromLine1(e.target.value)} />
          </div>
          <div className="field" style={{ flex: 1, minWidth: 120 }}>
            <label htmlFor="mail-from-city">City<RequiredMark /></label>
            <input aria-required="true" id="mail-from-city" placeholder="City" value={fromCity} onChange={(e) => setFromCity(e.target.value)} />
          </div>
          <div className="field" style={{ width: 80 }}>
            <label htmlFor="mail-from-state">State<RequiredMark /></label>
            <input aria-required="true" id="mail-from-state" maxLength={2} placeholder="MN" value={fromState} onChange={(e) => setFromState(e.target.value)} />
          </div>
          <div className="field" style={{ width: 110 }}>
            <label htmlFor="mail-from-zip">ZIP<RequiredMark /></label>
            <input aria-required="true" id="mail-from-zip" placeholder="55110" value={fromZip} onChange={(e) => setFromZip(e.target.value)} />
          </div>
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1.25rem' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '.45rem', fontSize: '.9rem', cursor: 'pointer' }}>
            <input type="checkbox" style={{ width: 'auto' }} checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            <span>Enable automated Print &amp; Mail dispatch for utility batches</span>
          </label>
          <label style={{ display: 'flex', alignItems: 'center', gap: '.45rem', fontSize: '.9rem', cursor: 'pointer' }}>
            <input type="checkbox" style={{ width: 'auto' }} checked={color} onChange={(e) => setColor(e.target.checked)} />
            <span>Print in color</span>
          </label>
        </div>

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
            {busy ? 'Saving…' : 'Save Print & Mail Settings'}
          </BusyButton>
          {cfg?.has_api_key && (
            <BusyButton
              type="button"
              className="btn danger"
              busy={busy}
              onClick={removeConfig}
            >
              Remove
            </BusyButton>
          )}
        </div>
      </form>
    </div>
  );
}
