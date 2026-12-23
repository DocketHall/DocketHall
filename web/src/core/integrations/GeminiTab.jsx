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
import BusyButton from '../BusyButton.jsx';
import FormError from '../FormError.jsx';
import ExternalUrlsField from './ExternalUrlsField.jsx';
import GeminiKeyFields from './GeminiKeyFields.jsx';
import GeminiModelFields from './GeminiModelFields.jsx';

function GeminiSummary({ geminiCfg }) {
  if (!geminiCfg?.configured) return null;
  return (
    <div
      className="u-background-slate-50 u-border-1px-solid-slate-200 u-border-radius-6px u-padding-0p75rem u-margin-bottom-1rem u-font-size-0p88rem u-display-grid u-gap-0p25rem"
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

export default function GeminiTab({ gemini }) {
  const { geminiCfg, geminiBusy, geminiMsg, geminiError, saveGemini, removeGeminiKeys } = gemini;
  return (
    <div className="card">
      <div className="between u-margin-bottom-0p75rem">
        <div>
          <h2 className="u-margin-0">AI Assistant (Gemini &amp; Meta Muse)</h2>
          <p className="muted u-margin-4px-0-0">
            Configure the AI model and API keys (Google Gemini or Meta Muse Spark) used by the AI Assistant and Permit Review checks.
          </p>
        </div>
        {geminiCfg && (
          <span className={`badge ${geminiCfg.configured ? 'active' : 'disabled'}`}>
            {geminiCfg.configured ? 'Configured' : 'Not Configured'}
          </span>
        )}
      </div>

      <GeminiSummary geminiCfg={geminiCfg} />

      <form
        onSubmit={saveGemini}
        className="u-display-grid u-gap-0p9rem u-max-width-560px"
      >
        <FormError error={geminiError} fields={{ model: 'gemini-model', daily_spend_limit_usd: 'gemini-daily-cap', api_key: 'gemini-api-key', meta_api_key: 'meta-api-key' }} />
        <GeminiModelFields gemini={gemini} />

        <GeminiKeyFields gemini={gemini} />

        <ExternalUrlsField externalUrls={gemini.externalUrls} setExternalUrls={gemini.setExternalUrls} />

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

        {geminiMsg.text && (
          <p role="status" className="ok-msg u-margin-0">
            {geminiMsg.text}
          </p>
        )}
      </form>
    </div>
  );
}
