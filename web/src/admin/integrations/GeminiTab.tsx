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
import LiveStatus from '../../core/LiveStatus.jsx';
import BusyButton from '../../core/BusyButton.jsx';
import FormError from '../../core/FormError.jsx';
import ExternalUrlsField from './ExternalUrlsField.jsx';
import GeminiKeyFields from './GeminiKeyFields.jsx';
import GeminiModelFields from './GeminiModelFields.jsx';
import type { GeminiSettings } from './useGeminiSettings.js';
import type { AiStatus } from './types.js';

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

export default function GeminiTab({ gemini }: { gemini: GeminiSettings }) {
  const { geminiCfg, geminiBusy, geminiMsg, geminiError, saveGemini, removeGeminiKeys } = gemini;
  return (
    <div className="card">
      <div className="between gap-below">
        <div>
          <h2 className="flush">AI Assistant (Gemini &amp; Meta Muse)</h2>
          <p className="muted subtitle">
            Configure the AI model and API keys (Google Gemini or Meta Muse Spark) used by the AI Assistant and Permit Review checks.
          </p>
        </div>
        {geminiCfg && (
          <Tag tone={geminiCfg.configured ? 'ok' : 'danger'}>
            {geminiCfg.configured ? 'Configured' : 'Not Configured'}
          </Tag>
        )}
      </div>

      <GeminiSummary geminiCfg={geminiCfg} />

      <form
        data-no-unsaved
        onSubmit={saveGemini}
        className="single-column column-narrow"
      >
        <FormError error={geminiError} fields={{ model: 'gemini-model', daily_spend_limit_usd: 'gemini-daily-cap', api_key: 'gemini-api-key', meta_api_key: 'meta-api-key' }} />
        <GeminiModelFields gemini={gemini} />

        <GeminiKeyFields gemini={gemini} />

        <ExternalUrlsField externalUrls={gemini.form.externalUrls} setExternalUrls={(externalUrls) => gemini.type({ externalUrls })} />

        <div className="actions">
          <BusyButton type="submit" className="btn primary" busy={geminiBusy || !geminiCfg}>
            {geminiBusy ? 'Verifying…' : 'Verify & Save'}
          </BusyButton>
          {geminiCfg?.configured && geminiCfg?.source !== 'env' && (
            <BusyButton
              type="button"
              className="btn danger"
              busy={geminiBusy}
              onClick={removeGeminiKeys}
            >
              Remove Keys
            </BusyButton>
          )}
        </div>

        <LiveStatus className="ok-msg flush">{geminiMsg.text}</LiveStatus>
      </form>
    </div>
  );
}
