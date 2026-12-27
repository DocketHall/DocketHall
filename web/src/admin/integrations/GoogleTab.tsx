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
import Tag from '../../core/Tag.jsx';
import { formatDate } from '../../core/api.js';
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import type { GoogleSettings } from './useGoogleSettings.js';
import type { GoogleConfig } from './types.js';

function GoogleSummary({ cfg }: { cfg: GoogleConfig | null }) {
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

export default function GoogleTab({ google }: { google: GoogleSettings }) {
  const { cfg, apiKey, setApiKey, projectId, setProjectId, enabled, setEnabled, busy, googleError, statusMsg, handleSave, handleTest, handleDisconnect } = google;
  return (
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

      <form data-no-unsaved onSubmit={handleSave} className="single-column column-narrow">
        <FormError error={googleError} fields={{ api_key: 'gc-api-key', project_id: 'gc-project-id' }} />
        <div className="field">
          <label htmlFor="gc-api-key">
            {cfg?.has_api_key ? 'Replace Google Cloud API Key (leave blank to keep current key)' : 'Google Cloud API Key'}
          </label>
          <input
            id="gc-api-key"
            type="password"
            autoComplete="new-password"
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

        <label className="check-option">
          <input
            type="checkbox"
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

        <LiveStatus className="ok-msg">{statusMsg.text}</LiveStatus>
      </form>
    </div>
  );
}
