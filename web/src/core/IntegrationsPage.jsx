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
import { api, formatDate } from './api.js';
import { useToast } from './toast.jsx';
import { useUrlTab } from './useUrlTab.js';

const INTEGRATIONS_TABS = ['email', 'subscribers', 'payments', 'google', 'gemini', 'o365'];

export default function IntegrationsPage({ user = null, initialTab = '' }) {
  const isManagedLocked = Boolean(user?.managed_hosting && !user?.is_platform_support);
  const showToast = useToast();
  const [tab, setTab] = useUrlTab('integrations', INTEGRATIONS_TABS, 'email', initialTab);
  const [cfg, setCfg] = useState(null);
  const [apiKey, setApiKey] = useState('');
  const [projectId, setProjectId] = useState('');
  const [enabled, setEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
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
  const [subData, setSubData] = useState({ topics: [], counts: {}, subscribers: [] });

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

  const loadConfig = useCallback(async () => {
    const [data, em, subs, ai, o365] = await Promise.all([
      api('/api/integrations/google-cloud'),
      api('/api/integrations/email'),
      api('/api/subscriptions').catch(() => ({ topics: [], counts: {}, subscribers: [] })),
      api('/api/ai/status').catch(() => null),
      api('/api/integrations/o365').catch(() => null),
    ]);
    if (o365) {
      setO365Cfg(o365);
      setO365Enabled(Boolean(o365.enabled));
      setO365TenantId(o365.tenant_id || '');
      setO365ClientId(o365.client_id || '');
      setO365Domains(o365.allowed_domains || '');
      setO365AutoProv(Boolean(o365.auto_provision));
      setO365DefaultRole(o365.default_role || 'non_admin_staff');
    }
    setCfg(data);
    setProjectId(data.project_id || '');
    setEnabled(data.has_api_key ? Boolean(data.enabled) : true);

    setEmailCfg(em);
    setSmtpHost(em.smtp_host || 'smtp.gmail.com');
    setSmtpPort(String(em.smtp_port || 587));
    setSmtpUsername(em.smtp_username || '');
    setSenderEmail(em.sender_email || '');
    setEmailEnabled(em.has_password ? Boolean(em.enabled) : true);
    setSubData(subs || { topics: [], counts: {}, subscribers: [] });
    if (ai) {
      setGeminiCfg(ai);
      setGeminiModel(ai.model || 'gemini-3.5-flash-lite');
      if (ai.daily_spend_limit_usd !== undefined && ai.daily_spend_limit_usd !== null) {
        setGeminiDailyCap(String(ai.daily_spend_limit_usd));
      }
      setExternalUrls(Array.isArray(ai.external_search_urls) ? ai.external_search_urls : []);
    }
  }, []);

  useEffect(() => {
    loadConfig().catch((e) => showToast(e.message, 'error'));
  }, [loadConfig, showToast]);

  async function handleSave(e) {
    e.preventDefault();
    setStatusMsg({ text: '', isError: false });
    if (!cfg?.has_api_key && !apiKey.trim()) {
      setStatusMsg({ text: 'Please enter a Google Cloud API key to link.', isError: true });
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
      setStatusMsg({ text: err.message, isError: true });
    } finally {
      setBusy(false);
    }
  }

  async function handleTest() {
    setStatusMsg({ text: 'Validating API key with Google Cloud…', isError: false });
    setBusy(true);
    try {
      const res = await api('/api/integrations/google-cloud/validate', {
        method: 'POST',
        body: JSON.stringify({ api_key: apiKey.trim() || null }),
      });
      if (res.config) setCfg(res.config);
      setStatusMsg({ text: res.message, isError: !res.valid });
      showToast(res.valid ? 'Google Cloud API key is valid' : 'Google Cloud API key validation failed', res.valid ? 'ok' : 'error');
    } catch (err) {
      setStatusMsg({ text: err.message, isError: true });
    } finally {
      setBusy(false);
    }
  }

  async function handleDisconnect() {
    if (!window.confirm('Remove the stored Google Cloud API key and disable this integration?')) return;
    setBusy(true);
    setStatusMsg({ text: '', isError: false });
    try {
      const updated = await api('/api/integrations/google-cloud', { method: 'DELETE' });
      setCfg(updated);
      setApiKey('');
      setProjectId('');
      setEnabled(true);
      setStatusMsg({ text: 'Google Cloud account unlinked.', isError: false });
      showToast('Google Cloud API key removed', 'ok');
    } catch (err) {
      setStatusMsg({ text: err.message, isError: true });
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
          Email (SMTP), Google Cloud, and AI Assistant credentials are managed by your hosting provider. You can still send test emails, manage Subscribers &amp; Bulletins, and configure Stripe payments.
        </div>
      )}
      <div className="tabs">
        <button type="button" className={`btn sm${tab === 'email' ? ' active' : ''}`} onClick={() => setTab('email')}>
          Outgoing Email (SMTP)
        </button>
        <button type="button" className={`btn sm${tab === 'subscribers' ? ' active' : ''}`} onClick={() => setTab('subscribers')}>
          Subscribers &amp; Bulletins ({(subData.subscribers || []).length})
        </button>
        <button type="button" className={`btn sm${tab === 'payments' ? ' active' : ''}`} onClick={() => setTab('payments')}>
          Payments (Stripe)
        </button>
        {!isManagedLocked && (
          <>
            <button type="button" className={`btn sm${tab === 'google' ? ' active' : ''}`} onClick={() => setTab('google')}>
              Google Cloud
            </button>
            <button type="button" className={`btn sm${tab === 'gemini' ? ' active' : ''}`} onClick={() => setTab('gemini')}>
              Gemini AI Assistant
            </button>
            <button type="button" className={`btn sm${tab === 'o365' ? ' active' : ''}`} onClick={() => setTab('o365')}>
              Microsoft 365 SSO
            </button>
          </>
        )}
      </div>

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
                setO365Msg({ text: err.message || 'Failed to save Microsoft 365 SSO settings', isError: true });
              } finally {
                setO365Busy(false);
              }
            }}
            style={{ display: 'grid', gap: '.75rem', maxWidth: 560 }}
          >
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
              <label htmlFor="o365-dom">Allowed Email Domains (comma-separated, optional)</label>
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
              <button type="submit" className="btn primary" disabled={o365Busy}>{o365Busy ? 'Saving…' : 'Save Microsoft 365 SSO'}</button>
              {o365Cfg?.has_client_secret && (
                <button
                  type="button"
                  className="btn danger"
                  disabled={o365Busy}
                  onClick={async () => {
                    await api('/api/integrations/o365', { method: 'DELETE' });
                    setO365Enabled(false);
                    setO365TenantId('');
                    setO365ClientId('');
                    setO365Secret('');
                    setO365Msg({ text: 'Microsoft 365 SSO configuration removed.', isError: false });
                    await loadConfig();
                  }}
                >
                  Remove
                </button>
              )}
              {o365Msg.text && <span className={o365Msg.isError ? 'error-msg' : 'ok-msg'} style={{ margin: 0 }}>{o365Msg.text}</span>}
            </div>
          </form>
        </div>
      )}

      {tab === 'gemini' && (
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
            const isMuse = geminiModel.startsWith('muse-');
            if (isMuse && !geminiCfg?.meta_configured && !metaKey.trim()) {
              setGeminiMsg({ text: 'Please enter a Meta AI API key for muse-spark-1.2-contributor.', isError: true });
              return;
            }
            if (!isMuse && !geminiCfg?.gemini_configured && !geminiCfg?.configured && !geminiKey.trim()) {
              setGeminiMsg({ text: 'Please enter a Gemini API key.', isError: true });
              return;
            }
            setGeminiBusy(true);
            try {
              const parsedCap = Number.parseFloat(geminiDailyCap);
              const payload = {
                model: geminiModel,
                daily_spend_limit_usd: Number.isFinite(parsedCap) && parsedCap >= 0 ? parsedCap : 1.0,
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
              setGeminiMsg({ text: err.message || 'Failed to verify AI API key.', isError: true });
            } finally {
              setGeminiBusy(false);
            }
          }}
          style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}
        >
          <div className="field">
            <label htmlFor="gemini-model">AI Model</label>
            <select
              id="gemini-model"
              value={geminiModel}
              onChange={(e) => setGeminiModel(e.target.value)}
            >
              {(geminiCfg?.available_models || ['gemini-3.5-flash-lite', 'gemini-3.1-flash-lite', 'gemini-3.8-flash', 'gemini-3.8-pro', 'muse-spark-1.2-contributor']).map((m) => (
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
                  ? ` / $${Number(geminiCfg.daily_spend_limit_usd).toFixed(2)} (${geminiCfg.today_requests || 0} calls)`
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
                ? 'Replace Meta AI API Key (for muse-spark-1.2-contributor — leave blank to keep current key)'
                : 'Meta AI API Key (for muse-spark-1.2-contributor)'}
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
                <input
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
                  onClick={() => setExternalUrls((prev) => prev.filter((_, i) => i !== idx))}
                >
                  Remove
                </button>
              </div>
            ))}
          </div>

          <div className="actions">
            <button type="submit" className="btn primary" disabled={geminiBusy}>
              {geminiBusy ? 'Verifying…' : 'Verify & Save'}
            </button>
            {geminiCfg?.configured && geminiCfg?.source !== 'env' && (
              <button
                type="button"
                className="btn danger"
                disabled={geminiBusy}
                onClick={async () => {
                  if (!window.confirm('Remove the stored AI API keys?')) return;
                  setGeminiBusy(true);
                  setGeminiMsg({ text: '', isError: false });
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
                    setGeminiMsg({ text: err.message, isError: true });
                  } finally {
                    setGeminiBusy(false);
                  }
                }}
              >
                Remove Keys
              </button>
            )}
          </div>

          {geminiMsg.text && (
            <p className={geminiMsg.isError ? 'error-msg' : 'ok-msg'} style={{ margin: 0 }}>
              {geminiMsg.text}
            </p>
          )}
        </form>
      </div>
      )}

      {tab === 'google' && (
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
              placeholder="e.g. my-city-civicdesk"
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
            <button type="submit" className="btn primary" disabled={busy}>
              {busy ? 'Validating…' : 'Validate & Save'}
            </button>
            <button
              type="button"
              className="btn"
              disabled={busy || (!apiKey.trim() && !cfg?.has_api_key)}
              onClick={handleTest}
            >
              Test Connection
            </button>
            {cfg?.has_api_key && (
              <button type="button" className="btn danger" disabled={busy} onClick={handleDisconnect}>
                Unlink Key
              </button>
            )}
          </div>

          {statusMsg.text && (
            <div className={statusMsg.isError ? 'error-msg' : 'ok-msg'} role="status">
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
              <a href="https://myaccount.google.com/apppasswords" target="_blank" rel="noreferrer">App Password</a>).
              Configure who receives each notification type inside each module&apos;s Preferences page.
            </p>
          </div>
          {emailCfg && (
            <span className={`badge ${emailCfg.has_password && emailCfg.enabled ? 'active' : 'disabled'}`}>
              {emailCfg.has_password ? (emailCfg.enabled ? 'Enabled' : 'Configured (Disabled)') : 'Not Configured'}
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
              setEmailMsg({ text: err.message, isError: true });
            } finally {
              setEmailBusy(false);
            }
          }}
          style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}
        >
          {!isManagedLocked && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '.75rem' }}>
            <div className="field">
              <label htmlFor="em-host">SMTP Host</label>
              <input
                id="em-host"
                required
                placeholder="smtp.gmail.com"
                value={smtpHost}
                onChange={(e) => setSmtpHost(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="em-port">SMTP Port</label>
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
            <label htmlFor="em-sender">Sender Email (From Address)</label>
            <input
              id="em-sender"
              type="email"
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
              {emailCfg?.has_password ? 'Replace SMTP Password / App Password (leave blank to keep current)' : 'SMTP Password / App Password'}
            </label>
            <input
              id="em-pass"
              type="password"
              autoComplete="off"
              placeholder={emailCfg?.has_password ? 'Enter new password to replace…' : 'Enter SMTP password or App Password'}
              value={appPassword}
              onChange={(e) => setAppPassword(e.target.value)}
            />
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

          <div className="field">
            <label htmlFor="em-test-to">Test Email Recipient</label>
            <input
              id="em-test-to"
              type="email"
              placeholder="Enter email address to send a test message"
              value={testRecipient}
              onChange={(e) => setTestRecipient(e.target.value)}
            />
          </div>

          <div className="actions">
            {!isManagedLocked && (
              <button type="submit" className="btn primary" disabled={emailBusy}>
                {emailBusy ? 'Saving…' : 'Save Email Settings'}
              </button>
            )}
            <button
              type="button"
              className="btn"
              disabled={emailBusy || !emailCfg?.has_password || !testRecipient.trim()}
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
            </button>
            {!isManagedLocked && emailCfg?.has_password && (
              <button
                type="button"
                className="btn danger"
                disabled={emailBusy}
                onClick={async () => {
                  if (!window.confirm('Remove stored SMTP password and disable email notifications?')) return;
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
              </button>
            )}
          </div>

          {emailMsg.text && (
            <div className={emailMsg.isError ? 'error-msg' : 'ok-msg'} role="status">
              {emailMsg.text}
            </div>
          )}
        </form>
      </div>
      )}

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
          <p className="muted" style={{ margin: 0 }}>No public subscribers yet.</p>
        ) : (
          <table>
            <thead>
              <tr><th>Email</th><th>Topic</th><th>Status</th><th>Subscribed</th><th>Action</th></tr>
            </thead>
            <tbody>
              {subData.subscribers.map((s) => (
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
                      onClick={async () => {
                        await api(`/api/subscriptions/${s.id}`, { method: 'DELETE' });
                        setSubData((prev) => ({
                          ...prev,
                          subscribers: prev.subscribers.filter((x) => x.id !== s.id),
                        }));
                        showToast('Subscriber removed', 'ok');
                      }}
                    >
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      )}

      {tab === 'payments' && <StripePaymentsCard showToast={showToast} />}
    </section>
  );
}

function BulletinComposer({ topics, showToast }) {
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
    <details style={{ marginBottom: '1rem', padding: '.75rem', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6 }}>
      <summary style={{ cursor: 'pointer', fontWeight: 600, fontSize: '.92rem', color: '#1e293b' }}>
        Send Email Bulletin / Newsletter to Subscribers
      </summary>
      <form onSubmit={handleSend} style={{ display: 'grid', gap: '.65rem', marginTop: '.75rem' }}>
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

function StripePaymentsCard({ showToast }) {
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
