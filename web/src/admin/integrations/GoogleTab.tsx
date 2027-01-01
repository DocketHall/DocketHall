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
import Tag from '../../core/Tag.jsx';
import { api, formatDate } from '../../core/api.js';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import Form from '../../core/Form.jsx';
import { useAppForm } from '../../core/form.js';
import { useToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { fieldMessage } from './fieldMessage.js';
import SectionLoadError from './SectionLoadError.jsx';
import { SETTINGS_FAILED, SETTINGS_PAGE } from './settingsPage.js';
import { useBesideForm } from './useBesideForm.js';
import type { GoogleConfig } from './types.js';
import type { GoogleConfigOut, GoogleKeyCheckedOut } from '../../core/apiTypes/index.js';

const PATH = '/api/integrations/google-cloud';

const formOf = (cfg?: GoogleConfig) => ({
  api_key: '',
  project_id: cfg?.project_id || '',
  enabled: cfg?.has_api_key ? Boolean(cfg.enabled) : true,
});

function GoogleSummary({ cfg }: { cfg?: GoogleConfig }) {
  if (!cfg?.has_api_key) return null;
  return (
    <div
      className="surface box-pad gap-below stack-md small-text"
    >
      <div><strong>Stored API Key:</strong> <code>{cfg.api_key_masked}</code></div>
      {cfg.project_id && <div><strong>Project ID:</strong> {cfg.project_id}</div>}
      <div><strong>Last Validated:</strong> {cfg.validated_at ? formatDate(cfg.validated_at) : 'Not yet validated'}</div>
      {cfg.last_status && <div><strong>Validation Status:</strong> {cfg.last_status}</div>}
    </div>
  );
}

export default function GoogleTab() {
  const showToast = useToast();
  const loaded = useApi<GoogleConfigOut>(PATH, SETTINGS_FAILED);
  const cfg = loaded.data;
  const [message, setMessage] = useState('');
  const form = useAppForm({
    values: formOf(cfg),
    blankAfter: true, // the key is not left on the page
    ...SETTINGS_PAGE,
    send: async ({ api_key, project_id, enabled }) => {
      setMessage('');
      if (!cfg?.has_api_key && !api_key.trim()) throw fieldMessage('Please enter a Google Cloud API key to link.', 'api_key');
      return api<GoogleConfigOut>(PATH, {
        method: 'PUT',
        body: JSON.stringify({ project_id: project_id.trim(), enabled, validate_key: true, api_key: api_key.trim() || undefined }),
      });
    },
    done: (updated) => {
      loaded.change(() => updated);
      setMessage(updated.last_status || 'Google Cloud configuration saved.');
      showToast('Google Cloud settings saved', 'ok');
    },
  });
  const typedKey = useWatch({ control: form.control, name: 'api_key' });
  const [working, run] = useBesideForm(form);
  const busy = form.busy || working;

  const test = () => run(async () => {
    setMessage('Validating API key with Google Cloud…');
    try {
      const res = await api<GoogleKeyCheckedOut>(`${PATH}/validate`, { method: 'POST', body: JSON.stringify({ api_key: typedKey.trim() || null }) });
      const { config } = res;
      if (config) loaded.change(() => config);
      showToast(res.valid ? 'Google Cloud API key is valid' : 'Google Cloud API key validation failed', res.valid ? 'ok' : 'error');
      if (!res.valid) throw fieldMessage(res.message, 'api_key');
      setMessage(res.message);
    } catch (err) {
      setMessage('');
      throw err;
    }
  });

  const unlink = () => run(async () => {
    setMessage('');
    const updated = await api<GoogleConfigOut>(PATH, { method: 'DELETE' });
    loaded.change(() => updated);
    form.startOver();
    setMessage('Google Cloud account unlinked.');
    showToast('Google Cloud API key removed', 'ok');
  });

  return (
    <>
      <SectionLoadError message={loaded.error} onRetry={loaded.reload} />
      <div className="card">
        <div className="between gap-below">
          <div>
            <h2 className="flush">Google Cloud Account (Optional)</h2>
            <p className="muted subtitle">
              Optionally link a Google Cloud API key for future Google services. Keys are validated directly against the Google Cloud API before saving.
            </p>
          </div>
          {cfg && (
            <Tag tone={cfg.has_api_key && cfg.enabled ? 'ok' : 'danger'}>
              {cfg.has_api_key ? (cfg.enabled ? 'Linked & Enabled' : 'Linked (Disabled)') : 'Not Linked'}
            </Tag>
          )}
        </div>

        <GoogleSummary cfg={cfg} />

        <Form of={form} className="single-column column-narrow">
          <div className="field">
            <label htmlFor="gc-api-key">
              {cfg?.has_api_key ? 'Replace Google Cloud API Key (leave blank to keep current key)' : 'Google Cloud API Key'}
            </label>
            <input
              id="gc-api-key"
              type="password"
              autoComplete="new-password"
              placeholder={cfg?.has_api_key ? 'Enter new key to replace existing…' : 'AIza…'}
              {...form.register('api_key')}
            />
          </div>

          <div className="field">
            <label htmlFor="gc-project-id">Google Cloud Project ID (optional)</label>
            <input id="gc-project-id" placeholder="e.g. my-city-dockethall" {...form.register('project_id')} />
          </div>

          <label className="check-option">
            <input type="checkbox" {...form.register('enabled')} />
            <span>Enable Google Cloud integration</span>
          </label>

          <div className="actions">
            <BusyButton type="submit" className="btn primary" busy={busy || !cfg}>
              {busy ? 'Validating…' : 'Validate & Save'}
            </BusyButton>
            <BusyButton className="btn" busy={busy || (!typedKey.trim() && !cfg?.has_api_key)} onClick={test}>Test Connection</BusyButton>
            {cfg?.has_api_key && <BusyButton className="btn danger" busy={busy} onClick={unlink}>Unlink Key</BusyButton>}
          </div>

          <LiveStatus className="ok-msg">{message}</LiveStatus>
        </Form>
      </div>
    </>
  );
}
