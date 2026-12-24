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
import { formatDate } from '../../core/api.js';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';

function GoogleSummary({ cfg }) {
  if (!cfg?.has_api_key) return null;
  return (
    <div
      style={{
        background: 'var(--cd-slate-50)',
        border: '1px solid var(--cd-slate-200)',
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
  );
}

export default function GoogleTab({ google }) {
  const { cfg, apiKey, setApiKey, projectId, setProjectId, enabled, setEnabled, busy, googleError, statusMsg, handleSave, handleTest, handleDisconnect } = google;
  return (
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

      <GoogleSummary cfg={cfg} />

      <form data-no-unsaved onSubmit={handleSave} style={{ display: 'grid', gap: '.9rem', maxWidth: 560 }}>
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
  );
}
