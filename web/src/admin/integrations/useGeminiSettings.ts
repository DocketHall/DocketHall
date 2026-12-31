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

import { useState } from 'react';
import type React from 'react';
import { api } from '../../core/api.js';
import { listOf } from '../../core/loaded.js';
import { useRecordEdits } from '../../core/recordForm.js';
import type { ShowToast } from '../../core/toast.jsx';
import { useApi } from '../../core/useApi.js';
import { fieldMessage } from './fieldMessage.js';
import { SETTINGS_PAGE, SETTINGS_FAILED } from './settingsPage.js';
import type { AiKeys, AiSaved, AiStatus, StatusLine } from './types.js';
import type { AiDisabledOut, AiSettingsOut, AiStatusOut } from '../../core/apiTypes/index.js';

const formOf = (cfg?: AiStatus) => ({
  model: cfg?.model || 'gemini-3.5-flash-lite',
  dailyCap: String(cfg?.daily_spend_limit_usd ?? '1.00'),
  externalUrls: listOf(cfg?.external_search_urls),
  geminiKey: '',
  metaKey: '',
});

type GeminiForm = ReturnType<typeof formOf>;

/** What the form lacks before it can be sent, or null. */
function geminiProblem(cfg: AiStatus | undefined, { model, dailyCap, geminiKey, metaKey }: GeminiForm) {
  const isMuse = model.startsWith('muse-');
  if (isMuse && !cfg?.meta_configured && !metaKey.trim()) {
    return fieldMessage(`Please enter a Meta AI API key for ${model}.`, 'meta_api_key');
  }
  if (!isMuse && !cfg?.gemini_configured && !cfg?.configured && !geminiKey.trim()) {
    return fieldMessage('Please enter a Gemini API key.', 'api_key');
  }
  const parsedCap = Number.parseFloat(dailyCap);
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

export function useGeminiSettings(showToast: ShowToast) {
  const loaded = useApi<AiStatusOut>('/api/ai/status', SETTINGS_FAILED);
  const geminiCfg = loaded.data;
  const edits = useRecordEdits('gemini', formOf(geminiCfg), SETTINGS_PAGE);
  const form = edits.values;
  const [geminiBusy, setGeminiBusy] = useState(false);
  const [geminiMsg, setGeminiMsg] = useState<StatusLine>({ text: '', isError: false });
  const [geminiError, setGeminiError] = useState<unknown>(null);

  async function saveGemini(e: React.FormEvent) {
    e.preventDefault();
    setGeminiMsg({ text: '', isError: false });
    setGeminiError(null);
    const problem = geminiProblem(geminiCfg, form);
    if (problem) {
      setGeminiError(problem);
      return;
    }
    const parsedCap = Number.parseFloat(form.dailyCap);
    setGeminiBusy(true);
    try {
      const payload: Record<string, string | number | string[]> = {
        model: form.model,
        daily_spend_limit_usd: parsedCap,
        external_search_urls: form.externalUrls.map((u) => u.trim()).filter(Boolean),
      };
      if (form.geminiKey.trim()) payload.api_key = form.geminiKey.trim();
      if (form.metaKey.trim()) payload.meta_api_key = form.metaKey.trim();
      const res = await api<AiSettingsOut>('/api/ai/config', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      loaded.change((now) => savedConfig(now, res));
      edits.markSaved(form);
      setGeminiMsg({ text: `Verified and saved (${res.model}).`, isError: false });
      showToast(`Saved AI settings (${res.model})`, 'ok');
    } catch (err) {
      setGeminiError(err);
    } finally {
      setGeminiBusy(false);
    }
  }

  async function removeGeminiKeys() {
    setGeminiBusy(true);
    setGeminiMsg({ text: '', isError: false });
    setGeminiError(null);
    try {
      const res = await api<AiDisabledOut>('/api/ai/config', { method: 'DELETE' });
      loaded.change((now) => clearedConfig(now, res));
      edits.markSaved({ geminiKey: form.geminiKey, metaKey: form.metaKey });
      setGeminiMsg({ text: 'AI API keys removed.', isError: false });
      showToast('AI API keys removed', 'ok');
    } catch (err) {
      setGeminiError(err);
    } finally {
      setGeminiBusy(false);
    }
  }

  return {
    geminiCfg, form, type: edits.setValues, geminiBusy, geminiMsg, geminiError, loadError: loaded.error, reload: loaded.reload,
    saveGemini, removeGeminiKeys,
  };
}

export type GeminiSettings = ReturnType<typeof useGeminiSettings>;
