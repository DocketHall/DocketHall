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
import type { GeminiSettings } from './useGeminiSettings.js';

export default function GeminiKeyFields({ gemini }: { gemini: GeminiSettings }) {
  const { geminiCfg, geminiKey, setGeminiKey, metaKey, setMetaKey } = gemini;
  return (
    <>
      <div className="field">
        <label htmlFor="gemini-api-key">
          {geminiCfg?.gemini_configured ? 'Replace Gemini API Key (leave blank to keep current key)' : 'Gemini API Key'}
        </label>
        <input
          id="gemini-api-key"
          type="password"
          autoComplete="new-password"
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
          autoComplete="new-password"
          placeholder={geminiCfg?.meta_configured ? '•••••••• (saved)' : 'Paste Meta AI API key'}
          value={metaKey}
          onChange={(e) => setMetaKey(e.target.value)}
        />
      </div>
    </>
  );
}
