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
import Tag from '../../core/Tag.jsx';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import type { AppForm } from '../../core/form.js';
import { listOf } from '../../core/loaded.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import ExternalUrlsField from './ExternalUrlsField.jsx';
import { fieldMessage } from './fieldMessage.js';
import GeminiKeyFields from './GeminiKeyFields.jsx';
import GeminiModelFields from './GeminiModelFields.jsx';
import SectionLoadError from './SectionLoadError.jsx';
import { SETTINGS_FAILED, SETTINGS_PAGE } from './settingsPage.js';
import { useBesideForm } from './useBesideForm.js';
import type { AiKeys, AiSaved, AiStatus } from './types.js';
import type { AiDisabledOut, AiSettingsOut, AiStatusOut } from '../../core/apiTypes/index.js';

const formOf = (cfg?: AiStatus) => ({
  model: cfg?.model || 'gemini-3.5-flash-lite',
  daily_spend_limit_usd: String(cfg?.daily_spend_limit_usd ?? '1.00'),
  external_search_urls: listOf(cfg?.external_search_urls),
  api_key: '',
  meta_api_key: '',
});

type GeminiValues = ReturnType<typeof formOf>;
export type GeminiForm = AppForm<GeminiValues>;

/** What the form lacks before it can be sent, or null. */
function geminiProblem(cfg: AiStatus | undefined, { model, daily_spend_limit_usd, api_key, meta_api_key }: GeminiValues) {
  const isMuse = model.startsWith('muse-');
  if (isMuse && !cfg?.meta_configured && !meta_api_key.trim()) {
    return fieldMessage(`Please enter a Meta AI API key for ${model}.`, 'meta_api_key');
  }
  if (!isMuse && !cfg?.gemini_configured && !cfg?.configured && !api_key.trim()) {
    return fieldMessage('Please enter a Gemini API key.', 'api_key');
  }
  const parsedCap = Number.parseFloat(daily_spend_limit_usd);
  if (!Number.isFinite(parsedCap) || parsedCap < 0) {
    return fieldMessage('Enter a daily spend cap, or 0 for unlimited.', 'daily_spend_limit_usd');
  }
  return null;
}

/** What was spent today and the models there are stay as they were: a save does not answer them. */
const savedConfig = (now: AiStatus, res: AiSaved): AiStatus => ({
  ...now,
  configured: !!res.configured,
  gemini_configured: res.gemini_configured ?? now.gemini_configured,
  meta_configured: res.meta_configured ?? now.meta_configured,
  model: res.model,
  source: res.source,
  daily_spend_limit_usd: res.daily_spend_limit_usd,
  external_search_urls: listOf(res.external_search_urls),
});

const clearedConfig = (now: AiStatus, res: AiKeys): AiStatus => ({
  ...now,
  configured: !!res.configured,
  gemini_configured: !!res.gemini_configured,
  meta_configured: !!res.meta_configured,
  model: res.model,
  source: res.source,
});

function GeminiSummary({ geminiCfg }: { geminiCfg?: AiStatus }) {
  if (!geminiCfg?.configured) return null;
  return (
    <div
      className="surface box-pad gap-below stack-md small-text"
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
  );
}

export default function GeminiTab() {
  const showToast = useToast();
  const loaded = useApi<AiStatusOut>('/api/ai/status', SETTINGS_FAILED);
  const cfg = loaded.data;
  const [message, setMessage] = useState('');
  const form = useAppForm({
    values: formOf(cfg),
    blankAfter: true, // the keys are not left on the page
    ...SETTINGS_PAGE,
    send: async (values) => {
      setMessage('');
      const problem = geminiProblem(cfg, values);
      if (problem) throw problem;
      return api<AiSettingsOut>('/api/ai/config', {
        method: 'PUT',
        body: JSON.stringify({
          model: values.model,
          daily_spend_limit_usd: Number.parseFloat(values.daily_spend_limit_usd),
          external_search_urls: values.external_search_urls.map((u) => u.trim()).filter(Boolean),
          api_key: values.api_key.trim() || undefined,
          meta_api_key: values.meta_api_key.trim() || undefined,
        }),
      });
    },
    done: (res) => {
      loaded.change((now) => savedConfig(now, res));
      setMessage(`Verified and saved (${res.model}).`);
      showToast(`Saved AI settings (${res.model})`, 'ok');
    },
  });
  const externalUrls = useWatch({ control: form.control, name: 'external_search_urls' });
  const [working, run] = useBesideForm(form);
  const busy = form.busy || working;

  const removeKeys = () => run(async () => {
    setMessage('');
    const res = await api<AiDisabledOut>('/api/ai/config', { method: 'DELETE' });
    loaded.change((now) => clearedConfig(now, res));
    form.set('api_key', '');
    form.set('meta_api_key', '');
    setMessage('AI API keys removed.');
    showToast('AI API keys removed', 'ok');
  });

  return (
    <>
      <SectionLoadError message={loaded.error} onRetry={loaded.reload} />
      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="flush">AI Assistant (Gemini &amp; Meta Muse)</h2>
            <p className="muted subtitle">
              Configure the AI model and API keys (Google Gemini or Meta Muse Spark) used by the AI Assistant and Permit Review checks.
            </p>
          </div>
          {cfg && (
            <Tag tone={cfg.configured ? 'ok' : 'danger'}>
              {cfg.configured ? 'Configured' : 'Not Configured'}
            </Tag>
          )}
        </div>

        <GeminiSummary geminiCfg={cfg} />

        <Form of={form} className="single-column column-narrow">
          <GeminiModelFields form={form} cfg={cfg} />

          <GeminiKeyFields form={form} cfg={cfg} />

          <ExternalUrlsField externalUrls={externalUrls} setExternalUrls={(next) => form.set('external_search_urls', next)} />

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
              {busy ? 'Verifying…' : 'Verify & Save'}
            </BusyButton>
            {cfg?.configured && cfg.source !== 'env' && <BusyButton className="btn danger" busy={busy} onClick={removeKeys}>Remove Keys</BusyButton>}
          </div>

          <LiveStatus className="ok-msg flush">{message}</LiveStatus>
        </Form>
      </div>
    </>
  );
}
