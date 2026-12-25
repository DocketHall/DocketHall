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
import { formatMoney } from '../../core/api.js';
import type { GeminiSettings } from './useGeminiSettings.js';

export default function GeminiModelFields({ gemini }: { gemini: GeminiSettings }) {
  const { geminiCfg, geminiModel, setGeminiModel, geminiDailyCap, setGeminiDailyCap } = gemini;
  return (
    <>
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
          <div className="muted help-text">
            Today&apos;s estimated spend: ${(geminiCfg.today_spend_usd || 0).toFixed(4)}
            {Number(geminiCfg.daily_spend_limit_usd) > 0
              ? ` / ${formatMoney(Number(geminiCfg.daily_spend_limit_usd))} (${geminiCfg.today_requests || 0} calls)`
              : ` (unlimited, ${geminiCfg.today_requests || 0} calls)`}
          </div>
        )}
      </div>
    </>
  );
}
