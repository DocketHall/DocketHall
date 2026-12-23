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
import EmptyState from './EmptyState.jsx';
import { handleTabListKeyDown, tabAttrs, tabPanelAttrs } from './a11y.js';
import { api, formatDate, formatMoney } from './api.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';
import Pagination, { usePagination } from './Pagination.jsx';

import { BulletinComposer, PrintMailCard, StripePaymentsCard } from './IntegrationsCards.jsx';
import WebhooksTab from './WebhooksTab.jsx';
import UnsentMessagesCard from './UnsentMessagesCard.jsx';
import BusyButton from './BusyButton.jsx';
import RequiredMark from './RequiredMark.jsx';
import FormError from './FormError.jsx';
import { usePageTitle } from './pageTitle.js';

/** A message about one field, in the shape FormError reads from the server. */
const fieldMessage = (message, field) => Object.assign(new Error(message), { detail: [{ loc: ['body', field], msg: message }] });

const INTEGRATIONS_TABS = ['email', 'subscribers', 'payments', 'print_mail', 'webhooks', 'google', 'gemini', 'o365'];

export default function IntegrationsPage({ user = null, initialTab = '' }) {
  // Email, Google, AI, Print & Mail and webhook settings need infrastructure access.
  const isManagedLocked = user?.can_manage_infra === false;
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('integrations', INTEGRATIONS_TABS, 'email', initialTab);
  usePageTitle({ email: 'Outgoing Email', subscribers: 'Subscribers', payments: 'Payments', print_mail: 'Print & Mail', webhooks: 'Webhooks', o365: 'Microsoft 365', google: 'Google Cloud', gemini: 'AI Assistant' }[tab]);
  const [cfg, setCfg] = useState(null);
  const [apiKey, setApiKey] = useState('');
  const [projectId, setProjectId] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [googleError, setGoogleError] = useState(null);
  const [geminiError, setGeminiError] = useState(null);
  const [o365Error, setO365Error] = useState(null);
  const [statusMsg, setStatusMsg] = useState({ text: '', isError: false });

  // Outgoing SMTP Email Server state
  const [emailCfg, setEmailCfg] = useState(null);
  const [smtpHost, setSmtpHost] = useState('smtp.gmail.com');
  const [smtpPort, setSmtpPort] = useState('587');
  const [smtpUsername, setSmtpUsername] = useState('');
  const [senderEmail, setSenderEmail] = useState('');
  const [appPassword, setAppPassword] = useState('');
  const [testRecipient, setTestRecipient] = useState('');
  const [emailEnabled, setEmailEnabled] = useState(true);
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailMsg, setEmailMsg] = useState({ text: '', isError: false });
  const [emailSaveError, setEmailSaveError] = useState(null);
  const [subData, setSubData] = useState({ topics: [], counts: {}, subscribers: [], total: 0 });
  const [loadingSubs, setLoadingSubs] = useState(false);
  // Sections whose saved settings could not be read. Saving one would overwrite what is stored.
  const [loadErrors, setLoadErrors] = useState(/** @type {Record<string, any>} */ ({}));
  const subPg = usePagination(subData.subscribers || [], 25);

  // Gemini AI Assistant state
  const [geminiCfg, setGeminiCfg] = useState(null);
  const [geminiKey, setGeminiKey] = useState('');
  const [metaKey, setMetaKey] = useState('');
  const [geminiModel, setGeminiModel] = useState('gemini-3.5-flash-lite');
  const [geminiDailyCap, setGeminiDailyCap] = useState('1.00');
  const [externalUrls, setExternalUrls] = useState([]);
  const [geminiBusy, setGeminiBusy] = useState(false);
  const [geminiMsg, setGeminiMsg] = useState({ text: '', isError: false });

  // Optional Microsoft 365 / Entra ID SSO state
  const [o365Cfg, setO365Cfg] = useState(null);
  const [o365Enabled, setO365Enabled] = useState(false);
  const [o365TenantId, setO365TenantId] = useState('');
  const [o365ClientId, setO365ClientId] = useState('');
  const [o365Secret, setO365Secret] = useState('');
  const [o365Domains, setO365Domains] = useState('');
  const [o365AutoProv, setO365AutoProv] = useState(false);
  const [o365DefaultRole, setO365DefaultRole] = useState('non_admin_staff');
  const [o365Busy, setO365Busy] = useState(false);
  const [o365Msg, setO365Msg] = useState({ text: '', isError: false });

  const loadConfig = useCallback(async (only = null) => {
    const paths = {
      google: '/api/integrations/google-cloud',
      email: '/api/integrations/email',
      subscribers: '/api/subscriptions',
      gemini: '/api/ai/status',
      o365: '/api/integrations/o365',
    };
    // Reading one section again leaves what is typed in the others alone.
    const keys = only || Object.keys(paths);
    const results = await Promise.allSettled(keys.map((k) => api(paths[k])));
    const data = {};
    const errors = {};
    results.forEach((res, i) => {
      if (res.status === 'fulfilled') data[keys[i]] = res.value;
      else errors[keys[i]] = res.reason?.message || 'Could not load these settings.';
    });
    setLoadErrors((prev) => ({ ...Object.fromEntries(Object.entries(prev).filter(([k]) => !keys.includes(k))), ...errors }));
    const { google, email: em, subscribers: subs, gemini: ai, o365 } = data;
    if (o365) {
      setO365Cfg(o365);
      setO365Enabled(Boolean(o365.enabled));
      setO365TenantId(o365.tenant_id || '');
      setO365ClientId(o365.client_id || '');
      setO365Domains(o365.allowed_domains || '');
      setO365AutoProv(Boolean(o365.auto_provision));
      setO365DefaultRole(o365.default_role || 'non_admin_staff');
    }
    if (google) {
      setCfg(google);
      setProjectId(google.project_id || '');
      setEnabled(google.has_api_key ? Boolean(google.enabled) : true);
    }
    if (em) {
      setEmailCfg(em);
      setSmtpHost(em.smtp_host || 'smtp.gmail.com');
      setSmtpPort(String(em.smtp_port || 587));
      setSmtpUsername(em.smtp_username || '');
      setSenderEmail(em.sender_email || '');
      setEmailEnabled(em.has_password ? Boolean(em.enabled) : true);
    }
    if (subs) setSubData(subs);
    if (ai) {
      setGeminiCfg(ai);
      setGeminiModel(ai.model || 'gemini-3.5-flash-lite');
      if (ai.daily_spend_limit_usd !== undefined && ai.daily_spend_limit_usd !== null) {
        setGeminiDailyCap(String(ai.daily_spend_limit_usd));
      }
      setExternalUrls(Array.isArray(ai.external_search_urls) ? ai.external_search_urls : []);
    }
  }, []);

  useEffect(() => { loadConfig(); }, [loadConfig]);

  const subTotal = subData.total ?? (subData.subscribers || []).length;

  const smtpNeedsPassword = Boolean(emailCfg?.has_password) && (
    (smtpHost.trim() || 'smtp.gmail.com').toLowerCase() !== (emailCfg.smtp_host || 'smtp.gmail.com').toLowerCase()
    || (Number(smtpPort) || 587) !== Number(emailCfg.smtp_port || 587)
    || smtpUsername.trim() !== (emailCfg.smtp_username || '')
  );

  async function loadMoreSubscribers() {
    setLoadingSubs(true);
    try {
      const more = await api(`/api/subscriptions?offset=${subData.subscribers.length}`);
      setSubData((prev) => {
        const seen = new Set(prev.subscribers.map((x) => x.id));
        return { ...prev, total: more.total, subscribers: [...prev.subscribers, ...more.subscribers.filter((x) => !seen.has(x.id))] };
      });
    } catch (err) {
      showToast(err.message || 'Could not load more subscribers', 'error');
    } finally {
      setLoadingSubs(false);
    }
  }

  async function removeSubscriber(sub) {
    if (!(await confirmAction({
      title: 'Remove subscriber?',
      message: `${sub.email} will stop receiving ${sub.topic_label} emails, and their subscription record is deleted.`,
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    try {
      await api(`/api/subscriptions/${sub.id}`, { method: 'DELETE' });
      setSubData((prev) => ({
        ...prev,
        total: Math.max(0, (prev.total ?? prev.subscribers.length) - 1),
        counts: { ...prev.counts, [sub.topic]: Math.max(0, (prev.counts?.[sub.topic] ?? 0) - 1) },
        subscribers: prev.subscribers.filter((x) => x.id !== sub.id),
      }));
      showToast('Subscriber removed', 'ok');
    } catch (err) {
      showToast(err.message || 'Could not remove the subscriber', 'error');
    }
  }

  async function removeO365() {
    if (!(await confirmAction({
      title: 'Remove Microsoft 365 sign-in?',
      message: 'Staff will no longer be able to sign in with Microsoft. Anyone without a DocketHall password needs a password reset to get in.',
      confirmLabel: 'Remove',
      danger: true,
    }))) return;
    setO365Busy(true);
    setO365Msg({ text: '', isError: false });
    setO365Error(null);
    try {
      await api('/api/integrations/o365', { method: 'DELETE' });
      setO365Secret('');
      await loadConfig(['o365']);
      setO365Msg({ text: 'Microsoft 365 SSO configuration removed.', isError: false });
    } catch (err) {
      setO365Error(err);
    } finally {
      setO365Busy(false);
    }
  }

  async function handleSave(e) {
    e.preventDefault();
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    if (!cfg?.has_api_key && !apiKey.trim()) {
      setGoogleError(fieldMessage('Please enter a Google Cloud API key to link.', 'api_key'));
      return;
    }
    setBusy(true);
    try {
      const payload = {
        project_id: projectId.trim(),
        enabled,
        validate_key: true,
      };
      if (apiKey.trim()) {
        payload.api_key = apiKey.trim();
      }
      const updated = await api('/api/integrations/google-cloud', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setCfg(updated);
      setApiKey('');
      setStatusMsg({
        text: updated.last_status || 'Google Cloud configuration saved.',
        isError: false,
      });
      showToast('Google Cloud settings saved', 'ok');
    } catch (err) {
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleTest() {
    setStatusMsg({ text: 'Validating API key with Google Cloud…', isError: false });
    setGoogleError(null);
    setBusy(true);
    try {
      const res = await api('/api/integrations/google-cloud/validate', {
        method: 'POST',
        body: JSON.stringify({ api_key: apiKey.trim() || null }),
      });
      if (res.config) setCfg(res.config);
      setStatusMsg({ text: res.valid ? res.message : '', isError: false });
      if (!res.valid) setGoogleError(fieldMessage(res.message, 'api_key'));
      showToast(res.valid ? 'Google Cloud API key is valid' : 'Google Cloud API key validation failed', res.valid ? 'ok' : 'error');
    } catch (err) {
      setStatusMsg({ text: '', isError: false });
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect() {
    if (!(await confirmAction('Remove the stored Google Cloud API key and disable this integration?'))) return;
    setBusy(true);
    setStatusMsg({ text: '', isError: false });
    setGoogleError(null);
    try {
      const updated = await api('/api/integrations/google-cloud', { method: 'DELETE' });
      setCfg(updated);
      setApiKey('');
      setProjectId('');
      setEnabled(true);
      setStatusMsg({ text: 'Google Cloud account unlinked.', isError: false });
      showToast('Google Cloud API key removed', 'ok');
    } catch (err) {
      setGoogleError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="section-integrations">
      <div className="between" style={{ flexWrap: 'wrap', gap: '.5rem', marginBottom: '.5rem' }}>
        <h1 style={{ margin: 0 }}>Email &amp; Integrations</h1>
        {user?.is_platform_support && (
          <span className="badge active">Platform Support Access</span>
        )}
      </div>
      {isManagedLocked && (
        <div
          style={{
            background: '#f8fafc',
            border: '1px solid #cbd5e1',
            borderRadius: 6,
            padding: '.65rem .85rem',
            marginBottom: '.75rem',
            fontSize: '.88rem',
            color: '#334155',
          }}
        >
          Email (SMTP), Google Cloud, and AI Assistant credentials, Print &amp; Mail, and webhooks are managed by your hosting provider. You can manage Subscribers &amp; Bulletins, Stripe payments, and Microsoft 365 SSO here.
        </div>
      )}
      <div className="tabs" role="tablist" aria-label="Integrations sections" onKeyDown={handleTabListKeyDown}>
        <button role="tab" aria-selected={tab === 'email'} {...tabAttrs('integrations', 'email', tab)} tabIndex={tab === 'email' ? 0 : -1} type="button" className={`btn sm${tab === 'email' ? ' active' : ''}`} onClick={() => setTab('email')}>
          Outgoing Email (SMTP)
        </button>
        <button role="tab" aria-selected={tab === 'subscribers'} {...tabAttrs('integrations', 'subscribers', tab)} tabIndex={tab === 'subscribers' ? 0 : -1} type="button" className={`btn sm${tab === 'subscribers' ? ' active' : ''}`} onClick={() => setTab('subscribers')}>
          Subscribers &amp; Bulletins ({subTotal})
        </button>
        <button role="tab" aria-selected={tab === 'payments'} {...tabAttrs('integrations', 'payments', tab)} tabIndex={tab === 'payments' ? 0 : -1} type="button" className={`btn sm${tab === 'payments' ? ' active' : ''}`} onClick={() => setTab('payments')}>
          Payments (Stripe)
        </button>
        {!isManagedLocked && (
          <button role="tab" aria-selected={tab === 'print_mail'} {...tabAttrs('integrations', 'print_mail', tab)} tabIndex={tab === 'print_mail' ? 0 : -1} type="button" className={`btn sm${tab === 'print_mail' ? ' active' : ''}`} onClick={() => setTab('print_mail')}>
            Print &amp; Mail
          </button>
        )}
        {!isManagedLocked && (
          <button role="tab" aria-selected={tab === 'webhooks'} {...tabAttrs('integrations', 'webhooks', tab)} tabIndex={tab === 'webhooks' ? 0 : -1} type="button" className={`btn sm${tab === 'webhooks' ? ' active' : ''}`} onClick={() => setTab('webhooks')}>
            Webhooks
          </button>
        )}
        <button role="tab" aria-selected={tab === 'o365'} {...tabAttrs('integrations', 'o365', tab)} tabIndex={tab === 'o365' ? 0 : -1} type="button" className={`btn sm${tab === 'o365' ? ' active' : ''}`} onClick={() => setTab('o365')}>
          Microsoft 365 SSO
        </button>
        {!isManagedLocked && (
          <>
            <button role="tab" aria-selected={tab === 'google'} {...tabAttrs('integrations', 'google', tab)} tabIndex={tab === 'google' ? 0 : -1} type="button" className={`btn sm${tab === 'google' ? ' active' : ''}`} onClick={() => setTab('google')}>
              Google Cloud
            </button>
            <button role="tab" aria-selected={tab === 'gemini'} {...tabAttrs('integrations', 'gemini', tab)} tabIndex={tab === 'gemini' ? 0 : -1} type="button" className={`btn sm${tab === 'gemini' ? ' active' : ''}`} onClick={() => setTab('gemini')}>
              AI Assistant
            </button>
          </>
        )}
      </div>
      <div {...tabPanelAttrs('integrations', tab)}>

      {loadErrors[tab] && (
        <div className="error-msg" role="alert" style={{ marginBottom: '.75rem' }}>
          The saved settings could not be loaded, so they cannot be changed yet. {loadErrors[tab]}{' '}
          <button type="button" className="btn sm" onClick={() => loadConfig([tab])}>Try again</button>
        </div>
      )}

      {tab === 'o365' && (
        <div className="card">
          <div className="between" style={{ marginBottom: '.75rem' }}>
            <div>
              <h2 style={{ margin: 0 }}>Microsoft 365 / Entra ID SSO (Optional)</h2>
              <p className="muted" style={{ margin: '4px 0 0' }}>
                Allow staff and council members to sign in with their municipal Microsoft 365 account via OpenID Connect.
              </p>
            </div>
            <span className={`badge ${o365Cfg?.enabled ? 'active' : 'draft'}`}>
              {o365Cfg?.enabled ? 'Enabled' : 'Optional / Off'}
            </span>
          </div>
          {o365Cfg?.redirect_uri && (
            <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: '.65rem', marginBottom: '.9rem', fontSize: '.85rem' }}>
              <strong>Azure Redirect URI:</strong> <code>{o365Cfg.redirect_uri}</code>
            </div>
          )}
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setO365Busy(true);
              setO365Msg({ text: '', isError: false });
              setO365Error(null);
              try {
                const updated = await api('/api/integrations/o365', {
                  method: 'PUT',
                  body: JSON.stringify({
                    enabled: o365Enabled,
                    tenant_id: o365TenantId.trim(),
                    client_id: o365ClientId.trim(),
                    client_secret: o365Secret.trim(),
                    allowed_domains: o365Domains.trim(),
                    auto_provision: o365AutoProv,
                    default_role: o365DefaultRole,
                  }),
                });
                setO365Cfg(updated);
                setO365Secret('');
                setO365Msg({ text: 'Microsoft 365 SSO settings saved.', isError: false });
              } catch (err) {
                setO365Error(err);
              } finally {
                setO365Busy(false);
              }
            }}
            style={{ display: 'grid', gap: '.75rem', maxWidth: 560 }}
          >
            <FormError error={o365Error} fields={{ tenant_id: 'o365-tid', client_id: 'o365-cid', client_secret: 'o365-sec', allowed_domains: 'o365-dom', default_role: 'o365-role' }} />
            <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', cursor: 'pointer' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={o365Enabled} onChange={(e) => setO365Enabled(e.target.checked)} />
              <span>Enable &ldquo;Sign in with Microsoft&rdquo; on login screen</span>
            </label>
            <div className="field">
              <label htmlFor="o365-tid">Entra Tenant ID</label>
              <input id="o365-tid" placeholder="e.g. 00000000-0000-0000-0000-000000000000" value={o365TenantId} onChange={(e) => setO365TenantId(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="o365-cid">Application (Client) ID</label>
              <input id="o365-cid" placeholder="e.g. 11111111-1111-1111-1111-111111111111" value={o365ClientId} onChange={(e) => setO365ClientId(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="o365-sec">{o365Cfg?.has_client_secret ? 'Replace Client Secret (leave blank to keep current)' : 'Client Secret'}</label>
              <input id="o365-sec" type="password" autoComplete="off" value={o365Secret} onChange={(e) => setO365Secret(e.target.value)} />
            </div>
            <div className="field">
              <label htmlFor="o365-dom">Allowed Email Domains (comma-separated; required to create accounts automatically)</label>
              <input id="o365-dom" placeholder="e.g. cityofmillbrook.gov" value={o365Domains} onChange={(e) => setO365Domains(e.target.value)} />
            </div>
            <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', cursor: 'pointer' }}>
              <input type="checkbox" style={{ width: 'auto' }} checked={o365AutoProv} onChange={(e) => setO365AutoProv(e.target.checked)} />
              <span>Auto-provision new accounts for verified domain logins</span>
            </label>
            {o365AutoProv && (
              <div className="field">
                <label htmlFor="o365-role">Default Role for Auto-Provisioned Users</label>
                <select id="o365-role" value={o365DefaultRole} onChange={(e) => setO365DefaultRole(e.target.value)}>
                  <option value="non_admin_staff">Non-Administrative Staff</option>
                  <option value="admin_staff">Administrative Staff</option>
                  <option value="council_member">Council Member</option>
                  <option value="read_only">Read-Only</option>
                  <option value="applicant">Applicant / Resident</option>
                </select>
              </div>
            )}
            <div className="actions">
              <BusyButton type="submit" className="btn primary" busy={o365Busy || !o365Cfg}>{o365Busy ? 'Saving…' : 'Save Microsoft 365 SSO'}</BusyButton>
              {o365Cfg?.has_client_secret && (
                <BusyButton
                  type="button"
                  className="btn danger"
                  busy={o365Busy}
                  onClick={removeO365}
                >
                  Remove
                </BusyButton>
              )}
              {o365Msg.text && <span role="status" className="ok-msg" style={{ margin: 0 }}>{o365Msg.text}</span>}
            </div>
          </form>
        </div>
      )}

      {!isManagedLocked && tab === 'gemini' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>AI Assistant (Gemini &amp; Meta Muse)</h2>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Configure the AI model and API keys (Google Gemini or Meta Muse Spark) used by the AI Assistant and Permit Review checks.
            </p>
          </div>
          {geminiCfg && (
            <span className={`badge ${geminiCfg.configured ? 'active' : 'disabled'}`}>
              {geminiCfg.configured ? 'Configured' : 'Not Configured'}
            </span>
          )}
        </div>

        {geminiCfg?.configured && (
          <div
            style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              padding: '.75rem',
              marginBottom: '1rem',
              fontSize: '.88rem',
              display: 'grid',
              gap: '.25rem',
            }}
          >
            <div><strong>Active Model:</strong> <code>{geminiCfg.model}</code></div>
            <div><strong>Key Source:</strong> {geminiCfg.source === 'env' ? 'Environment Variable' : 'Stored in DocketHall Integrations'}</div>
            <div>
              <strong>Saved Keys:</strong>{' '}
              <span>Gemini: {geminiCfg.gemini_configured ? 'Configured' : 'Not set'}</span>
              {' · '}
              <span>Meta Muse: {geminiCfg.meta_configured ? 'Configured' : 'Not set'}</span>
            </div>
          </div>
        )}

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setGeminiMsg({ text: '', isError: false });
            setGeminiError(null);
            const isMuse = geminiModel.startsWith('muse-');
            if (isMuse && !geminiCfg?.meta_configured && !metaKey.trim()) {
              setGeminiError(fieldMessage(`Please enter a Meta AI API key for ${geminiModel}.`, 'meta_api_key'));
              return;
            }
            if (!isMuse && !geminiCfg?.gemini_configured && !geminiCfg?.configured && !geminiKey.trim()) {
              setGeminiError(fieldMessage('Please enter a Gemini API key.', 'api_key'));
              return;
            }
            const parsedCap = Number.parseFloat(geminiDailyCap);
            if (!Number.isFinite(parsedCap) || parsedCap < 0) {
              setGeminiError(fieldMessage('Enter a daily spend cap, or 0 for unlimited.', 'daily_spend_limit_usd'));
              return;
            }
            setGeminiBusy(true);
            try {
              const payload = {
                model: geminiModel,
                daily_spend_limit_usd: parsedCap,
                external_search_urls: externalUrls.map((u) => u.trim()).filter(Boolean),
              };
              if (geminiKey.trim()) payload.api_key = geminiKey.trim();
              if (metaKey.trim()) payload.meta_api_key = metaKey.trim();
              const res = await api('/api/ai/config', {
                method: 'PUT',
                body: JSON.stringify(payload),
              });
              setGeminiCfg((prev) => ({
                ...(prev || {}),
                configured: !!res.configured,
                gemini_configured: res.gemini_configured ?? prev?.gemini_configured,
                meta_configured: res.meta_configured ?? prev?.meta_configured,
                model: res.model,
                source: res.source,
                daily_spend_limit_usd: res.daily_spend_limit_usd,
                external_search_urls: res.external_search_urls || [],
              }));
              setExternalUrls(Array.isArray(res.external_search_urls) ? res.external_search_urls : []);
              setGeminiKey('');
              setMetaKey('');
              setGeminiMsg({ text: `Verified and saved (${res.model}).`, isError: false });
              showToast(`Saved AI settings (${res.model})`, 'ok');
              window.dispatchEvent(new CustomEvent('dockethall:ai-config-changed'));
            } catch (err) {
              setGeminiError(err);
            } finally {
              setGeminiBusy(false);
            }
          }}
          style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}
        >
          <FormError error={geminiError} fields={{ model: 'gemini-model', daily_spend_limit_usd: 'gemini-daily-cap', api_key: 'gemini-api-key', meta_api_key: 'meta-api-key' }} />
          <div className="field">
            <label htmlFor="gemini-model">AI Model</label>
            <select
              id="gemini-model"
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
            >
              {(geminiCfg?.available_models || ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.8-flash', 'gemini-3.8-pro', 'muse-ember-1.1']).map((m) => (
                <option key={m} value={m}>{m}</option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="gemini-daily-cap">Daily Spend Cap (USD, 0 = unlimited)</label>
            <input
              id="gemini-daily-cap"
              type="number"
              min="0"
              max="10000"
              step="0.25"
              value={geminiDailyCap}
              onChange={(e) => setGeminiDailyCap(e.target.value)}
            />
            {geminiCfg && (
              <div className="muted" style={{ fontSize: '.82rem', marginTop: '.25rem' }}>
                Today&apos;s estimated spend: ${(geminiCfg.today_spend_usd || 0).toFixed(4)}
                {Number(geminiCfg.daily_spend_limit_usd) > 0
                  ? ` / ${formatMoney(Number(geminiCfg.daily_spend_limit_usd))} (${geminiCfg.today_requests || 0} calls)`
                  : ` (unlimited, ${geminiCfg.today_requests || 0} calls)`}
              </div>
            )}
          </div>

          <div className="field">
            <label htmlFor="gemini-api-key">
              {geminiCfg?.gemini_configured ? 'Replace Gemini API Key (leave blank to keep current key)' : 'Gemini API Key'}
            </label>
            <input
              id="gemini-api-key"
              type="password"
              autoComplete="off"
              placeholder={geminiCfg?.gemini_configured ? '•••••••• (saved)' : 'Paste Gemini API key (AQ... or AIza...)'}
              value={geminiKey}
              onChange={(e) => setGeminiKey(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="meta-api-key">
              {geminiCfg?.meta_configured
                ? 'Replace Meta AI API Key (for Muse Spark models — leave blank to keep current key)'
                : 'Meta AI API Key (for Muse Spark models)'}
            </label>
            <input
              id="meta-api-key"
              type="password"
              autoComplete="off"
              placeholder={geminiCfg?.meta_configured ? '•••••••• (saved)' : 'Paste Meta AI API key'}
              value={metaKey}
              onChange={(e) => setMetaKey(e.target.value)}
            />
          </div>

          <div className="field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '.35rem' }}>
              <label style={{ margin: 0 }}>External Websites for AI Search (optional)</label>
              <button
                type="button"
                className="btn sm"
                onClick={() => setExternalUrls((prev) => [...prev, ''])}
              >
                + Add Website
              </button>
            </div>
            <div className="muted" style={{ fontSize: '.82rem', marginBottom: '.45rem' }}>
              Allow the AI assistant (staff and public portal) to search external municipal websites when information isn&apos;t in DocketHall.
            </div>
            {externalUrls.map((url, idx) => (
              <div key={idx} style={{ display: 'flex', gap: '.5rem', marginBottom: '.4rem' }}>
                <input aria-label={`External website URL ${idx + 1}`}
                  style={{ flex: 1 }}
                  type="url"
                  placeholder="https://example.gov/"
                  value={url}
                  onChange={(e) => {
                    const next = [...externalUrls];
                    next[idx] = e.target.value;
                    setExternalUrls(next);
                  }}
                />
                <button
                  type="button"
                  className="btn sm"
                  aria-label={`Remove external URL ${url || idx + 1}`}
                  onClick={() => setExternalUrls((prev) => prev.filter((_, i) => i !== idx))}
                >
                  Remove
                </button>
              </div>
            ))}
          </div>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={geminiBusy || !geminiCfg}>
              {geminiBusy ? 'Verifying…' : 'Verify & Save'}
            </BusyButton>
            {geminiCfg?.configured && geminiCfg?.source !== 'env' && (
              <BusyButton
                type="button"
                className="btn danger"
                busy={geminiBusy}
                onClick={async () => {
                  if (!(await confirmAction('Remove the stored AI API keys? The model, spend cap and external websites are kept.'))) return;
                  setGeminiBusy(true);
                  setGeminiMsg({ text: '', isError: false });
                  setGeminiError(null);
                  try {
                    const res = await api('/api/ai/config', { method: 'DELETE' });
                    setGeminiCfg((prev) => ({
                      ...(prev || {}),
                      configured: !!res.configured,
                      gemini_configured: !!res.gemini_configured,
                      meta_configured: !!res.meta_configured,
                      model: res.model,
                      source: res.source,
                    }));
                    setGeminiKey('');
                    setMetaKey('');
                    setGeminiMsg({ text: 'AI API keys removed.', isError: false });
                    showToast('AI API keys removed', 'ok');
                    window.dispatchEvent(new CustomEvent('dockethall:ai-config-changed'));
                  } catch (err) {
                    setGeminiError(err);
                  } finally {
                    setGeminiBusy(false);
                  }
                }}
              >
                Remove Keys
              </BusyButton>
            )}
          </div>

          {geminiMsg.text && (
            <p role="status" className="ok-msg" style={{ margin: 0 }}>
              {geminiMsg.text}
            </p>
          )}
        </form>
      </div>
      )}

      {!isManagedLocked && tab === 'google' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Google Cloud Account (Optional)</h2>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Optionally link a Google Cloud API key for future Google services. Keys are validated directly against the Google Cloud API before saving.
            </p>
          </div>
          {cfg && (
            <span className={`badge ${cfg.has_api_key && cfg.enabled ? 'active' : 'disabled'}`}>
              {cfg.has_api_key ? (cfg.enabled ? 'Linked & Enabled' : 'Linked (Disabled)') : 'Not Linked'}
            </span>
          )}
        </div>

        {cfg?.has_api_key && (
          <div
            style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              padding: '.75rem',
              marginBottom: '1rem',
              fontSize: '.88rem',
              display: 'grid',
              gap: '.25rem',
            }}
          >
            <div><strong>Stored API Key:</strong> <code>{cfg.api_key_masked}</code></div>
            {cfg.project_id && <div><strong>Project ID:</strong> {cfg.project_id}</div>}
            <div><strong>Last Validated:</strong> {cfg.validated_at ? formatDate(cfg.validated_at) : 'Not yet validated'}</div>
            {cfg.last_status && <div><strong>Validation Status:</strong> {cfg.last_status}</div>}
          </div>
        )}

        <form onSubmit={handleSave} style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}>
          <FormError error={googleError} fields={{ api_key: 'gc-api-key', project_id: 'gc-project-id' }} />
          <div className="field">
            <label htmlFor="gc-api-key">
              {cfg?.has_api_key ? 'Replace Google Cloud API Key (leave blank to keep current key)' : 'Google Cloud API Key'}
            </label>
            <input
              id="gc-api-key"
              type="password"
              autoComplete="off"
              placeholder={cfg?.has_api_key ? 'Enter new key to replace existing…' : 'AIza…'}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="gc-project-id">Google Cloud Project ID (optional)</label>
            <input
              id="gc-project-id"
              placeholder="e.g. my-city-dockethall"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
            />
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', fontSize: '.9rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto' }}
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
            />
            <span>Enable Google Cloud integration</span>
          </label>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
              {busy ? 'Validating…' : 'Validate & Save'}
            </BusyButton>
            <BusyButton
              type="button"
              className="btn"
              busy={busy || (!apiKey.trim() && !cfg?.has_api_key)}
              onClick={handleTest}
            >
              Test Connection
            </BusyButton>
            {cfg?.has_api_key && (
              <BusyButton type="button" className="btn danger" busy={busy} onClick={handleDisconnect}>
                Unlink Key
              </BusyButton>
            )}
          </div>

          {statusMsg.text && (
            <div className="ok-msg" role="status">
              {statusMsg.text}
            </div>
          )}
        </form>
      </div>
      )}

      {tab === 'email' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Outgoing Email Server (SMTP)</h2>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Configure the municipal or organization SMTP server used to send notifications (e.g., Amazon SES, Microsoft 365, Google Workspace, SendGrid, or Gmail with an{' '}
              <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App Password<span className="sr-only"> (opens in new tab)</span></a>).
              Configure who receives each notification type inside each module&apos;s Preferences page.
            </p>
          </div>
          {emailCfg && (
            <span className={`badge ${emailCfg.configured ? 'active' : 'disabled'}`}>
              {emailCfg.configured ? 'Enabled' : (emailCfg.has_password && !emailCfg.enabled ? 'Configured (Disabled)' : 'Not Configured')}
            </span>
          )}
        </div>

        {!isManagedLocked && emailCfg?.has_password && (
          <div
            style={{
              background: '#f8fafc',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              padding: '.75rem',
              marginBottom: '1rem',
              fontSize: '.88rem',
              display: 'grid',
              gap: '.25rem',
            }}
          >
            <div><strong>SMTP Server:</strong> <code>{emailCfg.smtp_host}:{emailCfg.smtp_port}</code></div>
            {emailCfg.smtp_username && <div><strong>SMTP Username:</strong> <code>{emailCfg.smtp_username}</code></div>}
            <div><strong>Sender Account:</strong> {emailCfg.sender_email}</div>
            <div><strong>Stored Password / App Password:</strong> <code>{emailCfg.password_masked}</code></div>
            <div><strong>Last Test Email:</strong> {emailCfg.validated_at ? formatDate(emailCfg.validated_at) : 'Not tested yet'}</div>
            {emailCfg.last_status && <div><strong>Status:</strong> {emailCfg.last_status}</div>}
          </div>
        )}

        <form
          onSubmit={async (e) => {
            e.preventDefault();
            setEmailSaveError(null);
            setEmailMsg({ text: '', isError: false });
            setEmailBusy(true);
            try {
              const payload = {
                smtp_host: smtpHost.trim() || 'smtp.gmail.com',
                smtp_port: Number(smtpPort) || 587,
                smtp_username: smtpUsername.trim(),
                sender_email: senderEmail.trim(),
                enabled: emailEnabled,
              };
              if (appPassword.trim()) payload.app_password = appPassword.trim();
              const updated = await api('/api/integrations/email', {
                method: 'PUT',
                body: JSON.stringify(payload),
              });
              setEmailCfg(updated);
              setAppPassword('');
              setEmailMsg({ text: 'Outgoing SMTP settings saved.', isError: false });
              showToast('Email settings saved', 'ok');
            } catch (err) {
              setEmailSaveError(err);
            } finally {
              setEmailBusy(false);
            }
          }}
          style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}
        >
          <FormError error={emailSaveError} fields={{ smtp_host: 'em-host', smtp_port: 'em-port', sender_email: 'em-sender', smtp_username: 'em-user', username: 'em-user' }} />
          {!isManagedLocked && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '.75rem' }}>
            <div className="field">
              <label htmlFor="em-host">SMTP Host<RequiredMark /></label>
              <input
                id="em-host"
                required
                placeholder="smtp.gmail.com"
                value={smtpHost}
                onChange={(e) => setSmtpHost(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="em-port">SMTP Port<RequiredMark /></label>
              <input
                id="em-port"
                type="number"
                required
                min={1}
                max={65535}
                value={smtpPort}
                onChange={(e) => setSmtpPort(e.target.value)}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="em-sender">Sender Email (From Address)<RequiredMark /></label>
            <input
              id="em-sender"
              type="email"
              autoComplete="email"
              required
              placeholder="e.g. notifications@cityofexample.gov"
              value={senderEmail}
              onChange={(e) => setSenderEmail(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="em-user">SMTP Username (optional — leave blank if same as Sender Email; required for Amazon SES e.g. AKIA… or SendGrid &ldquo;apikey&rdquo;)</label>
            <input
              id="em-user"
              type="text"
              autoComplete="off"
              placeholder="Leave blank to use Sender Email, or enter SES SMTP username"
              value={smtpUsername}
              onChange={(e) => setSmtpUsername(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="em-pass">
              {!emailCfg?.has_password
                ? 'SMTP Password / App Password'
                : smtpNeedsPassword
                  ? 'SMTP Password / App Password (enter it again)'
                  : 'Replace SMTP Password / App Password (leave blank to keep current)'}
            </label>
            <input
              id="em-pass"
              type="password"
              autoComplete="off"
              required={smtpNeedsPassword}
              aria-describedby={smtpNeedsPassword ? 'em-pass-note' : undefined}
              placeholder={emailCfg?.has_password && !smtpNeedsPassword ? 'Enter new password to replace…' : 'Enter SMTP password or App Password'}
              value={appPassword}
              onChange={(e) => setAppPassword(e.target.value)}
            />
            {smtpNeedsPassword && (
              <p id="em-pass-note" role="status" style={{ margin: '.25rem 0 0', fontSize: '.85rem' }}>
                You changed the SMTP server, port, or username. Enter the SMTP password again so the saved one is not sent to a different server.
              </p>
            )}
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '.5rem', fontSize: '.9rem' }}>
            <input
              type="checkbox"
              style={{ width: 'auto' }}
              checked={emailEnabled}
              onChange={(e) => setEmailEnabled(e.target.checked)}
            />
            <span>Enable outgoing email notifications</span>
          </label>
            </>
          )}

          {!isManagedLocked && (
            <div className="field">
              <label htmlFor="em-test-to">Test Email Recipient</label>
              <input
                id="em-test-to"
                type="email"
                autoComplete="email"
                placeholder="Enter email address to send a test message"
                value={testRecipient}
                onChange={(e) => setTestRecipient(e.target.value)}
              />
            </div>
          )}

          <div className="actions">
            {!isManagedLocked && (
              <BusyButton type="submit" className="btn primary" busy={emailBusy || !emailCfg}>
                {emailBusy ? 'Saving…' : 'Save Email Settings'}
              </BusyButton>
            )}
            {!isManagedLocked && (
              <BusyButton
                type="button"
                className="btn"
                busy={emailBusy || !emailCfg?.has_password || !testRecipient.trim()}
                onClick={async () => {
                  setEmailMsg({ text: 'Sending test email…', isError: false });
                  setEmailBusy(true);
                  try {
                    const res = await api('/api/integrations/email/test', {
                      method: 'POST',
                      body: JSON.stringify({ to_email: testRecipient.trim() }),
                    });
                    if (res.config) setEmailCfg(res.config);
                    setEmailMsg({ text: res.message, isError: false });
                    showToast(res.message, 'ok');
                  } catch (err) {
                    setEmailMsg({ text: err.message, isError: true });
                  } finally {
                    setEmailBusy(false);
                  }
                }}
              >
                Send Test Email
              </BusyButton>
            )}
            {!isManagedLocked && emailCfg?.has_password && (
              <BusyButton
                type="button"
                className="btn danger"
                busy={emailBusy}
                onClick={async () => {
                  if (!(await confirmAction('Remove stored SMTP password and disable email notifications?'))) return;
                  setEmailBusy(true);
                  try {
                    const updated = await api('/api/integrations/email', { method: 'DELETE' });
                    setEmailCfg(updated);
                    setSmtpHost('smtp.gmail.com');
                    setSmtpPort('587');
                    setSmtpUsername('');
                    setSenderEmail('');
                    setAppPassword('');
                    setTestRecipient('');
                    setEmailMsg({ text: 'Email configuration removed.', isError: false });
                    showToast('Email configuration removed', 'ok');
                  } catch (err) {
                    setEmailMsg({ text: err.message, isError: true });
                  } finally {
                    setEmailBusy(false);
                  }
                }}
              >
                Remove Email Config
              </BusyButton>
            )}
          </div>

          {emailMsg.text && (
            <div className={emailMsg.isError ? 'error-msg' : 'ok-msg'} role={emailMsg.isError ? 'alert' : 'status'}>
              {emailMsg.text}
            </div>
          )}
        </form>
      </div>
      )}

      {tab === 'email' && <UnsentMessagesCard />}

      {tab === 'subscribers' && (
      <div className="card">
        <div className="between" style={{ marginBottom: '.75rem' }}>
          <div>
            <h2 style={{ margin: 0 }}>Public Alert Subscribers</h2>
            <p className="muted" style={{ margin: '4px 0 0' }}>
              Residents subscribed on the Public Portal for automatic email alerts when agendas, City Code sections, or public records are published.
            </p>
          </div>
          <div style={{ display: 'flex', gap: '.4rem', flexWrap: 'wrap' }}>
            {(subData.topics || []).map((t) => (
              <span key={t.id} className="badge active">
                {t.label}: {subData.counts?.[t.id] ?? 0}
              </span>
            ))}
          </div>
        </div>

        <BulletinComposer topics={subData.topics || []} showToast={showToast} />

        {!(subData.subscribers || []).length ? (
          !loadErrors.subscribers && <EmptyState>No public subscribers yet.</EmptyState>
        ) : (
          <>
          <div role="region" tabIndex={0} aria-label="Public Alert Subscribers" style={{ overflowX: 'auto' }}>
          <DataTable aria-label="Public Alert Subscribers">
            <thead>
              <tr><th scope="col">Email</th><th scope="col">Topic</th><th scope="col">Status</th><th scope="col">Subscribed</th><th scope="col">Action</th></tr>
            </thead>
            <tbody>
              {subPg.pageItems.map((s) => (
                <tr key={s.id}>
                  <td>{s.email}</td>
                  <td>{s.topic_label}</td>
                  <td>
                    <span className={`badge ${s.is_active ? 'active' : 'disabled'}`}>
                      {s.is_active ? 'Active' : 'Unsubscribed'}
                    </span>
                  </td>
                  <td className="muted">{s.created_at ? formatDate(s.created_at) : '—'}</td>
                  <td>
                    <button
                      type="button"
                      className="btn sm danger"
                      aria-label={`Remove subscriber ${s.email} from ${s.topic_label}`}
                      onClick={() => removeSubscriber(s)}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </DataTable>
          </div>
          <Pagination
            page={subPg.page}
            totalPages={subPg.totalPages}
            totalItems={subPg.totalItems}
            pageSize={subPg.pageSize}
            onPageChange={subPg.setPage}
            onPageSizeChange={subPg.setPageSize}
          />
          {subData.subscribers.length < subTotal && (
            <div className="actions" style={{ marginTop: '.6rem' }}>
              <BusyButton type="button" className="btn sm" busy={loadingSubs} onClick={loadMoreSubscribers}>
                {loadingSubs ? 'Loading…' : 'Load more subscribers'}
              </BusyButton>
              <span className="muted" style={{ fontSize: '.85rem' }}>
                Showing {subData.subscribers.length} of {subTotal} subscriptions.
              </span>
            </div>
          )}
          </>
        )}
      </div>
      )}

      {tab === 'payments' && <StripePaymentsCard showToast={showToast} />}
      {tab === 'print_mail' && !isManagedLocked && <PrintMailCard showToast={showToast} />}
      {tab === 'webhooks' && !isManagedLocked && <WebhooksTab />}
      </div>
    </section>
  );
}

